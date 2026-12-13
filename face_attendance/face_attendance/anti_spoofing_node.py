"""Scores each recognized face for liveness (real face vs. photo or screen replay).

Subscribes:  image_topic (sensor_msgs/Image) and faces (FaceResultArray),
             time-synchronized with message_filters
Publishes:   faces_verified (FaceResultArray with liveness filled in)
             debug_image (sensor_msgs/Image, annotated; if publish_debug_image is true)
"""
import os
import time

import cv2
from ament_index_python.packages import get_package_share_directory
from cv_bridge import CvBridge
import message_filters
import rclpy
from rcl_interfaces.msg import SetParametersResult
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image

from face_attendance_interfaces.msg import FaceResultArray

from .liveness import is_too_far, LivenessClassifier
from .recognizer import UNKNOWN
from .ros_utils import msg_to_box, RateMeter


class AntiSpoofingNode(Node):
    def __init__(self):
        super().__init__('anti_spoofing')
        share = get_package_share_directory('face_attendance')

        self.declare_parameter('image_topic', '/camera/image_raw')
        self.declare_parameter('model_dir', os.path.join(share, 'models/anti_spoof'))
        self.declare_parameter('device', 'cpu')  # or 'cuda:0'
        self.declare_parameter('liveness_threshold', 0.5)
        self.declare_parameter('min_liveness_face_px', 85)
        self.declare_parameter('sync_slop_s', 0.05)
        self.declare_parameter('publish_debug_image', True)

        p = lambda name: self.get_parameter(name).value  # noqa: E731
        self.classifier = LivenessClassifier(p('model_dir'), p('device'))
        self.threshold = float(p('liveness_threshold'))
        self.min_face_px = int(p('min_liveness_face_px'))
        self.debug = bool(p('publish_debug_image'))
        self.add_on_set_parameters_callback(self._on_params)

        self.bridge = CvBridge()
        self.meter = RateMeter(self.get_logger(), 'anti-spoofing')
        self.pub = self.create_publisher(FaceResultArray, 'faces_verified', 10)
        self.debug_pub = self.create_publisher(Image, 'debug_image', qos_profile_sensor_data)

        image_sub = message_filters.Subscriber(self, Image, p('image_topic'),
                                               qos_profile=qos_profile_sensor_data)
        faces_sub = message_filters.Subscriber(self, FaceResultArray, 'faces')
        self.sync = message_filters.ApproximateTimeSynchronizer(
            [image_sub, faces_sub], queue_size=30, slop=float(p('sync_slop_s')))
        self.sync.registerCallback(self._on_synced)
        self.get_logger().info(
            f'{len(self.classifier.models)} MiniFASNet models on {self.classifier.device}, '
            f'threshold {self.threshold}, no verdict below {self.min_face_px} px face width')

    def _on_params(self, params):
        for prm in params:
            if prm.name == 'liveness_threshold':
                if not 0.0 <= float(prm.value) <= 1.0:
                    return SetParametersResult(successful=False, reason='must be in [0, 1]')
                self.threshold = float(prm.value)
            elif prm.name == 'min_liveness_face_px':
                if int(prm.value) < 0:
                    return SetParametersResult(successful=False, reason='must be >= 0 (0 = off)')
                self.min_face_px = int(prm.value)
            elif prm.name == 'publish_debug_image':
                self.debug = bool(prm.value)
        return SetParametersResult(successful=True)

    def _on_synced(self, image_msg: Image, faces_msg: FaceResultArray):
        t0 = time.perf_counter()
        bgr = self.bridge.imgmsg_to_cv2(image_msg, desired_encoding='bgr8')
        near = []
        for face in faces_msg.faces:
            box = msg_to_box(face.bbox)
            face.too_far = is_too_far(box.w, self.min_face_px)
            if not face.too_far:
                near.append((face, box))
        scores = self.classifier.score(bgr, [box for _, box in near])
        for (face, _), score in zip(near, scores):
            face.liveness_score = float(score)
            face.is_live = score >= self.threshold
        self.pub.publish(faces_msg)
        self.meter.tick(time.perf_counter() - t0)

        if self.debug and self.debug_pub.get_subscription_count() > 0:
            self._publish_debug(bgr, faces_msg, image_msg.header)

    def _publish_debug(self, bgr, faces_msg, header):
        bgr = bgr.copy()  # cv_bridge may hand back a read-only view of the message buffer
        for face in faces_msg.faces:
            b = msg_to_box(face.bbox)
            if face.too_far:
                color, label = (160, 160, 160), 'too far'
            elif not face.is_live:
                color, label = (0, 0, 255), f'SPOOF {face.liveness_score:.2f}'
            elif face.identity == UNKNOWN:
                color, label = (0, 200, 255), f'unknown {face.liveness_score:.2f}'
            else:
                color, label = (0, 200, 0), f'{face.identity} {face.liveness_score:.2f}'
            cv2.rectangle(bgr, (b.x, b.y), (b.x + b.w, b.y + b.h), color, 2)
            cv2.putText(bgr, label, (b.x, max(15, b.y - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
        out = self.bridge.cv2_to_imgmsg(bgr, encoding='bgr8')
        out.header = header
        self.debug_pub.publish(out)


def main(args=None):
    rclpy.init(args=args)
    node = AntiSpoofingNode()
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
