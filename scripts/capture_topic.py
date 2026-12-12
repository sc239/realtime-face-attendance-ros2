#!/usr/bin/env python3
"""Save the images of one topic as PNG files, without a display (works under Wayland, in containers, over SSH).

Run inside the dev container while the pipeline runs:

    python3 /ws/src/repo/scripts/capture_topic.py /clips/gif_frames --seconds 5
    python3 /ws/src/repo/scripts/capture_topic.py /clips/gif_frames --topic /camera/image_raw --max-frames 50

Files are named by the image header stamp, so several captures into the same folder sort in time order.
Then build a GIF on the host: scripts/make_gif.sh ~/clips/gif_frames demo.gif
"""
import argparse
import os
import time

import cv2
from cv_bridge import CvBridge
import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('out_dir')
    parser.add_argument('--topic', default='/face_attendance/debug_image')
    parser.add_argument('--seconds', type=float, default=5.0, help='stop after this long (from the first frame)')
    parser.add_argument('--max-frames', type=int, default=0, help='stop after this many frames (0 = no limit)')
    args = parser.parse_args()
    os.makedirs(args.out_dir, exist_ok=True)

    rclpy.init()
    node = Node('topic_capture')
    bridge = CvBridge()
    state = {'count': 0, 'first': None}

    def on_image(msg):
        stamp_ns = msg.header.stamp.sec * 1_000_000_000 + msg.header.stamp.nanosec
        path = os.path.join(args.out_dir, f'frame_{stamp_ns:020d}.png')
        cv2.imwrite(path, bridge.imgmsg_to_cv2(msg, desired_encoding='bgr8'))
        state['count'] += 1
        if state['first'] is None:
            state['first'] = time.monotonic()

    node.create_subscription(Image, args.topic, on_image, qos_profile_sensor_data)
    node.get_logger().info(f'Waiting for images on {args.topic} ...')
    try:
        while rclpy.ok():
            rclpy.spin_once(node, timeout_sec=0.1)
            if state['first'] is not None and time.monotonic() - state['first'] >= args.seconds:
                break
            if args.max_frames and state['count'] >= args.max_frames:
                break
    except KeyboardInterrupt:
        pass
    node.get_logger().info(f'Saved {state["count"]} frame(s) to {args.out_dir}')
    node.destroy_node()
    rclpy.try_shutdown()


if __name__ == '__main__':
    main()
