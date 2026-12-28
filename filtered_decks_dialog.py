"""
Dialogue graphique pour le générateur de paquets filtrés Anki EDN.
Design sobre, minimaliste et sans emojis, conforme aux règles globales.
"""

from typing import Dict, Any, List, Optional, Tuple
from aqt import mw
from aqt.qt import *
from aqt.utils import showInfo, showWarning, askUser, tooltip

from .filtered_decks import (
    ROOT_DECK_NAME,
    ORDER_SMART_SORT,
    ITEM_SORT_NUMBER,
    ITEM_SORT_CARDS_DESC,
    ITEM_SORT_RATIO_UNSUSPENDED,
    ITEM_SORT_RATIO_TOTAL,
    ORDERED_MINDMAP_OFF,
    ORDERED_MINDMAP_AFTER,
    ORDERED_MINDMAP_BEFORE,
    ORDERED_MINDMAP_BOTH,
    VALID_ORDERED_MINDMAP_MODES,
    resolve_item_sort_mode,
    normalize_tag_key,
    sort_specialties_by_priority,
    analyze_edn_curriculum,
    generate_filtered_hierarchy,
    empty_all_edn_filtered_decks,
    rebuild_all_edn_filtered_decks,
    delete_all_edn_filtered_decks,
    get_edn_filtered_deck_ids,
    get_edn_deck_and_config,
    sync_hierarchy_deck_options,
    load_filtered_decks_settings,
    save_filtered_decks_settings
)
from .logger import log, log_error
from .ui_theme import (
    build_tooltip_qss,
    clamp_dialog_size,
    get_edn_palette,
    is_dark_mode as _ui_is_dark_mode,
)


class CurriculumTreeWidgetItem(QTreeWidgetItem):
    """Élément d'arborescence pour spécialités, items qualifiés et sous-parties avec tri naturel."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.is_specialty: bool = True
        self.is_subtag: bool = False
        self.has_subtags: bool = False
        self.item_tag: str = ""
        self.spec_cards: int = 0
        self.subtag_data: Optional[Dict[str, Any]] = None

    def __lt__(self, other: "QTreeWidgetItem") -> bool:
        tree = self.treeWidget()
        col = tree.sortColumn() if tree else 0
        if getattr(self, "is_specialty", False) and getattr(other, "is_specialty", False) and col == 0:
            sp1 = self.data(0, Qt.ItemDataRole.UserRole)
            sp2 = other.data(0, Qt.ItemDataRole.UserRole)
            if sp1 == "ECOS" and sp2 != "ECOS":
                return True
            if sp2 == "ECOS" and sp1 != "ECOS":
                return False
        val1 = self.data(col, Qt.ItemDataRole.UserRole)
        val2 = other.data(col, Qt.ItemDataRole.UserRole)
        if val1 is not None and val2 is not None:
            try:
                return val1 < val2
            except TypeError:
                pass
        return super().__lt__(other)


class NoWheelComboBox(QComboBox):
    """QComboBox ignorant la molette pour éviter les déréglages accidentels au trackpad."""

    def wheelEvent(self, event: QWheelEvent):
        event.ignore()


class NoWheelSpinBox(QSpinBox):
    """QSpinBox ignorant la molette pour éviter les déréglages accidentels au trackpad."""

    def wheelEvent(self, event: QWheelEvent):
        event.ignore()


class PriorityCurriculumTreeWidget(QTreeWidget):
    """Arborescence supportant le réordonnancement par glisser-déposer des matières racines."""

    specialtyOrderChanged = pyqtSignal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._priority_mode: bool = False

    def set_priority_mode(self, enabled: bool):
        """Active ou désactive le glisser-déposer interne pour les matières."""
        self._priority_mode = bool(enabled)
        if self._priority_mode:
            self.setDragEnabled(True)
            self.setAcceptDrops(True)
            self.setDropIndicatorShown(True)
            self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
            self.setDefaultDropAction(Qt.DropAction.MoveAction)
        else:
            self.setDragEnabled(False)
            self.setAcceptDrops(False)
            self.setDropIndicatorShown(False)
            self.setDragDropMode(QAbstractItemView.DragDropMode.NoDragDrop)

    def dragMoveEvent(self, event):
        """N'autorise le déplacement que pour les spécialités racines en mode priorité."""
        if not self._priority_mode:
            event.ignore()
            return
        dragged = self.currentItem()
        if not dragged or not getattr(dragged, "is_specialty", False) or dragged.parent() is not None:
            event.ignore()
            return
        super().dragMoveEvent(event)

    def dropEvent(self, event):
        """Déplace manuellement l'élément top-level sans recourir à InternalMove Qt pour préserver la sous-classe."""
        if not self._priority_mode:
            event.ignore()
            return
        dragged = self.currentItem()
        if not dragged or not getattr(dragged, "is_specialty", False) or dragged.parent() is not None:
            event.ignore()
            return

        src_index = self.indexOfTopLevelItem(dragged)
        if src_index < 0:
            event.ignore()
            return

        pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
        target_item = self.itemAt(pos)
        while target_item is not None and target_item.parent() is not None:
            target_item = target_item.parent()

        drop_pos = self.dropIndicatorPosition()
        count = self.topLevelItemCount()

        if target_item is None or drop_pos == QAbstractItemView.DropIndicatorPosition.OnViewport:
            target_index = count - 1
        else:
            dst_index = self.indexOfTopLevelItem(target_item)
            if dst_index < 0:
                event.ignore()
                return
            if drop_pos == QAbstractItemView.DropIndicatorPosition.AboveItem:
                target_index = dst_index if src_index > dst_index else dst_index - 1
            else:
                target_index = dst_index + 1 if src_index > dst_index else dst_index
            target_index = max(0, min(count - 1, target_index))

        if target_index != src_index:
            was_expanded = dragged.isExpanded()
            taken = self.takeTopLevelItem(src_index)
            if taken is not None:
                self.insertTopLevelItem(target_index, taken)
                taken.setExpanded(was_expanded)
                self.setCurrentItem(taken)
                new_order = [
                    self.topLevelItem(i).data(0, Qt.ItemDataRole.UserRole)
                    for i in range(self.topLevelItemCount())
                ]
                self.specialtyOrderChanged.emit([sp for sp in new_order if sp])

        # IgnoreAction empêche QAbstractItemView::startDrag de supprimer l'élément après le drop manuel
        event.setDropAction(Qt.DropAction.IgnoreAction)
        event.accept()



def get_theme_colors(is_dark: bool) -> dict:
    """Retourne la palette de couleurs unifiée conforme aux thèmes clair et sombre d'Anki."""
    p = get_edn_palette(is_dark)
    if is_dark:
        return {
            "is_dark": True,
            "bg_window": p["bg_dialog"],
            "bg_card": p["bg_card"],
            "bg_subtle": p["bg_subtle"],
            "bg_hover": p["bg_hover"],
            "text_primary": p["text_main"],
            "text_secondary": p["text_muted"],
            "text_muted": p["text_muted"],
            "border": p["border"],
            "border_subtle": "#30323a",
            "accent": p["accent"],
            "accent_hover": p["accent_hover"],
            "accent_subtle": "#162740",
            "accent_text": p["accent_text"],
            "danger": p["danger"],
            "danger_bg": "#391b1e",
            "danger_border": "#5c2428",
            "selection_bg": "#1c385c",
            "selection_text": "#79b8ff",
            "focus_ring": p["accent_hover"],
            "pill_bg": "#253346",
            "pill_text": p["accent_link"],
            "pill_border": "#314563",
            "subtag_text": p["text_muted"],
            "tooltip_bg": p["tooltip_bg"],
            "tooltip_text": p["tooltip_text"],
            "tooltip_border": p["tooltip_border"],
        }
    return {
        "is_dark": False,
        "bg_window": p["bg_dialog"],
        "bg_card": p["bg_card"],
        "bg_subtle": p["bg_subtle"],
        "bg_hover": p["bg_hover"],
        "text_primary": p["text_main"],
        "text_secondary": p["text_muted"],
        "text_muted": p["text_muted"],
        "border": p["border"],
        "border_subtle": "#f1f5f9",
        "accent": p["accent"],
        "accent_hover": p["accent_hover"],
        "accent_subtle": "#eff6ff",
        "accent_text": p["accent_text"],
        "danger": p["danger"],
        "danger_bg": p["danger_bg"],
        "danger_border": "#fecaca",
        "selection_bg": "#eff6ff",
        "selection_text": p["accent"],
        "focus_ring": p["accent"],
        "pill_bg": "#f0f7ff",
        "pill_text": p["accent"],
        "pill_border": "#bae6fd",
        "subtag_text": p["text_muted"],
        "tooltip_bg": p["tooltip_bg"],
        "tooltip_text": p["tooltip_text"],
        "tooltip_border": p["tooltip_border"],
    }


def build_dialog_stylesheet(c: dict) -> str:
    """Génère la feuille de style QSS scopée sous QDialog#filteredDecksDialog."""
    return f"""
    QDialog#filteredDecksDialog {{
        background-color: {c['bg_window']};
        color: {c['text_primary']};
        font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
        font-size: 13px;
    }}
    QDialog#filteredDecksDialog QLabel {{
        color: {c['text_primary']};
        background: transparent;
    }}
    QDialog#filteredDecksDialog QGroupBox {{
        background-color: {c['bg_card']};
        border: 1px solid {c['border']};
        border-radius: 8px;
        margin-top: 14px;
        padding: 14px;
        padding-top: 18px;
        color: {c['text_primary']};
        font-weight: 600;
        font-size: 13px;
    }}
    QDialog#filteredDecksDialog QGroupBox::title {{
        subcontrol-origin: margin;
        left: 12px;
        padding: 0 6px;
        color: {c['accent']};
        font-weight: 600;
    }}
    QDialog#filteredDecksDialog QTreeWidget {{
        background-color: {c['bg_card']};
        color: {c['text_primary']};
        border: 1px solid {c['border']};
        border-radius: 6px;
        padding: 2px;
    }}
    QDialog#filteredDecksDialog QTreeWidget:focus {{
        border: 1px solid {c['focus_ring']};
    }}
    QDialog#filteredDecksDialog QTreeWidget::item {{
        padding: 6px 4px;
        border-bottom: 1px solid {c['border_subtle']};
    }}
    QDialog#filteredDecksDialog QTreeWidget::item:hover {{
        background-color: {c['bg_subtle']};
    }}
    QDialog#filteredDecksDialog QTreeWidget::item:selected {{
        background-color: {c['selection_bg']};
        color: {c['selection_text']};
    }}
    QDialog#filteredDecksDialog QHeaderView::section {{
        background-color: {c['bg_subtle']};
        color: {c['text_secondary']};
        padding: 6px 10px;
        border: none;
        border-right: 1px solid {c['border']};
        border-bottom: 1px solid {c['border']};
        font-weight: 600;
        font-size: 12px;
    }}
    QDialog#filteredDecksDialog QLineEdit {{
        background-color: {c['bg_card']};
        color: {c['text_primary']};
        border: 1px solid {c['border']};
        border-radius: 6px;
        padding: 6px 10px;
        min-height: 20px;
        selection-background-color: {c['selection_bg']};
        selection-color: {c['selection_text']};
    }}
    QDialog#filteredDecksDialog QLineEdit:focus {{
        border: 1px solid {c['focus_ring']};
    }}
    QDialog#filteredDecksDialog QComboBox,
    QDialog#filteredDecksDialog QSpinBox {{
        background-color: {c['bg_card']};
        color: {c['text_primary']};
        border: 1px solid {c['border']};
        border-radius: 6px;
        padding: 5px 10px;
        min-height: 20px;
    }}
    QDialog#filteredDecksDialog QComboBox:focus,
    QDialog#filteredDecksDialog QSpinBox:focus {{
        border: 1px solid {c['focus_ring']};
    }}
    QDialog#filteredDecksDialog QComboBox::drop-down {{
        border: none;
        width: 20px;
    }}
    QDialog#filteredDecksDialog QComboBox QAbstractItemView {{
        background-color: {c['bg_card']};
        color: {c['text_primary']};
        border: 1px solid {c['border']};
        selection-background-color: {c['selection_bg']};
        selection-color: {c['selection_text']};
    }}
    QDialog#filteredDecksDialog QRadioButton,
    QDialog#filteredDecksDialog QCheckBox {{
        color: {c['text_primary']};
        spacing: 8px;
        background: transparent;
    }}
    QDialog#filteredDecksDialog QRadioButton::indicator,
    QDialog#filteredDecksDialog QCheckBox::indicator {{
        width: 16px;
        height: 16px;
    }}
    QDialog#filteredDecksDialog QPushButton {{
        background-color: {c['bg_card']};
        color: {c['text_primary']};
        border: 1px solid {c['border']};
        border-radius: 6px;
        padding: 6px 14px;
        font-weight: 500;
        font-size: 12.5px;
    }}
    QDialog#filteredDecksDialog QPushButton:hover {{
        background-color: {c['bg_subtle']};
        border-color: {c['border']};
    }}
    QDialog#filteredDecksDialog QPushButton:pressed {{
        background-color: {c['bg_hover']};
    }}
    QDialog#filteredDecksDialog QPushButton:disabled {{
        color: {c['text_muted']};
        background-color: {c['bg_subtle']};
        opacity: 0.6;
    }}
    QDialog#filteredDecksDialog QPushButton#ToolBtn {{
        padding: 4px 10px;
        font-size: 11.5px;
        background-color: {c['bg_subtle']};
    }}
    QDialog#filteredDecksDialog QPushButton#ToolBtn:hover {{
        background-color: {c['bg_hover']};
    }}
    QDialog#filteredDecksDialog QPushButton#PrimaryButton {{
        background-color: {c['accent']};
        color: {c['accent_text']};
        border: 1px solid {c['accent']};
        font-weight: 600;
        padding: 8px 18px;
    }}
    QDialog#filteredDecksDialog QPushButton#PrimaryButton:hover {{
        background-color: {c['accent_hover']};
        border-color: {c['accent_hover']};
    }}
    QDialog#filteredDecksDialog QPushButton#SecondaryAccentButton {{
        background-color: {c['accent_subtle']};
        color: {c['pill_text']};
        border: 1px solid {c['pill_border']};
        font-weight: 600;
        padding: 5px 12px;
    }}
    QDialog#filteredDecksDialog QPushButton#SecondaryAccentButton:hover {{
        background-color: {c['pill_bg']};
        border-color: {c['accent']};
    }}
    QDialog#filteredDecksDialog QPushButton#DangerButton {{
        background-color: {c['danger_bg']};
        color: {c['danger']};
        border: 1px solid {c['danger_border']};
    }}
    QDialog#filteredDecksDialog QPushButton#DangerButton:hover {{
        background-color: {c['danger']};
        color: #ffffff;
    }}
    QDialog#filteredDecksDialog QPushButton#DangerButton:disabled {{
        background-color: {c['bg_subtle']};
        color: {c['text_muted']};
        border-color: {c['border']};
    }}
    QDialog#filteredDecksDialog QLabel#ActiveDecksBadge {{
        background-color: {c['bg_subtle']};
        color: {c['text_secondary']};
        border: 1px solid {c['border']};
        border-radius: 12px;
        padding: 3px 10px;
        font-size: 11.5px;
        font-weight: 600;
    }}
    QDialog#filteredDecksDialog QLabel#FieldLabel {{
        color: {c['text_primary']};
        font-weight: 600;
        font-size: 12.5px;
        margin-top: 2px;
    }}
    QDialog#filteredDecksDialog QLabel#MutedHint {{
        color: {c['text_secondary']};
        font-size: 12px;
    }}
    QDialog#filteredDecksDialog QScrollArea#RightScroll,
    QDialog#filteredDecksDialog QWidget#RightPane {{
        background: transparent;
        border: none;
    }}
    QDialog#filteredDecksDialog QProgressBar {{
        background-color: {c['bg_subtle']};
        border: 1px solid {c['border']};
        border-radius: 6px;
        text-align: center;
        color: {c['text_primary']};
    }}
    QDialog#filteredDecksDialog QProgressBar::chunk {{
        background-color: {c['accent']};
        border-radius: 5px;
    }}
    QToolTip, CustomLabel, QLabel[customTooltip="true"] {{
        background-color: {c['tooltip_bg']};
        color: {c['tooltip_text']};
        border: 1px solid {c['tooltip_border']};
        border-radius: 6px;
        padding: 8px 12px;
        font-size: 12px;
    }}
    """


class FilteredDecksDialog(QDialog):
    """Dialogue de configuration et génération des paquets filtrés EDN."""

    def __init__(self, parent=None, initial_query: str = ""):
        super().__init__(parent or mw)
        self.setObjectName("filteredDecksDialog")
        self.setWindowTitle("Générateur de Paquets Filtrés - Anki EDN")
        self.setMinimumSize(860, 580)
        clamp_dialog_size(self, 1080, 720)
        self.curriculum_data = {}
        self.specialty_items: Dict[str, CurriculumTreeWidgetItem] = {}
        self.specialty_priority_order: List[str] = []
        self._specialty_base_labels: Dict[str, str] = {}
        self._updating_checks = False
        self._is_first_load = True
        self._pre_search_expanded: Optional[Dict[str, bool]] = None

        self.saved_settings = load_filtered_decks_settings()
        self.setup_ui()
        self.apply_saved_ui_settings()
        self.load_data()
        if initial_query:
            self.search_input.setText(initial_query)

    def is_dark_mode(self) -> bool:
        """Détecte si l'interface d'Anki est en mode nuit / sombre."""
        return _ui_is_dark_mode()

    def update_theme(self, force: bool = False):
        """Applique dynamiquement la palette de couleurs clair/sombre (avec verrou anti-réentrance)."""
        if getattr(self, "_updating_theme", False):
            return
        is_dark = self.is_dark_mode()
        if not force and hasattr(self, "_current_is_dark") and self._current_is_dark == is_dark:
            return
        self._updating_theme = True
        try:
            self._current_is_dark = is_dark
            c = get_theme_colors(is_dark)
            self.setStyleSheet(build_dialog_stylesheet(c))

            if hasattr(self, "title_label"):
                self.title_label.setStyleSheet(f"font-size: 16px; font-weight: 700; color: {c['accent']};")
            if hasattr(self, "desc_label"):
                self.desc_label.setStyleSheet(f"color: {c['text_secondary']}; font-size: 12px;")
            if hasattr(self, "multi_tag_info_label"):
                self.multi_tag_info_label.setStyleSheet(f"color: {c['text_secondary']}; font-size: 11.5px;")
            if hasattr(self, "summary_label"):
                self.update_selection_summary()
            if self.specialty_items:
                child_color = QColor(c["text_secondary"])
                sub_color = QColor(c["subtag_text"])
                for parent in self.specialty_items.values():
                    for i in range(parent.childCount()):
                        child = parent.child(i)
                        for col in range(3):
                            child.setForeground(col, child_color)
                        for j in range(child.childCount()):
                            sub_child = child.child(j)
                            for col in range(3):
                                sub_child.setForeground(col, sub_color)
        finally:
            self._updating_theme = False

    def changeEvent(self, event: QEvent):
        """Met à jour le thème instantanément si la palette de l'application change."""
        if not getattr(self, "_updating_theme", False):
            if event.type() in (QEvent.Type.PaletteChange, QEvent.Type.ApplicationPaletteChange):
                self.update_theme()
        super().changeEvent(event)

    def setup_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(18, 16, 18, 16)
        main_layout.setSpacing(12)

        # ── En-tête sobre et compact ──
        header_layout = QVBoxLayout()
        header_layout.setSpacing(3)

        header_top_row = QHBoxLayout()
        header_top_row.setSpacing(10)
        self.title_label = QLabel("Générateur de Paquets Filtrés - Anki EDN")
        header_top_row.addWidget(self.title_label)
        header_top_row.addStretch()

        self.unlock_item_btn = QPushButton("Débloquer un item étudié")
        self.unlock_item_btn.setObjectName("SecondaryAccentButton")
        self.unlock_item_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.unlock_item_btn.setToolTip(
            "Rechercher un item étudié, le débloquer progressivement (Essentiel, Rang A, Complet) "
            "et ordonner les nouvelles cartes avec le tri intelligent."
        )
        self.unlock_item_btn.clicked.connect(self._open_unlock_item_dialog)
        try:
            from .unlock_item import is_unlock_item_enabled
            self.unlock_item_btn.setVisible(is_unlock_item_enabled())
        except Exception:
            pass
        header_top_row.addWidget(self.unlock_item_btn)

        self.active_decks_label = QLabel("Aucun paquet actif")
        self.active_decks_label.setObjectName("ActiveDecksBadge")
        header_top_row.addWidget(self.active_decks_label)
        header_layout.addLayout(header_top_row)

        self.desc_label = QLabel(
            "Sélectionnez vos disciplines ou items à gauche, réglez les filtres à droite, puis générez l'arborescence sous « EDN - Paquets Filtrés »."
        )
        header_layout.addWidget(self.desc_label)

        self.multi_tag_info_label = QLabel(
            "Note : dans Anki, une carte ne peut appartenir qu'à un seul paquet filtré à la fois. "
            "Les paquets sont créés selon l'ordre de priorité des matières défini dans « Sélection uniquement » "
            "(par défaut : ECOS, puis ordre alphabétique, et items par numéro croissant). "
            "Les cartes multi-taggées rejoignent donc le premier paquet correspondant créé."
        )
        self.multi_tag_info_label.setWordWrap(True)
        header_layout.addWidget(self.multi_tag_info_label)
        main_layout.addLayout(header_layout)

        # ── Zone principale en 2 colonnes (Arborescence à gauche | Paramètres & Maintenance à droite) ──
        content_layout = QHBoxLayout()
        content_layout.setSpacing(14)

        # ── Colonne gauche : Disciplines et matières ──
        tree_group = QGroupBox("Disciplines et matières à générer")
        tree_layout = QVBoxLayout(tree_group)
        tree_layout.setSpacing(10)

        # Barre de recherche et filtre rapide
        search_bar = QHBoxLayout()
        search_bar.setSpacing(8)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Rechercher une matière, un item ou SDD (Ctrl+F)...")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(self.on_search_text_changed)
        search_bar.addWidget(self.search_input, 1)
        QShortcut(QKeySequence("Ctrl+F"), self, activated=lambda: self.search_input.setFocus())

        self.filter_only_selected_cb = QCheckBox("Sélection uniquement")
        self.filter_only_selected_cb.setToolTip("Masquer les disciplines et items non cochés")
        self.filter_only_selected_cb.toggled.connect(self.on_filter_selected_toggled)
        search_bar.addWidget(self.filter_only_selected_cb)

        tree_layout.addLayout(search_bar)

        # Barre d'actions rapides de l'arborescence
        action_bar = QHBoxLayout()
        action_bar.setSpacing(6)

        self.check_all_btn = QPushButton("Tout cocher")
        self.check_all_btn.setObjectName("ToolBtn")
        self.check_all_btn.clicked.connect(self.on_check_all_clicked)
        action_bar.addWidget(self.check_all_btn)

        uncheck_all_btn = QPushButton("Tout décocher")
        uncheck_all_btn.setObjectName("ToolBtn")
        uncheck_all_btn.clicked.connect(self.on_uncheck_all_clicked)
        action_bar.addWidget(uncheck_all_btn)

        expand_all_btn = QPushButton("Tout développer")
        expand_all_btn.setObjectName("ToolBtn")
        expand_all_btn.clicked.connect(lambda: self.tree_widget.expandAll())
        action_bar.addWidget(expand_all_btn)

        collapse_all_btn = QPushButton("Tout réduire")
        collapse_all_btn.setObjectName("ToolBtn")
        collapse_all_btn.clicked.connect(lambda: self.tree_widget.collapseAll())
        action_bar.addWidget(collapse_all_btn)

        self.sort_tree_btn = QPushButton("Tri : Numéro ↑")
        self.sort_tree_btn.setObjectName("ToolBtn")
        self.sort_tree_btn.setToolTip("Tri actif : Numéro croissant. Cliquez pour trier par nombre de cartes décroissant.")
        self.sort_tree_btn.clicked.connect(self.on_toggle_tree_sort_clicked)
        action_bar.addWidget(self.sort_tree_btn)

        action_bar.addStretch()

        tree_layout.addLayout(action_bar)

        # Barre contextuelle d'ordonnancement prioritaire (visible uniquement avec "Sélection uniquement")
        self.priority_bar_widget = QWidget()
        priority_bar = QHBoxLayout(self.priority_bar_widget)
        priority_bar.setContentsMargins(0, 0, 0, 0)
        priority_bar.setSpacing(6)

        priority_hint = QLabel("Priorité d'attribution (haut = prioritaire) :")
        priority_hint.setObjectName("MutedHint")
        priority_bar.addWidget(priority_hint)

        self.move_up_btn = QPushButton("Monter")
        self.move_up_btn.setObjectName("ToolBtn")
        self.move_up_btn.setToolTip("Monter la matière sélectionnée d'un rang (plus prioritaire)")
        self.move_up_btn.clicked.connect(lambda: self.move_selected_specialty(-1))
        priority_bar.addWidget(self.move_up_btn)

        self.move_down_btn = QPushButton("Descendre")
        self.move_down_btn.setObjectName("ToolBtn")
        self.move_down_btn.setToolTip("Descendre la matière sélectionnée d'un rang (moins prioritaire)")
        self.move_down_btn.clicked.connect(lambda: self.move_selected_specialty(1))
        priority_bar.addWidget(self.move_down_btn)

        priority_bar.addStretch()

        self.reset_priority_btn = QPushButton("Ordre par défaut")
        self.reset_priority_btn.setObjectName("ToolBtn")
        self.reset_priority_btn.setToolTip("Rétablir l'ordre par défaut (ECOS puis ordre alphabétique)")
        self.reset_priority_btn.clicked.connect(self.on_reset_priority_order_clicked)
        priority_bar.addWidget(self.reset_priority_btn)

        self.priority_bar_widget.setVisible(False)
        tree_layout.addWidget(self.priority_bar_widget)

        # Arborescence hiérarchique (Discipline -> Items -> Sous-parties)
        self.tree_widget = PriorityCurriculumTreeWidget()
        self.tree_widget.setHeaderLabels(["Discipline / Item", "Qualification", "Cartes"])
        self.tree_widget.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tree_widget.header().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.tree_widget.header().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.tree_widget.setRootIsDecorated(True)
        self.tree_widget.setUniformRowHeights(True)
        self.tree_widget.setSortingEnabled(True)
        self.tree_widget.setIndentation(18)
        self.tree_widget.setAnimated(True)
        self.tree_widget.itemChanged.connect(self.on_item_changed)
        self.tree_widget.specialtyOrderChanged.connect(self.on_tree_specialty_order_changed)
        self.tree_widget.currentItemChanged.connect(self._update_priority_buttons_state)
        tree_layout.addWidget(self.tree_widget, 1)

        # Indicateur dynamique de sélection
        self.summary_label = QLabel("Aucune discipline sélectionnée")
        tree_layout.addWidget(self.summary_label)

        content_layout.addWidget(tree_group, 3)

        # ── Colonne droite : Paramètres et maintenance (dans QScrollArea) ──
        right_scroll = QScrollArea()
        right_scroll.setObjectName("RightScroll")
        right_scroll.setWidgetResizable(True)
        right_scroll.setFrameShape(QFrame.Shape.NoFrame)
        right_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        right_scroll.setMinimumWidth(415)
        right_scroll.setMaximumWidth(470)

        right_pane = QWidget()
        right_pane.setObjectName("RightPane")
        right_layout = QVBoxLayout(right_pane)
        right_layout.setContentsMargins(0, 0, 10, 0)
        right_layout.setSpacing(12)

        # Carte 1 : Paramètres de filtrage
        options_group = QGroupBox("Paramètres de filtrage")
        options_layout = QVBoxLayout(options_group)
        options_layout.setSpacing(10)

        # Périmètre
        scope_label = QLabel("Périmètre des sous-paquets")
        scope_label.setObjectName("FieldLabel")
        options_layout.addWidget(scope_label)

        self.radio_scope_matiere = QRadioButton("Volet matière de l'item seul (Recommandé)")
        self.radio_scope_matiere.setToolTip("N'inclut que les cartes taguées à la fois par l'item et par la matière sélectionnée.")
        self.radio_scope_matiere.setChecked(True)
        self.radio_scope_item = QRadioButton("Item complet (toutes les cartes de l'item)")
        self.radio_scope_item.setToolTip("Inclut toutes les cartes de l'item, même celles rattachées à d'autres matières.")
        options_layout.addWidget(self.radio_scope_matiere)
        options_layout.addWidget(self.radio_scope_item)

        # État des cartes
        status_label = QLabel("État des cartes")
        status_label.setObjectName("FieldLabel")
        options_layout.addWidget(status_label)

        self.status_combo = NoWheelComboBox()
        self.status_combo.addItem("Uniquement les révisions du jour (Recommandé)", "due_only")
        self.status_combo.addItem("À faire aujourd'hui : Dues + Nouvelles", "due_and_new")
        self.status_combo.addItem("Toutes les cartes (même celles dues dans longtemps, sans restriction)", "all")
        self.status_combo.addItem("Uniquement les nouvelles cartes (Bleues)", "new_only")
        options_layout.addWidget(self.status_combo)

        # Objectifs de connaissances (Rang A / B)
        rank_label = QLabel("Objectifs de connaissances")
        rank_label.setObjectName("FieldLabel")
        options_layout.addWidget(rank_label)

        self.rank_combo = NoWheelComboBox()
        self.rank_combo.addItem("Toutes les cartes", "all")
        self.rank_combo.addItem("Rang A uniquement (Connaissances indispensables)", "A")
        self.rank_combo.addItem("Rang B uniquement (Connaissances approfondies)", "B")
        options_layout.addWidget(self.rank_combo)

        # Ordre des cartes
        order_label = QLabel("Ordre des cartes")
        order_label.setObjectName("FieldLabel")
        options_layout.addWidget(order_label)

        self.order_combo = NoWheelComboBox()
        self.order_combo.addItem("Hériter du deck EDN principal (Recommandé)", "inherit")
        self.order_combo.addItem(
            "Tri intelligent (Sommaire → Sémiologie → Examens → Thérapeutique)",
            ORDER_SMART_SORT,
        )
        self.order_combo.addItem("Facilité décroissante (FSRS / Intervalles)", "ease_desc")
        self.order_combo.addItem("Ordre d'échéance (Cartes dues en premier)", 6)
        self.order_combo.addItem("Ordre d'ajout (Chronologique / Date de création)", 5)
        self.order_combo.addItem("Aléatoire (Mélange complet)", 1)
        self.order_combo.addItem("Retard relatif (Priorité aux retards FSRS)", 10)
        self.order_combo.addItem("Plus ancien révisé en premier", 0)
        self.order_combo.addItem("Intervalles croissants", 2)
        self.order_combo.addItem("Intervalles décroissants", 3)
        self.order_combo.currentIndexChanged.connect(self._update_order_hint)
        options_layout.addWidget(self.order_combo)

        self.smart_sort_hint_label = QLabel(
            "1. Sommaire → 2. Définitions & Sémiologie\n"
            "3. Examens complémentaires → 4. Thérapeutique & Scores"
        )
        self.smart_sort_hint_label.setObjectName("MutedHint")
        self.smart_sort_hint_label.setWordWrap(True)
        self.smart_sort_hint_label.setVisible(False)
        options_layout.addWidget(self.smart_sort_hint_label)

        # Seuil d'attribution
        threshold_row = QHBoxLayout()
        threshold_row.setSpacing(8)
        threshold_label = QLabel("Seuil d'attribution :")
        threshold_label.setObjectName("FieldLabel")
        threshold_label.setToolTip("Pourcentage minimal de cartes d'un item appartenant à une matière pour l'y rattacher.")
        threshold_row.addWidget(threshold_label)
        threshold_row.addStretch()
        self.threshold_spin = NoWheelSpinBox()
        self.threshold_spin.setRange(10, 90)
        self.threshold_spin.setSuffix(" %")
        self.threshold_spin.setValue(40)
        self.threshold_spin.setToolTip("Pourcentage minimal de cartes d'un item appartenant à une matière pour l'y rattacher.")
        self.threshold_spin.valueChanged.connect(self.on_threshold_changed)
        threshold_row.addWidget(self.threshold_spin)
        options_layout.addLayout(threshold_row)

        # FSRS
        self.resched_checkbox = QCheckBox("Rééchelonner selon les réponses (FSRS actif)")
        self.resched_checkbox.setChecked(True)
        options_layout.addWidget(self.resched_checkbox)

        # Tri des items et notification session ordonnée
        item_sort_label = QLabel("Tri des items (écran principal & révision ordonnée)")
        item_sort_label.setObjectName("FieldLabel")
        options_layout.addWidget(item_sort_label)

        self.item_sort_combo = NoWheelComboBox()
        self.item_sort_combo.addItem("Par numéro (ordre alphabétique)", ITEM_SORT_NUMBER)
        self.item_sort_combo.addItem("Nombre de cartes dues ↓", ITEM_SORT_CARDS_DESC)
        self.item_sort_combo.addItem("Part due / cartes désuspendues ↓ (retard réel)", ITEM_SORT_RATIO_UNSUSPENDED)
        self.item_sort_combo.addItem("Part due / total de l'item ↓", ITEM_SORT_RATIO_TOTAL)
        self.item_sort_combo.setToolTip(
            "Détermine l'ordre des items dans l'écran principal d'Anki et en révision ordonnée :\n"
            "• Numéro : ordre numérique/alphabétique\n"
            "• Cartes dues ↓ : nombre brut de cartes restantes\n"
            "• Part due / désuspendues ↓ : priorité aux items les plus en retard sur les cartes débloquées\n"
            "• Part due / total ↓ : proportion de cartes dues sur l'ensemble de l'item"
        )
        options_layout.addWidget(self.item_sort_combo)

        self.ordered_notify_cb = QCheckBox("Notifier au changement d'item (révision ordonnée)")
        self.ordered_notify_cb.setToolTip("Affiche un bandeau intégré non natif lors du passage automatique d'un item à l'autre.")
        self.ordered_notify_cb.setChecked(True)
        options_layout.addWidget(self.ordered_notify_cb)

        self.ordered_ignore_subdecks_cb = QCheckBox("Mélanger les matières (item par item)")
        self.ordered_ignore_subdecks_cb.setToolTip(
            "En révision ordonnée depuis la racine, enchaîne directement item par item toutes matières confondues "
            "(chaque item reste groupé : Généralités puis sous-items). Décoché : regroupe par matière."
        )
        self.ordered_ignore_subdecks_cb.setChecked(True)
        options_layout.addWidget(self.ordered_ignore_subdecks_cb)

        mindmap_mode_label = QLabel("Mindmap EDN en révision ordonnée")
        mindmap_mode_label.setObjectName("FieldLabel")
        options_layout.addWidget(mindmap_mode_label)

        self.ordered_mindmap_combo = NoWheelComboBox()
        self.ordered_mindmap_combo.addItem("Désactivée", ORDERED_MINDMAP_OFF)
        self.ordered_mindmap_combo.addItem("À la fin de chaque item", ORDERED_MINDMAP_AFTER)
        self.ordered_mindmap_combo.addItem("Avant chaque item (plein écran, page blanche)", ORDERED_MINDMAP_BEFORE)
        self.ordered_mindmap_combo.addItem("Avant et à la fin de chaque item", ORDERED_MINDMAP_BOTH)
        self.ordered_mindmap_combo.setToolTip(
            "Affiche automatiquement la mindmap de l'item (si Anki_EDN_Mindmap est installé) :\n"
            "• Avant : affiche la mindmap pliée en plein écran avant les questions (technique de la page blanche) avec bouton pour passer en révision\n"
            "• Fin : ouvre la mindmap de synthèse à la fin de chaque item avec pause avant le suivant"
        )
        options_layout.addWidget(self.ordered_mindmap_combo)

        right_layout.addWidget(options_group)

        # Carte 2 : Maintenance des paquets existants
        maintenance_group = QGroupBox("Paquets existants")
        maintenance_layout = QVBoxLayout(maintenance_group)
        maintenance_layout.setSpacing(8)

        self.maintenance_status_label = QLabel("Aucun paquet filtré actif.")
        self.maintenance_status_label.setObjectName("MutedHint")
        self.maintenance_status_label.setWordWrap(True)
        maintenance_layout.addWidget(self.maintenance_status_label)

        maint_btn_row = QHBoxLayout()
        maint_btn_row.setSpacing(8)

        self.rebuild_btn = QPushButton("Régénérer les paquets")
        self.rebuild_btn.setToolTip("Reconstruit et réattribue les cartes dans tous les paquets filtrés existants sous 'EDN - Paquets Filtrés'.")
        self.rebuild_btn.clicked.connect(self.on_rebuild_clicked)
        maint_btn_row.addWidget(self.rebuild_btn)

        self.empty_btn = QPushButton("Vider les paquets")
        self.empty_btn.setToolTip("Restaure toutes les cartes dans le paquet Anki EDN sans supprimer les filtres.")
        self.empty_btn.clicked.connect(self.on_empty_clicked)
        maint_btn_row.addWidget(self.empty_btn)

        maintenance_layout.addLayout(maint_btn_row)

        self.delete_btn = QPushButton("Supprimer l'arborescence")
        self.delete_btn.setObjectName("DangerButton")
        self.delete_btn.setToolTip("Vide les paquets et supprime complètement l'arborescence EDN - Paquets Filtrés.")
        self.delete_btn.clicked.connect(self.on_delete_clicked)
        maintenance_layout.addWidget(self.delete_btn)

        right_layout.addWidget(maintenance_group)
        right_layout.addStretch(1)

        right_scroll.setWidget(right_pane)
        content_layout.addWidget(right_scroll, 2)
        main_layout.addLayout(content_layout, 1)

        # ── Pied de page : Progression + Actions principales ──
        bottom_layout = QHBoxLayout()
        bottom_layout.setSpacing(10)

        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        bottom_layout.addWidget(self.progress_bar, 1)

        bottom_layout.addStretch()

        close_btn = QPushButton("Fermer")
        close_btn.clicked.connect(self.reject)
        bottom_layout.addWidget(close_btn)

        self.generate_btn = QPushButton("Générer les paquets filtrés")
        self.generate_btn.setObjectName("PrimaryButton")
        self.generate_btn.setDefault(True)
        self.generate_btn.clicked.connect(self.on_generate_clicked)
        bottom_layout.addWidget(self.generate_btn)

        main_layout.addLayout(bottom_layout)

        # Application initiale du thème adaptatif
        self.update_theme()

    def update_active_decks_status(self):
        """Met à jour l'indicateur du nombre de paquets filtrés actuellement actifs."""
        try:
            dids = get_edn_filtered_deck_ids()
            count = len(dids) if dids else 0
        except Exception:
            count = 0

        if hasattr(self, "active_decks_label"):
            if count == 0:
                self.active_decks_label.setText("Aucun paquet actif")
            else:
                self.active_decks_label.setText(f"{count} paquet{'s' if count > 1 else ''} actif{'s' if count > 1 else ''}")

        if hasattr(self, "maintenance_status_label"):
            if count == 0:
                self.maintenance_status_label.setText("Aucun paquet filtré actif sous « EDN - Paquets Filtrés ».")
            else:
                self.maintenance_status_label.setText(
                    f"{count} paquet{'s' if count > 1 else ''} actif{'s' if count > 1 else ''} sous « EDN - Paquets Filtrés »."
                )

        has_active = count > 0
        for btn_name in ("rebuild_btn", "empty_btn", "delete_btn"):
            btn = getattr(self, btn_name, None)
            if btn is not None:
                btn.setEnabled(has_active)

    def apply_saved_ui_settings(self):
        """Restaure les options de filtrage et d'échéance depuis les derniers réglages utilisateur."""
        if not self.saved_settings:
            return

        # Seuil d'attribution
        threshold = self.saved_settings.get("threshold")
        if threshold is not None and isinstance(threshold, (int, float)):
            self.threshold_spin.blockSignals(True)
            self.threshold_spin.setValue(int(threshold))
            self.threshold_spin.blockSignals(False)

        # Périmètre (Scope)
        scope = self.saved_settings.get("scope", "volet_matiere")
        if scope == "item_complet":
            self.radio_scope_item.setChecked(True)
        else:
            self.radio_scope_matiere.setChecked(True)

        # État des cartes
        card_filter = self.saved_settings.get("card_filter")
        if card_filter:
            idx = self.status_combo.findData(card_filter)
            if idx >= 0:
                self.status_combo.setCurrentIndex(idx)

        # Rangs A / B
        rank_filter = self.saved_settings.get("rank_filter")
        if rank_filter:
            idx = self.rank_combo.findData(rank_filter)
            if idx >= 0:
                self.rank_combo.setCurrentIndex(idx)

        # Ordre des cartes
        order_val = self.saved_settings.get("order")
        if order_val is not None:
            idx = self.order_combo.findData(order_val)
            if idx >= 0:
                self.order_combo.setCurrentIndex(idx)
        self._update_order_hint()

        # FSRS rééchelonnement
        resched = self.saved_settings.get("resched")
        if resched is not None:
            self.resched_checkbox.setChecked(bool(resched))

        # Filtre sélection uniquement
        filter_selected = self.saved_settings.get("filter_only_selected")
        if filter_selected is not None:
            self.filter_only_selected_cb.setChecked(bool(filter_selected))

        # Tri des items par cartes / ratio et notification session ordonnée
        item_sort_mode = resolve_item_sort_mode(self.saved_settings)
        if hasattr(self, "item_sort_combo"):
            idx = self.item_sort_combo.findData(item_sort_mode)
            if idx >= 0:
                self.item_sort_combo.setCurrentIndex(idx)

        ordered_notify = self.saved_settings.get("ordered_notify_item_change")
        if ordered_notify is not None and hasattr(self, "ordered_notify_cb"):
            self.ordered_notify_cb.setChecked(bool(ordered_notify))

        ordered_ignore_subdecks = self.saved_settings.get("ordered_ignore_subdecks")
        if ordered_ignore_subdecks is not None and hasattr(self, "ordered_ignore_subdecks_cb"):
            self.ordered_ignore_subdecks_cb.setChecked(bool(ordered_ignore_subdecks))

        mindmap_mode = self.saved_settings.get("ordered_mindmap_mode", ORDERED_MINDMAP_OFF)
        if hasattr(self, "ordered_mindmap_combo"):
            idx = self.ordered_mindmap_combo.findData(mindmap_mode)
            if idx >= 0:
                self.ordered_mindmap_combo.setCurrentIndex(idx)

        # Ordre de priorité des matières
        raw_priority = self.saved_settings.get("specialty_priority_order", [])
        if isinstance(raw_priority, list):
            seen_p = set()
            clean_p: List[str] = []
            for sp in raw_priority:
                if isinstance(sp, str) and sp and sp not in seen_p:
                    seen_p.add(sp)
                    clean_p.append(sp)
            self.specialty_priority_order = clean_p

    def load_data(self, curriculum_data: Optional[Dict[str, Any]] = None):
        """Charge l'analyse du curriculum EDN et construit l'arborescence."""
        try:
            sync_hierarchy_deck_options()
        except Exception as e:
            log_error(f"Erreur harmonisation options EDN: {e}")

        # Sauvegarde des sélections actuelles pour restauration si changement de seuil
        prev_specs, prev_items = self.get_selected_data() if self.specialty_items else ([], {})

        # Si premier chargement, restaurer les sélections sauvegardées
        if self._is_first_load:
            if not prev_items and self.saved_settings.get("selected_items"):
                prev_items = self.saved_settings.get("selected_items", {})
            fully_checked_set = set(self.saved_settings.get("fully_checked_specs", []))
        else:
            fully_checked_set = set()

        self.tree_widget.setSortingEnabled(False)
        self.tree_widget.clear()
        self.specialty_items.clear()
        self._specialty_base_labels.clear()

        threshold = float(self.threshold_spin.value())
        if curriculum_data is not None:
            self.curriculum_data = curriculum_data
        else:
            self.curriculum_data = analyze_edn_curriculum(threshold_pct=threshold)
        specialties = self.curriculum_data.get("specialties", {})

        other_specs = sorted([s for s in specialties.keys() if s != "ECOS"])
        sorted_specs = (["ECOS"] if "ECOS" in specialties else []) + other_specs
        self._updating_checks = True
        c = get_theme_colors(self.is_dark_mode())
        child_color = QColor(c["text_secondary"])
        sub_color = QColor(c["subtag_text"])

        try:
            for sp in sorted_specs:
                data = specialties[sp]

                # Élément parent (Discipline)
                parent = CurriculumTreeWidgetItem(self.tree_widget)
                parent.is_specialty = True
                parent.setFlags(
                    (parent.flags() | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsDragEnabled)
                    & ~Qt.ItemFlag.ItemIsDropEnabled
                )
                parent.setCheckState(0, Qt.CheckState.Unchecked)
                disp_label = "ECOS (Situations de Départ)" if sp == "ECOS" else sp
                self._specialty_base_labels[sp] = disp_label
                parent.setText(0, disp_label)
                parent.setData(0, Qt.ItemDataRole.UserRole, sp)
                parent.setText(1, f"{data['item_count']} SDD" if sp == "ECOS" else f"{data['item_count']} items")
                parent.setData(1, Qt.ItemDataRole.UserRole, data['item_count'])
                parent.setText(2, f"{data['total_cards']} cartes")
                parent.setData(2, Qt.ItemDataRole.UserRole, data['total_cards'])

                # Style texte renforcé pour les disciplines
                font = parent.font(0)
                font.setBold(True)
                parent.setFont(0, font)
                parent.setFont(1, font)
                parent.setFont(2, font)

                # Éléments enfants (Items qualifiés)
                for it in data["items"]:
                    child = CurriculumTreeWidgetItem(parent)
                    child.is_specialty = False
                    child.item_tag = it["tag"]
                    child.item_tag_variants = list(it.get("tag_variants") or [it["tag"]])
                    child.spec_cards = it["spec_cards"]
                    child.has_subtags = it.get("has_subtags", False)
                    child.setFlags(
                        (child.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                        & ~Qt.ItemFlag.ItemIsDragEnabled
                        & ~Qt.ItemFlag.ItemIsDropEnabled
                    )
                    child.setCheckState(0, Qt.CheckState.Unchecked)
                    child.setText(0, it["label"])
                    if it.get("is_ecos_global"):
                        child.setData(0, Qt.ItemDataRole.UserRole, (-1, it["label"]))
                        child.setText(1, "Deck global")
                        child.setData(1, Qt.ItemDataRole.UserRole, 0)
                        f_glob = child.font(0)
                        f_glob.setBold(True)
                        child.setFont(0, f_glob)
                    elif child.has_subtags:
                        child.setData(0, Qt.ItemDataRole.UserRole, (it["item_num"], it["label"]))
                        sub_count = len(it.get("subtags", []))
                        child.setText(1, f"{sub_count} sous-parties")
                        child.setData(1, Qt.ItemDataRole.UserRole, sub_count)
                    else:
                        child.setData(0, Qt.ItemDataRole.UserRole, (it["item_num"], it["label"]))
                        child.setText(1, f"{it['pct']:.0f} %")
                        child.setData(1, Qt.ItemDataRole.UserRole, it["pct"])

                    child.setText(2, f"{it['spec_cards']} cartes")
                    child.setData(2, Qt.ItemDataRole.UserRole, it["spec_cards"])

                    # Nuance visuelle sobre pour les lignes enfants
                    child.setForeground(0, child_color)
                    child.setForeground(1, child_color)
                    child.setForeground(2, child_color)

                    if child.has_subtags:
                        for sub in it.get("subtags", []):
                            sub_child = CurriculumTreeWidgetItem(child)
                            sub_child.is_specialty = False
                            sub_child.is_subtag = True
                            sub_child.item_tag = it["tag"]
                            sub_child.subtag_data = sub
                            sub_child.spec_cards = sub["spec_cards"]
                            sub_child.setFlags(
                                (sub_child.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                                & ~Qt.ItemFlag.ItemIsDragEnabled
                                & ~Qt.ItemFlag.ItemIsDropEnabled
                            )
                            sub_child.setCheckState(0, Qt.CheckState.Unchecked)
                            sub_child.setText(0, sub["name"])
                            sub_child.setData(0, Qt.ItemDataRole.UserRole, (it["item_num"], sub["name"]))
                            sub_child.setText(1, "Sous-paquet")
                            sub_child.setData(1, Qt.ItemDataRole.UserRole, 0)
                            sub_child.setText(2, f"{sub['spec_cards']} cartes")
                            sub_child.setData(2, Qt.ItemDataRole.UserRole, sub["spec_cards"])

                            sub_child.setForeground(0, sub_color)
                            sub_child.setForeground(1, sub_color)
                            sub_child.setForeground(2, sub_color)

                self.specialty_items[sp] = parent

            # Restauration des sélections si présentes
            if prev_items or fully_checked_set:
                for sp, target_entries in prev_items.items():
                    if sp in self.specialty_items:
                        parent = self.specialty_items[sp]
                        target_set = set(target_entries) if target_entries else set()
                        is_fully = (sp in fully_checked_set)
                        for i in range(parent.childCount()):
                            child = parent.child(i)
                            b_tag = getattr(child, "item_tag", "")
                            tag_vars = set(getattr(child, "item_tag_variants", None) or ([b_tag] if b_tag else []))
                            has_sub = getattr(child, "has_subtags", False)
                            if is_fully or bool(target_set.intersection(tag_vars)):
                                child.setCheckState(0, Qt.CheckState.Checked)
                                self._set_check_state_down(child, Qt.CheckState.Checked)
                            elif has_sub:
                                for j in range(child.childCount()):
                                    sub_child = child.child(j)
                                    s_name = sub_child.subtag_data.get("name") if sub_child.subtag_data else ""
                                    if (
                                        s_name in target_set
                                        or any(f"{vt}::{s_name}" in target_set for vt in tag_vars)
                                    ):
                                        sub_child.setCheckState(0, Qt.CheckState.Checked)
                                self._update_check_state_up(child)

                for sp in fully_checked_set:
                    if sp in self.specialty_items and sp not in prev_items:
                        parent = self.specialty_items[sp]
                        parent.setCheckState(0, Qt.CheckState.Checked)
                        self._set_check_state_down(parent, Qt.CheckState.Checked)

                for parent in self.specialty_items.values():
                    self._update_check_state_up(parent)

        finally:
            self._updating_checks = False
            self._is_first_load = False

        self.tree_widget.setSortingEnabled(True)
        self.tree_widget.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        self.update_selection_summary()
        self.update_active_decks_status()
        self.apply_filter()
        self._sync_tree_priority_presentation()

    def _set_check_state_down(self, item: QTreeWidgetItem, state: Qt.CheckState):
        """Propage récursivement l'état des cases à cocher vers tous les descendants."""
        for i in range(item.childCount()):
            child = item.child(i)
            child.setCheckState(0, state)
            self._set_check_state_down(child, state)

    def _update_check_state_up(self, parent: Optional[QTreeWidgetItem]):
        """Met à jour récursivement l'état des cases à cocher vers tous les ancêtres."""
        if not parent:
            return
        total = parent.childCount()
        if total == 0:
            return
        checked_cnt = sum(1 for i in range(total) if parent.child(i).checkState(0) == Qt.CheckState.Checked)
        partial_cnt = sum(1 for i in range(total) if parent.child(i).checkState(0) == Qt.CheckState.PartiallyChecked)
        if checked_cnt == total:
            parent.setCheckState(0, Qt.CheckState.Checked)
        elif checked_cnt > 0 or partial_cnt > 0:
            parent.setCheckState(0, Qt.CheckState.PartiallyChecked)
        else:
            parent.setCheckState(0, Qt.CheckState.Unchecked)
        self._update_check_state_up(parent.parent())

    def on_item_changed(self, item: QTreeWidgetItem, column: int):
        """Synchronise l'état des cases à cocher de façon récursive (parent <-> enfants <-> sous-parties)."""
        if column != 0 or self._updating_checks:
            return

        self._updating_checks = True
        try:
            state = item.checkState(0)
            if state in (Qt.CheckState.Checked, Qt.CheckState.Unchecked):
                self._set_check_state_down(item, state)
            self._update_check_state_up(item.parent())
        finally:
            self._updating_checks = False

        self.update_selection_summary()
        if self.filter_only_selected_cb.isChecked():
            self.apply_filter()

    def on_check_all_clicked(self):
        """Coche toutes les disciplines visibles (ou uniquement les résultats filtrés si recherche active)."""
        query = self.search_input.text().strip()
        self._updating_checks = True
        try:
            if query:
                for parent in self.specialty_items.values():
                    if parent.isHidden():
                        continue
                    for i in range(parent.childCount()):
                        child = parent.child(i)
                        if child.isHidden():
                            continue
                        if getattr(child, "has_subtags", False):
                            for j in range(child.childCount()):
                                sub = child.child(j)
                                if not sub.isHidden():
                                    sub.setCheckState(0, Qt.CheckState.Checked)
                            self._update_check_state_up(child)
                        else:
                            child.setCheckState(0, Qt.CheckState.Checked)
                    self._update_check_state_up(parent)
            else:
                for parent in self.specialty_items.values():
                    if not parent.isHidden():
                        parent.setCheckState(0, Qt.CheckState.Checked)
                        self._set_check_state_down(parent, Qt.CheckState.Checked)
        finally:
            self._updating_checks = False
        self.update_selection_summary()

    def on_uncheck_all_clicked(self):
        """Décoche l'intégralité des disciplines et éléments."""
        self._updating_checks = True
        try:
            for parent in self.specialty_items.values():
                parent.setCheckState(0, Qt.CheckState.Unchecked)
                self._set_check_state_down(parent, Qt.CheckState.Unchecked)
        finally:
            self._updating_checks = False
        self.update_selection_summary()
        if self.filter_only_selected_cb.isChecked():
            self.apply_filter()

    def on_search_text_changed(self, text: str):
        """Déclenche le filtrage textuel dynamique lors de la frappe."""
        has_query = bool(text.strip())
        if hasattr(self, "check_all_btn"):
            self.check_all_btn.setText("Cocher les résultats" if has_query else "Tout cocher")
        if has_query and self._pre_search_expanded is None:
            self._pre_search_expanded = {
                sp: item.isExpanded() for sp, item in self.specialty_items.items()
            }
        self.apply_filter()
        if not has_query and self._pre_search_expanded is not None:
            for sp, was_exp in self._pre_search_expanded.items():
                if sp in self.specialty_items:
                    self.specialty_items[sp].setExpanded(was_exp)
            self._pre_search_expanded = None

    def on_filter_selected_toggled(self, checked: bool):
        """Active ou désactive l'affichage exclusif des éléments cochés."""
        self.apply_filter()
        self._sync_tree_priority_presentation()

    def on_toggle_tree_sort_clicked(self):
        """Bascule le tri de l'arborescence entre le nombre de cartes décroissant et l'ordre numérique."""
        if not hasattr(self, "_tree_sort_by_cards"):
            self._tree_sort_by_cards = False
        self._tree_sort_by_cards = not self._tree_sort_by_cards
        if self.filter_only_selected_cb.isChecked():
            col_idx = 2 if self._tree_sort_by_cards else 0
            order = Qt.SortOrder.DescendingOrder if self._tree_sort_by_cards else Qt.SortOrder.AscendingOrder
            for parent in self.specialty_items.values():
                parent.sortChildren(col_idx, order)
        else:
            if self._tree_sort_by_cards:
                self.tree_widget.sortByColumn(2, Qt.SortOrder.DescendingOrder)
            else:
                self.tree_widget.sortByColumn(0, Qt.SortOrder.AscendingOrder)

        if hasattr(self, "sort_tree_btn"):
            if self._tree_sort_by_cards:
                self.sort_tree_btn.setText("Tri : Cartes ↓")
                self.sort_tree_btn.setToolTip("Tri actif : Cartes décroissantes. Cliquez pour trier par numéro.")
            else:
                self.sort_tree_btn.setText("Tri : Numéro ↑")
                self.sort_tree_btn.setToolTip("Tri actif : Numéro croissant. Cliquez pour trier par nombre de cartes.")

    def get_ordered_specialties(self) -> List[str]:
        """Retourne toutes les spécialités chargées dans l'ordre de priorité courant."""
        return sort_specialties_by_priority(
            list(self.specialty_items.keys()),
            self.specialty_priority_order
        )

    def _sync_tree_priority_presentation(self):
        """Synchronise le mode priorité (barre d'outils, drag-and-drop, ordre top-level et numéros de rang)."""
        in_priority_mode = self.filter_only_selected_cb.isChecked()
        if hasattr(self, "priority_bar_widget"):
            self.priority_bar_widget.setVisible(in_priority_mode)
        if hasattr(self.tree_widget, "set_priority_mode"):
            self.tree_widget.set_priority_mode(in_priority_mode)

        current_item = self.tree_widget.currentItem()
        self._updating_checks = True
        try:
            if in_priority_mode:
                self.tree_widget.setSortingEnabled(False)
                ordered_specs = self.get_ordered_specialties()
                for target_idx, sp in enumerate(ordered_specs):
                    parent = self.specialty_items.get(sp)
                    if parent is None:
                        continue
                    cur_idx = self.tree_widget.indexOfTopLevelItem(parent)
                    if cur_idx != target_idx and cur_idx >= 0:
                        was_expanded = parent.isExpanded()
                        was_hidden = parent.isHidden()
                        taken = self.tree_widget.takeTopLevelItem(cur_idx)
                        if taken is not None:
                            self.tree_widget.insertTopLevelItem(target_idx, taken)
                            taken.setExpanded(was_expanded)
                            taken.setHidden(was_hidden)

                sort_by_cards = getattr(self, "_tree_sort_by_cards", False)
                child_col = 2 if sort_by_cards else 0
                child_order = Qt.SortOrder.DescendingOrder if sort_by_cards else Qt.SortOrder.AscendingOrder
                rank = 1
                for i in range(self.tree_widget.topLevelItemCount()):
                    item = self.tree_widget.topLevelItem(i)
                    sp = item.data(0, Qt.ItemDataRole.UserRole)
                    base_label = self._specialty_base_labels.get(sp, item.text(0))
                    if not item.isHidden():
                        item.setText(0, f"{rank}. {base_label}")
                        rank += 1
                    else:
                        item.setText(0, base_label)
                    item.sortChildren(child_col, child_order)
            else:
                for sp, parent in self.specialty_items.items():
                    base_label = self._specialty_base_labels.get(sp)
                    if base_label:
                        parent.setText(0, base_label)
                self.tree_widget.setSortingEnabled(True)
                if getattr(self, "_tree_sort_by_cards", False):
                    self.tree_widget.sortByColumn(2, Qt.SortOrder.DescendingOrder)
                else:
                    self.tree_widget.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        finally:
            self._updating_checks = False

        if current_item is not None and self.tree_widget.indexOfTopLevelItem(current_item) >= 0:
            self.tree_widget.setCurrentItem(current_item)
        self._update_priority_buttons_state()

    def _get_current_specialty_item(self) -> Optional[CurriculumTreeWidgetItem]:
        """Retourne l'élément top-level (spécialité) correspondant à la sélection courante."""
        item = self.tree_widget.currentItem()
        while item is not None and item.parent() is not None:
            item = item.parent()
        if item is not None and getattr(item, "is_specialty", False):
            return item
        return None

    def _update_priority_buttons_state(self, *args):
        """Active ou désactive les boutons Monter/Descendre selon la position de la matière sélectionnée."""
        if not hasattr(self, "move_up_btn") or not hasattr(self, "move_down_btn"):
            return
        if not self.filter_only_selected_cb.isChecked():
            self.move_up_btn.setEnabled(False)
            self.move_down_btn.setEnabled(False)
            return

        visible_items = [
            self.tree_widget.topLevelItem(i)
            for i in range(self.tree_widget.topLevelItemCount())
            if not self.tree_widget.topLevelItem(i).isHidden()
        ]
        curr_sp = self._get_current_specialty_item()
        if curr_sp is None or curr_sp not in visible_items or len(visible_items) <= 1:
            self.move_up_btn.setEnabled(False)
            self.move_down_btn.setEnabled(False)
            return

        pos = visible_items.index(curr_sp)
        self.move_up_btn.setEnabled(pos > 0)
        self.move_down_btn.setEnabled(pos < len(visible_items) - 1)

    def move_selected_specialty(self, delta: int):
        """Déplace la matière sélectionnée vers le haut (delta < 0) ou vers le bas (delta > 0)."""
        if not self.filter_only_selected_cb.isChecked():
            return
        curr_sp = self._get_current_specialty_item()
        if curr_sp is None:
            return

        visible_specs = []
        for i in range(self.tree_widget.topLevelItemCount()):
            item = self.tree_widget.topLevelItem(i)
            if not item.isHidden():
                sp = item.data(0, Qt.ItemDataRole.UserRole)
                if sp:
                    visible_specs.append(sp)

        curr_name = curr_sp.data(0, Qt.ItemDataRole.UserRole)
        if curr_name not in visible_specs:
            return

        pos = visible_specs.index(curr_name)
        new_pos = pos + delta
        if new_pos < 0 or new_pos >= len(visible_specs):
            return

        visible_specs[pos], visible_specs[new_pos] = visible_specs[new_pos], visible_specs[pos]
        current_full = self.get_ordered_specialties()
        hidden_specs = [sp for sp in current_full if sp not in visible_specs]
        self.specialty_priority_order = visible_specs + hidden_specs

        self._sync_tree_priority_presentation()
        self.tree_widget.setCurrentItem(curr_sp)
        self.tree_widget.scrollToItem(curr_sp)
        self._update_priority_buttons_state()

    def on_tree_specialty_order_changed(self, new_order: List[str]):
        """Met à jour l'ordre de priorité après un glisser-déposer dans l'arborescence."""
        self.specialty_priority_order = [sp for sp in new_order if sp]
        self._sync_tree_priority_presentation()

    def on_reset_priority_order_clicked(self):
        """Rétablit l'ordre de priorité par défaut (ECOS puis alphabétique)."""
        self.specialty_priority_order = []
        self._sync_tree_priority_presentation()

    def apply_filter(self):
        """Filtre l'arborescence selon la recherche textuelle et l'état de sélection."""
        query = normalize_tag_key(self.search_input.text())
        only_selected = self.filter_only_selected_cb.isChecked()

        for sp, parent in self.specialty_items.items():
            is_checked = parent.checkState(0) in (Qt.CheckState.Checked, Qt.CheckState.PartiallyChecked)

            if only_selected and not is_checked:
                parent.setHidden(True)
                continue

            sp_norm = normalize_tag_key(sp)
            if sp == "ECOS":
                sp_norm = f"{sp_norm} sdd situations de depart"
            parent_matches = (not query) or (query in sp_norm)

            matching_children = 0
            child_count = parent.childCount()

            for i in range(child_count):
                child = parent.child(i)
                child_text_norm = normalize_tag_key(child.text(0))
                child_matches = (not query) or (query in child_text_norm)
                child_checked = child.checkState(0) in (Qt.CheckState.Checked, Qt.CheckState.PartiallyChecked)

                sub_matches_count = 0
                if getattr(child, "has_subtags", False):
                    for j in range(child.childCount()):
                        sub_child = child.child(j)
                        sub_norm = normalize_tag_key(sub_child.text(0))
                        sub_matches = (not query) or parent_matches or child_matches or (query in sub_norm)
                        sub_chk = (sub_child.checkState(0) == Qt.CheckState.Checked)
                        if only_selected:
                            sub_visible = sub_chk and sub_matches
                        else:
                            sub_visible = sub_matches
                        sub_child.setHidden(not sub_visible)
                        if sub_visible:
                            sub_matches_count += 1

                if getattr(child, "has_subtags", False):
                    child_visible = (sub_matches_count > 0)
                else:
                    if only_selected:
                        child_visible = child_checked and (parent_matches or child_matches)
                    else:
                        child_visible = parent_matches or child_matches

                child.setHidden(not child_visible)
                if child_visible:
                    matching_children += 1
                    if query and not parent_matches:
                        child.setExpanded(True)

            if not query:
                parent.setHidden(False)
            else:
                if parent_matches or matching_children > 0:
                    parent.setHidden(False)
                    if matching_children > 0 and not parent_matches:
                        parent.setExpanded(True)
                else:
                    parent.setHidden(True)

        if only_selected:
            self._updating_checks = True
            try:
                rank = 1
                for i in range(self.tree_widget.topLevelItemCount()):
                    item = self.tree_widget.topLevelItem(i)
                    sp = item.data(0, Qt.ItemDataRole.UserRole)
                    base_label = self._specialty_base_labels.get(sp, item.text(0))
                    if not item.isHidden():
                        item.setText(0, f"{rank}. {base_label}")
                        rank += 1
                    else:
                        item.setText(0, base_label)
            finally:
                self._updating_checks = False
            self._update_priority_buttons_state()

    def on_threshold_changed(self):
        """Réactualise l'analyse du curriculum lors d'un changement de seuil."""
        self.load_data()

    def update_selection_summary(self):
        """Met à jour l'indicateur textuel de sélection en temps réel."""
        selected_specs_count = 0
        total_items = 0
        total_cards = 0

        for sp, parent in self.specialty_items.items():
            state = parent.checkState(0)
            if state in (Qt.CheckState.Checked, Qt.CheckState.PartiallyChecked):
                selected_specs_count += 1
                if sp == "ECOS":
                    # Pour ECOS, si le deck global est coché, compter 1 paquet et les cartes totales
                    ecos_global_checked = False
                    for i in range(parent.childCount()):
                        child = parent.child(i)
                        if child.checkState(0) == Qt.CheckState.Checked and getattr(child, "item_tag", "") == "EDN::SDD*":
                            ecos_global_checked = True
                            break
                    if ecos_global_checked or state == Qt.CheckState.Checked:
                        total_items += 1
                        total_cards += parent.data(2, Qt.ItemDataRole.UserRole) or 0
                    else:
                        for i in range(parent.childCount()):
                            child = parent.child(i)
                            if child.checkState(0) == Qt.CheckState.Checked:
                                total_items += 1
                                total_cards += getattr(child, "spec_cards", 0)
                else:
                    for i in range(parent.childCount()):
                        child = parent.child(i)
                        if getattr(child, "has_subtags", False):
                            for j in range(child.childCount()):
                                sub_child = child.child(j)
                                if sub_child.checkState(0) == Qt.CheckState.Checked:
                                    total_items += 1
                                    total_cards += getattr(sub_child, "spec_cards", 0)
                        else:
                            if child.checkState(0) == Qt.CheckState.Checked:
                                total_items += 1
                                total_cards += getattr(child, "spec_cards", 0)

        c = get_theme_colors(self.is_dark_mode())
        if selected_specs_count == 0:
            self.summary_label.setText("Aucune discipline sélectionnée")
            self.summary_label.setStyleSheet(f"color: {c['text_secondary']}; font-weight: 500; font-size: 12px; padding: 2px 0;")
        else:
            disc_str = f"{selected_specs_count} discipline{'s' if selected_specs_count > 1 else ''}"
            items_str = f"{total_items} item{'s' if total_items > 1 else ''}/paquet{'s' if total_items > 1 else ''}"
            cards_str = f"{total_cards} carte{'s' if total_cards > 1 else ''} estimée{'s' if total_cards > 1 else ''}"
            self.summary_label.setText(f"Sélection : {disc_str} • {items_str} • {cards_str}")
            self.summary_label.setStyleSheet(f"color: {c['accent']}; font-weight: 600; font-size: 12px; padding: 2px 0;")

    def get_selected_data(self) -> Tuple[List[str], Dict[str, List[str]]]:
        """Retourne la liste des spécialités cochées (dans l'ordre de priorité) et le dictionnaire des items sélectionnés."""
        selected_specs = []
        selected_items = {}

        for sp in self.get_ordered_specialties():
            parent = self.specialty_items.get(sp)
            if parent is None:
                continue
            state = parent.checkState(0)
            if state in (Qt.CheckState.Checked, Qt.CheckState.PartiallyChecked):
                selected_specs.append(sp)
                checked_tags = []
                for i in range(parent.childCount()):
                    child = parent.child(i)
                    b_tag = getattr(child, "item_tag", "")
                    has_sub = getattr(child, "has_subtags", False)
                    if not has_sub:
                        if child.checkState(0) == Qt.CheckState.Checked and b_tag:
                            checked_tags.append(b_tag)
                    else:
                        if child.checkState(0) == Qt.CheckState.Checked and b_tag:
                            checked_tags.append(b_tag)
                        elif child.checkState(0) == Qt.CheckState.PartiallyChecked and b_tag:
                            for j in range(child.childCount()):
                                sub_child = child.child(j)
                                if sub_child.checkState(0) == Qt.CheckState.Checked:
                                    s_name = sub_child.subtag_data.get("name") if sub_child.subtag_data else ""
                                    if s_name:
                                        checked_tags.append(f"{b_tag}::{s_name}")
                selected_items[sp] = checked_tags

        return selected_specs, selected_items

    def get_selected_specialties(self) -> List[str]:
        """Rétrocompatibilité : retourne la liste des spécialités sélectionnées."""
        return self.get_selected_data()[0]

    def _update_order_hint(self):
        """Affiche la légende des 4 paliers lorsque le Tri intelligent est sélectionné."""
        if hasattr(self, "smart_sort_hint_label") and hasattr(self, "order_combo"):
            self.smart_sort_hint_label.setVisible(
                self.order_combo.currentData() == ORDER_SMART_SORT
            )

    def collect_current_settings(self) -> Dict[str, Any]:
        """Collecte l'ensemble des réglages actuels de l'interface en préservant les clés existantes."""
        selected_specs, selected_items = self.get_selected_data()
        fully_checked = []
        for sp, parent in self.specialty_items.items():
            if parent.checkState(0) == Qt.CheckState.Checked:
                fully_checked.append(sp)

        scope = "volet_matiere" if self.radio_scope_matiere.isChecked() else "item_complet"
        card_filter = self.status_combo.currentData() or "due_only"
        rank_filter = self.rank_combo.currentData() or "all"
        order_val = self.order_combo.currentData()
        if order_val is None:
            order_val = "inherit"
        resched = self.resched_checkbox.isChecked()
        filter_selected = self.filter_only_selected_cb.isChecked()
        item_sort_mode = (
            self.item_sort_combo.currentData()
            if hasattr(self, "item_sort_combo")
            else ITEM_SORT_NUMBER
        ) or ITEM_SORT_NUMBER
        sort_by_cards = (item_sort_mode != ITEM_SORT_NUMBER)
        ordered_notify = self.ordered_notify_cb.isChecked() if hasattr(self, "ordered_notify_cb") else True
        ordered_ignore_subdecks = (
            self.ordered_ignore_subdecks_cb.isChecked()
            if hasattr(self, "ordered_ignore_subdecks_cb")
            else True
        )
        ordered_mindmap_mode = (
            self.ordered_mindmap_combo.currentData()
            if hasattr(self, "ordered_mindmap_combo")
            else ORDERED_MINDMAP_OFF
        )
        if ordered_mindmap_mode not in VALID_ORDERED_MINDMAP_MODES:
            ordered_mindmap_mode = ORDERED_MINDMAP_OFF
        threshold = self.threshold_spin.value()

        base = dict(self.saved_settings) if isinstance(self.saved_settings, dict) else {}
        if order_val != ORDER_SMART_SORT:
            base["previous_non_smart_order"] = order_val
        base.update({
            "selected_specs": selected_specs,
            "selected_items": selected_items,
            "fully_checked_specs": fully_checked,
            "specialty_priority_order": list(self.specialty_priority_order),
            "threshold": threshold,
            "scope": scope,
            "card_filter": card_filter,
            "rank_filter": rank_filter,
            "order": order_val,
            "resched": resched,
            "filter_only_selected": filter_selected,
            "item_sort_mode": item_sort_mode,
            "sort_items_by_cards": sort_by_cards,
            "ordered_notify_item_change": ordered_notify,
            "ordered_ignore_subdecks": ordered_ignore_subdecks,
            "ordered_mindmap_mode": ordered_mindmap_mode,
        })
        return base

    def save_current_settings(self):
        """Enregistre les réglages actuels de l'utilisateur."""
        try:
            settings = self.collect_current_settings()
            save_filtered_decks_settings(settings)
            self.saved_settings = settings
        except Exception as e:
            log_error(f"Erreur sauvegarde réglages utilisateur : {e}")

    def reject(self):
        """Sauvegarde les réglages avant fermeture du dialogue."""
        self.save_current_settings()
        super().reject()

    def accept(self):
        """Sauvegarde les réglages lors de la validation du dialogue."""
        self.save_current_settings()
        super().accept()

    def closeEvent(self, event):
        """Sauvegarde les réglages lors de la fermeture de la fenêtre."""
        self.save_current_settings()
        super().closeEvent(event)

    def _open_unlock_item_dialog(self):
        """Ouvre le dialogue de déblocage progressif d'item avec pré-remplissage contextuel."""
        import re as _re
        initial_query = ""
        curr = self.tree_widget.currentItem()
        if curr is not None and not getattr(curr, "is_specialty", True):
            text0 = curr.text(0) or ""
            m_num = _re.search(r'^(?:Item\s+)?0*(\d+)\b', text0.strip(), _re.IGNORECASE)
            if m_num:
                initial_query = m_num.group(1)
            else:
                initial_query = text0
        if not initial_query:
            initial_query = self.search_input.text().strip()

        from .unlock_item import show_unlock_item_dialog
        did_unlock = show_unlock_item_dialog(parent=self, initial_query=initial_query)
        if did_unlock:
            self.update_active_decks_status()
            self.update_selection_summary()
            if mw:
                mw.reset()

    def on_generate_clicked(self):
        """Déclenche la génération de l'arborescence des paquets filtrés."""
        self.save_current_settings()
        selected_specs, selected_items = self.get_selected_data()
        if not selected_specs:
            showWarning("Veuillez cocher au moins une discipline ou matière à générer.", parent=self)
            return

        total_items = sum(len(items) for items in selected_items.values())
        if total_items == 0:
            showWarning("Aucun item sélectionné dans les disciplines cochées.", parent=self)
            return

        scope = "volet_matiere" if self.radio_scope_matiere.isChecked() else "item_complet"
        card_filter = self.status_combo.currentData() or "due_only"
        rank_filter = self.rank_combo.currentData() or "all"
        resched = self.resched_checkbox.isChecked()

        order_val = self.order_combo.currentData()
        if order_val is None:
            order_val = "inherit"

        options = {
            "root_name": ROOT_DECK_NAME,
            "scope": scope,
            "card_filter": card_filter,
            "rank_filter": rank_filter,
            "order": order_val,
            "resched": resched,
            "rebuild": True,
            "specialty_priority_order": list(self.specialty_priority_order)
        }

        self._set_busy_state(True)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        QApplication.processEvents()

        def update_progress(current, total, deck_name):
            if total > 0:
                pct = int((current / total) * 100)
                self.progress_bar.setValue(pct)
            QApplication.processEvents()

        try:
            res = generate_filtered_hierarchy(
                selected_specialties=selected_specs,
                curriculum_data=self.curriculum_data,
                options=options,
                progress_callback=update_progress,
                selected_items=selected_items
            )
        finally:
            self.progress_bar.setVisible(False)
            self._set_busy_state(False)

        if res.get("success"):
            created = res.get("created_decks", 0)
            cards = res.get("rebuilt_cards", 0)
            preset_name = res.get("inherited_preset_name", "Par défaut")
            order_line = (
                "• Ordre des cartes : Tri intelligent (Sommaire → Thérapeutique)\n"
                if order_val == ORDER_SMART_SORT
                else ""
            )
            showInfo(
                f"Génération terminée avec succès.\n\n"
                f"• Paquets filtrés créés / mis à jour : {created}\n"
                f"• Cartes actuellement allouées : {cards}\n"
                f"{order_line}"
                f"• Options de révision héritées : Preset '{preset_name}'\n"
                f"• Emplacement : {ROOT_DECK_NAME}\n\n"
                f"L'arborescence est disponible dans la fenêtre principale d'Anki.",
                parent=self
            )
            if mw:
                mw.reset()
            self.accept()
        else:
            showWarning(f"Erreur lors de la génération : {res.get('error', 'Erreur inconnue')}", parent=self)

    def on_rebuild_clicked(self):
        """Reconstruit et réattribue les cartes dans tous les paquets filtrés existants."""
        self.save_current_settings()

        dids = get_edn_filtered_deck_ids()
        if not dids:
            showInfo(
                "Aucun paquet filtré actif n'a été détecté sous 'EDN - Paquets Filtrés'.\n\n"
                "Utilisez le bouton 'Générer les paquets filtrés' pour créer l'arborescence.",
                parent=self
            )
            return

        self._set_busy_state(True)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        QApplication.processEvents()

        def update_progress(current, total, did):
            if total > 0:
                pct = int((current / total) * 100)
                self.progress_bar.setValue(pct)
            QApplication.processEvents()

        try:
            res = rebuild_all_edn_filtered_decks(progress_callback=update_progress)
            count = res.get("count", 0)
            total_cards = res.get("total_cards", 0)
            if mw:
                mw.reset()
            self.update_active_decks_status()
            tooltip(f"{count} paquets filtrés régénérés ({total_cards} cartes allouées).")
        except Exception as e:
            log_error(f"Erreur lors de la régénération des paquets filtrés : {e}")
            showWarning(f"Erreur lors de la régénération : {e}", parent=self)
        finally:
            self.progress_bar.setVisible(False)
            self._set_busy_state(False)

    def _set_busy_state(self, busy: bool) -> None:
        """Désactive les boutons d'action et affiche un curseur d'attente pendant les opérations."""
        for attr in ("generate_btn", "rebuild_btn", "empty_btn", "delete_btn"):
            btn = getattr(self, attr, None)
            if btn is not None:
                btn.setEnabled(not busy)
        if busy:
            QApplication.setOverrideCursor(QCursor(Qt.CursorShape.WaitCursor))
        else:
            QApplication.restoreOverrideCursor()
            self.update_active_decks_status()

    def on_empty_clicked(self):
        """Vide tous les paquets filtrés EDN sans supprimer l'arborescence."""
        self.save_current_settings()
        if not askUser(
            "Voulez-vous vider tous les paquets filtrés sous 'EDN - Paquets Filtrés' ?\n\n"
            "Toutes les cartes réintégreront instantanément le paquet principal Anki EDN "
            "sans modifier vos échéances de révision.",
            parent=self
        ):
            return

        count = empty_all_edn_filtered_decks()
        if mw:
            mw.reset()
        self.update_active_decks_status()
        tooltip(f"{count} paquets filtrés vidés avec succès.")

    def on_delete_clicked(self):
        """Supprime complètement l'arborescence des paquets filtrés après vidage."""
        if not askUser(
            "Êtes-vous certain de vouloir supprimer l'arborescence 'EDN - Paquets Filtrés' ?\n\n"
            "Toutes les cartes seront automatiquement réintégrées dans leur paquet d'origine.",
            parent=self
        ):
            return

        success = delete_all_edn_filtered_decks()
        if mw:
            mw.reset()
        self.update_active_decks_status()
        if success:
            showInfo("L'arborescence des paquets filtrés a été supprimée.", parent=self)
            self.accept()
        else:
            showInfo("Aucune arborescence active à supprimer.", parent=self)


def open_filtered_decks_dialog(parent=None, initial_query: str = ""):
    """Ouvre la fenêtre du générateur de paquets filtrés."""
    dialog = FilteredDecksDialog(parent or mw, initial_query=initial_query)
    dialog.exec()
