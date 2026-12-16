from glob import glob
import os

from setuptools import find_packages, setup

package_name = 'face_attendance'

setup(
    name=package_name,
    version='1.0.0',
    packages=find_packages(exclude=['test']),
    package_data={'face_attendance.third_party.minifasnet': ['LICENSE']},
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        (os.path.join('share', package_name, 'launch'), glob('launch/*.launch.py')),
        (os.path.join('share', package_name, 'config'), glob('config/*.yaml')),
        (os.path.join('share', package_name, 'models', 'anti_spoof'), glob('models/anti_spoof/*.pth')),
        (os.path.join('share', package_name, 'models', 'detection'), glob('models/detection/*')),
    ],
    install_requires=['setuptools'],
    extras_require={'test': ['pytest']},
    zip_safe=True,
    maintainer='Swarnava Chowdhury',
    maintainer_email='swarnava.chowdhury154@gmail.com',
    description='Real-time face recognition attendance with anti-spoofing, as ROS 2 nodes.',
    license='MIT',
    entry_points={
        'console_scripts': [
            'face_recognition_node = face_attendance.face_recognition_node:main',
            'anti_spoofing_node = face_attendance.anti_spoofing_node:main',
            'attendance_manager_node = face_attendance.attendance_manager_node:main',
            'eval_clip = face_attendance.eval_clip:main',
        ],
    },
)
