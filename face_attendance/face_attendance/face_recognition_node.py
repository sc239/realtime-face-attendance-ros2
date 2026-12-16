"""Detects faces in the camera stream and identifies them against the enrolled database.

Subscribes:  image_topic (sensor_msgs/Image)
Publishes:   faces (face_attendance_interfaces/FaceResultArray), liveness not yet scored
Services:    enroll_face (face_attendance_interfaces/EnrollFace)
"""
import os
import time

import cv2
from ament_index_python.packages import get_package_share_directory
from cv_bridge import CvBridge
import rclpy
from rcl_interfaces.msg import SetParametersResult
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image

from face_attendance_interfaces.msg import FaceResult, FaceResultArray
from face_attendance_interfaces.srv import EnrollFace

from .detector import FaceDetector, check_input_mode
from .identity_cache import Identity, IdentityCache
from .recognizer import FaceDatabase, FaceEncoder
from .ros_utils import box_to_msg, RateMeter
from .watchdog import InputWatchdog


class FaceRecognitionNode(Node):
    def __init__(self):
        super().__init__('face_recognition')
        share = get_package_share_directory('face_attendance')

        self.declare_parameter('image_topic', '/camera/image_raw')
        self.declare_parameter('face_db_dir', '~/.ros/face_attendance/faces')
        self.declare_parameter('detector_prototxt', os.path.join(share, 'models/detection/deploy.prototxt'))
        self.declare_parameter('detector_model',
                               os.path.join(share, 'models/detection/Widerface-RetinaFace.caffemodel'))
        self.declare_parameter('detector_confidence', 0.6)
        self.declare_parameter('min_face_size', 40)
        self.declare_parameter('detector_input', 'small')
        self.declare_parameter('match_tolerance', 0.6)
        self.declare_parameter('identity_reuse_s', 0.0)
        self.declare_parameter('process_every_n_frames', 1)
        self.declare_parameter('no_image_warn_s', 5.0)

        p = lambda name: self.get_parameter(name).value  # noqa: E731
        self.detector = FaceDetector(p('detector_prototxt'), p('detector_model'),
                                     p('detector_confidence'), p('min_face_size'),
                                     check_input_mode(p('detector_input')))
        self.encoder = FaceEncoder()
        self.db = FaceDatabase(p('face_db_dir'), p('match_tolerance'))
        self.cache = IdentityCache(float(p('identity_reuse_s')))
        self.every_n = max(1, int(p('process_every_n_frames')))
        self.add_on_set_parameters_callback(self._on_params)

        self.bridge = CvBridge()
        self.latest_bgr = None
        self.frame_count = 0
        self.meter = RateMeter(self.get_logger(), 'recognition')
        self.watchdog = InputWatchdog(float(p('no_image_warn_s')))
        self.create_timer(1.0, self._check_input)

        self.pub = self.create_publisher(FaceResultArray, 'faces', 10)
        self.create_subscription(Image, p('image_topic'), self._on_image, qos_profile_sensor_data)
        self.create_service(EnrollFace, 'enroll_face', self._on_enroll)
        self.get_logger().info(
            f'Listening on {p("image_topic")}; {len(self.db)} enrolled face(s) in {self.db.directory}')

    def _on_params(self, params):
        for prm in params:
            if prm.name == 'match_tolerance':
                self.db.tolerance = float(prm.value)
                self.cache.clear()
            elif prm.name == 'identity_reuse_s':
                if float(prm.value) < 0.0:
                    return SetParametersResult(successful=False, reason='must be >= 0 (0 = off)')
                self.cache.reuse_s = float(prm.value)
            elif prm.name == 'detector_confidence':
                self.detector.confidence_threshold = float(prm.value)
            elif prm.name == 'min_face_size':
                self.detector.min_face_size = int(prm.value)
            elif prm.name == 'detector_input':
                try:
                    self.detector.input_mode = check_input_mode(str(prm.value))
                except ValueError as e:
                    return SetParametersResult(successful=False, reason=str(e))
                self.cache.clear()
            elif prm.name == 'no_image_warn_s':
                self.watchdog.timeout_s = float(prm.value)
            elif prm.name == 'process_every_n_frames':
                if int(prm.value) < 1:
                    return SetParametersResult(successful=False, reason='must be >= 1')
                self.every_n = int(prm.value)
        return SetParametersResult(successful=True)

    def _check_input(self):
        warning = self.watchdog.check()
        if warning:
            self.get_logger().warning(
                f'{warning} Is the camera running and publishing on {self.get_parameter("image_topic").value}?')

    def _on_image(self, msg: Image):
        recovered = self.watchdog.feed()
        if recovered:
            self.get_logger().info(recovered)
        self.frame_count += 1
        bgr = self.bridge.imgmsg_to_cv2(msg, desired_encoding='bgr8')
        self.latest_bgr = bgr
        if self.frame_count % self.every_n:
            return

        t0 = time.perf_counter()
        boxes = self.detector.detect(bgr)
        stamp = msg.header.stamp.sec + msg.header.stamp.nanosec * 1e-9
        identities = self._identify(bgr, boxes, stamp)

        out = FaceResultArray()
        out.header = msg.header  # same stamp as the image, so the anti-spoofing node can sync on it
        for box, who in zip(boxes, identities):
            out.faces.append(FaceResult(bbox=box_to_msg(box), identity=who.name, match_distance=who.distance,
                                        identity_age_s=stamp - who.stamp, liveness_score=-1.0, is_live=False))
        self.pub.publish(out)
        self.meter.tick(time.perf_counter() - t0)

    def _identify(self, bgr, boxes, stamp):
        """Identity of every box: the name it had a moment ago if it stayed in place, else from an embedding."""
        identities = self.cache.lookup(stamp, boxes)
        new = [i for i, who in enumerate(identities) if who is None]
        if new:
            embeddings = self.encoder.encode(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB), [boxes[i] for i in new])
            for i, emb in zip(new, embeddings):
                identities[i] = Identity(*self.db.match(emb), stamp, boxes[i])
        self.cache.store(identities)
        return identities

    def _on_enroll(self, request, response):
        if self.latest_bgr is None:
            response.success, response.message = False, 'No camera image received yet.'
            return response
        bgr = self.latest_bgr.copy()
        boxes = self.detector.detect(bgr)
        if len(boxes) != 1:
            response.success = False
            response.message = f'Need exactly one face in view, found {len(boxes)}.'
            return response
        emb = self.encoder.encode(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB), boxes)[0]
        closest = self.db.closest(emb)
        try:
            self.db.add(request.name, emb)
        except ValueError as e:
            response.success, response.message = False, str(e)
            return response
        self.cache.clear()
        response.success = True
        response.message = f'Enrolled "{request.name.strip()}".'
        if closest and closest[1] <= self.db.tolerance and closest[0] != request.name.strip():
            response.message += f' Warning: also close to "{closest[0]}" (distance {closest[1]:.2f}).'
        self.get_logger().info(response.message)
        return response


def main(args=None):
    rclpy.init(args=args)
    node = FaceRecognitionNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
