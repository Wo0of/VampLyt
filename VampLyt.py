from __future__ import annotations

import copy
import ctypes
import json
import os
import sys

from PyQt6.QtCore import QSignalBlocker, Qt, QTimer
from PyQt6.QtGui import QAction, QColor, QIcon, QPainter, QPixmap, QScreen
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QColorDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QSlider,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

BASE_DIR = os.path.dirname(
    sys.executable if getattr(sys, "frozen", False) else os.path.abspath(__file__)
)
CONFIG_FILE = os.path.join(BASE_DIR, "vamplyt_config.json")
LEGACY_CONFIG_FILE = os.path.join(BASE_DIR, "dimmer_config.json")
ICON_NAME = "icon.ico"
MAX_DIM_PERCENT = 85

DEFAULT_CONFIG = {
    "pos_x": 120,
    "pos_y": 120,
    "enabled": True,
    "always_on_top": True,
    "bg_color": "#141414",
    "bg_alpha": 0.88,
    "text_color": "#dddddd",
    "accent_color": "#00d4ff",
    "text_alpha": 1.0,
    "dim_color": "#000000",
    "master_level": 35,
    "screens": {},
}


def resource_path(relative_path: str) -> str:
    base = getattr(sys, "_MEIPASS", BASE_DIR)
    return os.path.join(base, relative_path)


if sys.platform == "win32":
    from ctypes import wintypes

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _shell32 = ctypes.WinDLL("shell32", use_last_error=True)

    _HWND_TOPMOST = wintypes.HWND(-1)
    _HWND_NOTOPMOST = wintypes.HWND(-2)
    _SWP_NOSIZE = 0x0001
    _SWP_NOMOVE = 0x0002
    _SWP_NOACTIVATE = 0x0010
    _GWL_EXSTYLE = -20
    _WS_EX_TRANSPARENT = 0x00000020
    _WS_EX_TOOLWINDOW = 0x00000080
    _WS_EX_TOPMOST = 0x00000008
    _WS_EX_LAYERED = 0x00080000
    _WS_EX_NOACTIVATE = 0x08000000
    _OVERLAY_EX_FLAGS = (
        _WS_EX_LAYERED
        | _WS_EX_TRANSPARENT
        | _WS_EX_TOOLWINDOW
        | _WS_EX_TOPMOST
        | _WS_EX_NOACTIVATE
    )
    _GW_HWNDPREV = 3
    _CURRENT_PID = os.getpid()

    _user32.SetWindowPos.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.UINT,
    ]
    _user32.SetWindowPos.restype = wintypes.BOOL
    _user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    _user32.GetWindowLongW.restype = wintypes.LONG
    _user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.LONG]
    _user32.SetWindowLongW.restype = wintypes.LONG
    _user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
    _user32.GetWindow.restype = wintypes.HWND
    _user32.IsWindowVisible.argtypes = [wintypes.HWND]
    _user32.IsWindowVisible.restype = wintypes.BOOL
    _user32.GetForegroundWindow.argtypes = []
    _user32.GetForegroundWindow.restype = wintypes.HWND
    _user32.GetWindowThreadProcessId.argtypes = [
        wintypes.HWND,
        ctypes.POINTER(wintypes.DWORD),
    ]
    _user32.GetWindowThreadProcessId.restype = wintypes.DWORD

    def set_app_user_model_id(app_id: str) -> None:
        try:
            _shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
        except Exception:
            pass

    def win32_apply_topmost(hwnd: int, topmost: bool) -> None:
        target = _HWND_TOPMOST if topmost else _HWND_NOTOPMOST
        _user32.SetWindowPos(
            hwnd, target, 0, 0, 0, 0, _SWP_NOMOVE | _SWP_NOSIZE | _SWP_NOACTIVATE
        )

    def win32_prepare_overlay(hwnd: int) -> None:
        ex_style = _user32.GetWindowLongW(hwnd, _GWL_EXSTYLE)
        if (ex_style & _OVERLAY_EX_FLAGS) != _OVERLAY_EX_FLAGS:
            _user32.SetWindowLongW(hwnd, _GWL_EXSTYLE, ex_style | _OVERLAY_EX_FLAGS)
        _user32.SetWindowPos(
            hwnd, _HWND_TOPMOST, 0, 0, 0, 0, _SWP_NOMOVE | _SWP_NOSIZE | _SWP_NOACTIVATE
        )

    def win32_keep_overlay_on_top(hwnd: int) -> None:
        ex_style = _user32.GetWindowLongW(hwnd, _GWL_EXSTYLE)
        if (ex_style & _OVERLAY_EX_FLAGS) != _OVERLAY_EX_FLAGS:
            win32_prepare_overlay(hwnd)
            return

        fg = _user32.GetForegroundWindow()
        prev = _user32.GetWindow(hwnd, _GW_HWNDPREV)
        steps = 0
        pid = wintypes.DWORD()

        while prev and steps < 40:
            steps += 1
            if _user32.IsWindowVisible(prev):
                _user32.GetWindowThreadProcessId(prev, ctypes.byref(pid))
                if pid.value != _CURRENT_PID:
                    prev_ex = _user32.GetWindowLongW(prev, _GWL_EXSTYLE)
                    if not (prev_ex & _WS_EX_TOPMOST) or prev == fg:
                        _user32.SetWindowPos(
                            hwnd,
                            _HWND_TOPMOST,
                            0,
                            0,
                            0,
                            0,
                            _SWP_NOMOVE | _SWP_NOSIZE | _SWP_NOACTIVATE,
                        )
                        return
            prev = _user32.GetWindow(prev, _GW_HWNDPREV)
else:
    def set_app_user_model_id(app_id: str) -> None:
        pass

    def win32_apply_topmost(hwnd: int, topmost: bool) -> None:
        pass

    def win32_prepare_overlay(hwnd: int) -> None:
        pass

    def win32_keep_overlay_on_top(hwnd: int) -> None:
        pass


def deep_merge(base: dict, override: dict) -> dict:
    result = copy.deepcopy(base)
    if not isinstance(override, dict):
        return result
    for key, val in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(val, dict):
            result[key] = deep_merge(result[key], val)
        else:
            result[key] = copy.deepcopy(val)
    return result


def load_config() -> dict:
    path = CONFIG_FILE if os.path.exists(CONFIG_FILE) else LEGACY_CONFIG_FILE
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return deep_merge(DEFAULT_CONFIG, json.load(f))
        except Exception:
            pass
    return copy.deepcopy(DEFAULT_CONFIG)


def save_config(cfg: dict) -> None:
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=4)
    except Exception:
        pass


class DimOverlay(QWidget):
    """Click-through, non-activating topmost overlay locked to a single QScreen."""

    def __init__(self, screen: QScreen):
        super().__init__()
        self.screen_ref = screen
        self._dim_percent = 0
        self._dim_color = QColor("#000000")

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowTransparentForInput
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

        screen.geometryChanged.connect(self.sync_geometry)
        self.sync_geometry()

    def sync_geometry(self) -> None:
        geom = self.screen_ref.geometry()
        if self.geometry() != geom:
            self.setGeometry(geom)

    def set_dim(self, enabled: bool, percent: int, color_hex: str) -> None:
        self._dim_percent = max(0, min(MAX_DIM_PERCENT, percent))
        self._dim_color = QColor(color_hex)

        if not enabled or self._dim_percent == 0:
            self.hide()
            return

        self.sync_geometry()
        if not self.isVisible():
            self.show()
        win32_prepare_overlay(int(self.winId()))
        self.update()

    def enforce_topmost(self) -> None:
        if not self.isVisible():
            return
        self.sync_geometry()
        win32_keep_overlay_on_top(int(self.winId()))

    def showEvent(self, event) -> None:
        super().showEvent(event)
        win32_prepare_overlay(int(self.winId()))

    def paintEvent(self, event) -> None:
        if self._dim_percent <= 0:
            return
        painter = QPainter(self)
        c = QColor(self._dim_color)
        c.setAlpha(int((self._dim_percent / 100.0) * 255))
        painter.fillRect(self.rect(), c)


class SettingsWindow(QWidget):
    def __init__(self, parent_widget: DimmerControlWindow):
        super().__init__()
        self.parent_widget = parent_widget

        self.setWindowTitle("VampLyt Settings")
        self.setWindowFlags(Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setStyleSheet(
            "background-color: #1e1e1e; color: #dddddd; "
            "font-family: 'Segoe UI'; font-size: 10pt;"
        )
        self.setFixedWidth(280)

        layout = QGridLayout(self)
        layout.setSpacing(8)
        layout.setContentsMargins(14, 12, 14, 12)

        header1 = QLabel("Colors & Dim Tint")
        header1.setStyleSheet("font-weight: bold; color: #ffffff;")
        layout.addWidget(header1, 0, 0, 1, 2)

        row = 1
        layout.addWidget(QLabel("Text Color:"), row, 0)
        self.text_btn = self._make_color_btn(self.pick_text_color)
        layout.addWidget(self.text_btn, row, 1, alignment=Qt.AlignmentFlag.AlignRight)
        row += 1

        layout.addWidget(QLabel("Accent Color:"), row, 0)
        self.accent_btn = self._make_color_btn(self.pick_accent_color)
        layout.addWidget(self.accent_btn, row, 1, alignment=Qt.AlignmentFlag.AlignRight)
        row += 1

        layout.addWidget(QLabel("Dim Tint:"), row, 0)
        self.tint_btn = self._make_color_btn(self.pick_dim_color)
        layout.addWidget(self.tint_btn, row, 1, alignment=Qt.AlignmentFlag.AlignRight)
        row += 1

        header2 = QLabel("Background & Transparency")
        header2.setStyleSheet("font-weight: bold; color: #ffffff; margin-top: 8px;")
        layout.addWidget(header2, row, 0, 1, 2)
        row += 1

        layout.addWidget(QLabel("BG Color:"), row, 0)
        self.bg_btn = self._make_color_btn(self.pick_bg_color)
        layout.addWidget(self.bg_btn, row, 1, alignment=Qt.AlignmentFlag.AlignRight)
        row += 1

        layout.addWidget(QLabel("BG Opacity:"), row, 0)
        self.bg_slider = QSlider(Qt.Orientation.Horizontal)
        self.bg_slider.setRange(0, 100)
        self.bg_slider.valueChanged.connect(self.on_bg_alpha)
        layout.addWidget(self.bg_slider, row, 1)
        row += 1

        layout.addWidget(QLabel("Text Opacity:"), row, 0)
        self.txt_slider = QSlider(Qt.Orientation.Horizontal)
        self.txt_slider.setRange(20, 100)
        self.txt_slider.valueChanged.connect(self.on_text_alpha)
        layout.addWidget(self.txt_slider, row, 1)
        row += 1

        header3 = QLabel("Behavior")
        header3.setStyleSheet("font-weight: bold; color: #ffffff; margin-top: 8px;")
        layout.addWidget(header3, row, 0, 1, 2)
        row += 1

        self.top_cb = QCheckBox("Always on Top")
        self.top_cb.toggled.connect(self.on_toggle_always_on_top)
        layout.addWidget(self.top_cb, row, 0, 1, 2)
        row += 1

        reset_btn = QPushButton("Reset to Default")
        reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        reset_btn.setStyleSheet(
            "background-color: #333333; color: #ffffff; padding: 6px; "
            "border: none; border-radius: 4px; margin-top: 8px;"
        )
        reset_btn.clicked.connect(self.reset_defaults)
        layout.addWidget(reset_btn, row, 0, 1, 2)

        self.sync_controls()

    @staticmethod
    def _make_color_btn(slot) -> QPushButton:
        btn = QPushButton()
        btn.setFixedSize(40, 20)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(slot)
        return btn

    def sync_controls(self) -> None:
        cfg = self.parent_widget.cfg

        self.text_btn.setStyleSheet(
            f"background-color: {cfg['text_color']}; border: 1px solid #444; border-radius: 3px;"
        )
        self.accent_btn.setStyleSheet(
            f"background-color: {cfg['accent_color']}; border: none; border-radius: 3px;"
        )
        self.tint_btn.setStyleSheet(
            f"background-color: {cfg['dim_color']}; border: 1px solid #444; border-radius: 3px;"
        )
        self.bg_btn.setStyleSheet(
            f"background-color: {cfg['bg_color']}; border: 1px solid #444; border-radius: 3px;"
        )

        with QSignalBlocker(self.bg_slider):
            self.bg_slider.setValue(int(cfg["bg_alpha"] * 100))

        with QSignalBlocker(self.txt_slider):
            self.txt_slider.setValue(int(cfg["text_alpha"] * 100))

        with QSignalBlocker(self.top_cb):
            self.top_cb.setChecked(cfg.get("always_on_top", True))

    def pick_text_color(self) -> None:
        cfg = self.parent_widget.cfg
        col = QColorDialog.getColor(QColor(cfg["text_color"]), self)
        if col.isValid():
            cfg["text_color"] = col.name()
            self.sync_controls()
            self.parent_widget.apply_styles()
            self.parent_widget.schedule_save()

    def pick_accent_color(self) -> None:
        cfg = self.parent_widget.cfg
        col = QColorDialog.getColor(QColor(cfg["accent_color"]), self)
        if col.isValid():
            cfg["accent_color"] = col.name()
            self.sync_controls()
            self.parent_widget.apply_styles()
            self.parent_widget.schedule_save()

    def pick_dim_color(self) -> None:
        cfg = self.parent_widget.cfg
        col = QColorDialog.getColor(QColor(cfg["dim_color"]), self)
        if col.isValid():
            cfg["dim_color"] = col.name()
            self.sync_controls()
            self.parent_widget.apply_all_overlays()
            self.parent_widget.schedule_save()

    def pick_bg_color(self) -> None:
        cfg = self.parent_widget.cfg
        col = QColorDialog.getColor(QColor(cfg["bg_color"]), self)
        if col.isValid():
            cfg["bg_color"] = col.name()
            self.sync_controls()
            self.parent_widget.update()
            self.parent_widget.schedule_save()

    def on_bg_alpha(self, val: int) -> None:
        self.parent_widget.cfg["bg_alpha"] = val / 100.0
        self.parent_widget.update()
        self.parent_widget.schedule_save()

    def on_text_alpha(self, val: int) -> None:
        self.parent_widget.cfg["text_alpha"] = val / 100.0
        self.parent_widget.apply_styles()
        self.parent_widget.schedule_save()

    def on_toggle_always_on_top(self, checked: bool) -> None:
        self.parent_widget.cfg["always_on_top"] = checked
        self.parent_widget.apply_window_flags()
        self.parent_widget.schedule_save()

    def reset_defaults(self) -> None:
        self.parent_widget.reset_defaults()
        self.sync_controls()


class DimmerControlWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.cfg = load_config()
        self._drag_pos = None
        self.settings_win: SettingsWindow | None = None
        self.overlays: dict[str, DimOverlay] = {}
        self.screen_rows: dict[str, tuple[QCheckBox, QSlider, QLabel]] = {}

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(250)
        self._save_timer.timeout.connect(self._flush_save)

        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
        if self.cfg.get("always_on_top", True):
            flags |= Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.move(self.cfg.get("pos_x", 120), self.cfg.get("pos_y", 120))
        self.setMinimumWidth(300)

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 10, 14, 12)
        root.setSpacing(10)

        # Header
        header = QHBoxLayout()
        header.setSpacing(8)
        self.title_lbl = QLabel("VampLyt")
        header.addWidget(self.title_lbl)
        header.addStretch()

        self.global_cb = QCheckBox("Active")
        self.global_cb.setChecked(self.cfg["enabled"])
        self.global_cb.toggled.connect(self.on_toggle_global)
        header.addWidget(self.global_cb)

        settings_btn = QPushButton("⚙")
        settings_btn.setFixedSize(16, 16)
        settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        settings_btn.setToolTip("Settings")
        settings_btn.setStyleSheet(
            "QPushButton { color: #aaaaaa; background: transparent; border: none; font-size: 11px; }"
            "QPushButton:hover { color: #ffffff; }"
        )
        settings_btn.clicked.connect(self.open_settings)
        header.addWidget(settings_btn)

        min_btn = QPushButton("—")
        min_btn.setFixedSize(16, 16)
        min_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        min_btn.setToolTip("Hide to Tray")
        min_btn.setStyleSheet(
            "QPushButton { color: #aaaaaa; background: transparent; border: none; font-weight: bold; }"
            "QPushButton:hover { color: #ffffff; }"
        )
        min_btn.clicked.connect(self.hide)
        header.addWidget(min_btn)

        close_btn = QPushButton("✕")
        close_btn.setFixedSize(16, 16)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.setToolTip("Quit")
        close_btn.setStyleSheet(
            "QPushButton { color: #ff5555; background: transparent; border: none; font-weight: bold; }"
            "QPushButton:hover { color: #ff8888; }"
        )
        close_btn.clicked.connect(QApplication.quit)
        header.addWidget(close_btn)
        root.addLayout(header)

        # Master Slider Row
        master_row = QHBoxLayout()
        self.master_lbl = QLabel("Master")
        self.master_lbl.setFixedWidth(58)
        self.master_slider = QSlider(Qt.Orientation.Horizontal)
        self.master_slider.setRange(0, MAX_DIM_PERCENT)
        self.master_slider.setValue(self.cfg["master_level"])
        self.master_slider.valueChanged.connect(self.on_master_changed)
        self.master_val_lbl = QLabel(f"{self.cfg['master_level']}%")
        self.master_val_lbl.setFixedWidth(34)
        self.master_val_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        master_row.addWidget(self.master_lbl)
        master_row.addWidget(self.master_slider)
        master_row.addWidget(self.master_val_lbl)
        root.addLayout(master_row)

        # Per-Screen Grid
        self.screens_layout = QGridLayout()
        self.screens_layout.setHorizontalSpacing(8)
        self.screens_layout.setVerticalSpacing(6)
        root.addLayout(self.screens_layout)

        self.apply_styles()
        self._setup_tray()

        app = QApplication.instance()
        app.screenAdded.connect(self.rebuild_screens)
        app.screenRemoved.connect(self.rebuild_screens)

        self.rebuild_screens()

        self._watchdog = QTimer(self)
        self._watchdog.setInterval(750)
        self._watchdog.timeout.connect(self._enforce_overlays)
        self._watchdog.start()

    def apply_styles(self) -> None:
        alpha_int = int(self.cfg["text_alpha"] * 255)
        tc = QColor(self.cfg["text_color"])
        ac = QColor(self.cfg["accent_color"])

        text_rgba = f"rgba({tc.red()}, {tc.green()}, {tc.blue()}, {alpha_int})"
        accent_rgba = f"rgba({ac.red()}, {ac.green()}, {ac.blue()}, {alpha_int})"

        self.setStyleSheet(
            f"""
            QLabel {{ color: {text_rgba}; background: transparent; font-family: 'Segoe UI'; font-size: 9.5pt; }}
            QCheckBox {{ color: {text_rgba}; background: transparent; font-family: 'Segoe UI'; font-size: 9.5pt; spacing: 6px; }}
            QCheckBox::indicator {{ width: 14px; height: 14px; border-radius: 3px; border: 1px solid #555; background: #222; }}
            QCheckBox::indicator:checked {{ background: {accent_rgba}; border-color: {accent_rgba}; }}
            QSlider::groove:horizontal {{ height: 4px; background: #333; border-radius: 2px; }}
            QSlider::sub-page:horizontal {{ background: {accent_rgba}; border-radius: 2px; }}
            QSlider::handle:horizontal {{ background: rgba(255, 255, 255, {alpha_int}); width: 12px; height: 12px; margin: -4px 0; border-radius: 6px; }}
            """
        )
        self.title_lbl.setStyleSheet(
            f"color: {text_rgba}; font-weight: bold; font-size: 10.5pt; background: transparent;"
        )
        self.master_lbl.setStyleSheet(
            f"color: {accent_rgba}; font-weight: bold; background: transparent;"
        )
        self.update()

    def apply_window_flags(self) -> None:
        want_top = bool(self.cfg.get("always_on_top", True))
        has_top = bool(self.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
        if want_top != has_top:
            self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, want_top)
            self.show()
        win32_apply_topmost(int(self.winId()), want_top)
        if self.settings_win is not None and self.settings_win.isVisible():
            self.settings_win.raise_()

    def open_settings(self) -> None:
        if self.settings_win is None:
            self.settings_win = SettingsWindow(self)
        else:
            self.settings_win.sync_controls()
        self.settings_win.show()
        self.settings_win.raise_()
        self.settings_win.activateWindow()

    def _setup_tray(self) -> None:
        icon = QApplication.windowIcon()
        if icon.isNull():
            pm = QPixmap(16, 16)
            pm.fill(QColor(self.cfg["accent_color"]))
            icon = QIcon(pm)

        self.tray = QSystemTrayIcon(icon, self)
        self.tray.setToolTip("VampLyt")

        menu = QMenu()
        toggle_win = QAction("Show / Hide Controls", self)
        toggle_win.triggered.connect(self._toggle_window_visibility)
        toggle_dim = QAction("Toggle Dimming", self)
        toggle_dim.triggered.connect(
            lambda: self.global_cb.setChecked(not self.global_cb.isChecked())
        )
        settings_act = QAction("Settings", self)
        settings_act.triggered.connect(self.open_settings)
        quit_act = QAction("Quit", self)
        quit_act.triggered.connect(QApplication.quit)

        menu.addAction(toggle_win)
        menu.addAction(toggle_dim)
        menu.addAction(settings_act)
        menu.addSeparator()
        menu.addAction(quit_act)

        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self._toggle_window_visibility()

    def _toggle_window_visibility(self) -> None:
        if self.isVisible():
            self.hide()
        else:
            self.show()
            self.raise_()
            self.activateWindow()

    def rebuild_screens(self, *args) -> None:
        for overlay in self.overlays.values():
            overlay.hide()
            overlay.deleteLater()
        self.overlays.clear()
        self.screen_rows.clear()

        while self.screens_layout.count():
            item = self.screens_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        screens = QApplication.screens()
        for idx, screen in enumerate(screens, start=1):
            key = screen.name() or f"Display-{idx}"
            if key not in self.cfg["screens"]:
                self.cfg["screens"][key] = {
                    "enabled": True,
                    "level": self.cfg["master_level"],
                }

            sec_cfg = self.cfg["screens"][key]
            overlay = DimOverlay(screen)
            self.overlays[key] = overlay

            geom = screen.geometry()
            cb = QCheckBox(f"Screen {idx}")
            cb.setToolTip(f"{key} ({geom.width()}x{geom.height()})")
            cb.setChecked(sec_cfg.get("enabled", True))
            cb.toggled.connect(lambda checked, k=key: self.on_screen_toggled(k, checked))

            slider = QSlider(Qt.Orientation.Horizontal)
            slider.setRange(0, MAX_DIM_PERCENT)
            slider.setValue(sec_cfg.get("level", 35))
            slider.valueChanged.connect(lambda val, k=key: self.on_screen_level(k, val))

            val_lbl = QLabel(f"{sec_cfg.get('level', 35)}%")
            val_lbl.setFixedWidth(34)
            val_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            row = idx - 1
            self.screens_layout.addWidget(cb, row, 0)
            self.screens_layout.addWidget(slider, row, 1)
            self.screens_layout.addWidget(val_lbl, row, 2)
            self.screen_rows[key] = (cb, slider, val_lbl)

        self.apply_all_overlays()
        self.adjustSize()

    def apply_all_overlays(self) -> None:
        global_on = bool(self.cfg["enabled"])
        color_hex = self.cfg["dim_color"]
        for key, overlay in self.overlays.items():
            sec = self.cfg["screens"].get(key, {"enabled": True, "level": 35})
            overlay.set_dim(
                global_on and sec.get("enabled", True), sec.get("level", 0), color_hex
            )
        if self.isVisible():
            self.raise_()

    def _enforce_overlays(self) -> None:
        if not self.cfg["enabled"]:
            return
        for overlay in self.overlays.values():
            overlay.enforce_topmost()

    def on_toggle_global(self, checked: bool) -> None:
        self.cfg["enabled"] = checked
        self.apply_all_overlays()
        self.schedule_save()

    def on_master_changed(self, val: int) -> None:
        self.cfg["master_level"] = val
        self.master_val_lbl.setText(f"{val}%")
        for key, (_, slider, val_lbl) in self.screen_rows.items():
            self.cfg["screens"][key]["level"] = val
            with QSignalBlocker(slider):
                slider.setValue(val)
            val_lbl.setText(f"{val}%")
        self.apply_all_overlays()
        self.schedule_save()

    def on_screen_toggled(self, key: str, checked: bool) -> None:
        self.cfg["screens"][key]["enabled"] = checked
        self.apply_all_overlays()
        self.schedule_save()

    def on_screen_level(self, key: str, val: int) -> None:
        self.cfg["screens"][key]["level"] = val
        _, _, val_lbl = self.screen_rows[key]
        val_lbl.setText(f"{val}%")
        self.apply_all_overlays()
        self.schedule_save()

    def reset_defaults(self) -> None:
        self.cfg = copy.deepcopy(DEFAULT_CONFIG)
        self.move(self.cfg["pos_x"], self.cfg["pos_y"])
        with QSignalBlocker(self.global_cb):
            self.global_cb.setChecked(self.cfg["enabled"])
        with QSignalBlocker(self.master_slider):
            self.master_slider.setValue(self.cfg["master_level"])
        self.master_val_lbl.setText(f"{self.cfg['master_level']}%")
        self.apply_window_flags()
        self.apply_styles()
        self.rebuild_screens()
        self._flush_save()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = QColor(self.cfg["bg_color"])
        c.setAlpha(max(1, int(self.cfg["bg_alpha"] * 255)))
        painter.setBrush(c)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(self.rect(), 8, 8)

    def schedule_save(self) -> None:
        self._save_timer.start()

    def _flush_save(self) -> None:
        if self._save_timer.isActive():
            self._save_timer.stop()
        save_config(self.cfg)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event) -> None:
        if event.buttons() & Qt.MouseButton.LeftButton and self._drag_pos is not None:
            self.move(event.globalPosition().toPoint() - self._drag_pos)

    def mouseReleaseEvent(self, event) -> None:
        if self._drag_pos is not None:
            self._drag_pos = None
            self.cfg["pos_x"] = self.x()
            self.cfg["pos_y"] = self.y()
            self._flush_save()

    def cleanup(self) -> None:
        self._watchdog.stop()
        self._flush_save()
        self.tray.hide()
        for overlay in self.overlays.values():
            overlay.close()


if __name__ == "__main__":
    set_app_user_model_id("VampLyt.ScreenDimmer")
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    icon_file = resource_path(ICON_NAME)
    if os.path.exists(icon_file):
        app.setWindowIcon(QIcon(icon_file))

    win = DimmerControlWindow()
    app.aboutToQuit.connect(win.cleanup)
    win.show()
    sys.exit(app.exec())