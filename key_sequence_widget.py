# -*- coding: utf-8 -*-
"""
Key Sequence Input Widget
A widget for capturing keyboard shortcuts with live preview, Esc cancel, and Enter confirm.
"""
from aqt.qt import (
    QEvent,
    QHBoxLayout,
    QKeySequence,
    QLineEdit,
    Qt,
    QWidget,
    pyqtSignal,
)

try:
    from .ui_theme import get_edn_palette
except ImportError:
    from ui_theme import get_edn_palette


class KeySequenceEdit(QWidget):
    """Custom widget for capturing keyboard shortcuts."""

    shortcutChanged = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.T = get_edn_palette()
        self._previous_shortcut = ""
        self._has_conflict = False
        self._focused = False
        self.setup_ui()

    def setup_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        self.display = QLineEdit()
        self.display.setReadOnly(True)
        self.display.setPlaceholderText("Cliquez et pressez vos touches...")
        self.display.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.display.installEventFilter(self)
        self._apply_style()
        layout.addWidget(self.display, 1)

    def _apply_style(self):
        T = self.T
        if self._has_conflict:
            border = f"2px solid {T['danger']}"
            pad = "3px 7px"
        elif self._focused:
            border = f"2px solid {T['accent']}"
            pad = "3px 7px"
        else:
            border = f"1px solid {T['border']}"
            pad = "4px 8px"

        self.display.setStyleSheet(f"""
            QLineEdit {{
                background: {T['bg_input']};
                color: {T['text_main']};
                border: {border};
                border-radius: 4px;
                padding: {pad};
                font-family: monospace;
                font-weight: 600;
            }}
        """)

    def set_conflict(self, conflict: bool) -> None:
        self._has_conflict = bool(conflict)
        self._apply_style()

    def shortcut(self) -> str:
        return self.display.text().strip()

    def set_shortcut(self, shortcut: str):
        """Set the displayed shortcut."""
        self.display.setText(shortcut or "")
        self._previous_shortcut = shortcut or ""

    def clear(self):
        """Clear the shortcut."""
        self.display.clear()
        self.shortcutChanged.emit("")

    def eventFilter(self, obj, event):
        if obj is self.display:
            etype = event.type()
            if etype == QEvent.Type.FocusIn:
                self._focused = True
                self._previous_shortcut = self.display.text()
                self._apply_style()
            elif etype == QEvent.Type.FocusOut:
                self._focused = False
                self._apply_style()
            elif etype == QEvent.Type.KeyPress:
                self._handle_key_press(event)
                return True
        return super().eventFilter(obj, event)

    def _handle_key_press(self, event):
        key = event.key()
        mods = event.modifiers()

        # Ignore standalone modifier keys
        if key in (
            Qt.Key.Key_Control,
            Qt.Key.Key_Shift,
            Qt.Key.Key_Alt,
            Qt.Key.Key_Meta,
            Qt.Key.Key_AltGr,
        ):
            event.accept()
            return

        # Escape cancels editing and restores the previous shortcut
        if key == Qt.Key.Key_Escape and not (
            mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier | Qt.KeyboardModifier.MetaModifier)
        ):
            self.display.setText(self._previous_shortcut)
            self.shortcutChanged.emit(self._previous_shortcut)
            self.display.clearFocus()
            event.accept()
            return

        # Return / Enter confirms editing and moves focus away
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not (
            mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier | Qt.KeyboardModifier.MetaModifier)
        ):
            self._previous_shortcut = self.display.text()
            self.display.clearFocus()
            event.accept()
            return

        modifiers = []
        if mods & Qt.KeyboardModifier.ControlModifier:
            modifiers.append("Ctrl")
        if mods & Qt.KeyboardModifier.ShiftModifier:
            modifiers.append("Shift")
        if mods & Qt.KeyboardModifier.AltModifier:
            modifiers.append("Alt")
        if mods & Qt.KeyboardModifier.MetaModifier:
            modifiers.append("Meta")

        key_text = QKeySequence(key).toString()
        if not key_text:
            event.accept()
            return

        shortcut = "+".join(modifiers + [key_text]) if modifiers else key_text
        self.display.setText(shortcut)
        self.shortcutChanged.emit(shortcut)
        event.accept()

    def keyPressEvent(self, event):
        self._handle_key_press(event)
