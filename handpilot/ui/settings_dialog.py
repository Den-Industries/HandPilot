"""Settings dialog. Every change applies live; the file is saved on close."""
from __future__ import annotations

import copy

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QPushButton,
                               QSlider, QTabWidget, QVBoxLayout, QWidget)

from ..config import Settings
from ..i18n import LANGUAGES, tr
from . import theme


class SettingsDialog(QDialog):
    changed = Signal(object)          # emits a Settings copy
    camera_changed = Signal()

    def __init__(self, settings: Settings, cameras: list[int], parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Настройки HandPilot", "HandPilot settings"))
        self.setWindowIcon(theme.app_icon())
        self.setMinimumWidth(560)
        self.s = settings
        lay = QVBoxLayout(self)
        tabs = QTabWidget()
        lay.addWidget(tabs)

        # --- General ------------------------------------------------------------
        gen = self._form(tabs, tr("Общие", "General"))
        self._combo(gen, tr("Язык интерфейса", "Interface language"), self.s.ui, "language",
                    [("", tr("Как в системе", "System default")), *LANGUAGES.items()])
        self._check(gen, tr("Показывать превью камеры", "Show the camera preview"), self.s.ui, "show_preview")
        self._check(gen, tr("Кольцо-подсказка у курсора", "Hint ring around the cursor"), self.s.ui, "show_hud")
        self._check(gen, tr("Запускать вместе с системой", "Start with the system"), self.s.ui, "autostart")

        # --- Cursor -------------------------------------------------------------
        cur = self._form(tabs, tr("Курсор", "Cursor"))
        self._combo(cur, tr("Режим", "Mode"), self.s.cursor, "mode",
                    [("relative", tr("Тачпад (движение руки)", "Touchpad (hand movement)")),
                     ("absolute", tr("Указка (положение руки)", "Pointer (hand position)"))])
        self._slider(cur, tr("Скорость", "Speed"), self.s.cursor, "speed", 0.3, 3.0)
        self._slider(cur, tr("Ускорение", "Acceleration"), self.s.cursor, "acceleration", 0.0, 2.0)
        self._slider(cur, tr("Плавность", "Smoothness"), self.s.cursor, "smoothing", 3.0, 0.2,
                     hint=tr("левее — отзывчивее, правее — плавнее", "left: more responsive, right: smoother"))
        self._slider(cur, tr("Отзывчивость на быстрых движениях", "Responsiveness on fast moves"),
                     self.s.cursor, "responsiveness", 0.05, 2.0)
        self._slider(cur, tr("Рабочая зона (режим «Указка»)", "Active area (Pointer mode)"),
                     self.s.cursor, "active_area", 0.9, 0.3,
                     hint=tr("правее — меньше движения руки", "right: less hand movement"))
        self._slider(cur, tr("Скорость прокрутки", "Scroll speed"), self.s.cursor, "scroll_speed", 0.2, 3.0)
        self._check(cur, tr("Естественная прокрутка (страница следует за рукой)",
                            "Natural scrolling (the page follows the hand)"), self.s.cursor, "natural_scroll")

        # --- Gestures -----------------------------------------------------------
        ges = self._form(tabs, tr("Жесты", "Gestures"))
        self._slider(ges, tr("Чувствительность щипка", "Pinch sensitivity"), self.s.gestures, "pinch_on", 0.18, 0.42,
                     hint=tr("правее — срабатывает раньше", "right: triggers earlier"), on_change=self._sync_pinch_off)
        self._slider(ges, tr("Порог начала перетаскивания", "Drag start threshold"),
                     self.s.gestures, "drag_threshold", 0.005, 0.06)
        self._slider(ges, tr("Заморозка курсора при клике, мс", "Cursor freeze on click, ms"),
                     self.s.gestures, "click_freeze_ms", 0, 500, integer=True)
        self._slider(ges, tr("Удержание 👍 для меню, мс", "Hold 👍 for the menu, ms"),
                     self.s.gestures, "menu_hold_ms", 600, 2500, integer=True)
        self._check(ges, tr("Прокрутка кулаком", "Scroll with a fist"), self.s.gestures, "scroll_enabled")
        self._check(ges, tr("Правый клик (большой + средний)", "Right click (thumb + middle)"),
                    self.s.gestures, "right_click_enabled")
        self._check(ges, tr("Масштаб двумя руками (щипки: развести / свести = Ctrl+колесо)",
                            "Two-hand zoom (pinches: spread / close = Ctrl+wheel)"), self.s.gestures, "zoom_enabled")
        self._slider(ges, tr("Шаг масштаба (меньше — чувствительнее)", "Zoom step (lower: more sensitive)"),
                     self.s.gestures, "zoom_step", 0.05, 0.3)
        self._check(ges, tr("Жесты-команды (✌ 🤟 🤘 🤙: окна, трек, громкость)",
                            "Gesture commands (✌ 🤟 🤘 🤙: windows, tracks, volume)"),
                    self.s.gestures, "shortcuts_enabled")
        self._slider(ges, tr("Длина взмаха, ладоней (меньше — чувствительнее)",
                             "Swipe length, palms (lower: more sensitive)"),
                     self.s.gestures, "swipe_distance", 1.2, 4.0)
        self._slider(ges, tr("Градусов наклона на шаг громкости", "Tilt degrees per volume step"),
                     self.s.gestures, "knob_step_deg", 5, 30)

        # --- Keyboard & dactyl ---------------------------------------------------
        kb = self._form(tabs, tr("Ввод текста", "Text input"))
        self._combo(kb, tr("Раскладка по умолчанию", "Default layout"), self.s.keyboard, "layout",
                    [("", tr("Как язык интерфейса", "Same as the interface")), ("ru", "Русская"), ("en", "English")])
        self._slider(kb, tr("Набор наведением, мс (0 — выкл.)", "Dwell typing, ms (0 = off)"),
                     self.s.keyboard, "dwell_ms", 0, 1500, integer=True)
        self._slider(kb, tr("Высота клавиатуры", "Keyboard height"), self.s.keyboard, "height_fraction", 0.25, 0.55)
        self._slider(kb, tr("Непрозрачность", "Opacity"), self.s.keyboard, "opacity", 0.6, 1.0)
        self._check(kb, tr("Подсказки слов", "Word suggestions"), self.s.keyboard, "suggestions")
        self._check(kb, tr("Звук нажатия", "Key click sound"), self.s.keyboard, "sound")
        self._slider(kb, tr("Дактиль: время удержания буквы, мс", "Fingerspelling: letter hold time, ms"),
                     self.s.dactyl, "stable_ms", 60, 800, integer=True)
        self._slider(kb, tr("Дактиль: минимальная уверенность", "Fingerspelling: minimum confidence"),
                     self.s.dactyl, "min_confidence", 0.3, 0.9)

        # --- Camera -------------------------------------------------------------
        cam = self._form(tabs, tr("Камера", "Camera"))
        self._combo(cam, tr("Камера", "Camera"), self.s.camera, "index",
                    [(i, tr(f"Камера #{i}", f"Camera #{i}")) for i in (cameras or [0])], restart=True)
        self._combo(cam, tr("Разрешение", "Resolution"), self.s.camera, "width",
                    [(640, tr("640×480 (рекомендуется)", "640×480 (recommended)")), (1280, "1280×720")],
                    restart=True, on_change=self._sync_height)
        self._check(cam, tr("Зеркальное изображение", "Mirror the image"), self.s.camera, "mirror")
        self._combo(cam, tr("Управляющая рука", "Controlling hand"), self.s.tracking, "preferred_hand",
                    [("any", tr("Любая", "Any")), ("Right", tr("Правая", "Right")), ("Left", tr("Левая", "Left"))])
        self._slider(cam, tr("Сглаживание скелета", "Skeleton smoothing"),
                     self.s.tracking, "landmark_smoothing", 4.0, 0.5)

        row = QHBoxLayout()
        reset = QPushButton(tr("Сбросить всё", "Reset all"))
        reset.setObjectName("ghost")
        reset.clicked.connect(self._reset)
        ok = QPushButton(tr("Готово", "Done"))
        ok.setObjectName("primary")
        ok.clicked.connect(self.accept)
        row.addWidget(reset)
        row.addStretch(1)
        row.addWidget(ok)
        lay.addLayout(row)

    # ------------------------------------------------------------------ helpers
    def _form(self, tabs: QTabWidget, title: str) -> QFormLayout:
        w = QWidget()
        f = QFormLayout(w)
        f.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        f.setVerticalSpacing(12)
        f.setContentsMargins(12, 16, 12, 12)
        tabs.addTab(w, title)
        return f

    def _emit(self):
        self.changed.emit(copy.deepcopy(self.s))

    def _slider(self, form, label, obj, attr, lo, hi, integer=False, hint="", on_change=None):
        s = QSlider(Qt.Orientation.Horizontal)
        s.setRange(0, 1000)
        val = QLabel()
        val.setObjectName("dim")
        val.setFixedWidth(46)

        def to_pos(v):
            return int(round((v - lo) / (hi - lo) * 1000))

        def from_pos(p):
            v = lo + (hi - lo) * p / 1000
            return int(round(v)) if integer else round(v, 3)

        def show(v):
            val.setText(str(v) if integer else f"{v:.2f}")

        s.setValue(to_pos(getattr(obj, attr)))
        show(getattr(obj, attr))

        def changed(p):
            v = from_pos(p)
            setattr(obj, attr, v)
            show(v)
            if on_change:
                on_change()
            self._emit()
        s.valueChanged.connect(changed)
        row = QHBoxLayout()
        row.addWidget(s, 1)
        row.addWidget(val)
        box = QWidget()
        box.setLayout(row)
        row.setContentsMargins(0, 0, 0, 0)
        lab = QLabel(label)
        if hint:
            lab.setToolTip(hint)
            s.setToolTip(hint)
        form.addRow(lab, box)

    def _check(self, form, label, obj, attr):
        c = QCheckBox(label)
        c.setChecked(bool(getattr(obj, attr)))

        def changed(v):
            setattr(obj, attr, bool(v))
            self._emit()
        c.toggled.connect(changed)
        form.addRow(c)

    def _combo(self, form, label, obj, attr, options, restart=False, on_change=None):
        c = QComboBox()
        for value, text in options:
            c.addItem(text, value)
        idx = max(0, c.findData(getattr(obj, attr)))
        c.setCurrentIndex(idx)

        def changed(i):
            setattr(obj, attr, c.itemData(i))
            if on_change:
                on_change()
            self._emit()
            if restart:
                self.camera_changed.emit()
        c.currentIndexChanged.connect(changed)
        form.addRow(QLabel(label), c)

    def _sync_pinch_off(self):
        self.s.gestures.pinch_off = round(self.s.gestures.pinch_on + 0.12, 3)

    def _sync_height(self):
        self.s.camera.height = {640: 480, 1280: 720}.get(self.s.camera.width, 480)

    def _reset(self):
        fresh = Settings()
        fresh.ui.first_run = False
        fresh.ui.language = self.s.ui.language        # resetting should not switch the language
        restart = (fresh.camera.index, fresh.camera.width) != (self.s.camera.index, self.s.camera.width)
        for name in ("camera", "tracking", "cursor", "gestures", "keyboard", "dactyl", "ui"):
            setattr(self.s, name, getattr(fresh, name))
        self._emit()
        if restart:
            self.camera_changed.emit()
        self.accept()
