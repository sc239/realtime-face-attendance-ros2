"""Start the camera driver and the three face_attendance nodes.

    ros2 launch face_attendance attendance.launch.py
    ros2 launch face_attendance attendance.launch.py video_device:=/dev/video2 view:=true
    ros2 launch face_attendance attendance.launch.py camera:=false   # e.g. play a rosbag instead
"""
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    share = get_package_share_directory('face_attendance')
    params_file = LaunchConfiguration('params_file')
    image_topic = LaunchConfiguration('image_topic')
    ns = 'face_attendance'

    return LaunchDescription([
        DeclareLaunchArgument('params_file', default_value=os.path.join(share, 'config', 'params.yaml')),
        DeclareLaunchArgument('camera', default_value='true', description='Start v4l2_camera'),
        DeclareLaunchArgument('video_device', default_value='/dev/video0'),
        DeclareLaunchArgument('image_topic', default_value='/camera/image_raw'),
        DeclareLaunchArgument('device', default_value='cpu', description="'cpu' or 'cuda:0'"),
        DeclareLaunchArgument('view', default_value='false', description='Open rqt_image_view'),

        Node(
            package='v4l2_camera', executable='v4l2_camera_node', name='camera', namespace='camera',
            condition=IfCondition(LaunchConfiguration('camera')),
            parameters=[{
                'video_device': LaunchConfiguration('video_device'),
                'image_size': [640, 480],
                'output_encoding': 'rgb8',
            }],
        ),
        Node(
            package='face_attendance', executable='face_recognition_node', name='face_recognition',
            namespace=ns, output='screen',
            parameters=[params_file, {'image_topic': image_topic}],
        ),
        Node(
            package='face_attendance', executable='anti_spoofing_node', name='anti_spoofing',
            namespace=ns, output='screen',
            parameters=[params_file, {'image_topic': image_topic,
                                      'device': LaunchConfiguration('device')}],
        ),
        Node(
            package='face_attendance', executable='attendance_manager_node', name='attendance_manager',
            namespace=ns, output='screen',
            parameters=[params_file],
        ),
        Node(
            package='rqt_image_view', executable='rqt_image_view', name='viewer',
            condition=IfCondition(LaunchConfiguration('view')),
            arguments=[f'/{ns}/debug_image'],
        ),
    ])
