# -*- coding: utf-8 -*-
"""
Anki EDN FSRS Optimizer Reminder Module
Monitors FSRS configuration freshness, maintains the last optimization date,
and displays a startup reminder pop-up dialog with configurable intervals:
- Default reminder interval: 3 weeks.
- If 'optimal settings were detected last time': shortened reminder of 1 week.
- Strictly no emojis.
"""
from __future__ import annotations

import time
from datetime import datetime
from typing import Optional, List, Dict, Any, Tuple

from aqt import mw, gui_hooks
from aqt.qt import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QRadioButton, QButtonGroup, QTimer, QApplication, QPalette, Qt
)
from aqt.utils import tooltip, showInfo
try:
    from .logger import log
    from .shared_menu import get_config, save_config
    from .ui_theme import build_tooltip_qss, clamp_dialog_size, get_edn_palette, is_dark_mode as _ui_is_dark_mode
except (ImportError, ValueError):
    try:
        from Anki_EDN_Installer.logger import log
        from Anki_EDN_Installer.shared_menu import get_config, save_config
        from Anki_EDN_Installer.ui_theme import build_tooltip_qss, clamp_dialog_size, get_edn_palette, is_dark_mode as _ui_is_dark_mode
    except (ImportError, ValueError):
        from logger import log
        from shared_menu import get_config, save_config
        from ui_theme import build_tooltip_qss, clamp_dialog_size, get_edn_palette, is_dark_mode as _ui_is_dark_mode

DEFAULT_INTERVAL_WEEKS = 3
OPTIMAL_DETECTED_INTERVAL_DAYS = 7


def is_dark_mode() -> bool:
    return _ui_is_dark_mode()


def get_theme_palette() -> dict:
    p = get_edn_palette()
    return {
        "bg_dialog": p["bg_dialog"],
        "bg_card": p["bg_card"],
        "border": p["border"],
        "text_main": p["text_main"],
        "text_muted": p["text_muted"],
        "accent": p["accent"],
        "accent_link": p["accent_link"],
        "btn_default_bg": p["btn_sec_bg"],
        "btn_default_hover": p["btn_sec_hover"],
        "btn_primary_bg": p["accent"],
        "btn_primary_hover": p["accent_hover"],
        "btn_primary_text": p["accent_text"],
        "badge_bg": p["bg_subtle"],
        "tooltip_bg": p["tooltip_bg"],
        "tooltip_text": p["tooltip_text"],
        "tooltip_border": p["tooltip_border"],
    }


def get_last_fsrs_optimization_timestamp() -> Optional[float]:
    """Retrieve timestamp of last optimization from config or fallback to deck config modification time."""
    cfg = get_config()
    ts = cfg.get("fsrs_last_optimization_time")
    if ts and isinstance(ts, (int, float)) and ts > 0:
        return float(ts)

    # Fallback to inspecting deck configs in collection
    if mw and mw.col:
        try:
            mods = []
            for conf in mw.col.decks.all_config():
                # Check for FSRS parameters presence
                has_fsrs = bool(
                    conf.get("fsrsWeights") or conf.get("fsrsParams5") or conf.get("fsrsParams6")
                )
                if has_fsrs and "mod" in conf:
                    mods.append(float(conf["mod"]))
            if mods:
                return max(mods)
        except Exception as e:
            log(f"[fsrs] Erreur lecture config decks: {e}")
    return None


def format_timestamp(ts: Optional[float]) -> str:
    """Format timestamp into readable date string."""
    if not ts:
        return "Aucune date enregistrée"
    try:
        dt = datetime.fromtimestamp(ts)
        return dt.strftime("%d/%m/%Y à %H:%M")
    except Exception:
        return "Date invalide"


def get_effective_interval_days() -> Tuple[int, str]:
    """
    Compute effective interval in days and descriptive label based on
    whether the last run detected optimal settings.
    """
    cfg = get_config()
    last_was_optimal = bool(cfg.get("fsrs_last_was_optimal", False))

    if last_was_optimal:
        return OPTIMAL_DETECTED_INTERVAL_DAYS, "1 semaine (réglages optimaux détectés la dernière fois)"

    weeks = int(cfg.get("fsrs_reminder_interval_weeks", DEFAULT_INTERVAL_WEEKS))
    if weeks < 1:
        weeks = 1
    unit = "semaine" if weeks == 1 else "semaines"
    return weeks * 7, f"{weeks} {unit}"


def record_install_time(custom_time: Optional[float] = None) -> None:
    """Record initial installation timestamp if not already set."""
    cfg = get_config()
    if not cfg.get("fsrs_install_time"):
        cfg["fsrs_install_time"] = custom_time if custom_time is not None else time.time()
        save_config(cfg)


def record_optimization(was_optimal: bool = False, custom_time: Optional[float] = None) -> None:
    """Save latest optimization timestamp and optimal state."""
    cfg = get_config()
    now = custom_time if custom_time is not None else time.time()
    cfg["fsrs_last_optimization_time"] = now
    cfg["fsrs_last_was_optimal"] = bool(was_optimal)
    cfg["fsrs_snooze_until"] = 0  # Clear snooze
    save_config(cfg)
    log(f"[fsrs] Optimisation enregistree : ts={now}, was_optimal={was_optimal}")


class FSRSReminderDialog(QDialog):
    """
    Startup modal dialog prompting the user to optimize their FSRS scheduler parameters,
    showing last optimization date and providing direct action triggers.
    """

    def __init__(self, parent=None, stale_configs: Optional[List[str]] = None):
        super().__init__(parent)
        self.stale_configs = stale_configs or []
        self.t = get_theme_palette()
        self.setup_ui()

    def setup_ui(self):
        T = self.t
        self.setObjectName("fsrsReminderDialog")
        self.setWindowTitle("Rappel FSRS — Optimisation des paramètres")
        self.setMinimumWidth(520)
        clamp_dialog_size(self, 560, 440)
        tooltip_qss = build_tooltip_qss(T, "fsrsReminderDialog")

        self.setStyleSheet(f"""
            QDialog#fsrsReminderDialog {{
                background-color: {T['bg_dialog']};
                color: {T['text_main']};
                font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif;
                font-size: 13px;
            }}
            QDialog#fsrsReminderDialog QLabel {{
                color: {T['text_main']};
                background: transparent;
            }}
            QDialog#fsrsReminderDialog QFrame.card {{
                background-color: {T['bg_card']};
                border: 1px solid {T['border']};
                border-radius: 6px;
                padding: 12px;
            }}
            QDialog#fsrsReminderDialog QPushButton {{
                background-color: {T['btn_default_bg']};
                color: {T['text_main']};
                border: 1px solid {T['border']};
                border-radius: 5px;
                padding: 6px 14px;
                font-size: 12.5px;
                font-weight: 600;
            }}
            QDialog#fsrsReminderDialog QPushButton:hover {{
                background-color: {T['btn_default_hover']};
            }}
            QDialog#fsrsReminderDialog QPushButton[primary="true"] {{
                background-color: {T['btn_primary_bg']};
                color: {T['btn_primary_text']};
                border: none;
                font-weight: 700;
            }}
            QDialog#fsrsReminderDialog QPushButton[primary="true"]:hover {{
                background-color: {T['btn_primary_hover']};
            }}
            QDialog#fsrsReminderDialog QRadioButton {{
                color: {T['text_main']};
                font-size: 12.5px;
                padding: 3px 0;
            }}
            {tooltip_qss}
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(14)

        # Title
        title_label = QLabel("Optimisation des paramètres FSRS recommandée")
        title_label.setStyleSheet(f"font-size: 15px; font-weight: 700; color: {T['accent_link']};")
        layout.addWidget(title_label)

        # Description
        desc_label = QLabel(
            "Pour adapter l'algorithme à votre historique récent de révisions et "
            "optimiser la précision du calcul des intervalles, il est recommandé de recalculer "
            "périodiquement vos poids FSRS dans les options de paquet."
        )
        desc_label.setWordWrap(True)
        desc_label.setStyleSheet(f"color: {T['text_muted']};")
        layout.addWidget(desc_label)

        # Status Card
        card = QFrame()
        card.setProperty("class", "card")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(12, 10, 12, 10)
        card_layout.setSpacing(8)

        last_ts = get_last_fsrs_optimization_timestamp()
        last_date_str = format_timestamp(last_ts)

        elapsed_str = ""
        if last_ts:
            days_ago = max(0, int((time.time() - last_ts) / 86400))
            if days_ago == 0:
                elapsed_str = " (aujourd'hui)"
            elif days_ago == 1:
                elapsed_str = " (hier)"
            else:
                elapsed_str = f" (il y a {days_ago} jours)"

        _, interval_label = get_effective_interval_days()

        card_layout.addWidget(
            QLabel(f"<b>Dernière optimisation :</b> {last_date_str}{elapsed_str}")
        )
        card_layout.addWidget(
            QLabel(f"<b>Fréquence de rappel configurée :</b> {interval_label}")
        )

        cfg = get_config()
        weeks = max(1, int(cfg.get("fsrs_reminder_interval_weeks", DEFAULT_INTERVAL_WEEKS)))
        weeks_label = f"{weeks} semaine" if weeks == 1 else f"{weeks} semaines"
        self._standard_delay_label = weeks_label

        if self.stale_configs:
            stale_lbl = QLabel(
                f"<b>Préréglages à vérifier :</b> {', '.join(self.stale_configs[:4])}"
                + ("..." if len(self.stale_configs) > 4 else "")
            )
            stale_lbl.setWordWrap(True)
            card_layout.addWidget(stale_lbl)

        if cfg.get("fsrs_last_was_optimal", False):
            info_sub = QLabel(
                "Note : le dernier diagnostic indiquait que les paramètres étaient déjà optimaux. "
                "Le rappel est donc rapproché à 1 semaine."
            )
            info_sub.setWordWrap(True)
            info_sub.setStyleSheet(f"color: {T['text_muted']}; font-size: 11.5px; font-style: italic;")
            card_layout.addWidget(info_sub)

        layout.addWidget(card)

        # Outcome selection on marking
        mark_box = QFrame()
        mark_box.setProperty("class", "card")
        mark_layout = QVBoxLayout(mark_box)
        mark_layout.setContentsMargins(12, 10, 12, 10)
        mark_layout.setSpacing(6)

        mark_title = QLabel("Enregistrer le résultat après optimisation :")
        mark_title.setStyleSheet(f"font-weight: 600; color: {T['text_main']};")
        mark_layout.addWidget(mark_title)

        self.btn_group = QButtonGroup(self)
        self.radio_updated = QRadioButton(f"Paramètres mis à jour (nouveaux poids FSRS) — rappel dans {weeks_label}")
        self.radio_optimal = QRadioButton("Réglages déjà optimaux détectés — rappel dans 1 semaine")

        self.btn_group.addButton(self.radio_updated, 1)
        self.btn_group.addButton(self.radio_optimal, 2)

        if cfg.get("fsrs_last_was_optimal", False):
            self.radio_optimal.setChecked(True)
        else:
            self.radio_updated.setChecked(True)

        mark_layout.addWidget(self.radio_updated)
        mark_layout.addWidget(self.radio_optimal)

        mark_action_btn = QPushButton("Marquer comme optimisé aujourd'hui")
        mark_action_btn.clicked.connect(self.on_mark_optimized)
        mark_layout.addWidget(mark_action_btn)

        layout.addWidget(mark_box)

        # Buttons
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(10)

        open_options_btn = QPushButton("Ouvrir les options du paquet...")
        open_options_btn.setProperty("primary", True)
        open_options_btn.setDefault(True)
        open_options_btn.clicked.connect(self.on_open_deck_options)
        btn_layout.addWidget(open_options_btn)

        snooze_btn = QPushButton("Rappeler dans 3 jours")
        snooze_btn.clicked.connect(self.on_snooze)
        btn_layout.addWidget(snooze_btn)

        btn_layout.addStretch()

        close_btn = QPushButton("Fermer")
        close_btn.clicked.connect(self.reject)
        btn_layout.addWidget(close_btn)

        layout.addLayout(btn_layout)

    def on_open_deck_options(self):
        """Open Anki's Deck Options dialog for the Anki EDN deck (or current deck)."""
        try:
            if not (mw and mw.col):
                return
            import aqt.deckoptions as deckoptions

            cfg = get_config()
            target_name = str(cfg.get("deck_name", "Anki EDN"))
            did = mw.col.decks.id_for_name(target_name)
            if not did:
                did = mw.col.decks.selected()
            deck = mw.col.decks.get(did) if did else None
            if deck is None:
                deck = mw.col.decks.current()
            if deck is None:
                raise RuntimeError("Aucun paquet disponible.")

            if hasattr(deckoptions, "display_options_for_deck"):
                deckoptions.display_options_for_deck(deck)
            elif hasattr(deckoptions, "display_options_for_deck_id"):
                deckoptions.display_options_for_deck_id(deck["id"])
            else:
                deckoptions.DeckOptionsDialog(mw, deck)
        except Exception as e:
            log(f"[fsrs] Erreur ouverture options: {e}")
            tooltip(f"Impossible d'ouvrir les options du paquet : {e}", parent=self)

    def on_mark_optimized(self):
        was_optimal = self.radio_optimal.isChecked()
        record_optimization(was_optimal=was_optimal)
        delay_msg = "1 semaine" if was_optimal else getattr(self, "_standard_delay_label", "3 semaines")
        tooltip(f"Date d'optimisation actualisée. Prochain rappel dans {delay_msg}.", period=3000)
        self.accept()

    def on_snooze(self):
        cfg = get_config()
        cfg["fsrs_snooze_until"] = time.time() + (3 * 86400)
        save_config(cfg)
        tooltip("Rappel FSRS reporté de 3 jours.", period=2000)
        self.accept()


def check_fsrs_status() -> None:
    """
    Checks if FSRS weights need re-optimization according to configured interval.
    Displays a modal pop-up at startup when overdue.
    """
    if not mw or not mw.col:
        return

    cfg = get_config()
    # Check if FSRS module is enabled
    modules = cfg.get("modules", {})
    if not modules.get("fsrs_checker", True):
        return

    now = time.time()

    # Never notify during the first 3 weeks following installation
    min_install_seconds = DEFAULT_INTERVAL_WEEKS * 7 * 86400
    install_ts = cfg.get("fsrs_install_time")
    has_recorded_opt = bool(cfg.get("fsrs_last_optimization_time"))
    if not install_ts or not isinstance(install_ts, (int, float)) or install_ts <= 0:
        if not has_recorded_opt:
            cfg["fsrs_install_time"] = now
            save_config(cfg)
            return
    elif (now - float(install_ts)) < min_install_seconds:
        return

    # Check snooze
    snooze_until = float(cfg.get("fsrs_snooze_until", 0))
    if now < snooze_until:
        return

    last_ts = get_last_fsrs_optimization_timestamp()
    interval_days, interval_label = get_effective_interval_days()
    limit_seconds = interval_days * 86400

    if last_ts is None:
        # No recorded optimization date: check deck config mod times
        stale_configs = []
        try:
            for conf in mw.col.decks.all_config():
                mod = float(conf.get("mod", 0))
                if (now - mod) > limit_seconds:
                    stale_configs.append(conf.get("name", "Inconnu"))
        except Exception:
            pass
        if stale_configs:
            _show_reminder_popup(stale_configs)
        return

    # Check elapsed time since last recorded optimization
    if (now - last_ts) > limit_seconds:
        _show_reminder_popup([])


def _show_reminder_popup(stale_configs: List[str]) -> None:
    """Show the FSRS reminder pop-up dialog with a brief safety delay."""
    def launch():
        try:
            if (
                mw
                and getattr(mw, "col", None) is not None
                and not mw.progress.busy()
                and QApplication.activeModalWidget() is None
            ):
                dialog = FSRSReminderDialog(mw, stale_configs=stale_configs)
                dialog.exec()
        except Exception as e:
            log(f"[fsrs] Erreur affichage dialogue rappel: {e}")

    QTimer.singleShot(1500, launch)


def init_fsrs() -> None:
    """Initialize profile open hook for FSRS status check."""
    gui_hooks.profile_did_open.append(check_fsrs_status)
    log("[fsrs] Module de surveillance FSRS initialise.")
