"""Application shell: wires the engine to the overlays, tray icon and hotkeys."""
from __future__ import annotations

import copy
import logging
import os
import sys

from PySide6.QtCore import QLockFile, QObject, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

from .. import platform as plat
from ..config import Settings, config_dir
from ..core.camera import list_cameras
from ..engine.engine import MODES, Engine, FrameState
from ..i18n import LANGUAGES, language, set_language, tr
from . import sound, theme
from .hud import CursorHud, DactylPanel, Toast
from .keyboard import KeyboardOverlay
from .menu import ModeMenu
from .onboarding import Onboarding
from .panel import ControlPanel
from .settings_dialog import SettingsDialog

log = logging.getLogger(__name__)



def mode_toast(mode: str) -> str:
    return {
        "mouse": tr("Мышь — ведите ладонью, щипок = клик", "Mouse: move your palm, pinch = click"),
        "keyboard": tr("Клавиатура — наведите и сведите пальцы", "Keyboard: hover a key and pinch"),
        "dactyl": tr("Дактиль — показывайте буквы", "Fingerspelling: show the letters"),
        "paused": tr("Пауза — держите 👍, чтобы продолжить", "Paused: hold 👍 to resume"),
    }[mode]


HOTKEYS = {"ctrl+alt+h": "pause", "ctrl+alt+m": "mouse", "ctrl+alt+k": "keyboard", "ctrl+alt+d": "dactyl"}


class Bridge(QObject):
    """Thread → GUI marshalling (engine and hotkey threads emit, the GUI thread handles)."""
    state = Signal(object)
    hotkey = Signal(str)


class HandPilotApp(QObject):
    def __init__(self, qapp: QApplication, video: str = "", inject: bool = True):
        super().__init__()
        self.qapp = qapp
        self.video, self.inject = video, inject
        self.settings = Settings.load()
        set_language(self.settings.ui.language)
        self.input = plat.create_input()
        if not inject:
            from ..platform.base import DryRunInput
            self.input = DryRunInput(self.input)   # demo: recognise everything, inject nothing
        self.bridge = Bridge()
        self.bridge.state.connect(self.on_state, Qt.ConnectionType.QueuedConnection)
        self.bridge.hotkey.connect(self.on_hotkey, Qt.ConnectionType.QueuedConnection)
        self.mode = None
        self.engine: Engine | None = None
        self.last_message = ""

        self.panel = ControlPanel()
        self.panel.mode_requested.connect(self.set_mode)
        self.panel.settings_requested.connect(self.open_settings)
        self.panel.tutorial_requested.connect(self.start_tutorial)
        self.hud = CursorHud()
        self.toast = Toast()
        self.keyboard = KeyboardOverlay(self.settings.keyboard, self.input)
        self.keyboard.closed.connect(lambda: self.set_mode("mouse"))
        self.menu = ModeMenu()
        self.menu.chosen.connect(self._menu_chosen)
        self.menu.cancelled.connect(self._menu_cancelled)
        self.dactyl = DactylPanel()
        self.onboarding = Onboarding()
        self.onboarding.finished.connect(self._tutorial_done)
        self._build_tray()

        self.hotkeys = plat.create_hotkeys({k: (lambda a=a: self.bridge.hotkey.emit(a)) for k, a in HOTKEYS.items()}) \
            if self.settings.ui.hotkeys else None
        if self.hotkeys:
            self.hotkeys.start()

        self.start_engine()
        self.panel.show()
        if self.settings.ui.first_run:
            QTimer.singleShot(800, self.start_tutorial)

    # ------------------------------------------------------------------ engine
    def start_engine(self) -> None:
        if self.engine is not None:
            self.engine.stop()
        self.engine = Engine(self.settings, self.input, self.bridge.state.emit, video_source=self.video)
        self.engine.inject = self.inject
        self.engine.start()

    def set_mode(self, mode: str) -> None:
        if self.engine:
            self.engine.set_mode(mode)

    def _menu_chosen(self, mode: str) -> None:
        sound.play("pop")
        self.set_mode(mode)

    def _menu_cancelled(self) -> None:
        if self.engine:
            self.engine.close_menu()

    def on_hotkey(self, action: str) -> None:
        if self.engine is None:
            return
        if action == "pause":
            self.engine.toggle_pause()
        else:
            self.set_mode(action)

    # ------------------------------------------------------------------ state
    def on_state(self, st: FrameState) -> None:
        if st.mode != self.mode:
            self._mode_changed(st.mode)
        if st.message and st.message != self.last_message:
            self.toast.show_message(st.message, theme.DANGER, 3.0)
        self.last_message = st.message
        if st.notice:
            self.toast.show_message(st.notice, theme.ACCENT, 1.0)

        self.panel.set_state(st)
        if self.engine is not None:     # no point scaling preview frames nobody sees
            self.engine.preview_enabled = self.settings.ui.show_preview and self.panel.isVisible()
        overlay_mode = not st.menu_open
        self.hud.set_state(st, active=overlay_mode and st.mode == "mouse" and self.settings.ui.show_hud)

        if st.menu_open:
            if not self.menu.isVisible():
                self.menu.open(st.mode)
            self.menu.set_pointer(st.pointer if st.hand else None, st.gesture.pinch_level, st.gesture.pinch_started)
        elif self.menu.isVisible():
            self.menu.hide()

        if st.mode == "keyboard":
            uv = st.pointer if (st.hand and overlay_mode) else None
            self.keyboard.set_pointer(uv, st.gesture.pinch_level, st.gesture.pinch_started and overlay_mode,
                                      st.gesture.pinch is not None)
        if st.mode == "dactyl":
            self.dactyl.set_state(st)
        self.onboarding.feed(st)

    def _mode_changed(self, mode: str) -> None:
        first = self.mode is None
        self.mode = mode
        self.keyboard.cfg = self.settings.keyboard
        if mode == "keyboard":
            self.keyboard.place()
            self.keyboard.show()
        else:
            self.keyboard.hide()
        if mode == "dactyl":
            self.dactyl.place()
            self.dactyl.show()
        else:
            self.dactyl.hide()
        for m, act in self.mode_actions.items():
            act.setChecked(m == mode)
        self.tray.setIcon(theme.app_icon(color=theme.MODE_COLORS[mode]))
        self.tray.setToolTip(f"HandPilot — {theme.mode_title(mode)}")
        if not first:
            self.toast.show_message(mode_toast(mode), theme.MODE_COLORS[mode])
            if mode == "dactyl" and self.engine and not self.engine.speller.available:
                self.toast.show_message(tr("Модель дактиля не найдена — запустите обучение",
                                           "Fingerspelling model not found: run the training first"),
                                        theme.WARN, 3.0)

    # ------------------------------------------------------------------ tray
    def _build_tray(self) -> None:
        self.tray = QSystemTrayIcon(theme.app_icon(), self)
        self.tray_menu = QMenu()
        self.tray.setContextMenu(self.tray_menu)
        self._fill_tray_menu()
        self.tray.activated.connect(lambda r: self._show_panel() if r == QSystemTrayIcon.ActivationReason.Trigger else None)
        self.tray.show()

    def _fill_tray_menu(self) -> None:
        menu = self.tray_menu
        menu.clear()
        menu.addAction(tr("Показать панель", "Show panel"), self._show_panel)
        menu.addSeparator()
        group = QActionGroup(menu)
        self.mode_actions = {}
        for m in MODES:
            a = QAction(f"{theme.MODE_ICONS[m]}  {theme.mode_title(m)}", menu, checkable=True)
            a.setChecked(m == self.mode)
            a.triggered.connect(lambda _=False, mode=m: self.set_mode(mode))
            group.addAction(a)
            menu.addAction(a)
            self.mode_actions[m] = a
        menu.addSeparator()
        langs = menu.addMenu(tr("Язык / Language", "Language / Язык"))
        lang_group = QActionGroup(langs)
        for code, name in LANGUAGES.items():
            a = QAction(name, langs, checkable=True)
            a.setChecked(code == language())
            a.triggered.connect(lambda _=False, c=code: self.set_ui_language(c))
            lang_group.addAction(a)
            langs.addAction(a)
        menu.addAction(tr("Настройки…", "Settings…"), self.open_settings)
        menu.addAction(tr("Обучение", "Tutorial"), self.start_tutorial)
        menu.addSeparator()
        menu.addAction(tr("Выход", "Quit"), self.quit)

    def set_ui_language(self, code: str) -> None:
        """Switches the interface language live and remembers the choice."""
        self.settings.ui.language = code
        self.settings.save()
        set_language(code)
        self._fill_tray_menu()
        self.panel.retranslate()
        if self.mode:
            self.tray.setToolTip(f"HandPilot — {theme.mode_title(self.mode)}")
        for w in (self.keyboard, self.menu, self.dactyl, self.onboarding, self.hud):
            w.update()

    def _show_panel(self) -> None:
        self.panel.showNormal()
        self.panel.raise_()
        self.panel.activateWindow()

    # ------------------------------------------------------------------ dialogs
    def open_settings(self) -> None:
        if getattr(self, "_settings_open", False):
            return
        self._settings_open = True
        try:
            self._run_settings()
        finally:
            self._settings_open = False

    def _run_settings(self) -> None:
        # Never probe the camera the engine is using: reopening it kills the live stream.
        busy = self.settings.camera.index if self.engine is not None else None
        cameras = list_cameras(in_use=busy) if not self.video else [0]
        dlg = SettingsDialog(copy.deepcopy(self.settings), cameras, self.panel)
        restart = {"needed": False}
        dlg.changed.connect(self._apply_settings)
        dlg.camera_changed.connect(lambda: restart.__setitem__("needed", True))
        autostart_before = self.settings.ui.autostart
        language_before = self.settings.ui.language
        dlg.exec()
        self.settings.save()
        if self.settings.ui.language != language_before:
            self.set_ui_language(self.settings.ui.language)
        if self.settings.ui.autostart != autostart_before:
            try:
                plat.set_autostart(self.settings.ui.autostart)
            except OSError as e:
                self.toast.show_message(tr(f"Автозапуск: {e}", f"Autostart: {e}"), theme.WARN, 3.0)
        if restart["needed"]:
            self.start_engine()

    def _apply_settings(self, s: Settings) -> None:
        s.ui.first_run = self.settings.ui.first_run
        self.settings = s
        self.keyboard.cfg = s.keyboard
        if self.engine:
            self.engine.apply_settings(copy.deepcopy(s))

    def start_tutorial(self) -> None:
        self.set_mode("mouse")
        self.onboarding.start()

    def _tutorial_done(self) -> None:
        self.settings.ui.first_run = False
        self.settings.save()
        if self.engine and self.engine.menu_open:
            self.engine.close_menu()
        self.toast.show_message(tr("Готово! Подсказки по жестам — в панели HandPilot",
                                   "All set! The gesture cheat sheet is in the HandPilot panel"), theme.ACCENT, 3.0)

    def quit(self) -> None:
        if self.engine:
            self.engine.stop()
        if self.hotkeys:
            self.hotkeys.stop()
        self.settings.save()
        self.tray.hide()
        # exit(), not quit(): in Qt 6 quit() first tries to close every window and is cancelled
        # when one refuses, and the panel refuses on purpose (closing it hides it to the tray).
        self.qapp.exit(0)


def run(video: str = "", inject: bool = True) -> int:
    plat.prepare_process()
    if sys.platform.startswith("linux"):
        # Overlays (always-on-top, click-through) only work reliably on X11/XWayland.
        os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
    qapp = QApplication(sys.argv)
    qapp.setApplicationName("HandPilot")
    qapp.setQuitOnLastWindowClosed(False)
    qapp.setStyleSheet(theme.STYLESHEET)
    qapp.setWindowIcon(theme.app_icon())

    lock = QLockFile(os.path.join(config_dir(), "handpilot.lock"))
    if not lock.tryLock(100):
        set_language(Settings.load().ui.language)
        QMessageBox.information(None, "HandPilot", tr("HandPilot уже запущен — ищите значок в трее.",
                                                      "HandPilot is already running: look for its tray icon."))
        return 0
    app = HandPilotApp(qapp, video=video, inject=inject)
    qapp.aboutToQuit.connect(lambda: app.engine and app.engine.stop())
    code = qapp.exec()
    lock.unlock()
    return code
