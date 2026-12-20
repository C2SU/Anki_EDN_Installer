"""

EDN Settings Dialog

Centralized settings for all EDN modules, Recommended Addons, Card Styles, and Linked Cards

"""

import os
from aqt import mw
from aqt.qt import *

try:
    from .shared_menu import (
        get_registered_modules, is_module_enabled, set_module_enabled,
        get_config, save_config, get_multi_window_config, set_multi_window_config,
        is_protect_user_edits_enabled, set_protect_user_edits_enabled,
        protect_user_edits_now,
    )
    from .card_styles import (
        load_prefs, save_prefs, _push_prefs_to_webview,
        ANKI_FLAGS, FLAG_COLORS, DEFAULT_PREFS,
    )
    from .ui_theme import (
        is_dark_mode, get_edn_palette, build_tooltip_qss,
        hex_to_rgba, clamp_dialog_size, NoWheelComboBox, NoWheelSpinBox,
    )
except ImportError:
    from shared_menu import (
        get_registered_modules, is_module_enabled, set_module_enabled,
        get_config, save_config, get_multi_window_config, set_multi_window_config,
        is_protect_user_edits_enabled, set_protect_user_edits_enabled,
        protect_user_edits_now,
    )
    from card_styles import (
        load_prefs, save_prefs, _push_prefs_to_webview,
        ANKI_FLAGS, FLAG_COLORS, DEFAULT_PREFS,
    )
    from ui_theme import (
        is_dark_mode, get_edn_palette, build_tooltip_qss,
        hex_to_rgba, clamp_dialog_size, NoWheelComboBox, NoWheelSpinBox,
    )

try:
    from .fsrs import get_last_fsrs_optimization_timestamp, format_timestamp
    from .symbols_importer import import_edn_symbols
except ImportError:
    try:
        from fsrs import get_last_fsrs_optimization_timestamp, format_timestamp
        from symbols_importer import import_edn_symbols
    except ImportError:
        get_last_fsrs_optimization_timestamp = lambda: None
        format_timestamp = lambda ts: "Aucune date enregistrée"
        import_edn_symbols = lambda force=False: (True, "OK", 0)


# ── Addon catalog definition (Sans emojis) ──

RECOMMENDED_ADDONS_CATALOG = [

    # ── Essentiels ──

    {

        "id": "445658251",

        "alt_ids": ["Anki_EDN_Lier_les_cartes", "445658251"],

        "module_id": "linked_cards",

        "name": "Lier les cartes Anki EDN",

        "description": "Recherche rapide, liens bidirectionnels et prévisualisation des cartes.",

        "url": "https://ankiweb.net/shared/info/445658251",

        "is_core_edn": True,

    },

    {

        "id": "1674438508",

        "alt_ids": ["Anki_EDN_Stats", "1674438508", "1201122026"],

        "module_id": "edn_progress",

        "name": "EDN Stat",

        "description": "Statistiques d'avancement, maîtrise et difficulté des items EDN.",

        "url": "https://ankiweb.net/shared/info/1674438508",

        "is_core_edn": True,

    },


    {

        "id": "1957538407",

        "alt_ids": ["1957538407", "AnkiCollab"],

        "module_id": None,

        "name": "AnkiCollab",

        "description": "Synchronisation collaborative des decks partagés EDN.",

        "url": "https://ankiweb.net/shared/info/1957538407",

        "is_core_edn": True,

    },

    {

        "id": "1052724801",

        "alt_ids": ["1052724801", "BetterSearch"],

        "module_id": None,

        "name": "BetterSearch",

        "description": "Recherche enrichie et autocomplétion intelligente dans le navigateur.",

        "url": "https://ankiweb.net/shared/info/1052724801",

        "is_core_edn": True,

    },

    {

        "id": "2040501954",

        "alt_ids": ["2040501954", "Symbols As You Type"],

        "module_id": None,

        "name": "Symbols As You Type",

        "description": "Insertion rapide de symboles et abréviations médicales.",

        "url": "https://ankiweb.net/shared/info/2040501954",

        "is_core_edn": True,

    },

    # ── Recommandés ──

    {

        "id": "353547840",

        "alt_ids": ["353547840", "1762336370", "Customize Keyboard Shortcuts", "Customize Keyboard Shortcuts (Enhanced Edition)"],

        "module_id": None,

        "name": "Customize Keyboard Shortcuts",

        "description": "Personnalisation des raccourcis clavier et visualiseur interactif.",

        "url": "https://ankiweb.net/shared/info/353547840",

        "is_core_edn": False,

    },

    {

        "id": "759844606",

        "alt_ids": ["759844606", "FSRS Helper"],

        "module_id": None,

        "name": "FSRS Helper",

        "description": "Outils FSRS : avance, report et équilibrage de charge.",

        "url": "https://ankiweb.net/shared/info/759844606",

        "is_core_edn": False,

    },

    {

        "id": "161867424",

        "alt_ids": ["161867424", "Flux V3", "1771074083", "Review Heatmap"],

        "module_id": None,

        "name": "Flux V3 (Review Heatmap)",

        "description": "Visualisation de l'activité, heatmap de révision et prévisions.",

        "url": "https://ankiweb.net/shared/info/161867424",

        "is_core_edn": False,

    },

    {

        "id": "183246496",

        "alt_ids": ["183246496", "quick_image_search"],

        "module_id": None,

        "name": "Quick Image Search",

        "description": "Recherche et insertion rapide d'images dans vos cartes.",

        "url": "https://ankiweb.net/shared/info/183246496",

        "is_core_edn": False,

    },

    {

        "id": "1071808091",

        "alt_ids": ["1071808091", "Anki_EDN_Fatigue_Alert", "Alerte Fatigue EDN", "Alerte Fatigue & Speed Focus"],

        "module_id": None,

        "name": "Alerte Fatigue & Speed Focus",

        "description": "Détection de la fatigue en révision, rappels de pause et cadenceur Speed Focus.",

        "url": "https://ankiweb.net/shared/info/1071808091",

        "is_core_edn": False,

    },

    {

        "id": "132168060",

        "alt_ids": ["132168060", "anki_import_diff", "Anki_Import_Diff_Review"],

        "module_id": None,

        "name": "Diff Hunk — Revue des mises à jour",

        "description": "Inspecte mot à mot les mises à jour AnkiCollab et imports dans un bac à sable non destructif.",

        "url": "https://ankiweb.net/shared/info/132168060",

        "is_core_edn": False,

    },

    {

        "id": "1177622942",

        "alt_ids": ["1177622942", "Image_Editor_Enhanced", "789309990"],

        "module_id": None,

        "name": "Image Editor Enhanced",

        "description": "Recadrage et édition rapide de vos images directement dans l'éditeur Anki.",

        "url": "https://ankiweb.net/shared/info/1177622942",

        "is_core_edn": False,

    },

]



DEFAULT_LINKED_CARDS_CONFIG = {

    "assistant_panel_open": False,

    "description_intelligente": True,

    "suggestions_de_liens": True,

    "gui_mirror_cb_state": True,

    "gui_recto_only_cb_state": False,

    "gui_trigger": "nid:",

    "hidden_preview_sections": [

        "sourcesMegaContainer",

        "commentsMegaContainer",

        "tagsMegaContainer"

    ],

    "mirror_link_on_paste": True,

    "show_preview_nav_bar": True

}





def get_theme_colors() -> dict:
    """Retourne la palette de couleurs unifiée adaptée au thème sombre ou clair."""
    p = get_edn_palette()
    dark = p["dark"]
    return {
        **p,
        "bg_pane": p["bg_dialog"],
        "bg_card_hover": p["bg_hover"],
        "border_pane": p["border"],
        "border_card": p["border"],
        "border_card_hover": p["border_strong"],
        "border_input": p["border"],
        "border_input_hover": p["accent"],
        "text_dim": p["text_muted"],
        "text_sub": p["text_main"],
        "btn_default_bg": p["btn_sec_bg"],
        "btn_default_hover": p["btn_sec_hover"],
        "btn_default_text": p["text_main"],
        "btn_default_border": p["btn_sec_border"],
        "btn_reset_bg": p["danger_bg"],
        "btn_reset_hover": "#3f171d" if dark else "#fee2e2",
        "btn_reset_text": p["danger"],
        "btn_reset_border": "#7f1d1d" if dark else "#fca5a5",
        "badge_active_bg": p["success_bg"],
        "badge_active_text": p["success"],
        "badge_active_border": p["success_border"],
        "badge_disabled_bg": p["warning_bg"],
        "badge_disabled_text": p["warning"],
        "badge_disabled_border": p["warning_border"],
        "badge_not_installed_bg": p["accent_soft"],
        "badge_not_installed_text": p["accent_link"],
        "badge_not_installed_border": p["accent"],
        "notice_bg": p["success_bg"],
        "notice_text": p["success"] if dark else "#166534",
        "notice_border": p["success_border"],
        "sep_color": p["border"],
        "scrollbar_thumb": p["border_strong"],
        "scrollbar_thumb_hover": p["text_muted"],
    }


def make_selectable_label(text: str) -> QLabel:
    """Crée un QLabel sans bordure parasite avec retour à la ligne et liens cliquables."""
    lbl = QLabel(text)
    lbl.setTextInteractionFlags(
        Qt.TextInteractionFlag.TextSelectableByMouse
        | Qt.TextInteractionFlag.LinksAccessibleByMouse
    )
    lbl.setWordWrap(True)
    lbl.setOpenExternalLinks(True)
    lbl.setStyleSheet("border: none; background: transparent;")
    return lbl





def is_dark_color(hex_color: str) -> bool:

    """Détermine si une couleur hexadécimale est sombre (pour ajuster la couleur du texte)."""

    try:

        c = QColor(hex_color)

        lum = 0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()

        return lum < 140

    except Exception:

        return True





def create_color_icon(hex_color: str, size: int = 14) -> QIcon:

    """Crée une icône carrée/arrondie avec la couleur spécifiée."""

    pixmap = QPixmap(size, size)

    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)

    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    painter.setBrush(QBrush(QColor(hex_color)))

    painter.setPen(QPen(QColor("#475569" if not is_dark_color(hex_color) else "#334155"), 1))

    painter.drawRoundedRect(1, 1, size - 2, size - 2, 3, 3)

    painter.end()

    return QIcon(pixmap)











class EDNSettingsDialog(QDialog):

    def __init__(self, parent=None, initial_tab=0):

        super().__init__(parent)

        self.setWindowTitle("Paramètres Anki EDN")

        self.setMinimumSize(680, 520)
        clamp_dialog_size(self, 860, 680)

        self.T = get_theme_colors()

        self.prefs = load_prefs()

        self.rank_color_a = self.prefs.get("rank_color_a", DEFAULT_PREFS["rank_color_a"])

        self.rank_color_b = self.prefs.get("rank_color_b", DEFAULT_PREFS["rank_color_b"])

        self.rank_color_c = self.prefs.get("rank_color_c", DEFAULT_PREFS["rank_color_c"])

        self.addon_rows = []

        self.restart_needed = False

        self.module_checkboxes = {}

        self.preview_section_cbs = {}

        self.linked_cards_cfg = self._load_linked_cards_config()

        try:

            self.multi_window_cfg = get_multi_window_config()

        except Exception:

            self.multi_window_cfg = {"browser": True, "add_cards": True, "edit_current": False}

        self.setup_ui(initial_tab)



    def _load_linked_cards_config(self) -> dict:

        cfg = dict(DEFAULT_LINKED_CARDS_CONFIG)

        mgr = getattr(mw, "addonManager", None) if mw else None

        if mgr:

            for aid in ["Anki_EDN_Lier_les_cartes", "445658251"]:

                loaded = mgr.getConfig(aid)

                if loaded is not None:

                    cfg.update(loaded)

                    break

        return cfg



    def _save_linked_cards_config(self, updates: dict):

        mgr = getattr(mw, "addonManager", None) if mw else None

        if mgr:

            for aid in ["Anki_EDN_Lier_les_cartes", "445658251"]:

                cfg = mgr.getConfig(aid)

                if cfg is not None:

                    cfg.update(updates)

                    mgr.writeConfig(aid, cfg)

        import sys
        for mod_name in ("Anki_EDN_Lier_les_cartes.linked_cards", "445658251.linked_cards"):
            mod = sys.modules.get(mod_name)
            if mod and hasattr(mod, "invalidate_card_script_cache"):
                try:
                    mod.invalidate_card_script_cache()
                except Exception:
                    pass
        if "show_preview_nav_bar" in updates:
            try:
                if mw and getattr(mw, "reviewer", None) and getattr(mw.reviewer, "web", None):
                    val_js = "true" if updates["show_preview_nav_bar"] else "false"
                    mw.reviewer.web.eval(f"window._ednShowPreviewNavBarCfg = {val_js};")
            except Exception:
                pass



    def setup_ui(self, initial_tab=0):
        T = self.T
        self.setObjectName("ednSettingsDialog")
        tooltip_qss = build_tooltip_qss(T, "ednSettingsDialog")

        self.setStyleSheet(f"""
            QDialog#ednSettingsDialog {{
                background-color: {T["bg_dialog"]};
                font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
            }}
            QDialog#ednSettingsDialog QLabel {{
                border: none;
                background: transparent;
                color: {T["text_main"]};
            }}
            QDialog#ednSettingsDialog QCheckBox {{
                spacing: 8px;
                color: {T["text_main"]};
                font-size: 13px;
                border: none;
                background: transparent;
            }}
            QDialog#ednSettingsDialog QCheckBox:disabled {{
                color: {T["text_muted"]};
            }}
            QDialog#ednSettingsDialog QCheckBox:focus {{
                outline: 1px dotted {T["accent"]};
            }}
            QDialog#ednSettingsDialog QPushButton:focus {{
                outline: 2px solid {T["accent"]};
                outline-offset: 1px;
            }}
            QDialog#ednSettingsDialog QPushButton:disabled {{
                opacity: 0.55;
                color: {T["text_muted"]};
            }}
            QDialog#ednSettingsDialog QFrame#ednSidebarPanel {{
                background-color: {T["bg_subtle"]};
                border: 1px solid {T["border"]};
                border-radius: 8px;
            }}
            QDialog#ednSettingsDialog QListWidget#ednSidebar {{
                background: transparent;
                border: none;
                outline: none;
                padding: 4px;
            }}
            QDialog#ednSettingsDialog QListWidget#ednSidebar::item {{
                padding: 0px 12px;
                margin: 0px;
                border-radius: 6px;
                color: {T["text_main"]};
                font-size: 13px;
                font-weight: 500;
            }}
            QDialog#ednSettingsDialog QListWidget#ednSidebar::item:hover:!selected {{
                background-color: {T["bg_hover"]};
            }}
            QDialog#ednSettingsDialog QListWidget#ednSidebar::item:selected {{
                background-color: {T["accent_soft"]};
                color: {T["accent_link"]};
                font-weight: 700;
            }}
            QDialog#ednSettingsDialog QFrame#ednSidebarSep {{
                border: none;
                border-top: 1px solid {T["border"]};
                max-height: 1px;
                margin: 2px 4px;
            }}
            QDialog#ednSettingsDialog QPushButton#ednSidebarShortcutsBtn {{
                text-align: left;
                padding: 7px 12px;
                border-radius: 6px;
                border: none;
                background: transparent;
                color: {T["text_main"]};
                font-size: 12.5px;
                font-weight: 600;
            }}
            QDialog#ednSettingsDialog QPushButton#ednSidebarShortcutsBtn:hover {{
                background-color: {T["bg_hover"]};
            }}
            QDialog#ednSettingsDialog QWidget#ednSidebarFooter QPushButton {{
                text-align: left;
                padding: 5px 12px;
                border-radius: 6px;
                border: none;
                background: transparent;
                color: {T["text_muted"]};
                font-size: 12px;
                font-weight: 500;
            }}
            QDialog#ednSettingsDialog QWidget#ednSidebarFooter QPushButton:hover {{
                background-color: {T["bg_hover"]};
                color: {T["text_main"]};
            }}
            QDialog#ednSettingsDialog QComboBox {{
                border: 1px solid {T["border_input"]};
                border-radius: 5px;
                padding: 4px 10px;
                background: {T["bg_input"]};
                color: {T["text_main"]};
                min-height: 24px;
            }}
            QDialog#ednSettingsDialog QComboBox:hover,
            QDialog#ednSettingsDialog QComboBox:focus {{
                border-color: {T["border_input_hover"]};
            }}
            QDialog#ednSettingsDialog QComboBox:disabled {{
                background: {T["bg_subtle"]};
                color: {T["text_muted"]};
            }}
            QDialog#ednSettingsDialog QComboBox QAbstractItemView {{
                background-color: {T["bg_card"]};
                color: {T["text_main"]};
                selection-background-color: {T["accent"]};
                selection-color: {T["accent_text"]};
                border: 1px solid {T["border_pane"]};
            }}
            QDialog#ednSettingsDialog QSpinBox {{
                border: 1px solid {T["border_input"]};
                border-radius: 5px;
                padding: 3px 8px;
                background: {T["bg_input"]};
                color: {T["text_main"]};
                min-height: 24px;
                font-weight: 600;
            }}
            QDialog#ednSettingsDialog QSpinBox:hover,
            QDialog#ednSettingsDialog QSpinBox:focus {{
                border-color: {T["border_input_hover"]};
            }}
            QDialog#ednSettingsDialog QSpinBox:disabled {{
                background: {T["bg_subtle"]};
                color: {T["text_muted"]};
            }}
            QDialog#ednSettingsDialog QLineEdit {{
                background: {T["bg_input"]};
                color: {T["text_main"]};
                border: 1px solid {T["border_input"]};
                border-radius: 4px;
                padding: 4px 8px;
            }}
            QDialog#ednSettingsDialog QLineEdit:hover,
            QDialog#ednSettingsDialog QLineEdit:focus {{
                border-color: {T["border_input_hover"]};
            }}
            QDialog#ednSettingsDialog QScrollBar:vertical {{
                background: transparent;
                width: 8px;
                margin: 0px;
            }}
            QDialog#ednSettingsDialog QScrollBar::handle:vertical {{
                background: {T["scrollbar_thumb"]};
                min-height: 20px;
                border-radius: 4px;
            }}
            QDialog#ednSettingsDialog QScrollBar::handle:vertical:hover {{
                background: {T["scrollbar_thumb_hover"]};
            }}
            QDialog#ednSettingsDialog QScrollBar::add-line:vertical,
            QDialog#ednSettingsDialog QScrollBar::sub-line:vertical,
            QDialog#ednSettingsDialog QScrollBar::add-page:vertical,
            QDialog#ednSettingsDialog QScrollBar::sub-page:vertical {{
                height: 0px;
                background: none;
            }}
            {tooltip_qss}
        """)

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(14, 14, 14, 12)
        main_layout.setSpacing(12)

        # ── Corps principal : Barre latérale 4 sections + Pile de vues ──
        body_layout = QHBoxLayout()
        body_layout.setSpacing(14)

        sidebar_panel = QFrame()
        sidebar_panel.setObjectName("ednSidebarPanel")
        sidebar_panel.setFixedWidth(210)
        sidebar_layout = QVBoxLayout(sidebar_panel)
        sidebar_layout.setContentsMargins(10, 12, 10, 10)
        sidebar_layout.setSpacing(10)

        brand_row = QHBoxLayout()
        brand_row.setContentsMargins(6, 2, 6, 4)
        brand_row.setSpacing(8)
        logo_path = os.path.join(os.path.dirname(__file__), "logo.png")
        if os.path.exists(logo_path):
            logo_label = QLabel()
            pixmap = QPixmap(logo_path)
            if not pixmap.isNull():
                dpr = self.devicePixelRatioF() if hasattr(self, "devicePixelRatioF") else 1.0
                if dpr <= 0:
                    dpr = 1.0
                target_size = 26
                scaled_pixmap = pixmap.scaled(
                    int(target_size * dpr),
                    int(target_size * dpr),
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                scaled_pixmap.setDevicePixelRatio(dpr)
                logo_label.setPixmap(scaled_pixmap)
                logo_label.setFixedSize(target_size, target_size)
                logo_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
                brand_row.addWidget(logo_label)
        brand_title = QLabel("Paramètres EDN")
        brand_title.setStyleSheet(f"font-size: 14px; font-weight: 700; color: {T['text_main']};")
        brand_row.addWidget(brand_title)
        brand_row.addStretch()
        sidebar_layout.addLayout(brand_row)

        self.sidebar_list = QListWidget()
        self.sidebar_list.setObjectName("ednSidebar")
        self.sidebar_list.setSpacing(4)
        self.sidebar_list.setUniformItemSizes(True)

        self.section_stack = QStackedWidget()

        def _add_nav_item(label: str) -> QListWidgetItem:
            nav_item = QListWidgetItem(label)
            nav_item.setSizeHint(QSize(0, 38))
            self.sidebar_list.addItem(nav_item)
            return nav_item

        # Section 0 : Add-ons
        addons_page = self._build_addons_tab()
        self.section_stack.addWidget(addons_page)
        _add_nav_item("Add-ons")

        # Section 1 : Outils & Maintenance
        tools_page = self._build_tools_tab()
        self.section_stack.addWidget(tools_page)
        _add_nav_item("Outils & Maintenance")

        # Section 2 : Réglages Cartes
        cards_page = self._build_cards_tab()
        self.section_stack.addWidget(cards_page)
        _add_nav_item("Réglages Cartes")

        # Section 3 : Lier les cartes (conditionnel)
        self.linked_cards_tab = self._build_linked_cards_tab()
        self.section_stack.addWidget(self.linked_cards_tab)
        self._linked_cards_nav_item = _add_nav_item("Lier les cartes")
        self._update_linked_cards_tab_visibility()

        self.sidebar_list.currentRowChanged.connect(self.section_stack.setCurrentIndex)
        target_idx = initial_tab if 0 <= initial_tab < self.sidebar_list.count() else 0
        if target_idx == 3 and self._linked_cards_nav_item.isHidden():
            target_idx = 0
        self.sidebar_list.setCurrentRow(target_idx)

        sidebar_layout.addWidget(self.sidebar_list, 1)

        sidebar_sep1 = QFrame()
        sidebar_sep1.setObjectName("ednSidebarSep")
        sidebar_sep1.setFrameShape(QFrame.Shape.HLine)
        sidebar_layout.addWidget(sidebar_sep1)

        self.sidebar_shortcuts_btn = QPushButton("Raccourcis clavier...")
        self.sidebar_shortcuts_btn.setObjectName("ednSidebarShortcutsBtn")
        self.sidebar_shortcuts_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.sidebar_shortcuts_btn.setToolTip("Personnaliser les raccourcis clavier des outils Anki EDN.")
        self.sidebar_shortcuts_btn.clicked.connect(self.open_shortcuts_dialog)
        sidebar_layout.addWidget(self.sidebar_shortcuts_btn)

        sidebar_sep2 = QFrame()
        sidebar_sep2.setObjectName("ednSidebarSep")
        sidebar_sep2.setFrameShape(QFrame.Shape.HLine)
        sidebar_layout.addWidget(sidebar_sep2)

        sidebar_footer = QWidget()
        sidebar_footer.setObjectName("ednSidebarFooter")
        sidebar_footer_layout = QVBoxLayout(sidebar_footer)
        sidebar_footer_layout.setContentsMargins(0, 0, 0, 0)
        sidebar_footer_layout.setSpacing(2)

        def _make_sidebar_link(label: str, obj_name: str, tip: str, url: str) -> QPushButton:
            btn = QPushButton(label)
            btn.setObjectName(obj_name)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setToolTip(tip)
            btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(url)))
            sidebar_footer_layout.addWidget(btn)
            return btn

        self.sidebar_discord_btn = _make_sidebar_link(
            "Discord ↗",
            "ednSidebarDiscordBtn",
            "Rejoindre le serveur Discord communautaire Anki EDN.",
            "https://discord.gg/2A7zHAEBYt",
        )
        self.sidebar_website_btn = _make_sidebar_link(
            "Tutoriel / Site ↗",
            "ednSidebarWebsiteBtn",
            "Ouvrir le guide officiel Anki EDN dans votre navigateur.",
            "https://c2su.github.io/Anki_EDN/Anki_EDN.html",
        )
        self.sidebar_github_btn = _make_sidebar_link(
            "GitHub ↗",
            "ednSidebarGithubBtn",
            "Consulter le dépôt GitHub C2SU / Anki EDN.",
            "https://github.com/C2SU",
        )

        sidebar_layout.addWidget(sidebar_footer)
        body_layout.addWidget(sidebar_panel)
        body_layout.addWidget(self.section_stack, 1)
        main_layout.addLayout(body_layout, 1)

        self.filtered_decks_tab = None

        # ── Pied de page unifié ──
        button_layout = QHBoxLayout()
        button_layout.setSpacing(10)

        reset_defaults_btn = QPushButton("Rétablir par défaut")
        reset_defaults_btn.setToolTip("Réinitialise toutes les options visuelles et paramètres EDN aux valeurs d'origine.")
        reset_defaults_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {T["btn_reset_bg"]};
                color: {T["btn_reset_text"]};
                border: 1px solid {T["btn_reset_border"]};
                padding: 8px 16px;
                border-radius: 6px;
                font-weight: 600;
                font-size: 12px;
            }}
            QPushButton:hover {{
                background-color: {T["btn_reset_hover"]};
                border-color: {T["btn_reset_text"]};
            }}
        """)
        reset_defaults_btn.clicked.connect(self.reset_to_defaults)
        button_layout.addWidget(reset_defaults_btn)
        button_layout.addStretch()

        cancel_btn = QPushButton("Annuler")
        cancel_btn.setToolTip("Ferme la fenêtre sans enregistrer les modifications en attente.")
        cancel_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {T["btn_default_bg"]};
                color: {T["btn_default_text"]};
                border: 1px solid {T["btn_default_border"]};
                padding: 8px 18px;
                border-radius: 6px;
                font-weight: 600;
            }}
            QPushButton:hover {{
                background-color: {T["btn_default_hover"]};
                color: {T["text_main"]};
            }}
        """)
        cancel_btn.clicked.connect(self.reject)
        button_layout.addWidget(cancel_btn)

        save_btn = QPushButton("Enregistrer")
        save_btn.setDefault(True)
        save_btn.setToolTip("Enregistre et applique immédiatement toutes vos préférences Anki EDN.")
        save_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {T["accent"]};
                color: {T["accent_text"]};
                padding: 8px 22px;
                border: none;
                border-radius: 6px;
                font-weight: 700;
            }}
            QPushButton:hover {{
                background-color: {T["accent_hover"]};
            }}
        """)
        save_btn.clicked.connect(self.save_and_apply)
        button_layout.addWidget(save_btn)

        main_layout.addLayout(button_layout)



    # ─────────────────────────────────────────────

    #  Tab 1 : Addons & Outils (Essentiels vs Recommandés)

    # ─────────────────────────────────────────────



    def _get_addon_status(self, item: dict):

        mgr = getattr(mw, "addonManager", None) if mw else None

        installed_addons = set(mgr.allAddons()) if (mgr and hasattr(mgr, "allAddons")) else set()



        for aid in item.get("alt_ids", []):

            if aid in installed_addons:

                is_enabled = mgr.isEnabled(aid) if (mgr and hasattr(mgr, "isEnabled")) else True

                mod_id = item.get("module_id")

                if mod_id and not is_module_enabled(mod_id):

                    is_enabled = False

                return ("installed_active" if is_enabled else "installed_disabled", aid)



        mod_id = item.get("module_id")

        if mod_id and mod_id in get_registered_modules():

            is_enabled = is_module_enabled(mod_id)

            return ("installed_active" if is_enabled else "installed_disabled", mod_id)



        return ("not_installed", item.get("id"))



    def _create_addon_card(self, item: dict) -> QFrame:

        T = self.T

        status, matched_id = self._get_addon_status(item)



        card_frame = QFrame()

        card_frame.setStyleSheet(f"""

            QFrame {{

                background-color: {T["bg_card"]};

                border: 1px solid {T["border_card"]};

                border-radius: 6px;

            }}

            QFrame:hover {{

                background-color: {T["bg_card_hover"]};

                border-color: {T["border_card_hover"]};

            }}

        """)

        card_layout = QHBoxLayout(card_frame)

        card_layout.setContentsMargins(12, 6, 12, 6)

        card_layout.setSpacing(10)



        # Checkbox

        cb = QCheckBox()

        if status == "installed_active":

            cb.setChecked(True)

        elif status == "installed_disabled":

            cb.setChecked(False)

        else:

            cb.setChecked(False)



        card_layout.addWidget(cb)



        # Details (nom + lien AnkiWeb + description visible)
        details_col = QVBoxLayout()
        details_col.setContentsMargins(0, 0, 0, 0)
        details_col.setSpacing(2)

        name_html = f"<a href='{item['url']}' style='color: {T['accent_link']}; text-decoration: none; font-weight: 600; font-size: 13px;'>{item['name']}</a>"
        name_lbl = make_selectable_label(name_html)
        details_col.addWidget(name_lbl)

        desc_lbl = QLabel(item.get("description", ""))
        desc_lbl.setWordWrap(True)
        desc_lbl.setStyleSheet(f"font-size: 11.5px; color: {T['text_muted']};")
        details_col.addWidget(desc_lbl)

        card_layout.addLayout(details_col, 1)

        # Badge de statut : affiché uniquement pour les états nécessitant une action
        if status == "installed_active":
            badge_text = "Actif"
            badge_style = f"background: {T['badge_active_bg']}; color: {T['badge_active_text']}; border: 1px solid {T['badge_active_border']};"
        elif status == "installed_disabled":
            badge_text = "Désactivé"
            badge_style = f"background: {T['badge_disabled_bg']}; color: {T['badge_disabled_text']}; border: 1px solid {T['badge_disabled_border']};"
        else:
            badge_text = "Non installé"
            badge_style = f"background: {T['badge_not_installed_bg']}; color: {T['badge_not_installed_text']}; border: 1px solid {T['badge_not_installed_border']};"

        badge = QLabel(f"<span style='padding: 2px 7px; border-radius: 4px; font-size: 10.5px; font-weight: bold; {badge_style}'>{badge_text}</span>")
        badge.setStyleSheet("border: none; background: transparent;")
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setVisible(status != "installed_active")
        card_layout.addWidget(badge)

        if item.get("id") == "2040501954":
            import_btn = QPushButton("Importer symboles")
            import_btn.setEnabled(status != "not_installed")
            import_btn.setToolTip(
                "Importe les symboles et abréviations médicales EDN dans Symbols As You Type."
                if status != "not_installed"
                else "Installez d'abord Symbols As You Type pour importer les symboles EDN."
            )
            import_btn.setStyleSheet(f"""
                QPushButton {{
                    font-size: 11px;
                    padding: 3px 8px;
                    border: 1px solid {T['border_card']};
                    border-radius: 4px;
                    background-color: {T['btn_default_bg']};
                    color: {T['text_main']};
                }}
                QPushButton:hover {{
                    background-color: {T['btn_default_hover']};
                }}
            """)
            def _quick_import():
                ok, msg, cnt = import_edn_symbols(force=True)
                from aqt.utils import tooltip, showInfo
                if ok:
                    tooltip(msg, period=3000, parent=self)
                else:
                    showInfo(msg, parent=self)
            import_btn.clicked.connect(_quick_import)
            card_layout.addWidget(import_btn)



        row_data = {

            "item": item,

            "checkbox": cb,

            "status": status,

            "matched_id": matched_id

        }

        self.addon_rows.append(row_data)



        if item.get("module_id"):

            self.module_checkboxes[item["module_id"]] = cb

            if item["module_id"] == "linked_cards":

                cb.stateChanged.connect(lambda s: self._update_linked_cards_tab_visibility())



        if status == "not_installed":

            cb.setToolTip(f"Cliquer pour télécharger et installer {item['name']} depuis AnkiWeb")

            cb.clicked.connect(lambda checked: self._on_addon_cb_clicked(checked, item, cb, badge, row_data, card_frame))

            card_frame.setCursor(Qt.CursorShape.PointingHandCursor)

            card_frame.setToolTip(

                f"{item['name']}\n{item['description']}\nURL : {item['url']}\n\n"

                "Statut : Non installé (cliquez pour télécharger et installer depuis AnkiWeb)"

            )

            def _card_mouse_press(event):
                try:
                    pos = event.pos() if hasattr(event, "pos") else None
                    child = card_frame.childAt(pos) if pos is not None else None
                except Exception:
                    child = None

                # Ne pas déclencher le téléchargement lors d'un clic sur le lien AnkiWeb ou un bouton
                if child is not name_lbl and child != cb and not (
                    child and (child.inherits("QCheckBox") or child.inherits("QPushButton"))
                ):
                    if row_data.get("status") == "not_installed" and not cb.isChecked():
                        cb.setChecked(True)
                        self._on_addon_cb_clicked(True, item, cb, badge, row_data, card_frame)

                try:
                    QFrame.mousePressEvent(card_frame, event)
                except TypeError:
                    pass

            card_frame.mousePressEvent = _card_mouse_press

        else:

            card_frame.setToolTip(f"{item['name']}\n{item['description']}\nURL : {item['url']}")

            cb.setToolTip(f"Activer / Désactiver {item['name']}")



        return card_frame



    def _on_addon_cb_clicked(self, checked: bool, item: dict, cb: QCheckBox, badge: QLabel, row_data: dict, card_frame: QFrame = None):

        """Déclenché lors du clic sur la case d'un add-on non installé pour lancer son téléchargement."""

        if row_data.get("status") != "not_installed":

            return



        if not checked:

            return



        self._download_and_install_addon(item, cb, badge, row_data, card_frame)



    def _download_and_install_addon(self, item: dict, cb: QCheckBox, badge: QLabel, row_data: dict, card_frame: QFrame = None):

        """Télécharge et installe un add-on depuis AnkiWeb via download_addons."""

        if not mw or not hasattr(mw, "addonManager") or not mw.addonManager:

            from aqt.utils import showInfo

            showInfo("Gestionnaire d'add-ons Anki indisponible.", parent=self)

            cb.setChecked(False)

            return



        # Résolution de l'identifiant numérique AnkiWeb

        aid_raw = item.get("id")

        aid_int = None

        if aid_raw and str(aid_raw).isdigit():

            aid_int = int(aid_raw)

        else:

            for alt in item.get("alt_ids", []):

                if alt and str(alt).isdigit():

                    aid_int = int(alt)

                    break



        if not aid_int:

            from aqt.utils import showInfo

            showInfo(f"Code de téléchargement AnkiWeb introuvable pour {item['name']}.", parent=self)

            cb.setChecked(False)

            return



        try:

            from aqt.addons import download_addons, InstallOk

        except ImportError:

            from aqt.utils import showInfo

            showInfo("Module de téléchargement d'add-ons indisponible dans cette version d'Anki.", parent=self)

            cb.setChecked(False)

            return



        # Verrouiller temporairement pour éviter les doubles clics et afficher l'état en cours
        cb.setEnabled(False)
        T = self.T
        badge_dl_style = f"background: {T['badge_not_installed_bg']}; color: {T['badge_not_installed_text']}; border: 1px solid {T['badge_not_installed_border']};"
        badge.setText(f"<span style='padding: 2px 7px; border-radius: 4px; font-size: 10.5px; font-weight: bold; {badge_dl_style}'>Téléchargement...</span>")
        badge.setVisible(True)
        if card_frame:
            card_frame.setEnabled(False)

        def _on_download_done(log):
            cb.setEnabled(True)
            if card_frame:
                card_frame.setEnabled(True)

            has_success = False
            for entry in log:
                res = entry[1] if isinstance(entry, (tuple, list)) and len(entry) > 1 else entry
                if (InstallOk and isinstance(res, InstallOk)) or type(res).__name__ == "InstallOk":
                    has_success = True
                    break
                elif not isinstance(res, Exception) and getattr(res, "name", None):
                    has_success = True
                    break

            if has_success:
                row_data["status"] = "installed_active"
                row_data["matched_id"] = str(aid_int)
                cb.setChecked(True)
                cb.setToolTip(f"Activer / Désactiver {item['name']}")
                badge.setVisible(False)



                if card_frame:

                    card_frame.setCursor(Qt.CursorShape.ArrowCursor)

                    card_frame.setToolTip(f"{item['name']}\n{item['description']}\nURL : {item['url']}")



                if item.get("module_id") == "linked_cards":

                    self._update_linked_cards_tab_visibility()



                if str(aid_int) == "2040501954" or item.get("id") == "2040501954":
                    try:
                        import_edn_symbols(force=True)
                    except Exception as e:
                        print(f"[EDN Settings] Erreur import symboles post-download: {e}")

                self.restart_needed = True



                from aqt.utils import tooltip

                tooltip(

                    f"L'add-on '{item['name']}' a été téléchargé et installé avec succès.\n"

                    "Il sera actif après redémarrage d'Anki.",

                    period=4000,

                    parent=self

                )

            else:
                cb.setChecked(False)
                badge_err_style = f"background: {T['badge_not_installed_bg']}; color: {T['badge_not_installed_text']}; border: 1px solid {T['badge_not_installed_border']};"
                badge.setText(f"<span style='padding: 2px 7px; border-radius: 4px; font-size: 10.5px; font-weight: bold; {badge_err_style}'>Non installé</span>")
                badge.setVisible(True)

                try:

                    from aqt.addons import show_log_to_user

                    show_log_to_user(self, log, title="Téléchargement d'add-on")

                except Exception:

                    from aqt.utils import showWarning

                    showWarning(f"Échec du téléchargement de l'add-on '{item['name']}'.", parent=self)



        download_addons(self, mw.addonManager, [aid_int], _on_download_done)



    def _build_addons_tab(self) -> QWidget:
        """Section 0 : Add-ons essentiels et recommandés + liens communautaires."""
        T = self.T
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(6, 4, 6, 4)
        layout.setSpacing(10)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")

        container = QWidget()
        container.setObjectName("scrollContent")
        container.setStyleSheet("QWidget#scrollContent { background: transparent; }")
        container_layout = QVBoxLayout(container)
        container_layout.setContentsMargins(0, 0, 6, 0)
        container_layout.setSpacing(8)

        self.addon_rows = []
        self.restart_needed = False
        self.module_checkboxes = {}

        core_addons = [item for item in RECOMMENDED_ADDONS_CATALOG if item.get("is_core_edn")]
        rec_addons = [item for item in RECOMMENDED_ADDONS_CATALOG if not item.get("is_core_edn")]

        core_header = make_selectable_label(
            f"<span style='font-size: 14px; font-weight: 700; color: {T['text_main']};'>Add-ons essentiels EDN</span>"
        )
        container_layout.addWidget(core_header)

        for item in core_addons:
            container_layout.addWidget(self._create_addon_card(item))

        container_layout.addSpacing(8)

        rec_header = make_selectable_label(
            f"<span style='font-size: 14px; font-weight: 700; color: {T['text_main']};'>Add-ons recommandés</span>"
        )
        container_layout.addWidget(rec_header)

        for item in rec_addons:
            container_layout.addWidget(self._create_addon_card(item))

        container_layout.addStretch()
        scroll.setWidget(container)
        layout.addWidget(scroll, 1)
        return widget

    def _build_tools_tab(self) -> QWidget:
        """Section 1 : Outils, rédaction, protection AnkiCollab, FSRS et maintenance NID."""
        T = self.T
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(6, 4, 6, 4)
        layout.setSpacing(10)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")

        container = QWidget()
        container.setObjectName("scrollContent")
        container.setStyleSheet("QWidget#scrollContent { background: transparent; }")
        container_layout = QVBoxLayout(container)
        container_layout.setContentsMargins(0, 0, 6, 0)
        container_layout.setSpacing(10)

        card_qss = f"""
            QFrame {{
                background-color: {T["bg_card"]};
                border: 1px solid {T["border_card"]};
                border-radius: 6px;
            }}
        """
        sec_btn_qss = f"""
            QPushButton {{
                background-color: {T['btn_default_bg']};
                color: {T['btn_default_text']};
                border: 1px solid {T['btn_default_border']};
                padding: 6px 12px;
                border-radius: 5px;
                font-weight: 600;
                font-size: 12px;
            }}
            QPushButton:hover {{
                background-color: {T['btn_default_hover']};
                color: {T['text_main']};
            }}
        """

        # ── Gestion multi-fenêtres ──
        container_layout.addWidget(make_selectable_label(
            f"<span style='font-size: 14px; font-weight: 700; color: {T['text_main']};'>Gestion multi-fenêtres</span>"
        ))
        mw_frame = QFrame()
        mw_frame.setStyleSheet(card_qss)
        mw_frame_layout = QVBoxLayout(mw_frame)
        mw_frame_layout.setContentsMargins(14, 10, 14, 10)
        mw_frame_layout.setSpacing(8)
        mw_frame_layout.addWidget(make_selectable_label(
            f"<span style='font-size: 11.5px; color: {T['text_muted']};'>"
            "Permet d'ouvrir plusieurs fenêtres simultanées au lieu de ramener la fenêtre existante au premier plan."
            "</span>"
        ))
        self.cb_mw_browser = QCheckBox("Navigateur de cartes")
        self.cb_mw_browser.setChecked(self.multi_window_cfg.get("browser", True))
        self.cb_mw_browser.setToolTip("Permet d'ouvrir plusieurs fenêtres du navigateur de cartes en parallèle.")
        mw_frame_layout.addWidget(self.cb_mw_browser)

        self.cb_mw_add_cards = QCheckBox("Fenêtre d'ajout de cartes")
        self.cb_mw_add_cards.setChecked(self.multi_window_cfg.get("add_cards", True))
        self.cb_mw_add_cards.setToolTip("Permet d'ouvrir plusieurs fenêtres d'ajout de cartes en parallèle.")
        mw_frame_layout.addWidget(self.cb_mw_add_cards)

        self.cb_mw_edit_current = QCheckBox("Édition de la carte en cours (déconseillé pendant la révision)")
        self.cb_mw_edit_current.setChecked(self.multi_window_cfg.get("edit_current", False))
        self.cb_mw_edit_current.setToolTip(
            "Permet d'ouvrir plusieurs fenêtres d'édition « E » pendant les révisions.\n"
            "Désactivé par défaut pour préserver la stabilité du focus et éviter les conflits."
        )
        mw_frame_layout.addWidget(self.cb_mw_edit_current)
        container_layout.addWidget(mw_frame)

        # ── Interface & Outils EDN ──
        container_layout.addWidget(make_selectable_label(
            f"<span style='font-size: 14px; font-weight: 700; color: {T['text_main']};'>Interface & Outils EDN</span>"
        ))
        tools_frame = QFrame()
        tools_frame.setStyleSheet(card_qss)
        tools_frame_layout = QVBoxLayout(tools_frame)
        tools_frame_layout.setContentsMargins(14, 10, 14, 10)
        tools_frame_layout.setSpacing(8)
        self.cb_enable_unlock_item = QCheckBox("Afficher l'outil « Débloquer un item étudié »")
        self.cb_enable_unlock_item.setChecked(self.prefs.get("enableUnlockItemTool", True))
        self.cb_enable_unlock_item.setToolTip(
            "Affiche ou masque le bouton « Débloquer un item étudié » sur l'écran d'accueil, "
            "dans le menu EDN et dans le générateur de paquets filtrés."
        )
        tools_frame_layout.addWidget(self.cb_enable_unlock_item)
        container_layout.addWidget(tools_frame)

        # ── Encadré « Actions rapides EDN » ──
        try:
            from .filtered_decks import load_filtered_decks_settings
            fd_settings = load_filtered_decks_settings()
        except Exception:
            try:
                from filtered_decks import load_filtered_decks_settings
                fd_settings = load_filtered_decks_settings()
            except Exception:
                fd_settings = {}

        container_layout.addWidget(make_selectable_label(
            f"<span style='font-size: 14px; font-weight: 700; color: {T['text_main']};'>Encadré « Actions rapides EDN »</span>"
        ))
        qa_frame = QFrame()
        qa_frame.setStyleSheet(card_qss)
        qa_layout = QVBoxLayout(qa_frame)
        qa_layout.setContentsMargins(14, 10, 14, 10)
        qa_layout.setSpacing(6)
        qa_layout.addWidget(make_selectable_label(
            f"<span style='font-size: 11.5px; color: {T['text_muted']};'>"
            "Choisissez les boutons et options affichés dans l'encadré d'aperçu des paquets filtrés EDN."
            "</span>"
        ))

        self.cb_qa_browse = QCheckBox("Voir dans l'explorateur")
        self.cb_qa_browse.setChecked(bool(fd_settings.get("quick_actions_show_browse", True)))
        qa_layout.addWidget(self.cb_qa_browse)

        self.cb_qa_unsuspend_a = QCheckBox("Dé-suspendre rangs A")
        self.cb_qa_unsuspend_a.setChecked(bool(fd_settings.get("quick_actions_show_unsuspend_a", True)))
        qa_layout.addWidget(self.cb_qa_unsuspend_a)

        self.cb_qa_unsuspend_all = QCheckBox("Dé-suspendre tout")
        self.cb_qa_unsuspend_all.setChecked(bool(fd_settings.get("quick_actions_show_unsuspend_all", True)))
        qa_layout.addWidget(self.cb_qa_unsuspend_all)

        self.cb_qa_scaffold = QCheckBox("Tri intelligent + Learn Now")
        self.cb_qa_scaffold.setChecked(bool(fd_settings.get("quick_actions_show_scaffold_learn_now", True)))
        qa_layout.addWidget(self.cb_qa_scaffold)

        self.cb_qa_ordered_start = QCheckBox("Révision ordonnée et reprise d'enchaînement")
        self.cb_qa_ordered_start.setChecked(bool(fd_settings.get("quick_actions_show_ordered_start", True)))
        qa_layout.addWidget(self.cb_qa_ordered_start)

        self.cb_qa_sort_toggle = QCheckBox("Bouton de tri des items (Cartes ↓ / Numéro)")
        self.cb_qa_sort_toggle.setChecked(bool(fd_settings.get("quick_actions_show_sort_toggle", True)))
        qa_layout.addWidget(self.cb_qa_sort_toggle)

        self.cb_qa_ordered_options = QCheckBox("Options de révision ordonnée (bandeau intégré, toutes matières)")
        self.cb_qa_ordered_options.setChecked(bool(fd_settings.get("quick_actions_show_ordered_options", True)))
        qa_layout.addWidget(self.cb_qa_ordered_options)

        container_layout.addWidget(qa_frame)

        # ── Protection des modifications (AnkiCollab) ──
        container_layout.addWidget(make_selectable_label(
            f"<span style='font-size: 14px; font-weight: 700; color: {T['text_main']};'>Protection des modifications (AnkiCollab)</span>"
        ))
        protect_frame = QFrame()
        protect_frame.setStyleSheet(card_qss)
        protect_frame_layout = QVBoxLayout(protect_frame)
        protect_frame_layout.setContentsMargins(14, 10, 14, 10)
        protect_frame_layout.setSpacing(8)
        protect_frame_layout.addWidget(make_selectable_label(
            f"<span style='font-size: 11.5px; color: {T['text_muted']};'>"
            "Préserve vos modifications personnelles lors des mises à jour AnkiCollab via les étiquettes "
            "<code>AnkiCollab_Protect::&lt;Champ&gt;</code>. Le champ « Erreurs faites » reste libre car personnel."
            "</span>"
        ))
        self.cb_protect_user_edits = QCheckBox("Protéger automatiquement les champs modifiés lors de l'édition")
        self.cb_protect_user_edits.setChecked(is_protect_user_edits_enabled())
        self.cb_protect_user_edits.setToolTip(
            "Empêche l'écrasement de vos personnalisations lors des mises à jour AnkiCollab."
        )
        protect_frame_layout.addWidget(self.cb_protect_user_edits)

        protect_btn_row = QHBoxLayout()
        self.btn_protect_now = QPushButton("Protéger maintenant les champs modifiés")
        self.btn_protect_now.setToolTip("Analyse vos notes EDN et protège immédiatement les champs que vous avez modifiés.")
        self.btn_protect_now.setStyleSheet(sec_btn_qss)
        self.btn_protect_now.clicked.connect(lambda: protect_user_edits_now(parent=self))
        protect_btn_row.addWidget(self.btn_protect_now)
        protect_btn_row.addStretch()
        protect_frame_layout.addLayout(protect_btn_row)
        container_layout.addWidget(protect_frame)

        # ── Surveillance & Rappel FSRS ──
        container_layout.addWidget(make_selectable_label(
            f"<span style='font-size: 14px; font-weight: 700; color: {T['text_main']};'>Surveillance et rappel FSRS</span>"
        ))
        fsrs_frame = QFrame()
        fsrs_frame.setStyleSheet(card_qss)
        fsrs_layout = QVBoxLayout(fsrs_frame)
        fsrs_layout.setContentsMargins(14, 10, 14, 10)
        fsrs_layout.setSpacing(8)

        self.cb_fsrs_checker = QCheckBox("Activer le rappel périodique d'optimisation FSRS au démarrage")
        self.cb_fsrs_checker.setChecked(is_module_enabled("fsrs_checker"))
        self.cb_fsrs_checker.setToolTip("Vérifie au démarrage d'Anki si vos paramètres FSRS méritent une nouvelle optimisation.")
        fsrs_layout.addWidget(self.cb_fsrs_checker)

        cfg = get_config()
        fsrs_timer_row = QHBoxLayout()
        fsrs_timer_row.setContentsMargins(20, 0, 0, 0)
        fsrs_timer_row.setSpacing(8)
        fsrs_timer_label = QLabel("Fréquence du rappel standard (semaines) :")
        fsrs_timer_label.setStyleSheet(f"color: {T['text_main']}; font-size: 12px;")
        self.spin_fsrs_weeks = NoWheelSpinBox()
        self.spin_fsrs_weeks.setRange(1, 12)
        self.spin_fsrs_weeks.setValue(int(cfg.get("fsrs_reminder_interval_weeks", 3)))
        self.spin_fsrs_weeks.setToolTip("Nombre de semaines entre deux rappels d'optimisation FSRS (3 par défaut).")
        fsrs_timer_row.addWidget(fsrs_timer_label)
        fsrs_timer_row.addWidget(self.spin_fsrs_weeks)
        fsrs_timer_row.addStretch()
        fsrs_layout.addLayout(fsrs_timer_row)

        last_ts = get_last_fsrs_optimization_timestamp()
        last_str = format_timestamp(last_ts)
        self.lbl_fsrs_last_date = QLabel(f"<b>Dernière optimisation enregistrée :</b> {last_str}")
        self.lbl_fsrs_last_date.setStyleSheet(f"color: {T['text_main']}; font-size: 12px; padding-left: 20px;")
        fsrs_layout.addWidget(self.lbl_fsrs_last_date)

        self.cb_fsrs_was_optimal = QCheckBox("Réduire à 1 semaine si les paramètres étaient déjà optimaux")
        self.cb_fsrs_was_optimal.setChecked(bool(cfg.get("fsrs_last_was_optimal", False)))
        self.cb_fsrs_was_optimal.setToolTip(
            "Si Anki a indiqué que vos paramètres sont déjà optimaux lors de la dernière optimisation,\n"
            "le prochain rappel est automatiquement rapproché à 1 semaine."
        )
        fsrs_opt_row = QHBoxLayout()
        fsrs_opt_row.setContentsMargins(20, 0, 0, 0)
        fsrs_opt_row.addWidget(self.cb_fsrs_was_optimal)
        fsrs_layout.addLayout(fsrs_opt_row)

        def _update_fsrs_state():
            on = self.cb_fsrs_checker.isChecked()
            self.spin_fsrs_weeks.setEnabled(on)
            self.cb_fsrs_was_optimal.setEnabled(on)

        self.cb_fsrs_checker.stateChanged.connect(lambda _s: _update_fsrs_state())
        _update_fsrs_state()
        self._update_fsrs_state = _update_fsrs_state
        container_layout.addWidget(fsrs_frame)

        # ── Outils de Rédaction & Saisie médicale ──
        container_layout.addWidget(make_selectable_label(
            f"<span style='font-size: 14px; font-weight: 700; color: {T['text_main']};'>Outils de Rédaction et Saisie médicale</span>"
        ))
        redac_frame = QFrame()
        redac_frame.setStyleSheet(card_qss)
        redac_layout = QVBoxLayout(redac_frame)
        redac_layout.setContentsMargins(14, 10, 14, 10)
        redac_layout.setSpacing(8)

        self.cb_auto_bullet = QCheckBox("Insérer une première puce dans les champs Verso / Description vides")
        self.cb_auto_bullet.setChecked(bool(cfg.get("auto_bullet_in_editor", True)))
        self.cb_auto_bullet.setToolTip(
            "Initialise automatiquement une puce (<ul><li>...</li></ul>) dans les champs de réponse vides\n"
            "(Verso dans Basique, Description dans Syndrome et Sémiologie) conformément aux normes du deck EDN."
        )
        redac_layout.addWidget(self.cb_auto_bullet)

        self.cb_editor_symbols_btn = QCheckBox("Afficher le bouton « Symboles » dans la barre d'outils de l'éditeur")
        self.cb_editor_symbols_btn.setChecked(bool(cfg.get("show_editor_symbols_button", True)))
        self.cb_editor_symbols_btn.setToolTip(
            "Ajoute un bouton « Symboles » dans la barre d'outils de l'éditeur Anki pour insérer\n"
            "les symboles EDN en 1 clic tout en affichant leur raccourci clavier."
        )
        redac_layout.addWidget(self.cb_editor_symbols_btn)
        container_layout.addWidget(redac_frame)

        # ── Maintenance et Réparation des NID ──
        container_layout.addWidget(make_selectable_label(
            f"<span style='font-size: 14px; font-weight: 700; color: {T['text_main']};'>Maintenance et Réparation des NID</span>"
        ))
        nid_frame = QFrame()
        nid_frame.setStyleSheet(card_qss)
        nid_layout = QVBoxLayout(nid_frame)
        nid_layout.setContentsMargins(14, 10, 14, 10)
        nid_layout.setSpacing(8)
        nid_layout.addWidget(make_selectable_label(
            f"<span style='font-size: 11.5px; color: {T['text_muted']};'>"
            "Harmonise les identifiants de notes (NID) locaux avec la base officielle AnkiCollab."
            "</span>"
        ))
        nid_btn_row = QHBoxLayout()
        self.btn_repair_nid = QPushButton("Réparer les NID")
        self.btn_repair_nid.setStyleSheet(sec_btn_qss)
        self.btn_repair_nid.setToolTip(
            "Met à jour les NID locaux de vos notes EDN conformément au mapping officiel\n"
            "pour assurer la compatibilité des liens entre cartes et la synchronisation."
        )
        self.btn_repair_nid.clicked.connect(self._on_repair_nid_clicked)
        nid_btn_row.addWidget(self.btn_repair_nid)
        nid_btn_row.addStretch()
        nid_layout.addLayout(nid_btn_row)
        container_layout.addWidget(nid_frame)

        container_layout.addStretch()
        scroll.setWidget(container)
        layout.addWidget(scroll, 1)

        return widget



    # ─────────────────────────────────────────────

    #  Tab 2 : Réglages Cartes

    # ─────────────────────────────────────────────



    def _build_cards_tab(self) -> QWidget:

        T = self.T

        widget = QWidget()

        outer_layout = QVBoxLayout(widget)

        outer_layout.setContentsMargins(14, 14, 14, 14)

        outer_layout.setSpacing(10)

        outer_layout.addWidget(self._build_card_preview_panel())

        scroll = QScrollArea()

        scroll.setWidgetResizable(True)

        scroll.setFrameShape(QFrame.Shape.NoFrame)

        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")



        container = QWidget()
        container.setObjectName("scrollContent")
        container.setStyleSheet("QWidget#scrollContent { background: transparent; }")

        layout = QVBoxLayout(container)

        layout.setContentsMargins(0, 0, 4, 0)

        layout.setSpacing(10)



        # ── Group 1 : Styles visuels des cartes ──

        group_visual = QFrame()

        group_visual.setStyleSheet(f"""

            QFrame {{

                background-color: {T["bg_card"]};

                border: 1px solid {T["border_card"]};

                border-radius: 8px;

            }}

        """)

        gv_layout = QVBoxLayout(group_visual)

        gv_layout.setContentsMargins(14, 12, 14, 12)

        gv_layout.setSpacing(10)



        gv_layout.addWidget(make_selectable_label(f"<b style='color: {T['text_main']};'>Affichage sur les Cartes</b>"))



        # Toggle 1 : Barre de rang

        self.cb_rank = QCheckBox("Colorer la barre latérale selon le rang de la carte")
        self.cb_rank.setChecked(self.prefs.get("showRankBadge", DEFAULT_PREFS["showRankBadge"]))

        self.cb_rank.setToolTip(

            "Colore la barre verticale d'icône (gauche) du premier champ selon le rang officiel :\n"

            "• Rang A : Essentiel (par défaut Rouge)\n"

            "• Rang B : Important (par défaut Bleu)\n"

            "• Rang C : Spécialité (par défaut Vert)"

        )

        gv_layout.addWidget(self.cb_rank)



        # Conteneur des réglages de couleurs de rang

        self.rank_colors_widget = QWidget()
        self.rank_colors_widget.setObjectName("rankColorsContainer")
        self.rank_colors_widget.setStyleSheet("QWidget#rankColorsContainer { background: transparent; border: none; }")

        rank_layout = QVBoxLayout(self.rank_colors_widget)

        rank_layout.setContentsMargins(16, 0, 4, 4)

        rank_layout.setSpacing(6)



        ranks_config = [

            ("A", "Rang A", "(Essentiel)", DEFAULT_PREFS["rank_color_a"]),

            ("B", "Rang B", "(Important)", DEFAULT_PREFS["rank_color_b"]),

            ("C", "Rang C", "(Spécialité)", DEFAULT_PREFS["rank_color_c"]),

        ]



        for letter, title_text, desc_text, default_hex in ranks_config:

            row_frame = QFrame()

            row_layout = QHBoxLayout(row_frame)

            row_layout.setContentsMargins(10, 4, 10, 4)

            row_layout.setSpacing(8)



            lbl = make_selectable_label(f"<b style='color: {T['text_main']};'>{title_text}</b> <span style='color: {T['text_muted']}; font-size: 11.5px;'>{desc_text}</span>")

            lbl.setMinimumWidth(160)

            row_layout.addWidget(lbl)



            row_layout.addStretch()



            color_btn = QPushButton()

            color_btn.setCursor(Qt.CursorShape.PointingHandCursor)

            color_btn.setToolTip("Cliquer pour choisir une couleur personnalisée")

            color_btn.clicked.connect(lambda checked=False, l=letter: self._choose_rank_color(l))

            row_layout.addWidget(color_btn)



            reset_btn = QPushButton("↺ Défaut")

            reset_btn.setStyleSheet(f"""

                QPushButton {{

                    background-color: {T['btn_default_bg']};

                    color: {T['btn_default_text']};

                    border: 1px solid {T['btn_default_border']};

                    border-radius: 4px;

                    padding: 4px 8px;

                    font-size: 11px;

                    font-weight: 600;

                }}

                QPushButton:hover {{

                    background-color: {T['btn_default_hover']};

                    color: {T['text_main']};

                }}

            """)

            reset_btn.setToolTip(f"Rétablir la couleur par défaut ({default_hex})")

            reset_btn.clicked.connect(lambda checked=False, l=letter, d=default_hex: self._reset_rank_color(l, d))

            row_layout.addWidget(reset_btn)



            setattr(self, f"frame_rank_{letter.lower()}", row_frame)

            setattr(self, f"btn_rank_{letter.lower()}", color_btn)



            current_color = getattr(self, f"rank_color_{letter.lower()}")

            self._update_rank_row_style(letter, current_color)



            row_frame.setToolTip(f"Couleur du {title_text} ({desc_text}). Défaut : {default_hex}")

            rank_layout.addWidget(row_frame)



        gv_layout.addWidget(self.rank_colors_widget)

        self.cb_rank.stateChanged.connect(lambda s: self._update_rank_state())

        self._update_rank_state()



        # Toggle 2 : Pictogrammes Desktop & Mobile (sur la même ligne)
        icons_row = QHBoxLayout()
        icons_row.setSpacing(12)
        self.cb_icons = QCheckBox("Pictogrammes de matière (sur cet ordinateur)")
        self.cb_icons.setChecked(self.prefs.get("showSpecialtyIcon", True))
        self.cb_icons.setToolTip("Affiche automatiquement les icônes de spécialités médicales (Cardio, Neuro, Hémato...) au-dessus du Recto sur ordinateur.")
        icons_row.addWidget(self.cb_icons)
        icons_row.addStretch()
        self.cb_icons_mobile = QCheckBox("Activer sur mobile")
        self.cb_icons_mobile.setMinimumWidth(145)
        self.cb_icons_mobile.setChecked(self.prefs.get("showSpecialtyIconMobile", False))
        self.cb_icons_mobile.setToolTip("Affiche les icônes de spécialités médicales lors de vos révisions sur smartphone (AnkiMobile / AnkiDroid).")
        icons_row.addWidget(self.cb_icons_mobile)
        gv_layout.addLayout(icons_row)

        # Toggle 2b : Étoiles "tombé" Desktop & Mobile (sur la même ligne)
        tombe_row = QHBoxLayout()
        tombe_row.setSpacing(12)
        self.cb_tombe_stars = QCheckBox("Étoiles « tombé » (sur cet ordinateur)")
        self.cb_tombe_stars.setChecked(self.prefs.get("showTombeStars", True))
        self.cb_tombe_stars.setToolTip(
            "Affiche en haut à gauche des cartes (recto et verso) autant d'étoiles que d'occurrences\n"
            "d'annales où la carte est tombée (tag tombé::X-fois, maximum configurable, 3 par défaut ; sources dans Références)."
        )
        tombe_row.addWidget(self.cb_tombe_stars)

        self.spin_max_tombe_stars = NoWheelSpinBox()
        self.spin_max_tombe_stars.setRange(1, 20)
        self.spin_max_tombe_stars.setValue(int(self.prefs.get("maxTombeStars", 3)))
        self.spin_max_tombe_stars.setPrefix("Max : ")
        self.spin_max_tombe_stars.setSuffix(" ★")
        self.spin_max_tombe_stars.setMaximumWidth(100)
        self.spin_max_tombe_stars.setToolTip(
            "Nombre maximal d'étoiles « tombé » affichées en haut à gauche des cartes (3 par défaut)."
        )
        tombe_row.addWidget(self.spin_max_tombe_stars)

        tombe_row.addStretch()
        self.cb_tombe_stars_mobile = QCheckBox("Activer sur mobile")
        self.cb_tombe_stars_mobile.setMinimumWidth(145)
        self.cb_tombe_stars_mobile.setChecked(self.prefs.get("showTombeStarsMobile", DEFAULT_PREFS["showTombeStarsMobile"]))
        self.cb_tombe_stars_mobile.setToolTip(
            "Affiche les étoiles « tombé » en haut à gauche des cartes lors de vos révisions sur smartphone (AnkiMobile / AnkiDroid)."
        )
        tombe_row.addWidget(self.cb_tombe_stars_mobile)
        gv_layout.addLayout(tombe_row)

        def _update_tombe_stars_state():
            self.spin_max_tombe_stars.setEnabled(
                self.cb_tombe_stars.isChecked() or self.cb_tombe_stars_mobile.isChecked()
            )

        self.cb_tombe_stars.stateChanged.connect(lambda _s: _update_tombe_stars_state())
        self.cb_tombe_stars_mobile.stateChanged.connect(lambda _s: _update_tombe_stars_state())
        _update_tombe_stars_state()
        self._update_tombe_stars_state = _update_tombe_stars_state



        # Toggle 2c : Infobulles au survol des symboles et abréviations médicales

        self.cb_symbol_tooltips = QCheckBox("Infobulles explicatives au survol des symboles et abréviations (☐, ◊, PDCB...)")

        self.cb_symbol_tooltips.setChecked(self.prefs.get("showSymbolTooltips", True))

        self.cb_symbol_tooltips.setToolTip(
            "Entoure automatiquement les symboles (☐, ◊, ∀, ¬...) et abréviations médicales (PDCB, TMO, aTDM...)\n"
            "d'une infobulle native au survol pendant la révision pour apprendre le code de Léo Picat sans quitter sa carte."
        )

        gv_layout.addWidget(self.cb_symbol_tooltips)



        # Toggle 3 : Encadrement par drapeau Anki

        self.cb_flags = QCheckBox("Encadrer les cartes selon les drapeaux Anki")

        self.cb_flags.setChecked(self.prefs.get("showFlagBorders", True))

        self.cb_flags.setToolTip("Applique un contour coloré autour des cartes selon le drapeau Anki actif (Rouge, Orange, Vert, Bleu, Rose, Turquoise, Violet).")

        gv_layout.addWidget(self.cb_flags)



        # Toggle 3b & 3c : Drapeau virtuel pour les nouvelles cartes Desktop & Mobile (sur la même ligne)
        virtual_new_row = QHBoxLayout()
        virtual_new_row.setSpacing(12)
        self.cb_virtual_new_pc = QCheckBox("Drapeau virtuel pour les nouvelles cartes (sur cet ordinateur)")
        self.cb_virtual_new_pc.setChecked(self.prefs.get("virtualBlueFlagForNewCards", False))
        self.cb_virtual_new_pc.setToolTip(
            "Affiche l'encadrement coloré sur les cartes neuves lors de leur toute première révision (recto et verso) sur ordinateur,\n"
            "sans modifier le drapeau dans la base Anki. L'encadrement disparaît automatiquement dès la deuxième révision."
        )
        virtual_new_row.addWidget(self.cb_virtual_new_pc)
        virtual_new_row.addStretch()
        self.cb_virtual_new_mobile = QCheckBox("Activer sur mobile")
        self.cb_virtual_new_mobile.setMinimumWidth(145)
        self.cb_virtual_new_mobile.setChecked(self.prefs.get("virtualBlueFlagForNewCardsMobile", False))
        self.cb_virtual_new_mobile.setToolTip(
            "Affiche l'encadrement coloré sur les cartes neuves lors de leur première révision sur smartphone (AnkiMobile / AnkiDroid)."
        )
        virtual_new_row.addWidget(self.cb_virtual_new_mobile)
        gv_layout.addLayout(virtual_new_row)



        self.frame_flag_review_new = QFrame()

        row_review_new_layout = QHBoxLayout(self.frame_flag_review_new)

        row_review_new_layout.setContentsMargins(12, 4, 10, 4)

        row_review_new_layout.setSpacing(8)



        lbl_review_new = make_selectable_label(f"Couleur des cartes <b>New</b> :")

        lbl_review_new.setMinimumWidth(160)

        self.combo_flag_review_new = NoWheelComboBox()

        for flag_id, label in ANKI_FLAGS:

            info = FLAG_COLORS.get(flag_id, {"hex": "#3182CE"})

            icon = create_color_icon(info["hex"])

            self.combo_flag_review_new.addItem(icon, f" {label}", flag_id)

        current_rev_new = self.prefs.get("virtual_flag_color_new", "flag4")

        idx_rev_new = self.combo_flag_review_new.findData(current_rev_new)

        if idx_rev_new >= 0:

            self.combo_flag_review_new.setCurrentIndex(idx_rev_new)



        row_review_new_layout.addWidget(lbl_review_new)

        row_review_new_layout.addStretch()

        row_review_new_layout.addWidget(self.combo_flag_review_new)

        gv_layout.addWidget(self.frame_flag_review_new)



        self.cb_dual_flags_review = QCheckBox("Double drapeau en révision : virtuel (50% gauche) + réel (50% droit)")

        self.cb_dual_flags_review.setChecked(self.prefs.get("reviewDualFlags", False))

        self.cb_dual_flags_review.setToolTip(

            "Pour les cartes ayant un drapeau réel ET un drapeau virtuel (nouvelle carte),\n"

            "divise l'encadrement en révision : drapeau virtuel à gauche (50%) et drapeau réel à droite (50%)."

        )

        gv_layout.addWidget(self.cb_dual_flags_review)



        def _update_review_new_state():

            is_active = (self.cb_virtual_new_pc.isChecked() or self.cb_virtual_new_mobile.isChecked()) and self.cb_flags.isChecked()

            self.frame_flag_review_new.setEnabled(is_active)

            self.cb_dual_flags_review.setEnabled(is_active)

            self._update_flag_row_style(self.combo_flag_review_new, self.frame_flag_review_new)



        self.cb_virtual_new_pc.stateChanged.connect(lambda s: _update_review_new_state())
        self.cb_virtual_new_mobile.stateChanged.connect(lambda s: _update_review_new_state())
        self.cb_flags.stateChanged.connect(lambda s: (_update_review_new_state(), self._update_virtual_flags_state()))
        self.combo_flag_review_new.currentIndexChanged.connect(
            lambda idx: self._update_flag_row_style(self.combo_flag_review_new, self.frame_flag_review_new)
        )
        _update_review_new_state()
        self._update_review_new_state = _update_review_new_state



        # Toggle 3c : Drapeau virtuel pour les cartes "leech"

        again_tooltip = (

            "Applique un drapeau virtuel autour des cartes ayant atteint le seuil d'échecs (Again) choisi (par défaut 7).\n"

            "Pour rechercher ces cartes dans le navigateur Anki, entrez : prop:lapses>=X (ex: prop:lapses>=7)."

        )

        again_row = QHBoxLayout()

        again_row.setSpacing(8)

        self.cb_again_flag = QCheckBox('Drapeau virtuel pour les cartes "leech"')
        self.cb_again_flag.setChecked(self.prefs.get("flagAgainEnabled", DEFAULT_PREFS["flagAgainEnabled"]))
        self.cb_again_flag.setToolTip(again_tooltip)
        again_row.addWidget(self.cb_again_flag)

        self.spin_again_count = NoWheelSpinBox()

        self.spin_again_count.setRange(1, 20)

        self.spin_again_count.setValue(self.prefs.get("flagAgainCount", 7))

        self.spin_again_count.setSuffix(" fois")

        self.spin_again_count.setMaximumWidth(90)

        self.spin_again_count.setToolTip(again_tooltip)

        again_row.addWidget(self.spin_again_count)

        again_row.addStretch()

        gv_layout.addLayout(again_row)



        self.frame_flag_review_leech = QFrame()

        self.frame_flag_review_leech.setToolTip(again_tooltip)

        row_review_leech_layout = QHBoxLayout(self.frame_flag_review_leech)

        row_review_leech_layout.setContentsMargins(12, 4, 10, 4)

        row_review_leech_layout.setSpacing(8)



        lbl_review_leech = make_selectable_label("Couleur des cartes <b>leech</b> :")

        lbl_review_leech.setMinimumWidth(160)

        self.combo_flag_review_leech = NoWheelComboBox()

        self.combo_flag_review_leech.setToolTip(again_tooltip)

        for flag_id, label in ANKI_FLAGS:

            info = FLAG_COLORS.get(flag_id, {"hex": "#DD6B20"})

            icon = create_color_icon(info["hex"])

            self.combo_flag_review_leech.addItem(icon, f" {label}", flag_id)

        current_rev_leech = self.prefs.get("virtual_flag_color_leech", "flag2")

        idx_rev_leech = self.combo_flag_review_leech.findData(current_rev_leech)

        if idx_rev_leech >= 0:

            self.combo_flag_review_leech.setCurrentIndex(idx_rev_leech)



        row_review_leech_layout.addWidget(lbl_review_leech)

        row_review_leech_layout.addStretch()

        row_review_leech_layout.addWidget(self.combo_flag_review_leech)

        gv_layout.addWidget(self.frame_flag_review_leech)



        def _update_again_state():

            is_active = self.cb_again_flag.isChecked()

            self.spin_again_count.setEnabled(is_active)

            self.frame_flag_review_leech.setEnabled(is_active)

            self._update_flag_row_style(self.combo_flag_review_leech, self.frame_flag_review_leech)



        self.cb_again_flag.stateChanged.connect(lambda s: _update_again_state())
        self.combo_flag_review_leech.currentIndexChanged.connect(
            lambda idx: self._update_flag_row_style(self.combo_flag_review_leech, self.frame_flag_review_leech)
        )
        _update_again_state()
        self._update_again_state = _update_again_state



        layout.addWidget(group_visual)



        # ── Group 2 : Formatage Visuel Automatique ──

        group_formatting = QFrame()

        group_formatting.setStyleSheet(f"""

            QFrame {{

                background-color: {T["bg_card"]};

                border: 1px solid {T["border_card"]};

                border-radius: 8px;

            }}

        """)

        gf_layout = QVBoxLayout(group_formatting)

        gf_layout.setContentsMargins(14, 12, 14, 12)

        gf_layout.setSpacing(10)



        gf_layout.addWidget(make_selectable_label(f"<b style='color: {T['text_main']};'>Formatage Visuel Automatique</b>"))

        gf_layout.addWidget(make_selectable_label(

            f"<span style='color: {T['text_muted']}; font-size: 11.5px;'>"

            f"Activez ou désactivez les règles de mise en page automatique appliquées à vos cartes."

            f"</span>"

        ))



        # 1. Compresser les sauts de ligne multiples

        self.cb_clean_duplicate_line_breaks = QCheckBox("Compresser les sauts de ligne multiples consécutifs")

        self.cb_clean_duplicate_line_breaks.setChecked(self.prefs.get("cleanDuplicateLineBreaks", True))

        self.cb_clean_duplicate_line_breaks.setToolTip(

            "Si activé (par défaut), remplace les séquences de sauts de ligne consécutifs (<br><br>) par un saut unique.\n"

            "Si désactivé, préserve scrupuleusement tous vos sauts de ligne et lignes vides."

        )

        gf_layout.addWidget(self.cb_clean_duplicate_line_breaks)



        lbl_br_desc = make_selectable_label(

            f"<small style='color: {T['text_muted']}; margin-left: 20px;'>"

            f"Désactivez cette option si vous souhaitez que vos lignes vides et espacements restent intacts."

            f"</small>"

        )

        gf_layout.addWidget(lbl_br_desc)



        # 2. Saut de ligne automatique après chaque carte liée

        self.cb_auto_line_break_linked_cards = QCheckBox("Saut de ligne automatique après chaque carte liée")

        self.cb_auto_line_break_linked_cards.setChecked(self.prefs.get("autoLineBreakLinkedCards", True))

        self.cb_auto_line_break_linked_cards.setToolTip(

            "Si activé, insère automatiquement un saut de ligne après chaque badge de carte liée et nettoie les sauts en début/fin de section.\n"

            "Si désactivé, respecte strictement la disposition manuelle de vos cartes liées."

        )

        gf_layout.addWidget(self.cb_auto_line_break_linked_cards)



        # 3. Majuscule première lettre des champs et puces

        self.cb_auto_capitalize_fields = QCheckBox("Mettre en majuscule la première lettre des champs et des puces")

        self.cb_auto_capitalize_fields.setChecked(self.prefs.get("autoCapitalizeFields", True))

        self.cb_auto_capitalize_fields.setToolTip(

            "Si activé, met automatiquement en majuscule le premier caractère de chaque champ et de chaque puce lors de l'affichage."

        )

        gf_layout.addWidget(self.cb_auto_capitalize_fields)



        # 4. Majuscule première lettre des cartes liées

        self.cb_auto_capitalize_linked_cards = QCheckBox("Mettre en majuscule la première lettre des cartes liées")

        self.cb_auto_capitalize_linked_cards.setChecked(self.prefs.get("autoCapitalizeLinkedCards", True))

        self.cb_auto_capitalize_linked_cards.setToolTip(

            "Si activé, met automatiquement en majuscule le premier mot de chaque entrée dans la section des cartes liées."

        )

        gf_layout.addWidget(self.cb_auto_capitalize_linked_cards)



        # 5. Nettoyage du presse-papier

        self.cb_clean_clipboard_formatting = QCheckBox("Nettoyer les styles de couleur et de fond au copier-coller")

        self.cb_clean_clipboard_formatting.setChecked(self.prefs.get("cleanClipboardFormatting", True))

        self.cb_clean_clipboard_formatting.setToolTip(

            "Si activé, supprime les couleurs et arrière-plans résiduels lors de la copie de texte depuis une carte."

        )

        gf_layout.addWidget(self.cb_clean_clipboard_formatting)



        layout.addWidget(group_formatting)



        # ── Group 2 : Multi-appareils info ──

        sentinel_info = make_selectable_label(
            f"<span style='font-size: 11.5px; color: {T['notice_text']};'><b>Synchronisation multi-appareils :</b> Les préférences "
            f"sont enregistrées localement et synchronisées avec vos appareils mobiles via <code>collection.media/_edn_prefs.js</code>.</span>"
        )

        sentinel_info.setStyleSheet(

            f"background: {T['notice_bg']}; border: 1px solid {T['notice_border']}; border-radius: 6px; "

            f"padding: 8px 12px; color: {T['notice_text']};"

        )

        layout.addWidget(sentinel_info)



        layout.addStretch()

        scroll.setWidget(container)

        outer_layout.addWidget(scroll, 1)

        self.combo_preview_rank.currentIndexChanged.connect(lambda _i: self._update_card_preview())
        self.combo_preview_state.currentIndexChanged.connect(lambda _i: self._update_card_preview())
        self.cb_rank.stateChanged.connect(lambda _s: self._update_card_preview())
        self.cb_icons.stateChanged.connect(lambda _s: self._update_card_preview())
        self.cb_tombe_stars.stateChanged.connect(lambda _s: self._update_card_preview())
        self.spin_max_tombe_stars.valueChanged.connect(lambda _v: self._update_card_preview())
        self.cb_symbol_tooltips.stateChanged.connect(lambda _s: self._update_card_preview())
        self.cb_flags.stateChanged.connect(lambda _s: self._update_card_preview())
        self.cb_virtual_new_pc.stateChanged.connect(lambda _s: self._update_card_preview())
        self.combo_flag_review_new.currentIndexChanged.connect(lambda _i: self._update_card_preview())
        self.cb_dual_flags_review.stateChanged.connect(lambda _s: self._update_card_preview())
        self.cb_again_flag.stateChanged.connect(lambda _s: self._update_card_preview())
        self.combo_flag_review_leech.currentIndexChanged.connect(lambda _i: self._update_card_preview())

        self._update_card_preview()

        return widget

    def _build_card_preview_panel(self) -> QWidget:
        """Construit un panneau d'aperçu visuel en direct d'une carte exemple EDN."""
        T = self.T
        panel = QFrame()
        panel.setObjectName("ednCardPreviewPanel")
        panel.setStyleSheet(f"""
            QFrame#ednCardPreviewPanel {{
                background-color: {T["bg_card"]};
                border: 1px solid {T["border_card"]};
                border-radius: 8px;
            }}
        """)
        p_layout = QVBoxLayout(panel)
        p_layout.setContentsMargins(12, 10, 12, 10)
        p_layout.setSpacing(8)

        header = QHBoxLayout()
        header.setSpacing(8)
        title_lbl = QLabel("<b>Aperçu en direct</b>")
        title_lbl.setStyleSheet(f"color: {T['text_main']}; font-size: 12.5px; border: none; background: transparent;")
        header.addWidget(title_lbl)
        header.addStretch()

        self.combo_preview_rank = NoWheelComboBox()
        self.combo_preview_rank.addItem("Rang A", "A")
        self.combo_preview_rank.addItem("Rang B", "B")
        self.combo_preview_rank.addItem("Rang C", "C")
        self.combo_preview_rank.setToolTip("Choisir le rang simulé dans l'aperçu")
        header.addWidget(self.combo_preview_rank)

        self.combo_preview_state = NoWheelComboBox()
        self.combo_preview_state.addItem("Standard", "standard")
        self.combo_preview_state.addItem("Nouvelle carte", "new")
        self.combo_preview_state.addItem("Drapeau réel (Rouge)", "real_flag")
        self.combo_preview_state.addItem("Nouvelle + Drapeau réel", "both")
        self.combo_preview_state.addItem("Leech", "leech")
        self.combo_preview_state.setToolTip("Choisir l'état simulé de la carte dans l'aperçu")
        header.addWidget(self.combo_preview_state)
        p_layout.addLayout(header)

        self.preview_card_outer = QFrame()
        self.preview_card_outer.setObjectName("ednCardPreviewOuter")
        outer_lay = QVBoxLayout(self.preview_card_outer)
        outer_lay.setContentsMargins(2, 2, 2, 2)
        outer_lay.setSpacing(0)

        self.preview_card_inner = QFrame()
        self.preview_card_inner.setObjectName("ednCardPreviewInner")
        inner_lay = QHBoxLayout(self.preview_card_inner)
        inner_lay.setContentsMargins(0, 0, 0, 0)
        inner_lay.setSpacing(0)

        self.preview_rank_bar = QFrame()
        self.preview_rank_bar.setObjectName("ednCardPreviewRankBar")
        self.preview_rank_bar.setFixedWidth(10)
        inner_lay.addWidget(self.preview_rank_bar)

        content_col = QWidget()
        content_col.setObjectName("ednCardPreviewContent")
        content_col.setStyleSheet("QWidget#ednCardPreviewContent { background: transparent; border: none; }")
        c_lay = QVBoxLayout(content_col)
        c_lay.setContentsMargins(10, 8, 10, 10)
        c_lay.setSpacing(6)

        meta_row = QHBoxLayout()
        meta_row.setContentsMargins(0, 0, 0, 0)
        meta_row.setSpacing(6)

        self.preview_tombe_lbl = QLabel("★★★")
        self.preview_tombe_lbl.setObjectName("ednCardPreviewTombe")
        self.preview_tombe_lbl.setToolTip("Tombé : EDN 2024, EDN 2025, EDN 2026")
        meta_row.addWidget(self.preview_tombe_lbl)

        meta_row.addStretch()

        self.preview_icons_lbl = QLabel("🫀 🦠")
        self.preview_icons_lbl.setObjectName("ednCardPreviewIcons")
        self.preview_icons_lbl.setToolTip("Spécialités : Cardiologie, Infectiologie")
        meta_row.addWidget(self.preview_icons_lbl)

        c_lay.addLayout(meta_row)

        self.preview_text_lbl = QLabel()
        self.preview_text_lbl.setObjectName("ednCardPreviewText")
        self.preview_text_lbl.setWordWrap(True)
        self.preview_text_lbl.setTextFormat(Qt.TextFormat.RichText)
        c_lay.addWidget(self.preview_text_lbl)

        inner_lay.addWidget(content_col, 1)
        outer_lay.addWidget(self.preview_card_inner)
        p_layout.addWidget(self.preview_card_outer)

        return panel

    def _update_card_preview(self) -> None:
        """Met à jour l'aperçu visuel en direct selon les réglages courants."""
        if not hasattr(self, "preview_card_outer"):
            return
        T = self.T
        rank = self.combo_preview_rank.currentData() or "A"
        state = self.combo_preview_state.currentData() or "standard"

        rank_colors = {
            "A": getattr(self, "rank_color_a", DEFAULT_PREFS["rank_color_a"]),
            "B": getattr(self, "rank_color_b", DEFAULT_PREFS["rank_color_b"]),
            "C": getattr(self, "rank_color_c", DEFAULT_PREFS["rank_color_c"]),
        }
        rank_hex = rank_colors.get(rank, DEFAULT_PREFS["rank_color_a"])
        show_rank = self.cb_rank.isChecked()
        bar_color = rank_hex if show_rank else T["border_strong"]
        self.preview_rank_bar.setStyleSheet(
            f"QFrame#ednCardPreviewRankBar {{ background-color: {bar_color}; border: none; "
            f"border-top-left-radius: 5px; border-bottom-left-radius: 5px; }}"
        )

        # Étoiles "tombé"
        show_tombe = self.cb_tombe_stars.isChecked()
        self.preview_tombe_lbl.setVisible(show_tombe)
        if show_tombe:
            n_stars = min(3, max(1, int(self.spin_max_tombe_stars.value())))
            self.preview_tombe_lbl.setText("★" * n_stars)
            tombe_border = rank_hex if show_rank else T["border_card"]
            self.preview_tombe_lbl.setStyleSheet(
                f"QLabel#ednCardPreviewTombe {{ color: #d97706; background: {T['bg_subtle']}; "
                f"border: 1px solid {tombe_border}; border-radius: 4px; padding: 1px 6px; "
                f"font-size: 11px; font-weight: 700; }}"
            )

        # Pictogrammes de spécialité
        show_icons = self.cb_icons.isChecked()
        self.preview_icons_lbl.setVisible(show_icons)
        if show_icons:
            icon_border = rank_hex if show_rank else T["border_card"]
            self.preview_icons_lbl.setStyleSheet(
                f"QLabel#ednCardPreviewIcons {{ color: {T['text_main']}; background: {T['bg_subtle']}; "
                f"border: 1px solid {icon_border}; border-radius: 4px; padding: 1px 6px; font-size: 12px; }}"
            )

        # Texte exemple + infobulles symboles
        if self.cb_symbol_tooltips.isChecked():
            tip_style = "border-bottom: 1px dotted #64748b; text-decoration: underline; text-decoration-style: dotted;"
            self.preview_text_lbl.setText(
                f"<b>Item 145 — Endocardite infectieuse :</b> "
                f"<span style='{tip_style}' title='Il faut / toujours'>☐</span> hémocultures + "
                f"<span style='{tip_style}' title='Échographie transthoracique'>ETT</span> avant "
                f"<span style='{tip_style}' title='Antibiothérapie'>ATB</span> ; "
                f"<span style='{tip_style}' title='Parfois / il est possible'>◊</span> "
                f"<span style='{tip_style}' title='Perte de conscience brève'>PDCB</span> si embolie"
            )
            self.preview_text_lbl.setToolTip("Infobulles actives : survolez ☐, ETT, ATB, ◊ ou PDCB pendant vos révisions.")
        else:
            self.preview_text_lbl.setText(
                "<b>Item 145 — Endocardite infectieuse :</b> "
                "☐ hémocultures + ETT avant ATB ; ◊ PDCB si embolie"
            )
            self.preview_text_lbl.setToolTip("")
        self.preview_text_lbl.setStyleSheet(
            f"QLabel#ednCardPreviewText {{ color: {T['text_main']}; font-size: 12.5px; "
            f"line-height: 1.4; background: transparent; border: none; }}"
        )

        # Bordure drapeau réel / virtuel / double drapeau
        show_flags = self.cb_flags.isChecked()
        real_color = None
        virtual_color = None
        if show_flags:
            if state in ("real_flag", "both"):
                real_color = FLAG_COLORS["flag1"]["hex"]
            elif state == "leech" and self.cb_again_flag.isChecked():
                leech_key = self.combo_flag_review_leech.currentData() or "flag2"
                real_color = FLAG_COLORS.get(leech_key, {}).get("hex", "#DD6B20")
            if state in ("new", "both") and self.cb_virtual_new_pc.isChecked():
                new_key = self.combo_flag_review_new.currentData() or "flag4"
                virtual_color = FLAG_COLORS.get(new_key, {}).get("hex", "#3182CE")

        inner_bg = T["bg_dialog"]
        if show_flags and self.cb_dual_flags_review.isChecked() and virtual_color and real_color:
            outer_bg = (
                f"qlineargradient(x1:0, y1:0, x2:1, y2:0, "
                f"stop:0 {virtual_color}, stop:0.499 {virtual_color}, "
                f"stop:0.501 {real_color}, stop:1 {real_color})"
            )
        else:
            active_color = real_color or virtual_color
            outer_bg = active_color if active_color else T["border_card"]

        self.preview_card_outer.setStyleSheet(
            f"QFrame#ednCardPreviewOuter {{ background: {outer_bg}; border: none; border-radius: 7px; }}"
        )
        self.preview_card_inner.setStyleSheet(
            f"QFrame#ednCardPreviewInner {{ background-color: {inner_bg}; border: none; border-radius: 5px; }}"
        )



    # ─────────────────────────────────────────────

    #  Tab 3 : Lier les cartes (Conditionnel et Responsive)

    # ─────────────────────────────────────────────



    def _build_linked_cards_tab(self) -> QWidget:

        T = self.T

        widget = QWidget()

        outer_layout = QVBoxLayout(widget)

        outer_layout.setContentsMargins(14, 14, 14, 14)

        outer_layout.setSpacing(10)

        outer_layout.addWidget(self._build_card_preview_panel())

        scroll = QScrollArea()

        scroll.setWidgetResizable(True)

        scroll.setFrameShape(QFrame.Shape.NoFrame)

        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")



        container = QWidget()
        container.setObjectName("scrollContent")
        container.setStyleSheet("QWidget#scrollContent { background: transparent; }")

        layout = QVBoxLayout(container)

        layout.setContentsMargins(0, 0, 4, 0)

        layout.setSpacing(10)



        # ── Groupe 1 : Liaison & Automatisation ──

        group_auto = QFrame()

        group_auto.setStyleSheet(f"""

            QFrame {{

                background-color: {T["bg_card"]};

                border: 1px solid {T["border_card"]};

                border-radius: 8px;

            }}

        """)

        ga_layout = QVBoxLayout(group_auto)

        ga_layout.setContentsMargins(14, 12, 14, 12)

        ga_layout.setSpacing(8)



        ga_layout.addWidget(make_selectable_label(f"<b style='color: {T['text_main']};'>Liaison et Automatisation dans l'Éditeur</b>"))



        self.cb_mirror_on_paste = QCheckBox("Proposer le lien miroir au collage de NID")

        self.cb_mirror_on_paste.setChecked(self.linked_cards_cfg.get("mirror_link_on_paste", True))

        self.cb_mirror_on_paste.setToolTip("Propose automatiquement de créer le lien retour réciproque (A ↔ B) dans l'éditeur après avoir collé un identifiant de note (NID).")

        ga_layout.addWidget(self.cb_mirror_on_paste)



        self.cb_desc_intelligent = QCheckBox("Description contextuelle intelligente")

        self.cb_desc_intelligent.setChecked(self.linked_cards_cfg.get("description_intelligente", True))

        self.cb_desc_intelligent.setToolTip("Génère un intitulé court pertinent pour les liens (ex: Signes, Traitements, Étiologies) au lieu d'insérer le texte brut complet du recto.")

        ga_layout.addWidget(self.cb_desc_intelligent)



        self.cb_suggestions = QCheckBox("Suggestions automatiques de liens")

        self.cb_suggestions.setChecked(self.linked_cards_cfg.get("suggestions_de_liens", True))

        self.cb_suggestions.setToolTip("Affiche en direct des suggestions de cartes associées pendant la saisie dans l'éditeur pour accélérer la création de liens.")

        ga_layout.addWidget(self.cb_suggestions)



        layout.addWidget(group_auto)



        # ── Groupe 2 : Recherche & Déclencheur ──

        group_trigger = QFrame()

        group_trigger.setStyleSheet(f"""

            QFrame {{

                background-color: {T["bg_card"]};

                border: 1px solid {T["border_card"]};

                border-radius: 8px;

            }}

        """)

        gt_layout = QVBoxLayout(group_trigger)

        gt_layout.setContentsMargins(14, 12, 14, 12)

        gt_layout.setSpacing(8)



        gt_layout.addWidget(make_selectable_label(f"<b style='color: {T['text_main']};'>Recherche Rapide & Fenêtre de Liaison</b>"))



        trigger_row = QHBoxLayout()

        trigger_row.addWidget(make_selectable_label(f"<b style='color: {T['text_main']};'>Mot-clé déclencheur dans l'éditeur :</b>"))

        self.edit_trigger = QLineEdit(self.linked_cards_cfg.get("gui_trigger", "nid:"))

        self.edit_trigger.setMaximumWidth(100)

        self.edit_trigger.setStyleSheet(f"""

            QLineEdit {{

                background: {T["bg_input"]};

                color: {T["text_main"]};

                border: 1px solid {T["border_input"]};

                border-radius: 4px;

                padding: 3px 8px;

                font-family: monospace;

                font-weight: bold;

            }}

            QLineEdit:hover, QLineEdit:focus {{

                border-color: {T["border_input_hover"]};

            }}

        """)

        self.edit_trigger.setToolTip("Texte saisi dans un champ de carte qui ouvre instantanément la boîte de recherche et de liaison (par défaut : nid:).")

        trigger_row.addWidget(self.edit_trigger)

        trigger_row.addStretch()

        gt_layout.addLayout(trigger_row)



        self.cb_gui_mirror = QCheckBox("Option 'Lien miroir' cochée par défaut dans la fenêtre")

        self.cb_gui_mirror.setChecked(self.linked_cards_cfg.get("gui_mirror_cb_state", True))

        self.cb_gui_mirror.setToolTip("Active par défaut la case 'Lien miroir' lors de l'ouverture de la boîte de recherche pour créer automatiquement le lien bidirectionnel.")

        gt_layout.addWidget(self.cb_gui_mirror)



        self.cb_gui_recto_only = QCheckBox("Rechercher uniquement dans le Recto par défaut")

        self.cb_gui_recto_only.setChecked(self.linked_cards_cfg.get("gui_recto_only_cb_state", False))

        self.cb_gui_recto_only.setToolTip("Limite la recherche de cartes cibles uniquement au champ Recto par défaut, ce qui accélère la sélection.")

        gt_layout.addWidget(self.cb_gui_recto_only)



        layout.addWidget(group_trigger)



        # ── Groupe 3 : Prévisualisation & Drapeaux Virtuels dans la Miniature ──

        group_preview = QFrame()

        group_preview.setStyleSheet(f"""

            QFrame {{

                background-color: {T["bg_card"]};

                border: 1px solid {T["border_card"]};

                border-radius: 8px;

            }}

        """)

        gp_layout = QVBoxLayout(group_preview)

        gp_layout.setContentsMargins(14, 12, 14, 12)

        gp_layout.setSpacing(8)



        gp_layout.addWidget(make_selectable_label(f"<b style='color: {T['text_main']};'>Prévisualisation au survol (Aperçu)</b>"))

        note_new_flag = make_selectable_label(
            f"<span style='font-size: 11.5px; color: {T['text_muted']};'>"
            "L'activation générale des drapeaux virtuels et la couleur des cartes <b>New</b> se règlent dans la section <b>Réglages Cartes</b>."
            "</span>"
        )
        gp_layout.addWidget(note_new_flag)

        self.flag_colors_widget = QWidget()
        self.flag_colors_widget.setObjectName("flagColorsContainer")
        self.flag_colors_widget.setStyleSheet("QWidget#flagColorsContainer { background: transparent; border: none; }")
        flag_colors_layout = QVBoxLayout(self.flag_colors_widget)
        flag_colors_layout.setContentsMargins(0, 0, 0, 0)
        flag_colors_layout.setSpacing(6)

        # Cartes Suspendues
        self.frame_flag_sus = QFrame()
        row_sus_layout = QHBoxLayout(self.frame_flag_sus)
        row_sus_layout.setContentsMargins(8, 4, 8, 4)
        row_sus_layout.setSpacing(8)

        lbl_sus = make_selectable_label(f"<span style='color: {T['text_main']};'>Cartes <b>Suspendues</b> (aperçu) :</span>")
        lbl_sus.setMinimumWidth(170)
        self.combo_flag_sus = NoWheelComboBox()
        for flag_id, label in ANKI_FLAGS:
            info = FLAG_COLORS.get(flag_id, {"hex": "#3182CE"})
            icon = create_color_icon(info["hex"])
            self.combo_flag_sus.addItem(icon, f" {label}", flag_id)
        current_sus = self.prefs.get("virtual_flag_color_suspended", "flag1")
        idx_sus = self.combo_flag_sus.findData(current_sus)
        if idx_sus >= 0:
            self.combo_flag_sus.setCurrentIndex(idx_sus)

        row_sus_layout.addWidget(lbl_sus)
        row_sus_layout.addStretch()
        row_sus_layout.addWidget(self.combo_flag_sus)
        flag_colors_layout.addWidget(self.frame_flag_sus)

        gp_layout.addWidget(self.flag_colors_widget)

        self.cb_preview_dual_flags = QCheckBox("Double drapeau en aperçu : virtuel (50% gauche) + réel (50% droit)")
        self.cb_preview_dual_flags.setChecked(self.prefs.get("previewDualFlags", False))
        self.cb_preview_dual_flags.setToolTip(
            "Pour les cartes qui ont un drapeau réel ET un statut virtuel (nouvelle ou suspendue),\n"
            "divise l'encadrement de l'aperçu en deux couleurs : drapeau virtuel à gauche (50%) et drapeau réel à droite (50%)."
        )
        gp_layout.addWidget(self.cb_preview_dual_flags)

        self.cb_show_preview_nav_bar = QCheckBox("Afficher la barre de navigation dans l'aperçu imbriqué (← Retour / Niveau)")
        self.cb_show_preview_nav_bar.setChecked(self.linked_cards_cfg.get("show_preview_nav_bar", True))
        self.cb_show_preview_nav_bar.setToolTip(
            "Si coché, affiche en haut de la miniature d'aperçu imbriqué le bouton « ← Retour » et l'indicateur de niveau."
        )
        gp_layout.addWidget(self.cb_show_preview_nav_bar)

        self.combo_flag_sus.currentIndexChanged.connect(
            lambda idx: self._update_flag_row_style(self.combo_flag_sus, self.frame_flag_sus)
        )
        self._update_flag_row_style(self.combo_flag_sus, self.frame_flag_sus)
        self._update_virtual_flags_state()



        layout.addWidget(group_preview)



        # ── Groupe 4 : Sections masquées dans la miniature au survol ──

        group_hidden = QFrame()

        group_hidden.setStyleSheet(f"""

            QFrame {{

                background-color: {T["bg_card"]};

                border: 1px solid {T["border_card"]};

                border-radius: 8px;

            }}

        """)

        gh_layout = QVBoxLayout(group_hidden)

        gh_layout.setContentsMargins(14, 12, 14, 12)

        gh_layout.setSpacing(8)



        gh_layout.addWidget(make_selectable_label(f"<b style='color: {T['text_main']};'>Éléments à Masquer dans la Miniature au Survol</b>"))



        hidden_sections = self.linked_cards_cfg.get("hidden_preview_sections", [

            "sourcesMegaContainer",

            "commentsMegaContainer",

            "tagsMegaContainer"

        ])



        target_fields = [

            ("sourcesMegaContainer", "Masquer les Sources"),

            ("commentsMegaContainer", "Masquer les Commentaires"),

            ("tagsMegaContainer", "Masquer les Tags"),

            ("cartesLieesMegaContainer", "Masquer les Cartes Liées"),

            ("erreursFaitesMegaContainer", "Masquer les Erreurs Précédentes"),

            ("mnemonicsMegaContainer", "Masquer les Mnémotechniques"),

            ("infoSupplementairesMegaContainer", "Masquer les Mots-clefs / Informations"),

        ]



        self.preview_section_cbs = {}

        for box_id, box_label in target_fields:

            cb = QCheckBox(box_label)

            cb.setChecked(box_id in hidden_sections)

            cb.setToolTip(f"Masque la section '{box_label.replace('Masquer les ', '')}' dans la miniature d'aperçu au survol.")

            gh_layout.addWidget(cb)

            self.preview_section_cbs[box_id] = cb



        layout.addWidget(group_hidden)



        layout.addStretch()

        scroll.setWidget(container)

        outer_layout.addWidget(scroll, 1)

        self.combo_preview_rank.currentIndexChanged.connect(lambda _i: self._update_card_preview())
        self.combo_preview_state.currentIndexChanged.connect(lambda _i: self._update_card_preview())
        self.cb_rank.stateChanged.connect(lambda _s: self._update_card_preview())
        self.cb_icons.stateChanged.connect(lambda _s: self._update_card_preview())
        self.cb_tombe_stars.stateChanged.connect(lambda _s: self._update_card_preview())
        self.spin_max_tombe_stars.valueChanged.connect(lambda _v: self._update_card_preview())
        self.cb_symbol_tooltips.stateChanged.connect(lambda _s: self._update_card_preview())
        self.cb_flags.stateChanged.connect(lambda _s: self._update_card_preview())
        self.cb_virtual_new_pc.stateChanged.connect(lambda _s: self._update_card_preview())
        self.combo_flag_review_new.currentIndexChanged.connect(lambda _i: self._update_card_preview())
        self.cb_dual_flags_review.stateChanged.connect(lambda _s: self._update_card_preview())
        self.cb_again_flag.stateChanged.connect(lambda _s: self._update_card_preview())
        self.combo_flag_review_leech.currentIndexChanged.connect(lambda _i: self._update_card_preview())

        self._update_card_preview()

        return widget

    def _build_card_preview_panel(self) -> QWidget:
        """Construit un panneau d'aperçu visuel en direct d'une carte exemple EDN."""
        T = self.T
        panel = QFrame()
        panel.setObjectName("ednCardPreviewPanel")
        panel.setStyleSheet(f"""
            QFrame#ednCardPreviewPanel {{
                background-color: {T["bg_card"]};
                border: 1px solid {T["border_card"]};
                border-radius: 8px;
            }}
        """)
        p_layout = QVBoxLayout(panel)
        p_layout.setContentsMargins(12, 10, 12, 10)
        p_layout.setSpacing(8)

        header = QHBoxLayout()
        header.setSpacing(8)
        title_lbl = QLabel("<b>Aperçu en direct</b>")
        title_lbl.setStyleSheet(f"color: {T['text_main']}; font-size: 12.5px; border: none; background: transparent;")
        header.addWidget(title_lbl)
        header.addStretch()

        self.combo_preview_rank = NoWheelComboBox()
        self.combo_preview_rank.addItem("Rang A", "A")
        self.combo_preview_rank.addItem("Rang B", "B")
        self.combo_preview_rank.addItem("Rang C", "C")
        self.combo_preview_rank.setToolTip("Choisir le rang simulé dans l'aperçu")
        header.addWidget(self.combo_preview_rank)

        self.combo_preview_state = NoWheelComboBox()
        self.combo_preview_state.addItem("Standard", "standard")
        self.combo_preview_state.addItem("Nouvelle carte", "new")
        self.combo_preview_state.addItem("Drapeau réel (Rouge)", "real_flag")
        self.combo_preview_state.addItem("Nouvelle + Drapeau réel", "both")
        self.combo_preview_state.addItem("Leech", "leech")
        self.combo_preview_state.setToolTip("Choisir l'état simulé de la carte dans l'aperçu")
        header.addWidget(self.combo_preview_state)
        p_layout.addLayout(header)

        self.preview_card_outer = QFrame()
        self.preview_card_outer.setObjectName("ednCardPreviewOuter")
        outer_lay = QVBoxLayout(self.preview_card_outer)
        outer_lay.setContentsMargins(2, 2, 2, 2)
        outer_lay.setSpacing(0)

        self.preview_card_inner = QFrame()
        self.preview_card_inner.setObjectName("ednCardPreviewInner")
        inner_lay = QHBoxLayout(self.preview_card_inner)
        inner_lay.setContentsMargins(0, 0, 0, 0)
        inner_lay.setSpacing(0)

        self.preview_rank_bar = QFrame()
        self.preview_rank_bar.setObjectName("ednCardPreviewRankBar")
        self.preview_rank_bar.setFixedWidth(10)
        inner_lay.addWidget(self.preview_rank_bar)

        content_col = QWidget()
        content_col.setObjectName("ednCardPreviewContent")
        content_col.setStyleSheet("QWidget#ednCardPreviewContent { background: transparent; border: none; }")
        c_lay = QVBoxLayout(content_col)
        c_lay.setContentsMargins(10, 8, 10, 10)
        c_lay.setSpacing(6)

        meta_row = QHBoxLayout()
        meta_row.setContentsMargins(0, 0, 0, 0)
        meta_row.setSpacing(6)

        self.preview_tombe_lbl = QLabel("★★★")
        self.preview_tombe_lbl.setObjectName("ednCardPreviewTombe")
        self.preview_tombe_lbl.setToolTip("Tombé : EDN 2024, EDN 2025, EDN 2026")
        meta_row.addWidget(self.preview_tombe_lbl)

        meta_row.addStretch()

        self.preview_icons_lbl = QLabel("🫀 🦠")
        self.preview_icons_lbl.setObjectName("ednCardPreviewIcons")
        self.preview_icons_lbl.setToolTip("Spécialités : Cardiologie, Infectiologie")
        meta_row.addWidget(self.preview_icons_lbl)

        c_lay.addLayout(meta_row)

        self.preview_text_lbl = QLabel()
        self.preview_text_lbl.setObjectName("ednCardPreviewText")
        self.preview_text_lbl.setWordWrap(True)
        self.preview_text_lbl.setTextFormat(Qt.TextFormat.RichText)
        c_lay.addWidget(self.preview_text_lbl)

        inner_lay.addWidget(content_col, 1)
        outer_lay.addWidget(self.preview_card_inner)
        p_layout.addWidget(self.preview_card_outer)

        return panel

    def _update_card_preview(self) -> None:
        """Met à jour l'aperçu visuel en direct selon les réglages courants."""
        if not hasattr(self, "preview_card_outer"):
            return
        T = self.T
        rank = self.combo_preview_rank.currentData() or "A"
        state = self.combo_preview_state.currentData() or "standard"

        rank_colors = {
            "A": getattr(self, "rank_color_a", DEFAULT_PREFS["rank_color_a"]),
            "B": getattr(self, "rank_color_b", DEFAULT_PREFS["rank_color_b"]),
            "C": getattr(self, "rank_color_c", DEFAULT_PREFS["rank_color_c"]),
        }
        rank_hex = rank_colors.get(rank, DEFAULT_PREFS["rank_color_a"])
        show_rank = self.cb_rank.isChecked()
        bar_color = rank_hex if show_rank else T["border_strong"]
        self.preview_rank_bar.setStyleSheet(
            f"QFrame#ednCardPreviewRankBar {{ background-color: {bar_color}; border: none; "
            f"border-top-left-radius: 5px; border-bottom-left-radius: 5px; }}"
        )

        # Étoiles "tombé"
        show_tombe = self.cb_tombe_stars.isChecked()
        self.preview_tombe_lbl.setVisible(show_tombe)
        if show_tombe:
            n_stars = min(3, max(1, int(self.spin_max_tombe_stars.value())))
            self.preview_tombe_lbl.setText("★" * n_stars)
            tombe_border = rank_hex if show_rank else T["border_card"]
            self.preview_tombe_lbl.setStyleSheet(
                f"QLabel#ednCardPreviewTombe {{ color: #d97706; background: {T['bg_subtle']}; "
                f"border: 1px solid {tombe_border}; border-radius: 4px; padding: 1px 6px; "
                f"font-size: 11px; font-weight: 700; }}"
            )

        # Pictogrammes de spécialité
        show_icons = self.cb_icons.isChecked()
        self.preview_icons_lbl.setVisible(show_icons)
        if show_icons:
            icon_border = rank_hex if show_rank else T["border_card"]
            self.preview_icons_lbl.setStyleSheet(
                f"QLabel#ednCardPreviewIcons {{ color: {T['text_main']}; background: {T['bg_subtle']}; "
                f"border: 1px solid {icon_border}; border-radius: 4px; padding: 1px 6px; font-size: 12px; }}"
            )

        # Texte exemple + infobulles symboles
        if self.cb_symbol_tooltips.isChecked():
            tip_style = "border-bottom: 1px dotted #64748b; text-decoration: underline; text-decoration-style: dotted;"
            self.preview_text_lbl.setText(
                f"<b>Item 145 — Endocardite infectieuse :</b> "
                f"<span style='{tip_style}' title='Il faut / toujours'>☐</span> hémocultures + "
                f"<span style='{tip_style}' title='Échographie transthoracique'>ETT</span> avant "
                f"<span style='{tip_style}' title='Antibiothérapie'>ATB</span> ; "
                f"<span style='{tip_style}' title='Parfois / il est possible'>◊</span> "
                f"<span style='{tip_style}' title='Perte de conscience brève'>PDCB</span> si embolie"
            )
            self.preview_text_lbl.setToolTip("Infobulles actives : survolez ☐, ETT, ATB, ◊ ou PDCB pendant vos révisions.")
        else:
            self.preview_text_lbl.setText(
                "<b>Item 145 — Endocardite infectieuse :</b> "
                "☐ hémocultures + ETT avant ATB ; ◊ PDCB si embolie"
            )
            self.preview_text_lbl.setToolTip("")
        self.preview_text_lbl.setStyleSheet(
            f"QLabel#ednCardPreviewText {{ color: {T['text_main']}; font-size: 12.5px; "
            f"line-height: 1.4; background: transparent; border: none; }}"
        )

        # Bordure drapeau réel / virtuel / double drapeau
        show_flags = self.cb_flags.isChecked()
        real_color = None
        virtual_color = None
        if show_flags:
            if state in ("real_flag", "both"):
                real_color = FLAG_COLORS["flag1"]["hex"]
            elif state == "leech" and self.cb_again_flag.isChecked():
                leech_key = self.combo_flag_review_leech.currentData() or "flag2"
                real_color = FLAG_COLORS.get(leech_key, {}).get("hex", "#DD6B20")
            if state in ("new", "both") and self.cb_virtual_new_pc.isChecked():
                new_key = self.combo_flag_review_new.currentData() or "flag4"
                virtual_color = FLAG_COLORS.get(new_key, {}).get("hex", "#3182CE")

        inner_bg = T["bg_dialog"]
        if show_flags and self.cb_dual_flags_review.isChecked() and virtual_color and real_color:
            outer_bg = (
                f"qlineargradient(x1:0, y1:0, x2:1, y2:0, "
                f"stop:0 {virtual_color}, stop:0.499 {virtual_color}, "
                f"stop:0.501 {real_color}, stop:1 {real_color})"
            )
        else:
            active_color = real_color or virtual_color
            outer_bg = active_color if active_color else T["border_card"]

        self.preview_card_outer.setStyleSheet(
            f"QFrame#ednCardPreviewOuter {{ background: {outer_bg}; border: none; border-radius: 7px; }}"
        )
        self.preview_card_inner.setStyleSheet(
            f"QFrame#ednCardPreviewInner {{ background-color: {inner_bg}; border: none; border-radius: 5px; }}"
        )



    def _is_linked_cards_active(self) -> bool:

        """Vérifie si le module 'Lier les cartes' est installé et activé."""

        if "linked_cards" in self.module_checkboxes:

            return self.module_checkboxes["linked_cards"].isChecked()

        status, _ = self._get_addon_status({

            "id": "445658251",

            "alt_ids": ["Anki_EDN_Lier_les_cartes", "445658251"],

            "module_id": "linked_cards"

        })

        return status == "installed_active"



    def _update_linked_cards_tab_visibility(self):
        """Affiche ou masque la section 'Lier les cartes' dans la barre latérale selon son statut actif."""
        is_active = self._is_linked_cards_active()
        nav_item = getattr(self, "_linked_cards_nav_item", None)
        if nav_item is not None:
            nav_item.setHidden(not is_active)
            if not is_active and getattr(self, "sidebar_list", None) is not None:
                if self.sidebar_list.currentRow() == 3:
                    self.sidebar_list.setCurrentRow(0)



    def _choose_rank_color(self, rank_letter: str):

        current_color = getattr(self, f"rank_color_{rank_letter.lower()}")

        color = QColorDialog.getColor(QColor(current_color), self, f"Choisir la couleur pour le Rang {rank_letter}")

        if color.isValid():

            hex_color = color.name()

            setattr(self, f"rank_color_{rank_letter.lower()}", hex_color)

            self._update_rank_row_style(rank_letter, hex_color)
            self._update_card_preview()



    def _reset_rank_color(self, rank_letter: str, default_hex: str):

        setattr(self, f"rank_color_{rank_letter.lower()}", default_hex)

        self._update_rank_row_style(rank_letter, default_hex)
        self._update_card_preview()



    def _update_rank_row_style(self, rank_letter: str, hex_color: str):
        T = self.T
        frame = getattr(self, f"frame_rank_{rank_letter.lower()}", None)
        btn = getattr(self, f"btn_rank_{rank_letter.lower()}", None)
        if frame:
            frame.setStyleSheet(f"""
                QFrame {{
                    background-color: transparent;
                    border: none;
                    border-bottom: 1px solid {T['sep_color']};
                }}
            """)
        if btn:
            btn.setText(f"  {hex_color.upper()}  ")
            text_color = "#ffffff" if is_dark_color(hex_color) else "#0f172a"
            border_btn = "#64748b" if T["dark"] else "#94a3b8"
            hover_border = "#94a3b8" if T["dark"] else "#475569"
            btn.setStyleSheet(f"""
                QPushButton {{
                    background-color: {hex_color};
                    color: {text_color};
                    border: 1px solid {border_btn};
                    border-radius: 4px;
                    padding: 4px 10px;
                    font-weight: bold;
                    font-family: monospace;
                    font-size: 11.5px;
                }}
                QPushButton:hover {{
                    border: 1px solid {hover_border};
                }}
            """)



    def _update_rank_state(self):

        rank_on = self.cb_rank.isChecked()

        self.rank_colors_widget.setEnabled(rank_on)



    def _update_flag_row_style(self, combo: QComboBox, frame: QFrame):
        T = self.T
        flag_id = combo.currentData()
        info = FLAG_COLORS.get(flag_id, {"hex": "#3182CE", "border": "#93C5FD"})
        hex_color = info["hex"]
        border_color = hex_to_rgba(hex_color, 0.55) if T["dark"] else info.get("border", hex_color)
        frame.setStyleSheet("QFrame { background-color: transparent; border: none; }")
        combo.setStyleSheet(f"""
            QComboBox {{
                border: 1.5px solid {border_color};
                border-radius: 5px;
                padding: 4px 10px;
                background: {T['bg_input']};
                color: {T['text_main']};
                font-weight: 600;
                min-height: 24px;
                min-width: 150px;
            }}
            QComboBox:hover {{
                border: 1.5px solid {hex_color};
                background: {T['bg_card_hover']};
            }}
            QComboBox:disabled {{
                background: {T['bg_subtle']};
                color: {T['text_muted']};
                border-color: {T['border']};
            }}
            QComboBox::drop-down {{
                border: none;
                width: 20px;
            }}
            QComboBox QAbstractItemView {{
                background-color: {T['bg_card']};
                color: {T['text_main']};
                selection-background-color: {T['accent']};
                selection-color: {T['accent_text']};
                border: 1px solid {T['border_card']};
            }}
        """)

    def _update_virtual_flags_state(self):
        vf_on = self.cb_flags.isChecked() if hasattr(self, "cb_flags") else True
        if hasattr(self, "flag_colors_widget"):
            self.flag_colors_widget.setEnabled(vf_on)
        if hasattr(self, "cb_preview_dual_flags"):
            self.cb_preview_dual_flags.setEnabled(vf_on)



    def reset_to_defaults(self):
        """Rétablit tous les réglages et couleurs par défaut."""
        from aqt.utils import askUser, tooltip

        if not askUser("Voulez-vous rétablir toutes les options et couleurs par défaut ?", parent=self):
            return

        # 1. Rétablir les réglages cartes
        self.cb_rank.setChecked(DEFAULT_PREFS["showRankBadge"])
        self.rank_color_a = DEFAULT_PREFS["rank_color_a"]
        self.rank_color_b = DEFAULT_PREFS["rank_color_b"]
        self.rank_color_c = DEFAULT_PREFS["rank_color_c"]
        self._update_rank_row_style("A", self.rank_color_a)
        self._update_rank_row_style("B", self.rank_color_b)
        self._update_rank_row_style("C", self.rank_color_c)
        self._update_rank_state()

        self.cb_icons.setChecked(DEFAULT_PREFS["showSpecialtyIcon"])
        self.cb_icons_mobile.setChecked(DEFAULT_PREFS["showSpecialtyIconMobile"])
        self.cb_tombe_stars.setChecked(DEFAULT_PREFS["showTombeStars"])
        self.cb_tombe_stars_mobile.setChecked(DEFAULT_PREFS["showTombeStarsMobile"])
        self.spin_max_tombe_stars.setValue(DEFAULT_PREFS["maxTombeStars"])
        if hasattr(self, "_update_tombe_stars_state"):
            self._update_tombe_stars_state()

        self.cb_flags.setChecked(DEFAULT_PREFS["showFlagBorders"])
        self.cb_virtual_new_pc.setChecked(DEFAULT_PREFS["virtualBlueFlagForNewCards"])
        self.cb_virtual_new_mobile.setChecked(DEFAULT_PREFS["virtualBlueFlagForNewCardsMobile"])
        idx_rev_new = self.combo_flag_review_new.findData(DEFAULT_PREFS["virtual_flag_color_new"])
        if idx_rev_new >= 0:
            self.combo_flag_review_new.setCurrentIndex(idx_rev_new)
        self._update_flag_row_style(self.combo_flag_review_new, self.frame_flag_review_new)
        self.cb_dual_flags_review.setChecked(DEFAULT_PREFS.get("reviewDualFlags", False))
        if hasattr(self, "_update_review_new_state"):
            self._update_review_new_state()

        self.cb_again_flag.setChecked(DEFAULT_PREFS["flagAgainEnabled"])
        self.spin_again_count.setValue(DEFAULT_PREFS["flagAgainCount"])
        idx_rev_leech = self.combo_flag_review_leech.findData(DEFAULT_PREFS.get("virtual_flag_color_leech", "flag2"))
        if idx_rev_leech >= 0:
            self.combo_flag_review_leech.setCurrentIndex(idx_rev_leech)
        self._update_flag_row_style(self.combo_flag_review_leech, self.frame_flag_review_leech)
        if hasattr(self, "_update_again_state"):
            self._update_again_state()

        self.cb_clean_duplicate_line_breaks.setChecked(DEFAULT_PREFS.get("cleanDuplicateLineBreaks", True))
        self.cb_auto_line_break_linked_cards.setChecked(DEFAULT_PREFS.get("autoLineBreakLinkedCards", True))
        self.cb_auto_capitalize_fields.setChecked(DEFAULT_PREFS.get("autoCapitalizeFields", True))
        self.cb_auto_capitalize_linked_cards.setChecked(DEFAULT_PREFS.get("autoCapitalizeLinkedCards", True))
        self.cb_clean_clipboard_formatting.setChecked(DEFAULT_PREFS.get("cleanClipboardFormatting", True))
        self.cb_symbol_tooltips.setChecked(DEFAULT_PREFS.get("showSymbolTooltips", True))

        # 2. Rétablir Outils & Maintenance
        if hasattr(self, "cb_enable_unlock_item"):
            self.cb_enable_unlock_item.setChecked(DEFAULT_PREFS.get("enableUnlockItemTool", True))
        for _qa_attr in (
            "cb_qa_browse",
            "cb_qa_unsuspend_a",
            "cb_qa_unsuspend_all",
            "cb_qa_scaffold",
            "cb_qa_ordered_start",
            "cb_qa_sort_toggle",
            "cb_qa_ordered_options",
        ):
            if hasattr(self, _qa_attr):
                getattr(self, _qa_attr).setChecked(True)
        if hasattr(self, "cb_mw_browser"):
            self.cb_mw_browser.setChecked(True)
        if hasattr(self, "cb_mw_add_cards"):
            self.cb_mw_add_cards.setChecked(True)
        if hasattr(self, "cb_mw_edit_current"):
            self.cb_mw_edit_current.setChecked(False)
        if hasattr(self, "cb_protect_user_edits"):
            self.cb_protect_user_edits.setChecked(False)
        if hasattr(self, "cb_fsrs_checker"):
            self.cb_fsrs_checker.setChecked(True)
        if hasattr(self, "spin_fsrs_weeks"):
            self.spin_fsrs_weeks.setValue(3)
        if hasattr(self, "cb_fsrs_was_optimal"):
            self.cb_fsrs_was_optimal.setChecked(False)
        if hasattr(self, "_update_fsrs_state"):
            self._update_fsrs_state()
        if hasattr(self, "cb_auto_bullet"):
            self.cb_auto_bullet.setChecked(True)
        if hasattr(self, "cb_editor_symbols_btn"):
            self.cb_editor_symbols_btn.setChecked(True)

        # 3. Rétablir Lier les cartes
        self.cb_mirror_on_paste.setChecked(DEFAULT_LINKED_CARDS_CONFIG["mirror_link_on_paste"])
        self.cb_desc_intelligent.setChecked(DEFAULT_LINKED_CARDS_CONFIG["description_intelligente"])
        self.cb_suggestions.setChecked(DEFAULT_LINKED_CARDS_CONFIG["suggestions_de_liens"])
        self.edit_trigger.setText(DEFAULT_LINKED_CARDS_CONFIG["gui_trigger"])
        self.cb_gui_mirror.setChecked(DEFAULT_LINKED_CARDS_CONFIG["gui_mirror_cb_state"])
        self.cb_gui_recto_only.setChecked(DEFAULT_LINKED_CARDS_CONFIG["gui_recto_only_cb_state"])
        self.cb_show_preview_nav_bar.setChecked(DEFAULT_LINKED_CARDS_CONFIG["show_preview_nav_bar"])

        idx_sus = self.combo_flag_sus.findData(DEFAULT_PREFS["virtual_flag_color_suspended"])
        if idx_sus >= 0:
            self.combo_flag_sus.setCurrentIndex(idx_sus)
        self._update_flag_row_style(self.combo_flag_sus, self.frame_flag_sus)
        self.cb_preview_dual_flags.setChecked(DEFAULT_PREFS.get("previewDualFlags", False))
        self._update_virtual_flags_state()

        default_hiddens = set(DEFAULT_LINKED_CARDS_CONFIG["hidden_preview_sections"])
        for box_id, cb in self.preview_section_cbs.items():
            cb.setChecked(box_id in default_hiddens)

        self._update_card_preview()
        tooltip("Valeurs par défaut rétablies. Cliquez sur Enregistrer pour appliquer.", parent=self)



    def save_and_apply(self):

        """Applique les installations, réactivations, et sauvegarde les préférences."""

        mgr = getattr(mw, "addonManager", None) if mw else None



        addons_to_install = []
        addons_to_enable = []
        addons_to_disable = []
        restart_needed = False

        for row in self.addon_rows:
            item = row["item"]
            cb = row["checkbox"]
            status = row["status"]
            matched_id = row["matched_id"]

            if cb.isChecked():
                if status == "not_installed":
                    aid = item.get("id")
                    if not aid or not str(aid).isdigit():
                        for alt in item.get("alt_ids", []):
                            if alt and str(alt).isdigit():
                                aid = alt
                                break
                    if aid and str(aid).isdigit() and mgr:
                        addons_to_install.append((int(aid), item["name"]))
                elif status == "installed_disabled":
                    if mgr and hasattr(mgr, "toggleEnabled") and matched_id:
                        addons_to_enable.append(matched_id)
            else:
                if status == "installed_active" and matched_id:
                    mod_id = item.get("module_id")
                    if mod_id:
                        set_module_enabled(mod_id, False)
                        restart_needed = True
                    elif mgr and hasattr(mgr, "toggleEnabled"):
                        addons_to_disable.append(matched_id)

            mod_id = item.get("module_id")
            if mod_id:
                set_module_enabled(mod_id, cb.isChecked())

        for aid in addons_to_enable:
            try:
                mgr.toggleEnabled(aid, enable=True)
                restart_needed = True
            except Exception:
                pass

        for aid in addons_to_disable:
            try:
                mgr.toggleEnabled(aid, enable=False)
                restart_needed = True
            except Exception:
                pass

        if addons_to_install and mgr:
            try:
                from aqt.addons import download_addons
                ids_to_dl = [aid for aid, _ in addons_to_install]

                def _batch_done(log):
                    if any(str(aid) == "2040501954" for aid, _ in addons_to_install):
                        try:
                            import_edn_symbols(force=True)
                        except Exception:
                            pass
                    try:
                        from aqt.utils import tooltip
                        tooltip(
                            f"Téléchargement de {len(ids_to_dl)} extension(s) terminé. Redémarrez Anki pour les activer.",
                            period=4500,
                            parent=mw,
                        )
                    except Exception:
                        pass

                download_addons(mw, mgr, ids_to_dl, _batch_done)
                restart_needed = True
            except Exception as e:
                print(f"[EDN Settings] Erreur installation batch add-ons: {e}")



        # Sauvegarde Réglages Cartes

        self.prefs["showRankBadge"] = self.cb_rank.isChecked()

        self.prefs["rank_color_a"] = self.rank_color_a

        self.prefs["rank_color_b"] = self.rank_color_b

        self.prefs["rank_color_c"] = self.rank_color_c

        self.prefs["showSpecialtyIcon"] = self.cb_icons.isChecked()

        self.prefs["showSpecialtyIconMobile"] = self.cb_icons_mobile.isChecked()

        self.prefs["showTombeStars"] = self.cb_tombe_stars.isChecked()

        self.prefs["showTombeStarsMobile"] = self.cb_tombe_stars_mobile.isChecked()

        self.prefs["maxTombeStars"] = self.spin_max_tombe_stars.value()

        self.prefs["showFlagBorders"] = self.cb_flags.isChecked()

        self.prefs["virtualBlueFlagForNewCards"] = self.cb_virtual_new_pc.isChecked()

        self.prefs["virtualBlueFlagForNewCardsMobile"] = self.cb_virtual_new_mobile.isChecked()

        self.prefs["virtual_flag_color_new"] = self.combo_flag_review_new.currentData()

        self.prefs["reviewDualFlags"] = self.cb_dual_flags_review.isChecked()

        self.prefs["flagAgainEnabled"] = self.cb_again_flag.isChecked()

        self.prefs["flagAgainCount"] = self.spin_again_count.value()

        self.prefs["virtual_flag_color_leech"] = self.combo_flag_review_leech.currentData()

        self.prefs["virtual_flag_color_suspended"] = self.combo_flag_sus.currentData()

        self.prefs["previewDualFlags"] = self.cb_preview_dual_flags.isChecked()

        self.prefs["cleanDuplicateLineBreaks"] = self.cb_clean_duplicate_line_breaks.isChecked()

        self.prefs["autoLineBreakLinkedCards"] = self.cb_auto_line_break_linked_cards.isChecked()

        self.prefs["autoCapitalizeFields"] = self.cb_auto_capitalize_fields.isChecked()

        self.prefs["autoCapitalizeLinkedCards"] = self.cb_auto_capitalize_linked_cards.isChecked()

        self.prefs["cleanClipboardFormatting"] = self.cb_clean_clipboard_formatting.isChecked()

        self.prefs["showSymbolTooltips"] = self.cb_symbol_tooltips.isChecked()

        if hasattr(self, "cb_enable_unlock_item"):

            self.prefs["enableUnlockItemTool"] = self.cb_enable_unlock_item.isChecked()



        save_prefs(self.prefs)

        _push_prefs_to_webview()
        try:
            if mw and getattr(mw, "state", None) == "review" and getattr(mw, "reviewer", None) and mw.reviewer.card:
                if hasattr(mw.reviewer, "_redraw_current_card"):
                    mw.reviewer._redraw_current_card()
        except Exception:
            pass

        try:

            from .unlock_item import set_unlock_item_menu_visibility

            set_unlock_item_menu_visibility(self.prefs.get("enableUnlockItemTool", True))

            if mw and getattr(mw, "state", None) == "deckBrowser" and getattr(mw, "deckBrowser", None):

                mw.deckBrowser.refresh()

        except Exception:

            pass

        # Sauvegarde visibilité encadré Actions rapides EDN
        try:
            try:
                from .filtered_decks import load_filtered_decks_settings, save_filtered_decks_settings
            except Exception:
                from filtered_decks import load_filtered_decks_settings, save_filtered_decks_settings
            fd_settings = load_filtered_decks_settings()
            qa_map = {
                "quick_actions_show_browse": "cb_qa_browse",
                "quick_actions_show_unsuspend_a": "cb_qa_unsuspend_a",
                "quick_actions_show_unsuspend_all": "cb_qa_unsuspend_all",
                "quick_actions_show_scaffold_learn_now": "cb_qa_scaffold",
                "quick_actions_show_ordered_start": "cb_qa_ordered_start",
                "quick_actions_show_sort_toggle": "cb_qa_sort_toggle",
                "quick_actions_show_ordered_options": "cb_qa_ordered_options",
            }
            for cfg_key, attr_name in qa_map.items():
                if hasattr(self, attr_name):
                    fd_settings[cfg_key] = bool(getattr(self, attr_name).isChecked())
            save_filtered_decks_settings(fd_settings)
            if mw and getattr(mw, "state", None) == "overview" and getattr(mw, "overview", None):
                mw.overview.refresh()
        except Exception as e:
            print(f"[EDN Settings] Erreur sauvegarde actions rapides EDN: {e}")



        # Sauvegarde Multi-fenêtres dans la configuration partagée EDN



        try:



            mw_updates = {



                "browser": self.cb_mw_browser.isChecked(),



                "add_cards": self.cb_mw_add_cards.isChecked(),



                "edit_current": self.cb_mw_edit_current.isChecked(),



            }



            set_multi_window_config(mw_updates)



        except Exception as e:



            print(f"[EDN Settings] Erreur sauvegarde multi_window: {e}")



        # Sauvegarde Protection AnkiCollab

        try:

            set_protect_user_edits_enabled(self.cb_protect_user_edits.isChecked())

        except Exception as e:

            print(f"[EDN Settings] Erreur sauvegarde protection: {e}")



        # Sauvegarde FSRS & Outils Redaction

        try:

            edn_cfg = get_config()

            if hasattr(self, "spin_fsrs_weeks"):

                edn_cfg["fsrs_reminder_interval_weeks"] = self.spin_fsrs_weeks.value()

            if hasattr(self, "cb_fsrs_was_optimal"):

                edn_cfg["fsrs_last_was_optimal"] = self.cb_fsrs_was_optimal.isChecked()

            if hasattr(self, "cb_auto_bullet"):

                edn_cfg["auto_bullet_in_editor"] = self.cb_auto_bullet.isChecked()

            if hasattr(self, "cb_editor_symbols_btn"):

                edn_cfg["show_editor_symbols_button"] = self.cb_editor_symbols_btn.isChecked()

            save_config(edn_cfg)

            if hasattr(self, "cb_fsrs_checker"):

                set_module_enabled("fsrs_checker", self.cb_fsrs_checker.isChecked())

        except Exception as e:

            print(f"[EDN Settings] Erreur sauvegarde FSRS/Redaction: {e}")







        # Sauvegarde Lier les cartes

        hiddens = [box_id for box_id, cb in self.preview_section_cbs.items() if cb.isChecked()]

        linked_updates = {

            "mirror_link_on_paste": self.cb_mirror_on_paste.isChecked(),

            "description_intelligente": self.cb_desc_intelligent.isChecked(),

            "suggestions_de_liens": self.cb_suggestions.isChecked(),

            "gui_trigger": self.edit_trigger.text().strip() or "nid:",

            "gui_mirror_cb_state": self.cb_gui_mirror.isChecked(),

            "gui_recto_only_cb_state": self.cb_gui_recto_only.isChecked(),

            "hidden_preview_sections": hiddens,

            "show_preview_nav_bar": self.cb_show_preview_nav_bar.isChecked(),

        }

        self._save_linked_cards_config(linked_updates)



        self.accept()

        needs_restart = restart_needed or getattr(self, "restart_needed", False) or bool(addons_to_enable) or bool(addons_to_disable)
        if needs_restart:
            parts = ["Préférences Anki EDN enregistrées."]
            if addons_to_enable:
                parts.append(f"{len(addons_to_enable)} extension(s) réactivée(s).")
            if addons_to_disable:
                parts.append(f"{len(addons_to_disable)} extension(s) désactivée(s).")
            parts.append("Veuillez redémarrer Anki pour finaliser les changements d'extensions.")
            from aqt.utils import showInfo
            showInfo("\n\n".join(parts), title="Paramètres Anki EDN", parent=mw)
        else:
            from aqt.utils import tooltip
            tooltip("Préférences Anki EDN enregistrées.", period=3000, parent=mw)



    def open_shortcuts_dialog(self):

        """Ouvre la configuration des raccourcis."""

        try:

            from .shortcuts_dialog import ShortcutsDialog

        except ImportError:

            from shortcuts_dialog import ShortcutsDialog

        dialog = ShortcutsDialog(self)

        dialog.exec()

    def _on_repair_nid_clicked(self) -> None:
        """Lance manuellement la réparation des NID depuis l'onglet des préférences."""
        try:
            try:
                from .nid_repair import migrate_nids
            except ImportError:
                try:
                    from nid_repair import migrate_nids
                except ImportError:
                    from Anki_EDN_Installer.nid_repair import migrate_nids
            migrate_nids(silent=False)
        except Exception as e:
            from aqt.utils import showCritical
            showCritical(f"Erreur lors de la réparation des NID :\n{str(e)}", parent=self)

