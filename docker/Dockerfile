# Build:  docker build -f docker/Dockerfile -t face_attendance .
# Run:    docker run --rm -it --device /dev/video0 -v ~/.ros:/root/.ros face_attendance
FROM ros:jazzy-ros-base

RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential cmake python3-pip python3-opencv \
        ros-jazzy-cv-bridge ros-jazzy-vision-msgs ros-jazzy-v4l2-camera ros-jazzy-message-filters \
    && rm -rf /var/lib/apt/lists/*

# CPU PyTorch, then face_recognition (compiles dlib, takes several minutes).
RUN pip3 install --break-system-packages --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
 && pip3 install --break-system-packages --no-cache-dir face_recognition

WORKDIR /ws
COPY face_attendance_interfaces src/face_attendance_interfaces
COPY face_attendance src/face_attendance
RUN . /opt/ros/jazzy/setup.sh && colcon build --symlink-install

RUN echo 'source /ws/install/setup.bash' >> /root/.bashrc
CMD ["bash", "-c", "source /ws/install/setup.bash && ros2 launch face_attendance attendance.launch.py"]
