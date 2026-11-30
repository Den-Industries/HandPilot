"""Synthetic checks for the gesture shortcuts and two-hand zoom (no camera needed):
python tests/test_shortcuts.py"""
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from handpilot.config import GestureSettings  # noqa: E402
from handpilot.engine.shortcuts import ShortcutDetector  # noqa: E402
from handpilot.engine.zoom import TwoHandZoom  # noqa: E402
from handpilot.tracking.base import HandObservation  # noqa: E402

PALM = 0.15   # palm size in frame heights


def hand(cx, cy, tilt_deg=0.0):
    """Minimal skeleton: wrist at (cx, cy), knuckles a palm above it, rotated by tilt (clockwise +)."""
    pts = np.zeros((21, 3), np.float32)
    a = math.radians(tilt_deg)
    up = np.array([math.sin(a), -math.cos(a)])
    side = np.array([math.cos(a), math.sin(a)])
    pts[:, 0], pts[:, 1] = cx, cy
    for i, off in ((5, -0.5), (9, -0.15), (13, 0.2), (17, 0.5)):
        p = np.array([cx, cy]) + up * PALM + side * off * PALM
        pts[i, :2] = p
    return pts


def run(pose, path, fps=30, tilt=None):
    det = ShortcutDetector(GestureSettings())
    events = []
    for i, (x, y) in enumerate(path):
        ev = det.update(pose, hand(x, y, tilt(i) if tilt else 0.0), PALM, i / fps)
        if ev:
            events.append((i, ev))
    return events


def line(x0, y0, x1, y1, n):
    return [(x0 + (x1 - x0) * k / (n - 1), y0 + (y1 - y0) * k / (n - 1)) for k in range(n)]


def check(name, ok):
    print(("PASS " if ok else "FAIL ") + name)
    return ok


def pinch_hand(cx, cy, pinched=True):
    """Open hand, fingers up; when pinched the index bends over and its tip meets the thumb tip."""
    pts = hand(cx, cy)
    up, P = np.array([0.0, -1.0]), PALM
    for mcp in (5, 9, 13, 17):                       # straight fingers
        for k in (1, 2, 3):
            pts[mcp + k, :2] = pts[mcp, :2] + up * 0.3 * k * P
    thumb_base = pts[0, :2] + np.array([-0.5, -0.3]) * P
    tip = pts[5, :2] + np.array([-0.3, -0.6]) * P   # where thumb and index meet
    if pinched:
        pts[6, :2] = pts[5, :2] + up * 0.3 * P
        pts[7, :2] = pts[6, :2] + np.array([-0.2, -0.15]) * P
        pts[8, :2] = tip
        thumb_tip = tip + np.array([0.02, 0.0]) * P
    else:
        thumb_tip = thumb_base + np.array([-0.6, -0.2]) * P
    for k, f in ((1, 0.0), (2, 0.35), (3, 0.7)):
        pts[k, :2] = thumb_base + (thumb_tip - thumb_base) * f
    pts[4, :2] = thumb_tip
    return HandObservation(norm=pts, world=None, handedness="Right", score=1.0)


def run_zoom(frames, fps=30):
    """frames: list of (gap between the hands, both pinched). Returns per-frame (active, notches)."""
    z = TwoHandZoom(GestureSettings())
    return [z.update([pinch_hand(0.5 - gap / 2, 0.6, pinched), pinch_hand(0.5 + gap / 2, 0.6, pinched)], 1.0, i / fps)
            for i, (gap, pinched) in enumerate(frames)]


def zoom_checks():
    res = []
    out = run_zoom([(0.3, True)] * 5 + [(0.3 + 0.3 * k / 15, True) for k in range(16)])
    ins = sum(n for _, n in out if n > 0)
    res.append(check(f"zoom: spreading pinched hands zooms in ({ins} notches)", ins >= 3 and all(n >= 0 for _, n in out)))
    out = run_zoom([(0.6, True)] * 5 + [(0.6 - 0.3 * k / 15, True) for k in range(16)])
    outs = -sum(n for _, n in out if n < 0)
    res.append(check(f"zoom: closing pinched hands zooms out ({outs} notches)", outs >= 3 and all(n <= 0 for _, n in out)))
    out = run_zoom([(0.3 + 0.3 * k / 15, False) for k in range(16)])
    res.append(check("zoom: open hands do nothing", not any(a or n for a, n in out)))
    out = run_zoom([(0.4, True)] * 20)
    res.append(check("zoom: still pinched hands engage without zooming", out[-1][0] and not any(n for _, n in out)))
    z = TwoHandZoom(GestureSettings())
    one = [z.update([pinch_hand(0.4, 0.6)], 1.0, i / 30)[0] for i in range(10)]
    res.append(check("zoom: one hand never zooms", not any(one)))
    return res


def main():
    results = []
    still = [(0.5, 0.5)] * 10
    # fast swipes: 0.45 frame heights (= 3 palms) in 0.27 s
    for pose, d, (x1, y1), keys in [
        ("victory", "right", (0.95, 0.5), {("tab", ("alt",))}),
        ("victory", "left", (0.05, 0.5), {("tab", ("alt", "shift"))}),
        ("victory", "up", (0.5, 0.05), {("tab", ("win",)), ("super", ())}),
        ("victory", "down", (0.5, 0.95), {("d", ("win",)), ("d", ("super",))}),
        ("three", "left", (0.05, 0.5), {("left", ("alt",))}),
        ("rock", "right", (0.95, 0.5), {("next", ())}),
    ]:
        ev = run(pose, still + line(0.5, 0.5, x1, y1, 9))
        results.append(check(f"{pose} swipe {d} fires exactly once",
                             len(ev) == 1 and ev[0][1].keys[0] in keys and bool(ev[0][1].text)))

    ev = run("victory", still + line(0.5, 0.5, 0.95, 0.5, 9) + line(0.95, 0.5, 0.5, 0.5, 9))
    results.append(check("swipe and the hand coming back = one event (cooldown)", len(ev) == 1))

    ev = run("victory", line(0.2, 0.5, 0.8, 0.5, 90))
    results.append(check("slow drift (3 s across the frame) does not fire", len(ev) == 0))

    ev = run("victory", still + line(0.5, 0.5, 0.8, 0.8, 9))
    results.append(check("diagonal move does not fire", len(ev) == 0))

    ev = run("victory", still + line(0.5, 0.5, 0.58, 0.5, 9))
    results.append(check("small jitter does not fire", len(ev) == 0))

    ev = run("three", still + line(0.5, 0.5, 0.5, 0.95, 9))
    results.append(check("three has no 'down' action", len(ev) == 0))

    # play/pause: hold the rock pose still for 1.2 s
    ev = run("rock", [(0.5, 0.5)] * 36)
    results.append(check("rock held still = play/pause once", len(ev) == 1 and ev[0][1].keys[0][0] == "playpause"))

    # knob: engage 0.25 s, then tilt +30 deg -> 2 steps up (12 deg per step), then back -30 -> 2 steps down
    ev = run("shaka", [(0.5, 0.5)] * 48, tilt=lambda i: min(30.0, max(0.0, (i - 12) * 6.0)) if i < 40 else 0.0)
    ups = sum(e.repeat for _, e in ev if e.keys[0][0] == "volup")
    downs = sum(e.repeat for _, e in ev if e.keys[0][0] == "voldown")
    results.append(check(f"knob: tilt right ~30deg -> volume up ({ups} steps)", 1 <= ups <= 3))
    results.append(check(f"knob: tilt back -> volume down ({downs} steps)", 1 <= downs <= 3))
    ev = run("shaka", [(0.5, 0.5)] * 40, tilt=lambda i: 3.0 * math.sin(i))   # wobble within +-3 deg
    results.append(check("knob: hand wobble does not change volume", len(ev) == 0))
    ev = run("shaka", [(0.5, 0.5)] * 40, tilt=lambda i: -40.0 if i > 12 else 0.0)
    results.append(check("knob: tilt left -> volume down", any(e.keys[0][0] == "voldown" for _, e in ev)))

    results += zoom_checks()

    print(f"\n{sum(results)}/{len(results)} passed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
