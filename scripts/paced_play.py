#!/usr/bin/env python3
"""Play the images of a bag at a fixed rate, in a loop, and log every image sent (used by run_latency.sh).

    python3 scripts/paced_play.py /bags/m0_live_60s --rate 10 --log /clips/latency/run1_offered.csv

`ros2 bag play` sends all 28.7 images per second of the recording, more than the machine can deliver, so how
many arrive changes from run to run. This player sends the same images at the same times in every run: slot k
of a pass gets the first recorded image at or after k / rate seconds, so the scene still runs at real speed.
Stamps are rewritten to the slot times (first recorded stamp + slots / rate) and keep rising over the loops.
The log has one line per image: stamp in ns, time sent (CLOCK_MONOTONIC, the clock of latency_bench.py).
"""
import argparse
import math
import queue
import struct
import sys
import threading
import time

READ_AHEAD = 20   # images (about 18 MB at 640x480), so a slow disk read does not delay an image


def slots(frames, rate):
    """Yield (slot number, data) from (seconds since the bag start, data) pairs in time order."""
    k = 0
    for t, data in frames:
        while k / rate <= t + 1e-6:
            yield k, data
            k += 1


def slots_per_pass(duration_s, rate):
    """Slots in one pass over the bag: every slot time from 0 up to the last image."""
    return int(math.floor((duration_s + 1e-6) * rate)) + 1


def with_stamp(data, stamp_ns):
    """The serialized message with the header stamp replaced (first field after the 4-byte CDR header)."""
    out = bytearray(data)
    struct.pack_into('<iI', out, 4, stamp_ns // 1_000_000_000, stamp_ns % 1_000_000_000)
    return bytes(out)


def read_bag(path, topic):
    """Yield (seconds since the first image, serialized image)."""
    import rosbag2_py
    reader = rosbag2_py.SequentialReader()
    reader.open(rosbag2_py.StorageOptions(uri=path, storage_id=''), rosbag2_py.ConverterOptions('cdr', 'cdr'))
    reader.set_filter(rosbag2_py.StorageFilter(topics=[topic]))
    t0 = None
    while reader.has_next():
        _, data, t = reader.read_next()
        t0 = t if t0 is None else t0
        yield (t - t0) * 1e-9, data


def read_ahead(bag, topic, rate, per_pass, base_ns):
    """Queue of (image number, stamp, message) over endless passes, filled by a background thread."""
    out = queue.Queue(maxsize=READ_AHEAD)

    def fill():
        loops = 0
        while True:
            for k, data in slots(read_bag(bag, topic), rate):
                n = loops * per_pass + k
                stamp = base_ns + round(n * 1e9 / rate)
                out.put((n, stamp, with_stamp(data, stamp)))
            loops += 1

    threading.Thread(target=fill, daemon=True).start()
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('bag')
    p.add_argument('--rate', type=float, default=10.0, help='images per second')
    p.add_argument('--log', required=True, help='CSV with stamp and send time of every image')
    p.add_argument('--topic', default='/camera/image_raw')
    p.add_argument('--subscribers', type=int, default=3,
                   help='wait (at most 15 s) for this many subscribers before starting')
    p.add_argument('--max-images', type=int, default=0, help='stop after this many images (0: until killed)')
    a = p.parse_args(argv)
    if a.rate <= 0:
        p.error('--rate must be above 0')

    import rclpy
    from rclpy.qos import QoSProfile, ReliabilityPolicy
    from sensor_msgs.msg import Image

    first = next(read_bag(a.bag, a.topic), None)
    if first is None:
        print(f'no images on {a.topic} in {a.bag}', file=sys.stderr)
        return 1
    sec, nsec = struct.unpack_from('<iI', first[1], 4)
    base_ns = sec * 1_000_000_000 + nsec
    duration = 0.0
    for duration, _ in read_bag(a.bag, a.topic):
        pass
    per_pass = slots_per_pass(duration, a.rate)

    images = read_ahead(a.bag, a.topic, a.rate, per_pass, base_ns)
    rclpy.init()
    node = rclpy.create_node('paced_play')
    # Reliable like the recorded camera publisher.
    pub = node.create_publisher(Image, a.topic, QoSProfile(depth=10, reliability=ReliabilityPolicy.RELIABLE))
    deadline = time.monotonic() + 15.0
    while pub.get_subscription_count() < a.subscribers and time.monotonic() < deadline:
        time.sleep(0.1)
    print(f'{a.bag}: {per_pass} images per pass at {a.rate:g} Hz, {pub.get_subscription_count()} subscriber(s)',
          flush=True)

    sent, late, start = 0, 0, None
    try:
        with open(a.log, 'w', buffering=1) as log:
            log.write('stamp_ns,sent_s\n')
            while not a.max_images or sent < a.max_images:
                n, stamp, message = images.get()
                start = time.monotonic() if start is None else start
                wait = start + n / a.rate - time.monotonic()
                if wait > 0:
                    time.sleep(wait)
                elif wait < -0.5 / a.rate:
                    late += 1
                if not rclpy.ok():      # stopped by a signal while waiting
                    break
                sent_s = time.monotonic()
                pub.publish(message)
                log.write(f'{stamp},{sent_s:.6f}\n')
                sent += 1
    except KeyboardInterrupt:
        pass
    print(f'sent {sent} images, {late} of them more than half a period late', flush=True)
    node.destroy_node()
    if rclpy.ok():
        rclpy.shutdown()
    return 0


if __name__ == '__main__':
    sys.exit(main())
