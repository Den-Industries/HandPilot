"""Two-hand pinch zoom: both hands pinch (thumb + index), spreading them apart zooms
in, bringing them together zooms out. Emitted as Ctrl + wheel notches, which zooms
browsers, image viewers, office documents, maps...

The distance between the two pinch points is compared on a log scale, so the
gesture feels the same near to and far from the camera.
"""
from __future__ import annotations

import math
from typing import Optional

import numpy as np

from ..config import GestureSettings
from ..core import geometry as g


class TwoHandZoom:
    ENGAGE_FRAMES = 2         # both pinches must hold this many frames before zooming starts
    LOST_S = 0.25             # a hand may drop out this long without ending the zoom
    MIN_INDEX_CURL = 0.55     # same rule as the click pinch: a fist is not a pinch
    MAX_NOTCHES_PER_FRAME = 3

    def __init__(self, cfg: GestureSettings):
        self.cfg = cfg
        self.reset()

    def reset(self) -> None:
        self.active = False
        self.frames = 0
        self.ref: Optional[float] = None
        self.level: Optional[float] = None
        self.last_seen = -1e9

    def _pinch(self, norm: np.ndarray, aspect: float, held: bool) -> Optional[np.ndarray]:
        """Pinch point of a hand if it is pinching (with hysteresis), else None."""
        p = g.aspect_correct(norm, aspect)
        s = g.palm_size(p)
        ratio = float(np.linalg.norm(p[4] - p[8]) / s)
        if g.index_curl_ratio(p) < self.MIN_INDEX_CURL:
            return None
        if ratio < (self.cfg.pinch_off if held else self.cfg.pinch_on):
            return (p[4, :2] + p[8, :2]) / 2
        return None

    def update(self, hands: list, aspect: float, t: float) -> tuple[bool, int]:
        """hands: tracker observations of this frame. Returns (zoom active, wheel notches)."""
        if not self.cfg.zoom_enabled:
            if self.active:
                self.reset()
            return False, 0
        pts = None
        if len(hands) >= 2:
            a, b = hands[0], hands[1]
            pa, pb = self._pinch(a.norm, aspect, self.active), self._pinch(b.norm, aspect, self.active)
            if pa is not None and pb is not None:
                palm = g.palm_size(g.aspect_correct(a.norm, aspect))
                # MediaPipe sometimes reports one hand twice: require two separate hands.
                if np.linalg.norm(pa - pb) > 0.8 * palm:
                    pts = (pa, pb)
        if pts is None:
            self.frames = 0
            if self.active and t - self.last_seen > self.LOST_S:
                self.reset()
            return self.active, 0

        self.last_seen = t
        level = math.log(float(np.linalg.norm(pts[0] - pts[1])))
        self.level = level if self.level is None else 0.5 * level + 0.5 * self.level
        if not self.active:
            self.frames += 1
            if self.frames >= self.ENGAGE_FRAMES:
                self.active, self.ref = True, self.level
            return self.active, 0
        step = max(self.cfg.zoom_step, 0.03)
        notches = int((self.level - self.ref) / step)
        if notches == 0:
            return True, 0
        notches = max(-self.MAX_NOTCHES_PER_FRAME, min(self.MAX_NOTCHES_PER_FRAME, notches))
        self.ref += notches * step
        return True, notches
