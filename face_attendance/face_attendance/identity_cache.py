"""Reuses the name of a face that stays in place, so not every frame needs an embedding.

The dlib embedding takes about 240 ms per face on the test machine and detection about 6 ms. A face that has not
moved still belongs to the same person a moment later, so its last name is kept for a short time.

A face reuses a name only if ALL of these hold, otherwise it must be embedded again:
  * it is the name of an enrolled person. "unknown" is never reused: it is often one bad frame of somebody who is
    enrolled, and keeping it would only delay them,
  * the embedding behind the name is younger than `reuse_s` (0 switches reuse off),
  * its box overlaps the box OF THAT EMBEDDING by at least `min_iou` (intersection over union). Comparing with the
    embedded box and not with the previous frame means that slow drift adds up and is noticed,
  * it was matched in every processed frame since then (a frame without it drops the entry),
  * no other face is close: the distance between the box centres is at least `near_widths` times the wider box.

This class only decides who is embedded. A wrong name can live for up to `reuse_s`; that it never reaches the
attendance log is the job of the vote, which logs only on a frame with a fresh identification
(see attendance.TemporalVoter).
"""
import math
from dataclasses import dataclass
from typing import List, Optional, Sequence

from .detector import Box
from .recognizer import UNKNOWN


@dataclass
class Identity:
    """A name with the time and box of the embedding it came from."""

    name: str
    distance: float
    stamp: float
    box: Box


def iou(a: Box, b: Box) -> float:
    """Intersection over union of two boxes: 1 for the same box, 0 for boxes that do not touch."""
    w = min(a.x + a.w, b.x + b.w) - max(a.x, b.x)
    h = min(a.y + a.h, b.y + b.h) - max(a.y, b.y)
    if w <= 0 or h <= 0:
        return 0.0
    inter = w * h
    return inter / float(a.w * a.h + b.w * b.h - inter)


def are_near(a: Box, b: Box, near_widths: float) -> bool:
    (ax, ay), (bx, by) = a.center, b.center
    return math.hypot(ax - bx, ay - by) < near_widths * max(a.w, b.w)


class IdentityCache:
    """Per frame: `lookup` the boxes, embed those that got None, then `store` the identity of every box."""

    def __init__(self, reuse_s: float = 0.0, min_iou: float = 0.5, near_widths: float = 2.0):
        self.reuse_s = reuse_s
        self.min_iou = min_iou
        self.near_widths = near_widths
        self._entries: List[Identity] = []

    def clear(self) -> None:
        """Forget every name (somebody was enrolled, or the tolerance changed)."""
        self._entries = []

    def lookup(self, t: float, boxes: Sequence[Box]) -> List[Optional[Identity]]:
        """The identity each box may reuse at time t, or None if it must be embedded."""
        out: List[Optional[Identity]] = []
        for i, box in enumerate(boxes):
            found = None
            if self.reuse_s > 0 and not any(are_near(box, other, self.near_widths)
                                            for j, other in enumerate(boxes) if j != i):
                matches = [e for e in self._entries if iou(box, e.box) >= self.min_iou]
                # The tolerance keeps an age of 0.75 s from rounding to just below the limit of 0.75 s.
                if len(matches) == 1 and matches[0].name != UNKNOWN:
                    if 0.0 <= t - matches[0].stamp < self.reuse_s - 1e-3:
                        found = matches[0]
            out.append(found)
        return out

    def store(self, identities: Sequence[Identity]) -> None:
        """Keep the identities of the frame just processed, reused or new. Everything else is forgotten."""
        self._entries = list(identities)
