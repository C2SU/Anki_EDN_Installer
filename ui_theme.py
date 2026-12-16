# -*- coding: utf-8 -*-
"""
Shared theme, palette, tooltip QSS, and input-guard widgets for Anki EDN Installer.
Ensures WCAG AA contrast in both light and dark modes and compliance with addons-anki.md.
"""
from typing import Optional

from aqt.qt import (
    QApplication,
    QComboBox,
    QDialog,
    QPalette,
    QSpinBox,
)


def is_dark_mode() -> bool:
    """Detect whether Anki is currently running in dark/night mode."""
    try:
        from aqt.theme import theme_manager
        if hasattr(theme_manager, "night_mode"):
            return bool(theme_manager.night_mode)
    except Exception:
        pass
    try:
        app = QApplication.instance()
        if app is not None:
            return app.palette().color(QPalette.ColorRole.Window).lightness() < 128
    except Exception:
        pass
    return False


_LIGHT_PALETTE = {
    "dark": False,
    "bg_dialog": "#f6f8fa",
    "bg_card": "#ffffff",
    "bg_subtle": "#f0f3f6",
    "bg_input": "#ffffff",
    "bg_hover": "#eaeef2",
    "border": "#d0d7de",
    "border_strong": "#afb8c1",
    "text_main": "#1f2328",
    "text_muted": "#59636e",
    "accent": "#0969da",
    "accent_hover": "#0550ae",
    "accent_text": "#ffffff",
    "accent_link": "#0969da",
    "accent_soft": "rgba(9, 105, 218, 0.10)",
    "success": "#1a7f37",
    "success_bg": "#dafbe1",
    "success_border": "#4ac26b",
    "warning": "#9a6700",
    "warning_bg": "#fff8c5",
    "warning_border": "#d4a72c",
    "danger": "#cf222e",
    "danger_hover": "#a40e26",
    "danger_bg": "#ffebe9",
    "btn_sec_bg": "#f6f8fa",
    "btn_sec_hover": "#eaeef2",
    "btn_sec_border": "#d0d7de",
    "tooltip_bg": "#ffffff",
    "tooltip_text": "#000000",
    "tooltip_border": "#cbd5e1",
}

_DARK_PALETTE = {
    "dark": True,
    "bg_dialog": "#1c1f24",
    "bg_card": "#242830",
    "bg_subtle": "#2c313c",
    "bg_input": "#1c1f24",
    "bg_hover": "#313744",
    "border": "#373e4a",
    "border_strong": "#4b5563",
    "text_main": "#e6edf3",
    "text_muted": "#9198a1",
    "accent": "#1f6feb",
    "accent_hover": "#388bfd",
    "accent_text": "#ffffff",
    "accent_link": "#58a6ff",
    "accent_soft": "rgba(56, 139, 253, 0.16)",
    "success": "#3fb950",
    "success_bg": "rgba(63, 185, 80, 0.15)",
    "success_border": "#3fb950",
    "warning": "#d29922",
    "warning_bg": "rgba(210, 153, 34, 0.15)",
    "warning_border": "#d29922",
    "danger": "#f85149",
    "danger_hover": "#da3633",
    "danger_bg": "rgba(248, 81, 73, 0.15)",
    "btn_sec_bg": "#2c313c",
    "btn_sec_hover": "#373e4a",
    "btn_sec_border": "#4b5563",
    "tooltip_bg": "#0f172a",
    "tooltip_text": "#f8fafc",
    "tooltip_border": "#334155",
}


def get_edn_palette(dark: Optional[bool] = None) -> dict:
    """Return a copy of the canonical EDN semantic color palette."""
    if dark is None:
        dark = is_dark_mode()
    return dict(_DARK_PALETTE if dark else _LIGHT_PALETTE)


def build_tooltip_qss(palette: Optional[dict] = None, dialog_id: Optional[str] = None) -> str:
    """Return the mandatory addons-anki.md tooltip protection CSS block."""
    t = palette if palette is not None else get_edn_palette()
    selectors = []
    if dialog_id:
        selectors.extend([
            f"QDialog#{dialog_id} QToolTip",
            f"QDialog#{dialog_id} QTipLabel",
            f"QDialog#{dialog_id} CustomLabel",
            f'QDialog#{dialog_id} QLabel[customTooltip="true"]',
        ])
    selectors.extend([
        "QToolTip",
        "CustomLabel",
        'QLabel[customTooltip="true"]',
    ])
    selector_block = ", ".join(selectors)
    return f"""
        {selector_block} {{
            background-color: {t["tooltip_bg"]};
            color: {t["tooltip_text"]};
            border: 1px solid {t["tooltip_border"]};
            border-radius: 6px;
            padding: 8px 12px;
            font-size: 12px;
        }}
    """


def hex_to_rgba(hex_color: str, alpha: float) -> str:
    """Convert '#RRGGBB' (or '#RGB') to Qt-safe 'rgba(r, g, b, alpha)'."""
    s = (hex_color or "").strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if len(s) >= 6:
        try:
            r = int(s[0:2], 16)
            g = int(s[2:4], 16)
            b = int(s[4:6], 16)
            a = max(0.0, min(1.0, float(alpha)))
            return f"rgba({r}, {g}, {b}, {a:.2f})"
        except ValueError:
            pass
    return f"rgba(9, 105, 218, {max(0.0, min(1.0, float(alpha))):.2f})"


def clamp_dialog_size(dialog: QDialog, pref_w: int, pref_h: int, margin: int = 60) -> None:
    """Resize dialog to preferred dimensions while fitting inside the current screen."""
    w, h = int(pref_w), int(pref_h)
    try:
        screen = dialog.screen() or QApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            w = min(w, max(420, avail.width() - margin))
            h = min(h, max(360, avail.height() - margin))
    except Exception:
        pass
    dialog.resize(w, h)


class NoWheelComboBox(QComboBox):
    """QComboBox that ignores mouse wheel events unless it already has focus."""

    def wheelEvent(self, event) -> None:
        if self.hasFocus():
            super().wheelEvent(event)
        else:
            event.ignore()


class NoWheelSpinBox(QSpinBox):
    """QSpinBox that ignores mouse wheel events unless it already has focus."""

    def wheelEvent(self, event) -> None:
        if self.hasFocus():
            super().wheelEvent(event)
        else:
            event.ignore()
