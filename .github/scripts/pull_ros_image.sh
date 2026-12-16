#!/usr/bin/env bash
# Pulls the official ROS image for one distro, with retries and backoff, from Docker Hub first and then from two
# public mirrors of the Docker official images (D41). Anonymous Docker Hub pulls are rate-limited per IP, and the
# shared runners hit that limit (HTTP 429), which failed whole CI runs before any build. No secret is needed.
# Usage: pull_ros_image.sh <distro> ; prints the image that was pulled, last line, and writes ROS_IMAGE to
# $GITHUB_ENV when that is set.
set -uo pipefail
distro="$1"
tag="${distro}-ros-base"
sources=(
    "docker.io/library/ros:${tag}"
    "public.ecr.aws/docker/library/ros:${tag}"
    "mirror.gcr.io/library/ros:${tag}"
)
delays=(0 20 60)
for src in "${sources[@]}"; do
    for d in "${delays[@]}"; do
        if [ "$d" -gt 0 ]; then echo "retrying ${src} in ${d} s"; sleep "$d"; fi
        if docker pull --quiet "$src"; then
            echo "pulled ${src}"
            if [ -n "${GITHUB_ENV:-}" ]; then echo "ROS_IMAGE=${src}" >> "$GITHUB_ENV"; fi
            exit 0
        fi
    done
done
echo "::error::could not pull ros:${tag} from Docker Hub or either mirror"
exit 1
