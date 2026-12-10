"""Small helpers shared by the nodes: message conversion and throughput stats."""
import time

from vision_msgs.msg import BoundingBox2D

from .detector import Box


def box_to_msg(box: Box) -> BoundingBox2D:
    msg = BoundingBox2D()
    cx, cy = box.center
    msg.center.position.x = float(cx)
    msg.center.position.y = float(cy)
    msg.size_x = float(box.w)
    msg.size_y = float(box.h)
    return msg


def msg_to_box(msg: BoundingBox2D) -> Box:
    w, h = int(round(msg.size_x)), int(round(msg.size_y))
    x = int(round(msg.center.position.x - msg.size_x / 2.0))
    y = int(round(msg.center.position.y - msg.size_y / 2.0))
    return Box(x, y, max(w, 1), max(h, 1))


class RateMeter:
    """Logs frames per second and mean processing time every `period_s` seconds."""

    def __init__(self, logger, label: str, period_s: float = 5.0):
        self.logger = logger
        self.label = label
        self.period_s = period_s
        self._start = time.monotonic()
        self._frames = 0
        self._busy = 0.0

    def tick(self, processing_s: float) -> None:
        self._frames += 1
        self._busy += processing_s
        elapsed = time.monotonic() - self._start
        if elapsed >= self.period_s:
            self.logger.info(
                f'{self.label}: {self._frames / elapsed:.1f} FPS, '
                f'{1000.0 * self._busy / max(self._frames, 1):.1f} ms per frame')
            self._start = time.monotonic()
            self._frames = 0
            self._busy = 0.0
