# -*- coding: utf-8 -*-
"""
Shortcuts Configuration Dialog for Anki EDN
"""
from collections import Counter

from aqt.qt import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)
from aqt import mw

try:
    from .shared_menu import get_registered_modules, get_shortcut, set_shortcut
    from .key_sequence_widget import KeySequenceEdit
    from .ui_theme import build_tooltip_qss, clamp_dialog_size, get_edn_palette
except ImportError:
    from shared_menu import get_registered_modules, get_shortcut, set_shortcut
    from key_sequence_widget import KeySequenceEdit
    from ui_theme import build_tooltip_qss, clamp_dialog_size, get_edn_palette


class ShortcutsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("ednShortcutsDialog")
        self.setWindowTitle("Configuration des Raccourcis — Anki EDN")
        self.setMinimumSize(620, 400)
        clamp_dialog_size(self, 740, 520)
        self.T = get_edn_palette()
        self.shortcut_inputs = {}
        self._initial_values = {}
        self.setup_ui()

    def setup_ui(self):
        T = self.T
        tooltip_qss = build_tooltip_qss(T, "ednShortcutsDialog")

        self.setStyleSheet(f"""
            QDialog#ednShortcutsDialog {{
                background-color: {T["bg_dialog"]};
                font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
            }}
            QDialog#ednShortcutsDialog QLabel {{
                border: none;
                background: transparent;
                color: {T["text_main"]};
            }}
            QDialog#ednShortcutsDialog QScrollBar:vertical {{
                background: transparent;
                width: 8px;
                margin: 0px;
            }}
            QDialog#ednShortcutsDialog QScrollBar::handle:vertical {{
                background: {T["border_strong"]};
                min-height: 20px;
                border-radius: 4px;
            }}
            QDialog#ednShortcutsDialog QScrollBar::handle:vertical:hover {{
                background: {T["text_muted"]};
            }}
            QDialog#ednShortcutsDialog QScrollBar::add-line:vertical,
            QDialog#ednShortcutsDialog QScrollBar::sub-line:vertical,
            QDialog#ednShortcutsDialog QScrollBar::add-page:vertical,
            QDialog#ednShortcutsDialog QScrollBar::sub-page:vertical {{
                height: 0px;
                background: none;
            }}
            {tooltip_qss}
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        header = QLabel("<span style='font-size: 16px; font-weight: bold;'>Raccourcis clavier</span>")
        layout.addWidget(header)

        desc = QLabel(
            "Cliquez dans un champ (ou utilisez Tab) puis pressez votre combinaison de touches. "
            "Appuyez sur Entrée pour valider ou Échap pour annuler la saisie."
        )
        desc.setWordWrap(True)
        desc.setStyleSheet(f"color: {T['text_muted']}; margin-bottom: 2px;")
        layout.addWidget(desc)

        self.validation_banner = QLabel()
        self.validation_banner.setWordWrap(True)
        self.validation_banner.setVisible(False)
        layout.addWidget(self.validation_banner)

        sep1 = QFrame()
        sep1.setFrameShape(QFrame.Shape.HLine)
        sep1.setStyleSheet(f"border: none; border-top: 1px solid {T['border']}; max-height: 1px;")
        layout.addWidget(sep1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")

        shortcuts_widget = QWidget()
        shortcuts_widget.setObjectName("scrollContent")
        shortcuts_widget.setStyleSheet("QWidget#scrollContent { background: transparent; }")
        shortcuts_layout = QVBoxLayout(shortcuts_widget)
        shortcuts_layout.setContentsMargins(0, 4, 4, 4)
        shortcuts_layout.setSpacing(8)

        modules = get_registered_modules()
        has_any = False

        for module_id, module_info in (modules or {}).items():
            actions = module_info.get("actions", [])
            for action_info in actions:
                shortcut = action_info.get("shortcut")
                if not shortcut:
                    continue
                has_any = True

                row = QFrame()
                row.setStyleSheet(f"""
                    QFrame {{
                        background-color: {T["bg_card"]};
                        border: 1px solid {T["border"]};
                        border-radius: 6px;
                    }}
                """)
                row_layout = QHBoxLayout(row)
                row_layout.setContentsMargins(12, 8, 12, 8)
                row_layout.setSpacing(10)

                label = QLabel(f"<b>{module_info['name']}</b> — {action_info['label']}")
                label.setWordWrap(True)
                row_layout.addWidget(label, 1)

                shortcut_input = KeySequenceEdit()
                action_key = action_info.get("shortcut_key") or f"{module_id}_{action_info['label']}"
                current = get_shortcut(action_key, shortcut)
                shortcut_input.set_shortcut(current)
                shortcut_input.setFixedWidth(210)
                shortcut_input.shortcutChanged.connect(lambda _s: self._validate_shortcuts())
                row_layout.addWidget(shortcut_input)

                self.shortcut_inputs[action_key] = {
                    "widget": shortcut_input,
                    "default": shortcut,
                }
                self._initial_values[action_key] = current

                reset_btn = QPushButton("↺ Défaut")
                reset_btn.setToolTip(f"Rétablir le raccourci par défaut ({shortcut})")
                reset_btn.setStyleSheet(f"""
                    QPushButton {{
                        background-color: {T["btn_sec_bg"]};
                        color: {T["text_main"]};
                        border: 1px solid {T["btn_sec_border"]};
                        border-radius: 4px;
                        padding: 4px 10px;
                        font-size: 11.5px;
                        font-weight: 600;
                    }}
                    QPushButton:hover {{
                        background-color: {T["btn_sec_hover"]};
                    }}
                """)
                reset_btn.clicked.connect(
                    lambda checked=False, ak=action_key: self.reset_shortcut(ak)
                )
                row_layout.addWidget(reset_btn)

                shortcuts_layout.addWidget(row)

        if not has_any:
            no_shortcuts = QLabel("Aucun module avec raccourci détecté.")
            no_shortcuts.setStyleSheet(f"color: {T['text_muted']}; font-style: italic; padding: 20px 0;")
            shortcuts_layout.addWidget(no_shortcuts)

        shortcuts_layout.addStretch()
        scroll.setWidget(shortcuts_widget)
        layout.addWidget(scroll, 1)

        sep2 = QFrame()
        sep2.setFrameShape(QFrame.Shape.HLine)
        sep2.setStyleSheet(f"border: none; border-top: 1px solid {T['border']}; max-height: 1px;")
        layout.addWidget(sep2)

        info = QLabel(
            "Les modifications nécessitent un redémarrage d'Anki pour prendre effet."
        )
        info.setWordWrap(True)
        info.setStyleSheet(f"color: {T['text_muted']}; font-size: 12px;")
        layout.addWidget(info)

        button_layout = QHBoxLayout()
        reset_all_btn = QPushButton("Tout réinitialiser")
        reset_all_btn.setToolTip("Rétablir tous les raccourcis à leurs valeurs par défaut.")
        reset_all_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {T["btn_sec_bg"]};
                color: {T["text_main"]};
                border: 1px solid {T["btn_sec_border"]};
                padding: 8px 14px;
                border-radius: 6px;
                font-weight: 600;
            }}
            QPushButton:hover {{
                background-color: {T["btn_sec_hover"]};
            }}
        """)
        reset_all_btn.clicked.connect(self.reset_all_shortcuts)
        button_layout.addWidget(reset_all_btn)
        button_layout.addStretch()

        cancel_btn = QPushButton("Annuler")
        cancel_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {T["btn_sec_bg"]};
                color: {T["text_main"]};
                border: 1px solid {T["btn_sec_border"]};
                padding: 8px 18px;
                border-radius: 6px;
                font-weight: 600;
            }}
            QPushButton:hover {{
                background-color: {T["btn_sec_hover"]};
            }}
        """)
        cancel_btn.clicked.connect(self.reject)
        button_layout.addWidget(cancel_btn)

        self.save_btn = QPushButton("Enregistrer")
        self.save_btn.setDefault(True)
        self.save_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {T["accent"]};
                color: {T["accent_text"]};
                padding: 8px 20px;
                border: none;
                border-radius: 6px;
                font-weight: 700;
            }}
            QPushButton:hover {{
                background-color: {T["accent_hover"]};
            }}
            QPushButton:disabled {{
                background-color: {T["bg_subtle"]};
                color: {T["text_muted"]};
                border: 1px solid {T["border"]};
            }}
        """)
        self.save_btn.clicked.connect(self.save_shortcuts)
        button_layout.addWidget(self.save_btn)

        layout.addLayout(button_layout)
        self._validate_shortcuts()

    def _validate_shortcuts(self) -> bool:
        """Detect duplicate shortcuts and unmodified single-key bindings."""
        T = self.T
        values = {
            ak: data["widget"].shortcut().lower()
            for ak, data in self.shortcut_inputs.items()
            if data["widget"].shortcut()
        }
        counts = Counter(values.values())
        duplicates = {sc for sc, c in counts.items() if c > 1}
        unmodified = [
            data["widget"].shortcut()
            for data in self.shortcut_inputs.values()
            if data["widget"].shortcut() and "+" not in data["widget"].shortcut()
        ]

        for ak, data in self.shortcut_inputs.items():
            sc = data["widget"].shortcut().lower()
            data["widget"].set_conflict(sc in duplicates)

        if duplicates:
            self.validation_banner.setText(
                "Conflit détecté : deux actions utilisent le même raccourci. "
                "Modifiez les champs encadrés en rouge avant d'enregistrer."
            )
            self.validation_banner.setStyleSheet(
                f"background: {T['danger_bg']}; color: {T['danger']}; "
                f"border: 1px solid {T['danger']}; border-radius: 6px; padding: 8px 10px; font-size: 12px;"
            )
            self.validation_banner.setVisible(True)
            self.save_btn.setEnabled(False)
            return False

        if unmodified:
            self.validation_banner.setText(
                f"Attention : le raccourci « {unmodified[0]} » n'utilise pas de modificateur (Ctrl/Alt/Shift) "
                "et risque d'entrer en conflit avec les touches natives d'Anki."
            )
            self.validation_banner.setStyleSheet(
                f"background: {T['warning_bg']}; color: {T['warning']}; "
                f"border: 1px solid {T['warning_border']}; border-radius: 6px; padding: 8px 10px; font-size: 12px;"
            )
            self.validation_banner.setVisible(True)
        else:
            self.validation_banner.setVisible(False)

        self.save_btn.setEnabled(True)
        return True

    def reset_shortcut(self, module_id):
        """Reset shortcut to default."""
        if module_id in self.shortcut_inputs:
            default = self.shortcut_inputs[module_id]["default"]
            self.shortcut_inputs[module_id]["widget"].set_shortcut(default)
            self._validate_shortcuts()

    def reset_all_shortcuts(self):
        """Reset all shortcuts to their default values."""
        for module_id, data in self.shortcut_inputs.items():
            data["widget"].set_shortcut(data["default"])
        self._validate_shortcuts()

    def save_shortcuts(self):
        """Save all modified shortcuts."""
        if not self._validate_shortcuts():
            return

        changed = False
        for module_id, data in self.shortcut_inputs.items():
            new_shortcut = data["widget"].shortcut()
            if new_shortcut and new_shortcut != self._initial_values.get(module_id):
                set_shortcut(module_id, new_shortcut)
                changed = True

        self.accept()

        if changed:
            from aqt.utils import showInfo
            showInfo(
                "Raccourcis sauvegardés !\n\n"
                "Veuillez redémarrer Anki pour que les changements prennent effet.",
                parent=self.parent(),
                title="Redémarrage requis",
            )
