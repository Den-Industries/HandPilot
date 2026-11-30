"""Renders a ~30 s promo video of HandPilot (1920×1080, 30 fps, H.264 + AAC).

    .venv-app\\Scripts\\python tools\\promo\\make_promo.py --lang en --out HandPilot-promo-en.mp4

Everything is drawn with Qt in the app's own style (colors, icon, the real on-screen
keyboard widget); the camera shots are real recordings with the skeleton from the real
tracker, and the fingerspelling shot shows what the real model types. Music and sound
effects are synthesized. Needs ffmpeg on PATH and the recordings from data/ (see --footage, --record).
"""
from __future__ import annotations

import argparse
import math
import os
import pickle
import subprocess
import sys
import tempfile
import wave

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
os.environ["APPDATA"] = tempfile.mkdtemp(prefix="handpilot-promo-")   # the keyboard must not learn words for real
os.environ.setdefault("GLOG_minloglevel", "2")

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt  # noqa: E402
from PySide6.QtGui import (QColor, QFont, QImage, QLinearGradient, QPainter, QPainterPath, QPen,  # noqa: E402
                           QPolygonF, QRadialGradient)
from PySide6.QtWidgets import QApplication  # noqa: E402

W, H, FPS = 1920, 1080, 30
SR = 44100


# ---------------------------------------------------------------------------- helpers
def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def ease_out(x):
    x = clamp(x)
    return 1 - (1 - x) ** 3


def ease_in_out(x):
    x = clamp(x)
    return 4 * x ** 3 if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2


def ease_back(x):
    x = clamp(x)
    c1, c3 = 1.70158, 2.70158
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2


def prog(t, start, dur):
    return clamp((t - start) / dur)


def font(px, weight=QFont.Weight.Normal, family="Segoe UI"):
    f = QFont(family)
    f.setPixelSize(int(px))
    f.setWeight(weight)
    f.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    return f


class Ctx:
    """Painter wrapper: opacity is multiplied by the scene's fade, so transitions compose."""

    def __init__(self, p: QPainter, base: float, dy: float):
        self.p, self.base, self.dy = p, base, dy

    def op(self, a=1.0):
        self.p.setOpacity(clamp(self.base * a))

    def text(self, s, x, y, px, color, a=1.0, weight=QFont.Weight.Normal, align="center", w=1600, family="Segoe UI"):
        if a <= 0:
            return
        p = self.p
        self.op(a)
        p.setFont(font(px, weight, family))
        p.setPen(color)
        flags = {"center": Qt.AlignmentFlag.AlignHCenter, "left": Qt.AlignmentFlag.AlignLeft,
                 "right": Qt.AlignmentFlag.AlignRight}[align] | Qt.AlignmentFlag.AlignVCenter
        left = {"center": x - w / 2, "left": x, "right": x - w}[align]
        p.drawText(QRectF(left, y + self.dy - px, w, px * 2), flags, s)

    def card(self, r: QRectF, radius=28, fill=None, border=None, a=1.0):
        from handpilot.ui import theme
        p = self.p
        self.op(a)
        p.setPen(QPen(border or QColor(255, 255, 255, 26), 1.5))
        p.setBrush(fill or theme.SURFACE)
        p.drawRoundedRect(r.translated(0, self.dy), radius, radius)

    def pill(self, s, cx, cy, px, fg, bg, a=1.0, border=None):
        p = self.p
        f = font(px, QFont.Weight.DemiBold)
        p.setFont(f)
        w = p.fontMetrics().horizontalAdvance(s) + px * 1.6
        h = px * 2.1
        r = QRectF(cx - w / 2, cy - h / 2 + self.dy, w, h)
        self.op(a)
        p.setPen(QPen(border, 1.5) if border else Qt.PenStyle.NoPen)
        p.setBrush(bg)
        p.drawRoundedRect(r, h / 2, h / 2)
        p.setPen(fg)
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, s)
        return w


def with_alpha(c: QColor, a: int) -> QColor:
    c = QColor(c)
    c.setAlpha(int(clamp(a, 0, 255)))
    return c


# ---------------------------------------------------------------------------- hands
def track_video(path: str, start: int, count: int, cache: str) -> tuple[list[np.ndarray], list]:
    """Mirrored frames and, per frame, (filtered landmarks, raw landmarks, handedness) or None,
    exactly as the engine gets them from the real tracker + stabilizer."""
    from handpilot.config import Settings
    from handpilot.tracking.mediapipe_tracker import MediaPipeTracker
    from handpilot.tracking.stabilizer import HandStabilizer
    cap = cv2.VideoCapture(path)
    cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, start - 15))    # warm the filters up before the shot
    s = Settings()
    tracker, stab = MediaPipeTracker(s.tracking), HandStabilizer(s.tracking.landmark_smoothing)
    frames, lms = [], []
    cached = None
    if os.path.exists(cache):
        with open(cache, "rb") as f:
            cached = pickle.load(f)
    i = max(0, start - 15)
    while len(frames) < count:
        ok, fr = cap.read()
        if not ok:
            cap.set(cv2.CAP_PROP_POS_FRAMES, start)
            continue
        fr = cv2.flip(fr, 1)
        if cached is None:
            h, w = fr.shape[:2]
            hands = tracker.process(cv2.cvtColor(fr, cv2.COLOR_BGR2RGB), int(i * 1000 / 30))
            th = stab.update(hands, i / 30, w / h)
        if i >= start:
            frames.append(fr)
            if cached is None:
                lms.append(None if th is None else (th.norm.copy(), th.raw.copy(), th.handedness))
        i += 1
    tracker.close()
    if cached is None:
        with open(cache, "wb") as f:
            pickle.dump(lms, f)
    else:
        lms = cached
    return frames, lms


# An idealised open palm facing the camera (palm-size units, y down), used for the illustrations.
OPEN_HAND = np.array([
    (0.0, 1.0),                                                   # wrist
    (-0.35, 0.75), (-0.65, 0.45), (-0.85, 0.15), (-1.0, -0.1),    # thumb
    (-0.4, -0.1), (-0.48, -0.6), (-0.53, -0.95), (-0.57, -1.25),  # index
    (-0.05, -0.18), (-0.07, -0.75), (-0.08, -1.12), (-0.09, -1.45),
    (0.28, -0.1), (0.33, -0.62), (0.37, -0.97), (0.4, -1.25),
    (0.55, 0.05), (0.68, -0.35), (0.76, -0.62), (0.83, -0.88),
])


def pinched(ref: np.ndarray, level: float) -> np.ndarray:
    """Bend thumb and index towards each other (level 0 = open, 1 = touching)."""
    p = ref.copy()
    m = (ref[4] + ref[8]) / 2 + (ref[5] - ref[8]) * 0.25
    k = ease_in_out(level)
    p[8] = ref[8] + (m - ref[8]) * k
    p[7] = ref[7] + ((ref[6] + m) / 2 - ref[7]) * k
    p[4] = ref[4] + (m - ref[4]) * k
    p[3] = ref[3] + ((ref[2] + m) / 2 - ref[3]) * k * 0.8
    return p


def draw_hand(c: Ctx, pts: np.ndarray, color: QColor, a=1.0, width=4.0, glow=True, pinch=0.0):
    from handpilot.core.geometry import HAND_CONNECTIONS
    from handpilot.ui import theme
    p = c.p
    q = [QPointF(x, y + c.dy) for x, y in pts]
    passes = [(width * 4.5, 30), (width * 2.2, 60), (width, 255)] if glow else [(width, 255)]
    for wd, al in passes:
        pen = QPen(with_alpha(color, al), wd)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        c.op(a)
        p.setPen(pen)
        for i, j in HAND_CONNECTIONS:
            p.drawLine(q[i], q[j])
    p.setPen(Qt.PenStyle.NoPen)
    for i, pt in enumerate(q):
        r = width * (1.5 if i in (4, 8, 12, 16, 20) else 1.15)
        p.setBrush(theme.TEXT if i in (4, 8) else color)
        p.drawEllipse(pt, r, r)
    if pinch > 0.05:
        c.op(a * pinch)
        p.setPen(QPen(theme.ACCENT_2, width * 0.8, Qt.PenStyle.DashLine))
        p.drawLine(q[4], q[8])


def place(ref: np.ndarray, cx, cy, size, mirror=False) -> np.ndarray:
    pts = ref * size
    if mirror:
        pts[:, 0] = -pts[:, 0]
    return pts + [cx, cy]


# ---------------------------------------------------------------------------- the film
class Promo:
    def __init__(self, lang: str, footage: str, record: str, record_start: int, cache_dir: str):
        from handpilot import i18n
        i18n.set_language(lang)
        from handpilot.ui import theme
        self.lang, self.tr, self.theme = lang, i18n.tr, theme
        os.makedirs(cache_dir, exist_ok=True)
        self.cam_frames, self.cam_lms = track_video(footage, 40, 150, os.path.join(cache_dir, "footage.pkl"))
        self.ds_frames, self.ds_lms = track_video(record, record_start, 130, os.path.join(cache_dir, f"record_{record_start}.pkl"))
        self.ds_text = self._spell(self.ds_frames, self.ds_lms)
        self.ref = OPEN_HAND
        self.icon = theme.app_icon(512).pixmap(512).toImage()
        self._qcache: dict = {}
        self._keyboard()
        self.sfx: list[tuple[float, str]] = []
        # scene: (start, duration, draw)
        self.scenes = [(0.0, 3.2, self.s_intro), (2.8, 5.2, self.s_webcam), (7.6, 3.9, self.s_mouse),
                       (11.1, 3.9, self.s_zoom), (14.6, 3.9, self.s_shortcuts), (18.1, 4.1, self.s_keyboard),
                       (21.8, 4.3, self.s_dactyl), (25.7, 4.3, self.s_outro)]
        self.duration = 30.0
        for st, _, _ in self.scenes[1:]:
            self.sfx.append((st, "whoosh"))

    # -------------------------------------------------------------- data prep
    def _spell(self, frames, lms):
        """What the real fingerspelling model types over the shot: [(frame, text so far, label, conf, progress)]."""
        from handpilot.config import Settings
        from handpilot.engine.fingerspell import Fingerspeller
        sp = Fingerspeller(Settings().dactyl)
        h, w = frames[0].shape[:2]
        out, text = [], ""
        for i, lm in enumerate(lms):
            ds = sp.update(lm[1] if lm else None, lm[2] if lm else "", True, w / h, i / 30)
            if ds.committed == "\b":
                text = text[:-1]
            elif ds.committed:
                text += ds.committed.upper()
            out.append((text, ds.label, ds.confidence, ds.progress))
        return out

    def _keyboard(self):
        from handpilot.config import KeyboardSettings
        from handpilot.ui.keyboard import KeyboardOverlay

        class Sink:
            text = ""

            def type_text(self, s):
                Sink.text += s

            def key(self, name, mods=()):
                if name == "backspace":
                    Sink.text = Sink.text[:-1]
        self.sink = Sink
        cfg = KeyboardSettings(layout=self.lang, sound=False)
        kb = KeyboardOverlay(cfg, Sink())
        kb.resize(1600, 560)
        kb._layout()
        self.kb = kb
        word = "привет мир" if self.lang == "ru" else "hello world"
        keys = {k.action[1]: k for k in kb.keys if k.action[0] == "char"}
        self.kb_script = [(0.55 + i * 0.24, keys[ch]) for i, ch in enumerate(word)]
        self.kb_state = -1

    # -------------------------------------------------------------- frame
    def frame(self, t: float) -> QImage:
        img = QImage(W, H, QImage.Format.Format_RGB32)
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        self.background(p, t)
        for start, dur, fn in self.scenes:
            if start - 0.01 <= t <= start + dur:
                lt = t - start
                fade_in = ease_out((lt - 0.3) / 0.35) if start > 0 else 1.0   # enters after the previous scene left
                fade_out = 1 - ease_in_out((lt - (dur - 0.4)) / 0.4) if fn.__name__ != "s_outro" else 1.0
                base = min(fade_in, fade_out)
                dy = (1 - fade_in) * 40 - (1 - fade_out) * 40
                self._scene_start = start
                p.save()
                fn(Ctx(p, base, dy), lt, dur)
                p.restore()
        # global fade in / out
        edge = min(clamp(t / 0.35), clamp((self.duration - t) / 0.7))
        if edge < 1:
            p.setOpacity(1 - edge)
            p.fillRect(0, 0, W, H, QColor(0, 0, 0))
        p.end()
        return img

    def background(self, p: QPainter, t: float):
        th = self.theme
        p.fillRect(0, 0, W, H, th.BG)
        for (cx, cy, col, r, ph) in ((0.2, 0.25, th.ACCENT, 900, 0.0), (0.85, 0.8, th.ACCENT_2, 1000, 2.0),
                                     (0.6, 0.1, QColor(96, 165, 250), 700, 4.0)):
            x = W * cx + 90 * math.sin(t * 0.35 + ph)
            y = H * cy + 60 * math.cos(t * 0.3 + ph)
            g = QRadialGradient(QPointF(x, y), r)
            g.setColorAt(0, with_alpha(col, 38))
            g.setColorAt(1, with_alpha(col, 0))
            p.fillRect(0, 0, W, H, g)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 10))
        off = (t * 12) % 48
        for gx in range(0, W + 48, 48):
            for gy in range(0, H + 48, 48):
                p.drawEllipse(QPointF(gx, gy - off), 1.3, 1.3)

    # -------------------------------------------------------------- scenes
    def s_intro(self, c: Ctx, t, dur):
        th, tr = self.theme, self.tr
        p = c.p
        s = 0.55 + 0.45 * ease_back(t / 0.7)
        size = 300 * s
        c.op(ease_out(t / 0.4))
        cy = 400
        for k in range(3):               # pulse rings
            rt = (t - 0.3 - k * 0.35) / 1.4
            if 0 < rt < 1:
                c.op(0.5 * (1 - rt))
                p.setPen(QPen(th.ACCENT, 3))
                p.setBrush(Qt.BrushStyle.NoBrush)
                rr = 160 + 260 * ease_out(rt)
                p.drawEllipse(QPointF(W / 2, cy + c.dy), rr, rr)
        c.op(ease_out(t / 0.4))
        p.drawImage(QRectF(W / 2 - size / 2, cy - size / 2 + c.dy, size, size), self.icon)
        a = ease_out((t - 0.55) / 0.5)
        c.dy += (1 - a) * 30
        c.text("HandPilot", W / 2, 660, 120, th.TEXT, a, QFont.Weight.Bold)
        b = ease_out((t - 1.0) / 0.5)
        c.dy += (1 - b) * 20 - (1 - a) * 30
        c.text(tr("Управляйте компьютером жестами рук", "Control your computer with hand gestures"),
               W / 2, 770, 46, th.TEXT_DIM, b)
        self._cue(t, 0.05, "rise")

    def s_webcam(self, c: Ctx, t, dur):
        th, tr = self.theme, self.tr
        p = c.p
        a1 = ease_out((t - 0.2) / 0.5)
        c.text(tr("Нужна только", "All you need is"), 140, 330, 60, th.TEXT, a1, QFont.Weight.DemiBold, "left", 700)
        c.text(tr("веб-камера", "a webcam"), 140, 410, 84, th.ACCENT, a1, QFont.Weight.Bold, "left", 700)
        a2 = ease_out((t - 0.6) / 0.5)
        c.text(tr("21 точка на руке, 30 раз в секунду.", "21 points per hand, 30 times a second."),
               140, 510, 34, th.TEXT_DIM, a2, align="left", w=640)
        c.text(tr("Всё работает офлайн, на обычном CPU.", "Fully offline, on an ordinary CPU."),
               140, 560, 34, th.TEXT_DIM, a2, align="left", w=640)
        for k, chip in enumerate(("MediaPipe", tr("офлайн", "offline"), tr("~20 мс", "~20 ms"))):
            a = ease_out((t - 1.0 - k * 0.15) / 0.4)
            x = 140 + sum(180 if j == 0 else 150 for j in range(k))
            c.pill(chip, x + (85 if k == 0 else 70), 650, 26, th.TEXT, th.SURFACE_HI, a)

        # camera card
        i = min(int(t * FPS), len(self.cam_frames) - 1)
        fr, lm = self.cam_frames[i], self.cam_lms[i][0] if self.cam_lms[i] is not None else None
        cw, ch = 1000, 562
        r = QRectF(800, 240, cw, ch)
        av = ease_out((t - 0.1) / 0.6)
        sc = 0.94 + 0.06 * av
        rr = QRectF(r.center().x() - cw * sc / 2, r.center().y() - ch * sc / 2 + c.dy, cw * sc, ch * sc)
        c.op(av)
        clip = QPainterPath()
        clip.addRoundedRect(rr, 30, 30)
        p.setClipPath(clip)
        rgb = cv2.cvtColor(fr, cv2.COLOR_BGR2RGB)
        q = QImage(rgb.data, rgb.shape[1], rgb.shape[0], 3 * rgb.shape[1], QImage.Format.Format_RGB888)
        p.drawImage(rr, q)
        p.fillRect(rr, QColor(18, 20, 28, 110))
        if lm is not None:
            pts = np.stack([rr.left() + lm[:, 0] * rr.width(), rr.top() + lm[:, 1] * rr.height() - c.dy], 1)
            draw_hand(c, pts, th.ACCENT, av * ease_out((t - 0.5) / 0.6), width=5)
        p.setClipping(False)
        c.op(av)
        p.setPen(QPen(QColor(255, 255, 255, 40), 2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(rr, 30, 30)
        # live chips on the card, like the app's panel
        c.dy += rr.top() - 240 - c.dy
        x = rr.left() + 20
        for s in (f"{29 + int(2 * math.sin(t * 3))} {tr('к/с', 'fps')}", f"{17 + int(3 * abs(math.sin(t * 2)))} {tr('мс', 'ms')}",
                  tr("правая рука", "right hand")):
            w = c.pill(s, 0, -1000, 22, th.TEXT, with_alpha(th.BG, 200), 0)     # measure
            c.pill(s, x + w / 2, 240 + 36, 22, th.TEXT, with_alpha(th.BG, 200), av)
            x += w + 10

    def s_mouse(self, c: Ctx, t, dur):
        th, tr = self.theme, self.tr
        p = c.p
        c.text(tr("Ведите ладонью. Щипок — клик.", "Move your palm. Pinch to click."), W / 2, 130, 64, th.TEXT,
               ease_out(t / 0.5), QFont.Weight.Bold)
        # mock window
        win = QRectF(170, 250, 1060, 660)
        c.card(win, 24, QColor(26, 29, 40))
        c.op(1)
        p.setPen(Qt.PenStyle.NoPen)
        for k, col in enumerate((QColor(248, 113, 113), QColor(251, 191, 36), QColor(74, 222, 128))):
            p.setBrush(col)
            p.drawEllipse(QPointF(win.left() + 32 + k * 26, win.top() + 30 + c.dy), 7, 7)
        p.setBrush(QColor(255, 255, 255, 18))
        p.drawRoundedRect(QRectF(win.left() + 130, win.top() + 16 + c.dy, 640, 28), 14, 14)
        for k, wd in enumerate((520, 760, 680, 420)):
            p.setBrush(QColor(255, 255, 255, 22 if k else 40))
            p.drawRoundedRect(QRectF(win.left() + 70, win.top() + 110 + k * 62 + c.dy, wd, 26 if k else 40), 10, 10)
        btn = QRectF(win.left() + 70, win.top() + 470, 320, 96)
        click_t = 2.05
        clicked = t >= click_t
        hover = 1 - abs(clamp((t - 1.55) / 0.4) - 1)
        p.setBrush(th.ACCENT if clicked else with_alpha(th.ACCENT, 60 + 80 * hover))
        bb = btn.adjusted(4, 4, -4, -4) if click_t <= t < click_t + 0.12 else btn
        p.drawRoundedRect(bb.translated(0, c.dy), 20, 20)
        p.setPen(QColor(11, 18, 32) if clicked else th.TEXT)
        p.setFont(font(34, QFont.Weight.DemiBold))
        p.drawText(bb.translated(0, c.dy), Qt.AlignmentFlag.AlignCenter,
                   ("✓ " if clicked else "") + tr("Скачать", "Download"))
        # cursor path
        k = ease_in_out(t / 1.6)
        start, end = QPointF(1060, 820), btn.center() + QPointF(105, 14)
        ctrl = QPointF(900, 420)
        cur = (1 - k) ** 2 * start + 2 * (1 - k) * k * ctrl + k ** 2 * end
        pinch = clamp((t - 1.6) / 0.45) if t < 2.6 else clamp(1 - (t - 2.6) / 0.3)
        self._ring(c, cur, pinch, t - click_t)
        self._arrow(c, cur)
        self._cue(t, click_t, "click")
        # the hand on the right
        hx = 1560 + (cur.x() - 600) * 0.12
        hy = 600 + (cur.y() - 600) * 0.12
        c.card(QRectF(1300, 250, 480, 660), 24, QColor(26, 29, 40))
        draw_hand(c, place(pinched(self.ref, pinch), hx, hy, 120), th.ACCENT, 1.0, 5, pinch=pinch)
        c.text("👌" if pinch > 0.9 else "🖐", 1540, 860, 40, th.TEXT, 1, family="Segoe UI Emoji")

    def _ring(self, c: Ctx, pos: QPointF, level: float, since_click: float):
        th = self.theme
        p = c.p
        q = pos + QPointF(0, c.dy)
        r = 30
        c.op(1)
        p.setPen(QPen(QColor(236, 238, 245, 140), 3))
        p.setBrush(with_alpha(th.ACCENT, 80) if level >= 0.99 else Qt.BrushStyle.NoBrush)
        p.drawEllipse(q, r, r)
        th.draw_arc(p, QRectF(q.x() - r, q.y() - r, 2 * r, 2 * r), level, th.ACCENT, 6)
        if 0 <= since_click < 0.5:
            f = since_click / 0.5
            c.op(1 - f)
            p.setPen(QPen(th.ACCENT, 4))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(q, r + 10 + 50 * f, r + 10 + 50 * f)

    def _arrow(self, c: Ctx, pos: QPointF):
        p = c.p
        x, y = pos.x(), pos.y() + c.dy
        poly = QPolygonF([QPointF(x, y), QPointF(x, y + 44), QPointF(x + 11, y + 33), QPointF(x + 20, y + 52),
                          QPointF(x + 28, y + 48), QPointF(x + 19, y + 30), QPointF(x + 33, y + 30)])
        c.op(1)
        p.setPen(QPen(QColor(10, 10, 14), 2.5))
        p.setBrush(QColor(250, 250, 252))
        p.drawPolygon(poly)

    def s_zoom(self, c: Ctx, t, dur):
        th, tr = self.theme, self.tr
        p = c.p
        c.text(tr("Масштаб двумя руками", "Zoom with both hands"), W / 2, 120, 64, th.TEXT, ease_out(t / 0.5),
               QFont.Weight.Bold)
        z = ease_in_out((t - 0.7) / 2.2)
        zoom = 1 + 1.4 * z
        frame = QRectF(W / 2 - 470, 230, 940, 560)
        c.card(frame.adjusted(-6, -6, 6, 6), 30, QColor(26, 29, 40))
        clip = QPainterPath()
        clip.addRoundedRect(frame.translated(0, c.dy), 26, 26)
        p.save()
        p.setClipPath(clip)
        p.translate(frame.center().x(), frame.center().y() + c.dy)
        p.scale(zoom, zoom)
        p.translate(-frame.center().x(), -frame.center().y())
        self._landscape(p, frame)
        p.restore()
        # notch toasts
        notches = int(z * 6)
        c.pill(f"Ctrl + {tr('колесо', 'wheel')} ↑  ×{notches}" if notches else f"Ctrl + {tr('колесо', 'wheel')}",
               W / 2, 860, 30, th.BG if notches else th.TEXT, th.ACCENT if notches else th.SURFACE_HI,
               ease_out((t - 0.3) / 0.4))
        for n in range(1, 7):
            self._cue(t, 0.7 + 2.2 * n / 6 * 0.85, "tick")
        # two pinched hands moving apart
        pin = clamp((t - 0.2) / 0.4)
        spread = 250 + 330 * z
        hy = 560 + 20 * math.sin(t * 2)
        for side in (-1, 1):
            pts = place(pinched(self.ref, pin), W / 2 + side * (spread + 150), hy, 105, mirror=side < 0)
            draw_hand(c, pts, th.ACCENT_2 if side < 0 else th.ACCENT, ease_out(t / 0.4), 5, pinch=pin)
        c.op(ease_out((t - 0.7) / 0.3) * (1 - clamp((t - 3.2) / 0.3)))
        pen = QPen(th.TEXT_DIM, 3, Qt.PenStyle.DashLine)
        p.setPen(pen)
        yy = hy + c.dy + 250
        p.drawLine(QPointF(W / 2 - spread + 60, yy), QPointF(W / 2 + spread - 60, yy))
        for side in (-1, 1):
            tip = QPointF(W / 2 + side * (spread - 60), yy)
            p.setPen(QPen(th.TEXT_DIM, 3))
            p.drawLine(tip, tip + QPointF(-side * 16, -12))
            p.drawLine(tip, tip + QPointF(-side * 16, 12))

    def _landscape(self, p: QPainter, r: QRectF):
        g = QLinearGradient(r.topLeft(), r.bottomLeft())
        g.setColorAt(0, QColor(40, 60, 120))
        g.setColorAt(0.6, QColor(240, 140, 120))
        g.setColorAt(1, QColor(250, 200, 150))
        p.fillRect(r, g)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 230, 170))
        p.drawEllipse(QPointF(r.center().x() + 120, r.top() + r.height() * 0.52), 70, 70)
        for k, (col, hgt) in enumerate(((QColor(70, 60, 110), 0.55), (QColor(45, 40, 80), 0.68), (QColor(25, 25, 45), 0.8))):
            poly = QPolygonF([QPointF(r.left(), r.bottom())])
            for i in range(13):
                x = r.left() + r.width() * i / 12
                y = r.top() + r.height() * (hgt - 0.12 * abs(math.sin(i * 1.7 + k * 2.1)))
                poly.append(QPointF(x, y))
            poly.append(QPointF(r.right(), r.bottom()))
            p.setBrush(col)
            p.drawPolygon(poly)
        p.setBrush(QColor(255, 255, 255, 200))
        for i in range(14):   # tiny stars / details that become visible when zoomed
            p.drawEllipse(QPointF(r.left() + 40 + (i * 137) % int(r.width() - 80), r.top() + 30 + (i * 59) % 160), 2, 2)

    def s_shortcuts(self, c: Ctx, t, dur):
        th, tr = self.theme, self.tr
        c.text(tr("Жесты-команды", "Gesture shortcuts"), W / 2, 150, 64, th.TEXT, ease_out(t / 0.5), QFont.Weight.Bold)
        items = [("✌", "Alt+Tab", tr("взмах — переключить окно", "swipe to switch windows")),
                 ("🤙", tr("Громкость", "Volume"), tr("поверните кисть, как ручку", "turn your hand like a knob")),
                 ("🤘", tr("Музыка", "Music"), tr("следующий трек · пауза", "next track · pause")),
                 ("🤟", tr("Браузер", "Browser"), tr("назад · вперёд · обновить", "back · forward · reload"))]
        cw, gap = 400, 32
        x0 = W / 2 - (4 * cw + 3 * gap) / 2
        for k, (emo, title, desc) in enumerate(items):
            a = ease_out((t - 0.25 - k * 0.15) / 0.45)
            if a <= 0:
                continue
            self._cue(t, 0.25 + k * 0.15, "pop")
            x = x0 + k * (cw + gap)
            off = (1 - a) * 60
            r = QRectF(x, 290 + off, cw, 560)
            c.card(r, 28, a=a)
            c.text(emo, x + cw / 2, 400 + off, 96, th.TEXT, a, family="Segoe UI Emoji", w=cw)
            c.text(title, x + cw / 2, 530 + off, 40, th.TEXT, a, QFont.Weight.DemiBold, w=cw)
            c.text(desc, x + cw / 2, 590 + off, 24, th.TEXT_DIM, a, w=cw - 20)
            demo = QRectF(x + 40, 660 + off, cw - 80, 140)
            c.op(a)
            lt = t - 0.6 - k * 0.15
            getattr(self, f"_demo{k}")(c, demo.translated(0, c.dy), lt)

    def _demo0(self, c, r, t):   # alt-tab: windows slide
        th, p = self.theme, c.p
        sel = int(max(t, 0) / 0.7) % 3
        for i in range(3):
            w = r.width() / 3 - 12
            rr = QRectF(r.left() + i * (w + 18), r.top() + 20, w, r.height() - 40)
            p.setPen(QPen(th.ACCENT, 3) if i == sel else QPen(QColor(255, 255, 255, 30), 1.5))
            p.setBrush(th.SURFACE_HI)
            p.drawRoundedRect(rr, 12, 12)

    def _demo1(self, c, r, t):   # volume bar
        th, p = self.theme, c.p
        v = 0.35 + 0.5 * ease_in_out(max(t, 0) / 1.6)
        bar = QRectF(r.left(), r.center().y() - 12, r.width(), 24)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(th.SURFACE_HI)
        p.drawRoundedRect(bar, 12, 12)
        p.setBrush(th.ACCENT)
        p.drawRoundedRect(QRectF(bar.left(), bar.top(), bar.width() * v, bar.height()), 12, 12)
        p.setPen(th.TEXT)
        p.setFont(font(26, QFont.Weight.DemiBold))
        p.drawText(QRectF(r.left(), r.top() - 10, r.width(), 40), Qt.AlignmentFlag.AlignCenter, f"🔊 {int(v * 100)}%")

    def _demo2(self, c, r, t):   # track progress
        th, p = self.theme, c.p
        n = 1 + int(max(t, 0) / 1.2)
        p.setPen(th.TEXT)
        p.setFont(font(26, QFont.Weight.DemiBold))
        p.drawText(QRectF(r.left(), r.top() - 10, r.width(), 40), Qt.AlignmentFlag.AlignCenter, f"⏭  Track {n}" if self.lang == "en" else f"⏭  Трек {n}")
        f = (max(t, 0) % 1.2) / 1.2
        bar = QRectF(r.left(), r.center().y() + 10, r.width(), 10)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(th.SURFACE_HI)
        p.drawRoundedRect(bar, 5, 5)
        p.setBrush(th.ACCENT_2)
        p.drawRoundedRect(QRectF(bar.left(), bar.top(), bar.width() * f, 10), 5, 5)

    def _demo3(self, c, r, t):   # back / forward arrows
        th, p = self.theme, c.p
        pulse = (max(t, 0) % 1.0)
        for i, ch in enumerate(("←", "→", "⟳")):
            active = int(max(t, 0)) % 3 == i
            p.setPen(th.ACCENT if active else th.TEXT_DIM)
            p.setFont(font(54 + (8 * (1 - pulse) if active else 0), QFont.Weight.Bold))
            p.drawText(QRectF(r.left() + i * r.width() / 3, r.top(), r.width() / 3, r.height()),
                       Qt.AlignmentFlag.AlignCenter, ch)

    def s_keyboard(self, c: Ctx, t, dur):
        th, tr = self.theme, self.tr
        p = c.p
        c.text(tr("Печатайте в воздухе", "Type in the air"), W / 2, 120, 64, th.TEXT, ease_out(t / 0.5), QFont.Weight.Bold)
        kb = self.kb
        # replay the key presses up to t
        idx = sum(1 for kt, _ in self.kb_script if kt <= t) - 1
        while self.kb_state < idx:
            self.kb_state += 1
            kb._press(self.kb_script[self.kb_state][1])
        hover_key = self.kb_script[min(idx + 1, len(self.kb_script) - 1)][1] if t > 0.3 else None
        last = self.kb_script[idx] if idx >= 0 else None
        kb.pressed = {id(last[1]): 0} if last and t - last[0] < 0.12 else {}
        kb.hover = hover_key
        if hover_key is not None and hover_key.rect is not None:
            prev = last[1].rect.center() if last else hover_key.rect.center() + QPointF(0, 120)
            seg = clamp((t - (last[0] if last else 0.3)) / 0.16)
            pt = prev + (hover_key.rect.center() - prev) * ease_out(seg)
            kb.pointer = pt
            nxt = self.kb_script[min(idx + 1, len(self.kb_script) - 1)][0]
            kb.pinch_level = clamp(1 - (nxt - t) / 0.12) if idx + 1 < len(self.kb_script) else 0
        else:
            kb.pointer = None
        for kt, _ in self.kb_script:
            self._cue(t, kt, "key")
        # text field
        a = ease_out(t / 0.5)
        field = QRectF(W / 2 - 600, 230, 1200, 120)
        c.card(field, 24, a=a)
        caret = "▏" if int(t * 2.5) % 2 == 0 else " "
        c.text(self.sink.text + caret, field.left() + 40, 290, 52, th.TEXT, a, align="left", w=1100)
        # the real keyboard widget
        img = QImage(kb.size(), QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(Qt.GlobalColor.transparent)
        kp = QPainter(img)
        kb.render(kp, QPoint(0, 0))
        kp.end()
        c.op(ease_out((t - 0.1) / 0.5))
        x = W / 2 - kb.width() / 2
        p.drawImage(QPointF(x, 400 + c.dy + (1 - ease_out((t - 0.1) / 0.5)) * 60), img)

    def s_dactyl(self, c: Ctx, t, dur):
        th, tr = self.theme, self.tr
        p = c.p
        c.text(tr("Дактильная азбука → текст", "Sign language letters → text"), W / 2, 120, 64, th.TEXT,
               ease_out(t / 0.5), QFont.Weight.Bold)
        i = min(int(t * FPS), len(self.ds_frames) - 1)
        fr, lm = self.ds_frames[i], self.ds_lms[i][0] if self.ds_lms[i] is not None else None
        av = ease_out(t / 0.5)
        r = QRectF(180, 230, 800, 600)
        c.op(av)
        clip = QPainterPath()
        clip.addRoundedRect(r.translated(0, c.dy), 30, 30)
        p.setClipPath(clip)
        rgb = cv2.cvtColor(fr, cv2.COLOR_BGR2RGB)
        q = QImage(rgb.data, rgb.shape[1], rgb.shape[0], 3 * rgb.shape[1], QImage.Format.Format_RGB888)
        p.drawImage(r.translated(0, c.dy), q)
        p.fillRect(r.translated(0, c.dy), QColor(18, 20, 28, 110))
        if lm is not None:
            pts = np.stack([r.left() + lm[:, 0] * r.width(), r.top() + lm[:, 1] * r.height()], 1)
            draw_hand(c, pts, QColor(96, 165, 250), av, 5)
        p.setClipping(False)
        # read-out like the app's DactylPanel
        text, label, conf, progress = self.ds_text[i]
        panel = QRectF(1060, 300, 680, 460)
        c.card(panel, 30, a=av)
        circle = QRectF(panel.left() + 50, panel.top() + 50, 210, 210).translated(0, c.dy)
        c.op(av)
        p.setPen(QPen(th.SURFACE_HI, 10))
        p.setBrush(th.BG)
        p.drawEllipse(circle)
        th.draw_arc(p, circle, progress, QColor(96, 165, 250) if progress < 1 else th.ACCENT, 10)
        p.setPen(th.TEXT)
        p.setFont(font(110, QFont.Weight.DemiBold))
        p.drawText(circle, Qt.AlignmentFlag.AlignCenter, label or "·")
        c.text(f"{int(conf * 100)}%" if label else "", circle.center().x(), panel.top() + 300, 28, th.TEXT_DIM, av)
        c.text(tr("Печатается:", "Typed:"), panel.left() + 300, panel.top() + 90, 28, th.TEXT_DIM, av, align="left", w=360)
        caret = "▏" if int(t * 2.5) % 2 == 0 else " "
        c.text(text[-12:] + caret, panel.left() + 300, panel.top() + 160, 44, th.TEXT, av, QFont.Weight.DemiBold,
               align="left", w=370)
        c.text(tr("👍 пробел   👎 стереть", "👍 space   👎 delete"), panel.left() + 50, panel.top() + 390, 28,
               th.TEXT_DIM, av, align="left", w=600)
        prev = self.ds_text[i - 1][0] if i else ""
        if len(text) > len(prev):
            self._cue(t, t, "pop")

    def s_outro(self, c: Ctx, t, dur):
        th, tr = self.theme, self.tr
        p = c.p
        a = ease_out(t / 0.6)
        s = 0.8 + 0.2 * ease_back(t / 0.7)
        size = 200 * s
        c.op(a)
        p.drawImage(QRectF(W / 2 - size / 2, 250 - size / 2 + c.dy, size, size), self.icon)
        c.text("HandPilot", W / 2, 450, 110, th.TEXT, a, QFont.Weight.Bold)
        pills = ["Windows · Ubuntu", tr("Офлайн", "Offline"), tr("Бесплатно · MIT", "Free & open source"),
                 "English · Русский"]
        widths = [c.pill(s_, 0, -1000, 30, th.TEXT, th.SURFACE_HI, 0) for s_ in pills]
        x = W / 2 - (sum(widths) + 24 * 3) / 2
        for k, (s_, w) in enumerate(zip(pills, widths)):
            b = ease_out((t - 0.5 - k * 0.12) / 0.4)
            c.pill(s_, x + w / 2, 590 + (1 - b) * 30, 30, th.TEXT, th.SURFACE_HI, b,
                   border=with_alpha(th.ACCENT, 90))
            x += w + 24
        d = ease_out((t - 1.2) / 0.5)
        c.text("github.com/Den-Industries/HandPilot", W / 2, 730, 44, th.ACCENT, d, QFont.Weight.DemiBold)
        c.text(tr("Скачайте и попробуйте — нужна только веб-камера", "Download it and try: all you need is a webcam"),
               W / 2, 805, 32, th.TEXT_DIM, d)
        self._cue(t, 0.0, "chime")

    # -------------------------------------------------------------- sound cues
    def _cue(self, t, at, kind):
        """Registers a sound effect once, when the scene clock passes `at` (frames come in order)."""
        key = (kind, round(self._scene_start + at, 3))
        if key in self._qcache or t < at:
            return
        self._qcache[key] = True
        self.sfx.append((self._scene_start + at, kind))

    def render(self, out: str, crf: int = 18):
        n = int(self.duration * FPS)
        wav = out + ".wav"
        frames_cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}",
                      "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "slow", "-crf", str(crf),
                      "-pix_fmt", "yuv420p", "-movflags", "+faststart", out + ".video.mp4"]
        enc = subprocess.Popen(frames_cmd, stdin=subprocess.PIPE)
        for f in range(n):
            img = self.frame(f / FPS)
            enc.stdin.write(bytes(img.constBits()))
            if f % 60 == 0:
                print(f"  frame {f}/{n}", flush=True)
        enc.stdin.close()
        if enc.wait():
            raise RuntimeError("ffmpeg (video) failed")
        write_wav(wav, soundtrack(self.duration, self.sfx))
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", out + ".video.mp4", "-i", wav, "-c:v", "copy",
                        "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", out], check=True)
        os.remove(out + ".video.mp4")
        os.remove(wav)


# ---------------------------------------------------------------------------- music
def _note(n):            # MIDI note → Hz
    return 440.0 * 2 ** ((n - 69) / 12)


def soundtrack(dur: float, sfx: list[tuple[float, str]]) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    mix = np.zeros((n, 2))
    bpm = 112
    beat = 60 / bpm
    chords = [(57, 60, 64), (53, 57, 60), (48, 52, 55), (55, 59, 62)]     # Am F C G
    bar = 4 * beat
    rng = np.random.default_rng(7)

    def add(sig, start, gain=1.0, pan=0.0):
        i = int(start * SR)
        if i >= n:
            return
        sig = sig[: n - i]
        mix[i:i + len(sig), 0] += sig * gain * (1 - pan) / 1.0
        mix[i:i + len(sig), 1] += sig * gain * (1 + pan) / 1.0

    # pad: detuned saws through a soft lowpass, one chord per bar
    pad = np.zeros(n)
    for b in range(int(dur / bar) + 1):
        root = chords[b % 4]
        s0, s1 = int(b * bar * SR), min(n, int((b + 1) * bar * SR))
        tt = t[s0:s1]
        if not len(tt):
            continue
        sig = np.zeros(len(tt))
        for note in root:
            for det in (-0.08, 0.08):
                f = _note(note + det)
                sig += 2 * ((tt * f) % 1.0) - 1
        env = np.minimum(1, (tt - tt[0]) / 0.3) * np.minimum(1, (tt[-1] - tt + 1e-3) / 0.3)
        pad[s0:s1] += sig * env / 6
    pad = np.convolve(pad, np.ones(24) / 24, mode="same")    # cheap lowpass
    mix += pad[:, None] * 0.22

    # bass + arpeggio + drums after the intro
    drums_from = 2.8
    step = beat / 2
    for k in range(int(dur / step)):
        st = k * step
        b = int(st / bar) % 4
        chord = chords[b]
        if st >= 1.0:   # arpeggio (plucks)
            note = chord[[0, 1, 2, 1, 0, 2, 1, 2][k % 8]] + 12
            ln = int(0.28 * SR)
            tt = np.arange(ln) / SR
            sig = (np.sin(2 * np.pi * _note(note) * tt) + 0.35 * np.sin(4 * np.pi * _note(note) * tt)) * np.exp(-tt * 14)
            add(sig, st, 0.10, pan=0.3 if k % 2 else -0.3)
        if st >= drums_from and k % 2 == 0:     # kick on beats
            ln = int(0.35 * SR)
            tt = np.arange(ln) / SR
            f = 50 + 90 * np.exp(-tt * 30)
            sig = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tt * 9)
            add(sig, st, 0.55)
            # bass note with the kick
            ln = int(beat * 0.9 * SR)
            tt = np.arange(ln) / SR
            fb = _note(chord[0] - 24)
            sig = np.tanh(2 * np.sin(2 * np.pi * fb * tt)) * np.exp(-tt * 3)
            add(sig, st, 0.16)
        if st >= drums_from and k % 2 == 1:     # hats on off-beats
            ln = int(0.06 * SR)
            sig = rng.standard_normal(ln) * np.exp(-np.arange(ln) / SR * 70)
            sig = np.diff(sig, prepend=0)
            add(sig, st, 0.05, pan=0.2)
        if st >= drums_from + 2 * bar and k % 8 == 4:   # clap on 2 and 4 later on
            ln = int(0.15 * SR)
            sig = rng.standard_normal(ln) * np.exp(-np.arange(ln) / SR * 25)
            add(sig, st, 0.10)

    # sound effects
    for at, kind in sfx:
        if kind == "whoosh":
            ln = int(0.5 * SR)
            tt = np.arange(ln) / SR
            noise = rng.standard_normal(ln)
            env = np.sin(np.pi * tt / tt[-1]) ** 2
            sig = np.convolve(noise, np.ones(18) / 18, mode="same") * env
            add(sig, at - 0.25, 0.35)
        elif kind in ("click", "key", "tick", "pop"):
            freq, ms, g = {"click": (1300, 40, 0.35), "key": (1800, 30, 0.16), "tick": (1500, 30, 0.14),
                           "pop": (880, 90, 0.22)}[kind]
            ln = int(ms / 1000 * SR)
            tt = np.arange(ln) / SR
            sig = (np.sin(2 * np.pi * freq * tt) + 0.3 * np.sin(4 * np.pi * freq * tt)) * np.exp(-tt * 1000 / (ms * 0.35))
            add(sig, at, g)
        elif kind in ("rise", "chime"):
            notes = (69, 76, 81, 88) if kind == "chime" else (57, 64, 69)
            for j, nt in enumerate(notes):
                ln = int(1.6 * SR)
                tt = np.arange(ln) / SR
                sig = np.sin(2 * np.pi * _note(nt) * tt) * np.exp(-tt * 2.2) * np.minimum(1, tt / 0.01)
                add(sig, at + j * 0.09, 0.16, pan=(-0.3, 0.3)[j % 2])

    fade = np.minimum(1, np.minimum(t / 0.3, (dur - t) / 1.2))
    mix *= fade[:, None]
    mix /= max(np.abs(mix).max(), 1e-6) / 0.89          # peak at about -1 dBFS
    return mix


def write_wav(path: str, data: np.ndarray):
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(data, -1, 1) * 32767).astype("<i2").tobytes())


def main():
    data = os.path.join(os.path.dirname(ROOT), "datasets-and-legacy", "data")
    ap = argparse.ArgumentParser(description="Render the HandPilot promo video")
    ap.add_argument("--lang", default="en", choices=("en", "ru"))
    ap.add_argument("--out", default="")
    ap.add_argument("--footage", default=os.path.join(data, "samples", "example2.mp4"),
                    help="HD clip with a hand for the 'webcam' shot")
    ap.add_argument("--record", default=os.path.join(data, "records", "record_20260702_113500.avi"),
                    help="fingerspelling recording for the dactyl shot")
    ap.add_argument("--record-start", type=int, default=2578,
                    help="first frame of the dactyl shot (2578: the model types СИМФЕРОПОЛЬ in 4 s)")
    ap.add_argument("--cache", default=os.path.join(tempfile.gettempdir(), "handpilot-promo-cache"))
    ap.add_argument("--preview", type=float, nargs="*", help="only save PNG stills at these times (seconds)")
    args = ap.parse_args()

    app = QApplication(sys.argv)   # the keyboard widget needs it
    promo = Promo(args.lang, args.footage, args.record, args.record_start, args.cache)
    out = args.out or os.path.join(ROOT, f"HandPilot-promo-{args.lang}.mp4")
    if args.preview is not None:
        for s in args.preview:
            promo.frame(s).save(f"{os.path.splitext(out)[0]}_{s:05.2f}.png")
        app.quit()
        return
    promo.render(out)
    print("saved", out)
    app.quit()


if __name__ == "__main__":
    main()
