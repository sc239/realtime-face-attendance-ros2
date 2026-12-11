# Stream a Windows webcam to the Linux ROS machine as H.264 over UDP (MPEG-TS).
# Needs ffmpeg on PATH. List camera names with:
#   ffmpeg -list_devices true -f dshow -i dummy
#
#   .\stream_windows.ps1 -ReceiverIp 192.168.0.101
#   .\stream_windows.ps1 -ReceiverIp 192.168.0.101 -Camera "HD WebCam" -Port 5000
#
# Start this first, then scripts/stream_receive.sh on Linux, then the ROS launch.
param(
    [Parameter(Mandatory = $true)][string]$ReceiverIp,
    [string]$Camera = "HD WebCam",
    [int]$Port = 5000,
    [string]$Size = "640x480",
    [int]$Fps = 30
)

ffmpeg -rtbufsize 100M `
    -f dshow -pixel_format yuyv422 -video_size $Size -framerate $Fps -i "video=$Camera" `
    -vcodec libx264 -pix_fmt yuv420p -preset ultrafast -tune zerolatency -g $Fps `
    -f mpegts "udp://${ReceiverIp}:${Port}?pkt_size=1316"
