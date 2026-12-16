"""
Module de révision ordonnée d'une matière EDN (item par item, facilité décroissante)
sans retour au menu principal, avec infobulle native Anki,
protection contre l'annulation (Ctrl+Z) et contrôles pour passer un item ou une matière.
"""

import time
from typing import Optional, List, Dict, Any, Tuple

from aqt import mw, gui_hooks
from aqt.qt import QTimer
from aqt.utils import tooltip

from .filtered_decks import (
    ROOT_DECK_NAME,
    load_filtered_decks_settings,
    get_subject_ordered_leaf_decks,
    get_root_ordered_leaf_decks,
    prepare_ordered_subject_decks,
    get_deck_due_counts_map,
)
from .logger import log, log_error

ORDERED_SKIP_ITEM_KEY = "ordered_skip_item_reviewer"
ORDERED_SKIP_ITEM_DEFAULT = "Alt+Right"
ORDERED_SKIP_SUBJECT_KEY = "ordered_skip_subject_reviewer"
ORDERED_SKIP_SUBJECT_DEFAULT = "Alt+Shift+Right"
ORDERED_START_RESUME_KEY = "ordered_session_start_or_resume"
ORDERED_START_RESUME_DEFAULT = "Ctrl+Alt+G"


def _safe_tooltip(msg: str, parent: Any = None, period: int = 3000) -> None:
    """Affiche une infobulle native Anki (bas-gauche) uniquement si Qt est initialisé."""
    try:
        if mw and getattr(mw, "app", None):
            target_parent = parent if (parent is not None and hasattr(parent, "mapToGlobal")) else mw
            tooltip(msg, period=period, parent=target_parent)
    except Exception:
        pass


def _get_skip_shortcuts() -> Tuple[str, str]:
    """Retourne les raccourcis actifs pour passer l'item et passer la matière."""
    try:
        from .shared_menu import get_shortcut
        item_sc = get_shortcut(ORDERED_SKIP_ITEM_KEY, ORDERED_SKIP_ITEM_DEFAULT) or ORDERED_SKIP_ITEM_DEFAULT
        subj_sc = get_shortcut(ORDERED_SKIP_SUBJECT_KEY, ORDERED_SKIP_SUBJECT_DEFAULT) or ORDERED_SKIP_SUBJECT_DEFAULT
        return item_sc, subj_sc
    except Exception:
        return ORDERED_SKIP_ITEM_DEFAULT, ORDERED_SKIP_SUBJECT_DEFAULT


def _get_start_resume_shortcut() -> str:
    """Retourne le raccourci actif pour commencer ou reprendre la révision guidée."""
    try:
        from .shared_menu import get_shortcut
        return get_shortcut(ORDERED_START_RESUME_KEY, ORDERED_START_RESUME_DEFAULT) or ORDERED_START_RESUME_DEFAULT
    except Exception:
        return ORDERED_START_RESUME_DEFAULT


def _format_banner_subtitle(entry: Dict[str, Any], card_count: int, fallback_index: int = 1, fallback_total: int = 1) -> str:
    """Formate le sous-titre de suivi (conservé pour compatibilité interne)."""
    item_idx = int(entry.get("item_index", fallback_index))
    item_tot = int(entry.get("item_total_count", fallback_total))
    sub_idx = int(entry.get("sub_index", 1))
    sub_tot = int(entry.get("sub_total", 1))
    base = f"{card_count} carte(s) • Item {item_idx} / {item_tot}"
    if sub_tot > 1:
        return f"{base} • Sous-partie {sub_idx}/{sub_tot}"
    return base


class OrderedSubjectSessionManager:
    """
    Gère une session de révision ordonnée sur une matière EDN :
    enchaîne automatiquement les paquets filtrés d'items sans repasser par l'écran d'accueil.
    """

    def __init__(self):
        self.active: bool = False
        self.paused: bool = False
        self.is_root_session: bool = False
        self.subject_name: str = ""
        self.subject_short_name: str = ""
        self.subject_did: int = 0
        self.leaf_decks: List[Dict[str, Any]] = []
        self.current_index: int = 0
        self.paused_did: int = 0
        self.notify_on_change: bool = True
        self.skipped_items: set = set()
        self.skipped_subjects: set = set()
        self._undo_in_progress: bool = False
        self._last_undo_monotonic: float = 0.0
        self._skip_in_progress: bool = False

    def stop_session(self) -> None:
        """Réinitialise l'état de la session ordonnée."""
        self.active = False
        self.paused = False
        self.is_root_session = False
        self.subject_name = ""
        self.subject_short_name = ""
        self.subject_did = 0
        self.leaf_decks = []
        self.current_index = 0
        self.paused_did = 0
        self.skipped_items.clear()
        self.skipped_subjects.clear()

    def pause_session(self, paused_did: int = 0) -> None:
        """Met la session en pause (ex: appui sur S ou Ctrl+Z) tout en conservant le contexte pour reprise."""
        self.active = False
        self.paused = True
        self.paused_did = int(paused_did or 0)

    def on_state_did_undo(self, *args, **kwargs) -> None:
        """Enregistre le timestamp d'une annulation (Ctrl+Z) pour empêcher tout saut d'item involontaire."""
        self._last_undo_monotonic = time.monotonic()

    def _is_undo_active(self, window_sec: float = 1.0) -> bool:
        """Indique si une opération d'annulation vient d'être exécutée ou est en cours."""
        if self._undo_in_progress:
            return True
        if self._last_undo_monotonic <= 0.0:
            return False
        return (time.monotonic() - self._last_undo_monotonic) < window_sec

    def _entry_item_key(self, entry: Dict[str, Any]) -> str:
        """Retourne l'identifiant stable de l'item parent pour une entrée feuille."""
        if entry.get("item_key"):
            return str(entry["item_key"])
        subj = str(entry.get("subject_short", self.subject_short_name or ""))
        lbl = str(entry.get("item_label", entry.get("short_label", "")))
        return f"{subj}::{lbl}"

    def has_other_subjects(self) -> bool:
        """Retourne True s'il reste au moins une autre matière non passée après l'entrée courante."""
        if not self.leaf_decks or not (0 <= self.current_index < len(self.leaf_decks)):
            return False
        cur_subj = str(self.leaf_decks[self.current_index].get("subject_short", ""))
        for entry in self.leaf_decks[self.current_index + 1:]:
            subj = str(entry.get("subject_short", ""))
            if subj and subj != cur_subj and subj not in self.skipped_subjects:
                if self._entry_item_key(entry) not in self.skipped_items:
                    return True
        return False

    def get_resume_info(self, current_did: int = 0) -> Optional[Dict[str, Any]]:
        """
        Retourne les informations de reprise si une session est en pause et que
        le paquet courant fait partie de la session en cours.
        """
        if not self.paused or not self.leaf_decks:
            return None
        if current_did:
            known_dids = {int(d["did"]) for d in self.leaf_decks}
            if int(current_did) not in known_dids and int(current_did) != int(self.paused_did):
                return None
        safe_idx = max(0, min(self.current_index, len(self.leaf_decks) - 1))
        cur_entry = self.leaf_decks[safe_idx]
        return {
            "label": self.subject_short_name or ROOT_DECK_NAME,
            "index": int(cur_entry.get("item_index", safe_idx + 1)),
            "total": int(cur_entry.get("item_total_count", len(self.leaf_decks))),
            "has_other_subjects": self.has_other_subjects(),
        }

    def _show_banner(self, parent_mw, title: str, subtitle: str = "") -> None:
        """Affiche la notification native Anki (infobulle jaune en bas à gauche) avec matière et item."""
        if title:
            _safe_tooltip(title, parent=parent_mw)

    def _find_next_available_index(self, col, start_idx: int) -> Tuple[Optional[int], int]:
        """
        Recherche le prochain paquet feuille non vide à partir de `start_idx`,
        en ignorant les items et matières explicitement passés.
        """
        if not col or not self.leaf_decks:
            return None, 0
        counts_map = get_deck_due_counts_map(col)
        for idx in range(max(0, start_idx), len(self.leaf_decks)):
            entry = self.leaf_decks[idx]
            subj = str(entry.get("subject_short", ""))
            if subj in self.skipped_subjects:
                continue
            if self._entry_item_key(entry) in self.skipped_items:
                continue
            cnt = counts_map.get(int(entry["did"]), 0)
            if cnt > 0:
                return idx, cnt
        return None, 0

    def _transition_to_entry(
        self,
        parent_mw,
        target_idx: int,
        target_count: int,
        title_prefix: str = "",
    ) -> None:
        """Bascule immédiatement le Reviewer vers l'entrée `target_idx`."""
        col = parent_mw.col
        target_deck = self.leaf_decks[target_idx]
        self.active = True
        self.paused = False
        self.paused_did = 0
        self.current_index = target_idx

        self._skip_in_progress = True
        try:
            col.decks.select(target_deck["did"])
            if getattr(parent_mw, "state", "") == "review":
                parent_mw.reset()
            else:
                parent_mw.moveToState("review")
        finally:
            self._skip_in_progress = False

        subj_label = target_deck.get("subject_short", self.subject_short_name)
        title = f"{title_prefix}{subj_label} — {target_deck['short_label']}"
        subtitle = _format_banner_subtitle(target_deck, target_count, target_idx + 1, len(self.leaf_decks))
        if self.notify_on_change:
            self._show_banner(parent_mw, title, subtitle)
        elif title_prefix:
            _safe_tooltip(title)

    def _finish_session(self, parent_mw, title: str, subtitle: str) -> None:
        """Termine proprement la session ordonnée et revient sur l'aperçu du conteneur."""
        col = getattr(parent_mw, "col", None) if parent_mw else None
        subj_did = self.subject_did
        should_notify = self.notify_on_change

        self._skip_in_progress = True
        try:
            self.stop_session()
            if col and subj_did:
                col.decks.select(subj_did)
                if getattr(parent_mw, "state", "") == "review":
                    parent_mw.moveToState("overview")
                elif getattr(parent_mw, "overview", None):
                    QTimer.singleShot(0, lambda: parent_mw.overview.refresh())
        finally:
            self._skip_in_progress = False

        if should_notify:
            self._show_banner(parent_mw, title, subtitle)
        else:
            _safe_tooltip(title)

    def start_session(
        self,
        parent_mw,
        subject_did: int,
        notify_on_change: Optional[bool] = None,
    ) -> bool:
        """
        Démarre la révision ordonnée d'une matière (item par item, facilité décroissante).
        Retourne True si la session a bien démarré.
        """
        if not parent_mw or not getattr(parent_mw, "col", None):
            return False

        col = parent_mw.col
        subject_deck = col.decks.get(subject_did)
        if not subject_deck or subject_deck.get("dyn", False):
            return False

        subject_name = subject_deck.get("name", "")
        is_root = subject_name.strip().lower() == ROOT_DECK_NAME.lower()
        is_subject = subject_name.startswith(f"{ROOT_DECK_NAME}::")
        if not is_root and not is_subject:
            return False

        settings = load_filtered_decks_settings()
        sort_by_cards = bool(settings.get("sort_items_by_cards", False))
        ignore_subdecks = bool(settings.get("ordered_ignore_subdecks", True))
        if notify_on_change is None:
            notify_on_change = bool(settings.get("ordered_notify_item_change", True))

        if is_root:
            leaf_decks = get_root_ordered_leaf_decks(
                col,
                subject_name,
                sort_by_cards=sort_by_cards,
                ignore_subdecks=ignore_subdecks,
            )
        else:
            leaf_decks = get_subject_ordered_leaf_decks(col, subject_name, sort_by_cards=sort_by_cards)

        if not leaf_decks:
            _safe_tooltip("Aucune carte à réviser dans cette sélection.")
            return False

        prepare_ordered_subject_decks(col, [d["did"] for d in leaf_decks])
        if is_root:
            leaf_decks = get_root_ordered_leaf_decks(
                col,
                subject_name,
                sort_by_cards=sort_by_cards,
                ignore_subdecks=ignore_subdecks,
            )
        else:
            leaf_decks = get_subject_ordered_leaf_decks(col, subject_name, sort_by_cards=sort_by_cards)

        if not leaf_decks:
            _safe_tooltip("Aucune carte à réviser dans cette sélection.")
            return False

        self.active = True
        self.paused = False
        self.is_root_session = is_root
        self.subject_name = subject_name
        self.subject_short_name = "EDN" if is_root else subject_name.split("::")[-1]
        self.subject_did = int(subject_did)
        self.leaf_decks = leaf_decks
        self.current_index = 0
        self.paused_did = 0
        self.notify_on_change = bool(notify_on_change)
        self.skipped_items.clear()
        self.skipped_subjects.clear()

        first = self.leaf_decks[0]
        col.decks.select(first["did"])
        parent_mw.moveToState("review")

        if self.notify_on_change:
            subj_label = first.get("subject_short", self.subject_short_name)
            sub_txt = _format_banner_subtitle(first, first["count"], 1, len(self.leaf_decks))
            self._show_banner(
                parent_mw,
                f"{subj_label} — {first['short_label']}",
                sub_txt,
            )

        log(
            f"Session ordonnée démarrée pour {self.subject_short_name} : "
            f"{len(self.leaf_decks)} paquet(s), premier = {first['short_label']}"
        )
        return True

    def resume_session(self, parent_mw) -> bool:
        """
        Reprend une session ordonnée mise en pause (ex: après appui sur S).
        Si le paquet courant a été vidé/terminé entre-temps, passe au suivant non vide.
        """
        if not self.paused or not self.leaf_decks or not parent_mw or not getattr(parent_mw, "col", None):
            return False

        col = parent_mw.col
        start_idx = max(0, min(self.current_index, len(self.leaf_decks) - 1))
        target_idx, target_count = self._find_next_available_index(col, start_idx)

        if target_idx is not None:
            changed_item = target_idx != self.current_index
            prefix = "" if changed_item else "Reprise : "
            self._transition_to_entry(parent_mw, target_idx, target_count, title_prefix=prefix)
            return True

        subj_short = self.subject_short_name
        total_items = int(self.leaf_decks[-1].get("item_total_count", len(self.leaf_decks)))
        self._finish_session(
            parent_mw,
            f"{subj_short} terminée",
            f"{total_items} / {total_items} items révisés",
        )
        return False

    def start_or_resume_session(self, parent_mw=None) -> bool:
        """
        Démarre une session de révision guidée (matière/racine courante en Overview,
        sinon paquet racine EDN) ou reprend la session en pause.
        """
        target_mw = parent_mw or mw
        if not target_mw or not getattr(target_mw, "col", None):
            return False

        if self.paused:
            return self.resume_session(target_mw)

        if self.active:
            _safe_tooltip("Une session de révision guidée est déjà en cours.")
            return True

        col = target_mw.col
        if getattr(target_mw, "state", "") == "overview":
            cur = col.decks.current()
            if cur and not cur.get("dyn", False):
                cur_name = str(cur.get("name", ""))
                is_root = cur_name.strip().lower() == ROOT_DECK_NAME.lower()
                is_subject = cur_name.startswith(f"{ROOT_DECK_NAME}::")
                if is_root or is_subject:
                    return self.start_session(target_mw, cur["id"])

        root_deck = col.decks.by_name(ROOT_DECK_NAME)
        if root_deck:
            return self.start_session(target_mw, root_deck["id"])

        _safe_tooltip("Aucun paquet filtré EDN trouvé. Générez vos paquets filtrés (Ctrl+Alt+F).")
        return False

    def skip_current_item(self, parent_mw=None) -> bool:
        """Passe l'item courant (y compris tous ses sous-items restants) vers le suivant."""
        target_mw = parent_mw or mw
        if (not self.active and not self.paused) or not self.leaf_decks or not target_mw or not getattr(target_mw, "col", None):
            return False

        safe_idx = max(0, min(self.current_index, len(self.leaf_decks) - 1))
        cur_entry = self.leaf_decks[safe_idx]
        cur_item_key = self._entry_item_key(cur_entry)
        cur_item_label = cur_entry.get("item_label", cur_entry.get("short_label", ""))
        self.skipped_items.add(cur_item_key)

        next_idx, next_count = self._find_next_available_index(target_mw.col, safe_idx + 1)
        if next_idx is not None:
            self._transition_to_entry(target_mw, next_idx, next_count, title_prefix="Item passé → ")
            return True

        self._finish_session(
            target_mw,
            f"Item passé : {cur_item_label}",
            "Fin de la session ordonnée",
        )
        return False

    def skip_current_subject(self, parent_mw=None) -> bool:
        """Passe tous les items restants de la matière courante vers la matière suivante."""
        target_mw = parent_mw or mw
        if (not self.active and not self.paused) or not self.leaf_decks or not target_mw or not getattr(target_mw, "col", None):
            return False

        safe_idx = max(0, min(self.current_index, len(self.leaf_decks) - 1))
        cur_entry = self.leaf_decks[safe_idx]
        cur_subj = str(cur_entry.get("subject_short", self.subject_short_name or ""))
        if cur_subj:
            self.skipped_subjects.add(cur_subj)

        next_idx, next_count = self._find_next_available_index(target_mw.col, safe_idx + 1)
        if next_idx is not None:
            self._transition_to_entry(target_mw, next_idx, next_count, title_prefix="Matière passée → ")
            return True

        self._finish_session(
            target_mw,
            f"Matière passée : {cur_subj}",
            "Fin de la session ordonnée",
        )
        return False

    def on_state_did_change(self, new_state: str, old_state: str) -> None:
        """
        Hook Anki : détecte la fin d'un paquet d'item (`review` -> `overview`)
        et passe directement au prochain item non vide sans repasser par le menu.
        """
        if not self.active or self._skip_in_progress:
            return

        if new_state == "deckBrowser":
            self.stop_session()
            return

        if not (old_state == "review" and new_state == "overview"):
            return

        if not mw or not getattr(mw, "col", None):
            self.stop_session()
            return

        col = mw.col
        current_did = 0
        try:
            current_did = int(col.decks.selected() or 0)
        except Exception:
            pass

        if self._is_undo_active():
            self.pause_session(current_did)
            return

        if 0 <= self.current_index < len(self.leaf_decks):
            expected_did = int(self.leaf_decks[self.current_index]["did"])
            if current_did and current_did != expected_did:
                self.pause_session(current_did)
                return

        try:
            is_finished = bool(col.sched._is_finished())
        except Exception:
            is_finished = False

        if not is_finished:
            # L'utilisateur a volontairement quitté la révision vers l'aperçu (ex: touche S)
            self.pause_session(current_did)
            return

        next_idx, next_count = self._find_next_available_index(col, self.current_index + 1)
        if next_idx is not None:
            self.current_index = next_idx
            next_deck = self.leaf_decks[next_idx]
            col.decks.select(next_deck["did"])
            QTimer.singleShot(0, lambda: mw.moveToState("review"))

            if self.notify_on_change:
                subj_label = next_deck.get("subject_short", self.subject_short_name)
                self._show_banner(
                    mw,
                    f"{subj_label} — {next_deck['short_label']}",
                    _format_banner_subtitle(next_deck, next_count, next_idx + 1, len(self.leaf_decks)),
                )
        else:
            subj_did = self.subject_did
            subj_short = self.subject_short_name
            total_items = int(self.leaf_decks[-1].get("item_total_count", len(self.leaf_decks))) if self.leaf_decks else 0
            should_notify = self.notify_on_change

            self.stop_session()
            if subj_did:
                col.decks.select(subj_did)
                if getattr(mw, "overview", None):
                    QTimer.singleShot(0, lambda: mw.overview.refresh())

            if should_notify:
                self._show_banner(
                    mw,
                    f"{subj_short} terminée",
                    f"{total_items} / {total_items} items révisés",
                )


session_manager = OrderedSubjectSessionManager()
_ORDERED_SESSION_HOOKS_INIT = False
_ORDERED_UNDO_WRAPPED = False


def start_or_resume_ordered_session(parent_mw=None) -> bool:
    """Point d'entrée nommé pour démarrer ou reprendre la révision guidée."""
    target_mw = parent_mw if (parent_mw is not None and not isinstance(parent_mw, bool)) else mw
    return session_manager.start_or_resume_session(target_mw)


def _on_state_shortcuts_will_change(state: str, shortcuts: list) -> None:
    """Enregistre les raccourcis Reviewer et Overview pour passer l'item ou la matière en session ordonnée."""
    if state not in ("review", "overview") or not isinstance(shortcuts, list):
        return
    item_sc, subj_sc = _get_skip_shortcuts()
    if item_sc:
        shortcuts.append((item_sc, lambda: session_manager.skip_current_item(mw)))
    if subj_sc:
        shortcuts.append((subj_sc, lambda: session_manager.skip_current_subject(mw)))


def _on_reviewer_will_show_context_menu(reviewer: Any, menu: Any) -> None:
    """Ajoute les actions Passer l'item / Passer la matière au menu contextuel du Reviewer avec le raccourci actif."""
    if not session_manager.active or menu is None:
        return
    try:
        item_sc, subj_sc = _get_skip_shortcuts()
        menu.addSeparator()
        item_label = f"Passer l'item — Révision ordonnée ({item_sc})" if item_sc else "Passer l'item — Révision ordonnée"
        act_item = menu.addAction(item_label)
        act_item.triggered.connect(lambda *_a: session_manager.skip_current_item(mw))
        if session_manager.has_other_subjects():
            subj_label = (
                f"Passer la matière — Révision ordonnée ({subj_sc})"
                if subj_sc
                else "Passer la matière — Révision ordonnée"
            )
            act_subj = menu.addAction(subj_label)
            act_subj.triggered.connect(lambda *_a: session_manager.skip_current_subject(mw))
    except Exception as e:
        log_error(f"Erreur menu contextuel révision ordonnée: {e}")


def init_ordered_subject_session_hooks() -> None:
    """Enregistre les hooks de transition automatique, d'annulation (Ctrl+Z) et de saut."""
    global _ORDERED_SESSION_HOOKS_INIT, _ORDERED_UNDO_WRAPPED
    if _ORDERED_SESSION_HOOKS_INIT:
        return
    try:
        gui_hooks.state_did_change.append(session_manager.on_state_did_change)
        if hasattr(gui_hooks, "state_did_undo"):
            gui_hooks.state_did_undo.append(session_manager.on_state_did_undo)
        if hasattr(gui_hooks, "state_shortcuts_will_change"):
            gui_hooks.state_shortcuts_will_change.append(_on_state_shortcuts_will_change)
        if hasattr(gui_hooks, "reviewer_will_show_context_menu"):
            gui_hooks.reviewer_will_show_context_menu.append(_on_reviewer_will_show_context_menu)

        try:
            import aqt.main as _aqt_main
            _main_cls = getattr(_aqt_main, "AnkiQt", None) or getattr(_aqt_main, "MainWindow", None)
            if _main_cls is not None and not _ORDERED_UNDO_WRAPPED and hasattr(_main_cls, "onUndo"):
                orig_on_undo = _main_cls.onUndo

                def wrapped_on_undo(self_mw, *args, **kwargs):
                    session_manager._undo_in_progress = True
                    session_manager._last_undo_monotonic = time.monotonic()
                    try:
                        return orig_on_undo(self_mw, *args, **kwargs)
                    finally:
                        session_manager._undo_in_progress = False
                        session_manager._last_undo_monotonic = time.monotonic()

                _main_cls.onUndo = wrapped_on_undo
                _ORDERED_UNDO_WRAPPED = True
        except Exception as e:
            log_error(f"Erreur wrapper AnkiQt.onUndo: {e}")

        _ORDERED_SESSION_HOOKS_INIT = True
        log("Hooks de session ordonnée EDN initialisés.")
    except Exception as e:
        log_error(f"Erreur initialisation hooks session ordonnée EDN: {e}")
