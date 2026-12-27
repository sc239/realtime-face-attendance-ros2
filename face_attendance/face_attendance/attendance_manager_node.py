"""Turns verified face results into attendance records.

Subscribes:  faces_verified (FaceResultArray)
Publishes:   attendance_events (AttendanceEvent), once per person per cooldown
Services:    get_attendance (GetAttendance)
"""
import rclpy
from builtin_interfaces.msg import Time
from rcl_interfaces.msg import SetParametersResult
from rclpy.node import Node

from face_attendance_interfaces.msg import AttendanceEvent, FaceResultArray
from face_attendance_interfaces.srv import GetAttendance

from .attendance import AttendanceLog, Observation, TemporalVoter
from .ros_utils import msg_to_box


def _to_time_msg(stamp: float) -> Time:
    sec = int(stamp)
    return Time(sec=sec, nanosec=int((stamp - sec) * 1e9))


class AttendanceManagerNode(Node):
    def __init__(self):
        super().__init__('attendance_manager')
        self.declare_parameter('db_path', '~/.ros/face_attendance/attendance.db')
        self.declare_parameter('min_consecutive_frames', 5)
        self.declare_parameter('max_gap_s', 1.0)
        self.declare_parameter('cooldown_s', 300.0)
        self.declare_parameter('min_streak_s', 1.5)
        self.declare_parameter('min_mean_liveness', 0.6)
        self.declare_parameter('max_not_live_share', 0.0)
        self.declare_parameter('max_not_live_run_s', 0.5)

        p = lambda name: self.get_parameter(name).value  # noqa: E731
        self.log = AttendanceLog(p('db_path'))
        self.voter = TemporalVoter(int(p('min_consecutive_frames')), float(p('max_gap_s')),
                                   float(p('cooldown_s')), float(p('min_streak_s')),
                                   float(p('min_mean_liveness')), float(p('max_not_live_share')),
                                   float(p('max_not_live_run_s')))
        self.add_on_set_parameters_callback(self._on_params)

        self.pub = self.create_publisher(AttendanceEvent, 'attendance_events', 10)
        self.create_subscription(FaceResultArray, 'faces_verified', self._on_faces, 10)
        self.create_service(GetAttendance, 'get_attendance', self._on_get)
        self.get_logger().info(f'Logging attendance to {p("db_path")}')

    def _on_params(self, params):
        for prm in params:
            if prm.name == 'min_consecutive_frames':
                if int(prm.value) < 1:
                    return SetParametersResult(successful=False, reason='must be >= 1')
                self.voter.min_consecutive = int(prm.value)
            elif prm.name == 'max_gap_s':
                self.voter.max_gap_s = float(prm.value)
            elif prm.name == 'cooldown_s':
                self.voter.cooldown_s = float(prm.value)
            elif prm.name == 'min_streak_s':
                if float(prm.value) < 0.0:
                    return SetParametersResult(successful=False, reason='must be >= 0')
                self.voter.min_streak_s = float(prm.value)
            elif prm.name == 'min_mean_liveness':
                self.voter.min_mean_liveness = float(prm.value)
            elif prm.name == 'max_not_live_share':
                if not 0.0 <= float(prm.value) < 1.0:
                    return SetParametersResult(successful=False, reason='must be >= 0 and < 1')
                self.voter.max_not_live_share = float(prm.value)
            elif prm.name == 'max_not_live_run_s':
                self.voter.max_not_live_run_s = float(prm.value)
        return SetParametersResult(successful=True)

    def _on_faces(self, msg: FaceResultArray):
        stamp = msg.header.stamp.sec + msg.header.stamp.nanosec * 1e-9
        if stamp == 0.0:
            stamp = self.get_clock().now().nanoseconds * 1e-9
        # Too-far faces have no liveness verdict: like an unseen face, they neither feed nor break a streak.
        names = self.voter.update(stamp, [
            Observation(f.identity, f.is_live, f.liveness_score, f.identity_age_s <= 0.0, msg_to_box(f.bbox))
            for f in msg.faces if not f.too_far])
        for name in names:
            liveness = max(f.liveness_score for f in msg.faces if f.identity == name)
            self.log.add(name, stamp, liveness)
            self.pub.publish(AttendanceEvent(stamp=_to_time_msg(stamp), identity=name,
                                             liveness_score=float(liveness)))
            self.get_logger().info(f'Marked present: {name} (liveness {liveness:.2f})')

    def _on_get(self, request, response):
        try:
            rows = self.log.on_day(request.date.strip() or None)
        except ValueError:
            self.get_logger().warning(f'Bad date "{request.date}", expected YYYY-MM-DD')
            return response
        response.events = [AttendanceEvent(stamp=_to_time_msg(s), identity=n, liveness_score=float(lv))
                           for n, s, lv in rows]
        return response

    def destroy_node(self):
        self.log.close()
        super().destroy_node()


def main(args=None):
    rclpy.init(args=args)
    node = AttendanceManagerNode()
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
