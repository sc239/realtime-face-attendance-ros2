cmake_minimum_required(VERSION 3.8)
project(face_attendance_interfaces)

find_package(ament_cmake REQUIRED)
find_package(rosidl_default_generators REQUIRED)
find_package(builtin_interfaces REQUIRED)
find_package(std_msgs REQUIRED)
find_package(vision_msgs REQUIRED)

rosidl_generate_interfaces(${PROJECT_NAME}
  "msg/FaceResult.msg"
  "msg/FaceResultArray.msg"
  "msg/AttendanceEvent.msg"
  "srv/EnrollFace.srv"
  "srv/GetAttendance.srv"
  DEPENDENCIES builtin_interfaces std_msgs vision_msgs
)

ament_export_dependencies(rosidl_default_runtime)
ament_package()
