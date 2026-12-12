"""Run the pipeline on an image or video file instead of a camera (no v4l2loopback needed).

    ros2 launch face_attendance replay.launch.py file:=/path/to/image_T1.jpg
    ros2 launch face_attendance replay.launch.py file:=/clips/sweep_lossless.mkv rate:=30.0
    ros2 launch face_attendance replay.launch.py file:=image_T1.jpg data_dir:=/tmp/fa_test   # throwaway data

image_publisher publishes the file on /camera/image_raw at `rate` Hz.
To exercise v4l2_camera as well, use scripts/play_clip.sh with attendance.launch.py instead.
"""
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    share = get_package_share_directory('face_attendance')

    return LaunchDescription([
        DeclareLaunchArgument('file', description='Image or video file to publish'),
        DeclareLaunchArgument('rate', default_value='10.0', description='Publish rate in Hz'),
        DeclareLaunchArgument('view', default_value='false', description='Open rqt_image_view'),
        DeclareLaunchArgument('data_dir', default_value='',
                              description='Folder for faces/ and attendance.db (empty: use params.yaml)'),

        Node(
            package='image_publisher', executable='image_publisher_node', name='image_publisher',
            namespace='camera',
            parameters=[{
                'filename': LaunchConfiguration('file'),
                'publish_rate': LaunchConfiguration('rate'),
            }],
        ),
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(os.path.join(share, 'launch', 'attendance.launch.py')),
            launch_arguments={'camera': 'false', 'view': LaunchConfiguration('view'),
                              'data_dir': LaunchConfiguration('data_dir')}.items(),
        ),
    ])
