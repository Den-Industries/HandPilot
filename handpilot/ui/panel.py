"""Main control panel: live camera preview with skeleton, mode switcher, status
and a context-sensitive gesture cheat sheet."""
from __future__ import annotations

from typing import Optional

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QFont, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QButtonGroup, QFrame, QGridLayout, QHBoxLayout, QLabel, QMainWindow, QPushButton,
                               QSizePolicy, QVBoxLayout, QWidget)

from ..core.geometry import HAND_CONNECTIONS
from ..i18n import tr
from . import theme

def cheatsheet(mode: str) -> list[tuple[str, str, str]]:
    menu = ("👍", tr("Держите большой палец вверх", "Hold a thumbs-up"), tr("меню режимов", "mode menu"))
    return {
        "mouse": [("🖐", tr("Двигайте ладонью", "Move your palm"), tr("курсор следует за рукой", "the cursor follows")),
                  ("👌", tr("Большой + указательный", "Thumb + index"),
                   tr("клик · держите и ведите — перетаскивание", "click · hold and move to drag")),
                  ("🖱", tr("Большой + средний", "Thumb + middle"), tr("правый клик", "right click")),
                  ("✊", tr("Кулак и движение", "Fist and move"), tr("прокрутка страницы", "scroll the page")),
                  ("🔍", tr("Щипки обеими руками", "Pinch with both hands"),
                   tr("развести — приблизить · свести — отдалить", "spread to zoom in · close to zoom out")),
                  ("✌", tr("Победа + взмах", "Victory + swipe"),
                   tr("→ ← Alt+Tab · ↑ обзор окон · ↓ рабочий стол", "→ ← Alt+Tab · ↑ task view · ↓ desktop")),
                  ("🤙", tr("Шака и наклон кисти", "Shaka and tilt"),
                   tr("вправо/влево — громкость + / −", "right/left: volume + / −")),
                  ("🤘", tr("Рок + взмах · держать", "Rock + swipe · hold"),
                   tr("след./пред. трек · пауза", "next/previous track · pause")),
                  ("🤟", tr("Три пальца + взмах", "Three fingers + swipe"),
                   tr("← назад · → вперёд · ↑ обновить", "← back · → forward · ↑ reload")),
                  menu],
        "keyboard": [("🖐", tr("Наведите ладонью", "Hover with your palm"), tr("на нужную клавишу", "over a key")),
                     ("👌", tr("Сведите пальцы", "Pinch"),
                      tr("нажать · держите на ⌫ — повтор", "press · hold on ⌫ to repeat")),
                     ("💡", tr("Подсказки сверху", "Suggestions on top"),
                      tr("дополняют слово целиком", "complete the whole word")),
                     menu],
        "dactyl": [("🤟", tr("Показывайте буквы", "Show letters"),
                    tr("русской дактильной азбуки", "of the Russian manual alphabet")),
                   ("⏱", tr("Задержите жест", "Hold the sign"),
                    tr("на мгновение — буква напечатается", "for a moment and it is typed")),
                   ("👍", tr("Большой палец вверх", "Thumbs-up"), tr("пробел (держать — меню)", "space (hold: menu)")),
                   ("👎", tr("Большой палец вниз", "Thumbs-down"),
                    tr("стереть символ · кивок — ещё один", "delete a character · nod: one more"))],
        "paused": [("⏸", tr("Управление на паузе", "Control is paused"),
                    tr("камера следит только за жестом меню", "only the menu gesture is watched")),
                   ("👍", tr("Держите большой палец вверх", "Hold a thumbs-up"), tr("чтобы вернуться", "to resume"))],
    }[mode]


def describe(st) -> str:
    if not st.hand:
        return tr("Рука не видна", "No hand in view")
    g = st.gesture
    if g.hold_progress > 0:
        return tr("Меню…", "Menu…")
    if st.mode == "mouse":
        if st.zooming:
            return tr("Масштаб: разводите / сводите руки", "Zoom: spread / close your hands")
        if st.scrolling:
            return tr("Прокрутка", "Scrolling")
        if st.dragging:
            return tr("Перетаскивание", "Dragging")
        if g.pinch == "left":
            return tr("Клик", "Click")
        if g.pinch == "right":
            return tr("Правый клик", "Right click")
        special = {"shaka": tr("Громкость (наклоняйте кисть)", "Volume (tilt your hand)"),
                   "victory": tr("Окна: взмах в сторону", "Windows: swipe sideways"),
                   "rock": tr("Музыка: взмах / держать", "Music: swipe / hold"),
                   "three": tr("Браузер: взмах", "Browser: swipe")}
        return special.get(g.pose, tr("Указатель", "Pointer"))
    if st.mode == "dactyl":
        return tr("Буква: ", "Letter: ") + st.dactyl.label if st.dactyl.label else tr("Покажите букву", "Show a letter")
    if st.mode == "keyboard":
        return tr("Нажатие", "Press") if g.pinch else tr("Наведение", "Hover")
    return tr("Пауза", "Paused")


class PreviewView(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumSize(400, 300)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.image: Optional[QImage] = None
        self.state = None
        self.message = tr("Запуск камеры…", "Starting the camera…")

    def set_state(self, st) -> None:
        self.state = st
        if st.frame is not None:
            f = np.ascontiguousarray(st.frame[:, :, ::-1])   # BGR → RGB
            h, w = f.shape[:2]
            self.image = QImage(f.data, w, h, 3 * w, QImage.Format.Format_RGB888).copy()
        if st.message:
            self.message = st.message
        elif self.image is not None:
            self.message = ""
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        area = QRectF(self.rect())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(theme.SURFACE)
        p.drawRoundedRect(area, 16, 16)
        st = self.state
        if self.image is not None:
            iw, ih = self.image.width(), self.image.height()
            scale = min(area.width() / iw, area.height() / ih)
            target = QRectF(0, 0, iw * scale, ih * scale)
            target.moveCenter(area.center())
            clip = QPainterPath()
            clip.addRoundedRect(target, 16, 16)
            p.setClipPath(clip)
            p.drawImage(target, self.image)
            p.fillRect(target, theme.with_alpha(theme.BG, 60))
            if st is not None and st.landmarks is not None:
                self._draw_hand(p, target, st)
            p.setClipping(False)
            if st is not None:
                self._draw_chips(p, target, st)
        if self.message:
            p.setPen(theme.TEXT_DIM)
            p.setFont(theme.font(12))
            p.drawText(area, Qt.AlignmentFlag.AlignCenter, self.message)
        p.end()

    def _draw_hand(self, p: QPainter, target: QRectF, st) -> None:
        pts = [QPointF(target.left() + x * target.width(), target.top() + y * target.height())
               for x, y, _ in st.landmarks]
        color = theme.MODE_COLORS.get(st.mode, theme.ACCENT)
        if st.gesture.pinch:
            color = theme.ACCENT_2
        alpha = int(120 + 135 * st.quality)
        pen = QPen(theme.with_alpha(color, alpha), 3.2)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        for a, b in HAND_CONNECTIONS:
            p.drawLine(pts[a], pts[b])
        p.setPen(Qt.PenStyle.NoPen)
        for i, pt in enumerate(pts):
            p.setBrush(theme.TEXT if i in (4, 8, 12, 16, 20) else theme.with_alpha(color, alpha))
            p.drawEllipse(pt, 4.2 if i in (4, 8, 12) else 3.0, 4.2 if i in (4, 8, 12) else 3.0)
        # Pinch indicator between thumb and index tips.
        lvl = st.gesture.pinch_level
        if lvl > 0.05:
            p.setPen(QPen(theme.with_alpha(theme.ACCENT_2, int(255 * lvl)), 2, Qt.PenStyle.DashLine))
            p.drawLine(pts[4], pts[8])

    def _draw_chips(self, p: QPainter, target: QRectF, st) -> None:
        chips = [f"{st.fps:4.0f} {tr('к/с', 'fps')}", f"{st.latency_ms:3.0f} {tr('мс', 'ms')}"]
        if st.hand:
            chips.append({"Right": tr("правая рука", "right hand"),
                          "Left": tr("левая рука", "left hand")}.get(st.handedness, tr("рука", "hand")))
        x = target.left() + 12
        p.setFont(theme.font(9, QFont.Weight.Medium))
        for text in chips:
            w = p.fontMetrics().horizontalAdvance(text) + 20
            r = QRectF(x, target.top() + 12, w, 24)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(theme.with_alpha(theme.BG, 190))
            p.drawRoundedRect(r, 12, 12)
            p.setPen(theme.TEXT)
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, text)
            x += w + 6
        # Big gesture caption at the bottom.
        cap = describe(st)
        r = QRectF(target.left() + 12, target.bottom() - 48, target.width() - 24, 36)
        p.setFont(theme.font(13, QFont.Weight.DemiBold))
        w = p.fontMetrics().horizontalAdvance(cap) + 32
        pill = QRectF(r.center().x() - w / 2, r.top(), w, 36)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(theme.with_alpha(theme.BG, 210))
        p.drawRoundedRect(pill, 18, 18)
        p.setPen(theme.MODE_COLORS.get(st.mode, theme.TEXT) if st.hand else theme.TEXT_DIM)
        p.drawText(pill, Qt.AlignmentFlag.AlignCenter, cap)


class ControlPanel(QMainWindow):
    mode_requested = Signal(str)
    settings_requested = Signal()
    tutorial_requested = Signal()

    def __init__(self):
        super().__init__()
        self.setWindowTitle("HandPilot")
        self.setWindowIcon(theme.app_icon())
        self.resize(1080, 640)
        root = QWidget()
        self.setCentralWidget(root)
        lay = QHBoxLayout(root)
        lay.setContentsMargins(18, 18, 18, 18)
        lay.setSpacing(18)

        self.preview = PreviewView()
        lay.addWidget(self.preview, 3)

        side = QVBoxLayout()
        side.setSpacing(12)
        lay.addLayout(side, 2)

        title = QLabel("HandPilot")
        title.setObjectName("h1")
        self.subtitle = QLabel()
        self.subtitle.setObjectName("dim")
        side.addWidget(title)
        side.addWidget(self.subtitle)

        modes = QGridLayout()
        modes.setSpacing(6)
        self.mode_group = QButtonGroup(self)
        self.mode_buttons = {}
        for m in ("mouse", "keyboard", "dactyl", "paused"):
            b = QPushButton()
            b.setCheckable(True)
            b.clicked.connect(lambda _=False, mode=m: self.mode_requested.emit(mode))
            self.mode_group.addButton(b)
            self.mode_buttons[m] = b
            b.setMinimumHeight(44)
            n = len(self.mode_buttons) - 1
            modes.addWidget(b, n // 2, n % 2)
        side.addLayout(modes)

        self.cheat = QFrame()
        self.cheat.setObjectName("card")
        self.cheat_layout = QVBoxLayout(self.cheat)
        self.cheat_layout.setContentsMargins(16, 14, 16, 14)
        self.cheat_layout.setSpacing(10)
        side.addWidget(self.cheat, 1)

        self.hotkeys_hint = QLabel()
        self.hotkeys_hint.setObjectName("dim")
        side.addWidget(self.hotkeys_hint)

        btns = QHBoxLayout()
        self.b_set = QPushButton()
        self.b_set.clicked.connect(self.settings_requested)
        self.b_tut = QPushButton()
        self.b_tut.clicked.connect(self.tutorial_requested)
        self.b_hide = QPushButton()
        self.b_hide.setObjectName("ghost")
        self.b_hide.clicked.connect(self.hide)
        btns.addWidget(self.b_set)
        btns.addWidget(self.b_tut)
        btns.addStretch(1)
        btns.addWidget(self.b_hide)
        side.addLayout(btns)
        self._mode = None
        self.retranslate()

    def retranslate(self) -> None:
        self.subtitle.setText(tr("Управление компьютером жестами", "Control your computer with hand gestures"))
        for m, b in self.mode_buttons.items():
            b.setText(f"{theme.MODE_ICONS[m]}  {theme.mode_title(m)}")
        self.hotkeys_hint.setText(tr("Ctrl+Alt+H — пауза · Ctrl+Alt+M — мышь\n"
                                     "Ctrl+Alt+K — клавиатура · Ctrl+Alt+D — дактиль",
                                     "Ctrl+Alt+H pause · Ctrl+Alt+M mouse\n"
                                     "Ctrl+Alt+K keyboard · Ctrl+Alt+D fingerspelling"))
        self.b_set.setText(tr("⚙  Настройки", "⚙  Settings"))
        self.b_tut.setText(tr("🎓  Обучение", "🎓  Tutorial"))
        self.b_hide.setText(tr("Свернуть в трей", "Hide to tray"))
        mode, self._mode = self._mode or "mouse", None
        self.set_mode(mode)
        self.preview.update()

    def set_mode(self, mode: str) -> None:
        if mode == self._mode:
            return
        self._mode = mode
        self.mode_buttons[mode].setChecked(True)
        while self.cheat_layout.count():
            item = self.cheat_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        head = QLabel(f"{tr('Жесты', 'Gestures')} · {theme.mode_title(mode)}")
        head.setObjectName("h2")
        self.cheat_layout.addWidget(head)
        for icon, title, desc in cheatsheet(mode):
            row = QHBoxLayout()
            ic = QLabel(icon)
            ic.setFont(theme.font(20))
            ic.setFixedWidth(40)
            txt = QLabel(f"<b>{title}</b><br><span style='color:{theme.TEXT_DIM.name()}'>{desc}</span>")
            txt.setWordWrap(True)
            row.addWidget(ic)
            row.addWidget(txt, 1)
            w = QWidget()
            w.setLayout(row)
            row.setContentsMargins(0, 0, 0, 0)
            self.cheat_layout.addWidget(w)
        self.cheat_layout.addStretch(1)

    def set_state(self, st) -> None:
        if self.isVisible():
            self.preview.set_state(st)
        self.set_mode(st.mode)

    def closeEvent(self, e):
        # Closing the panel keeps the app running in the tray.
        e.ignore()
        self.hide()
