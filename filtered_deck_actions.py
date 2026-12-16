"""
Module d'actions rapides pour les paquets filtrés EDN (Anki_EDN_Installer).
Ajoute un bandeau sobre directement dans la page d'aperçu (Overview) du paquet filtré :
- 'Voir dans l'explorateur' (affiche toutes les cartes de l'item / volet)
- 'Dé-suspendre rangs A' (dé-suspend uniquement les cartes de rang A et régénère)
- 'Dé-suspendre tout' (dé-suspend toutes les cartes de l'item et régénère)
- 'Scaffolder + Learn Now' (trie et passe en apprentissage immédiat les nouvelles cartes actives)
Et dans la page d'aperçu d'une matière :
- 'Révision ordonnée (item par item, facilité décroissante)' + option de notification non native
- Tri des items sur l'écran principal d'Anki (du plus rempli au plus vide)
"""

import re
import html
from typing import Optional, Tuple, List, Any, Dict

from aqt import mw, gui_hooks
from aqt.utils import tooltip, askUser
from aqt.overview import Overview, OverviewContent

from .logger import log, log_error
from .filtered_decks import (
    ROOT_DECK_NAME,
    load_filtered_decks_settings,
    save_filtered_decks_settings,
    get_edn_filtered_deck_ids,
    get_subject_ordered_leaf_decks,
    get_root_ordered_leaf_decks,
    delete_all_edn_filtered_decks,
    empty_all_edn_filtered_decks,
    rebuild_all_edn_filtered_decks,
    _is_generalites_label,
)


def is_edn_filtered_deck(deck: Optional[dict]) -> bool:
    """Vérifie si un paquet est un paquet filtré feuille issu de la hiérarchie EDN."""
    if not deck or not deck.get("dyn", False):
        return False
    name = deck.get("name", "")
    return name.startswith(ROOT_DECK_NAME) or ("EDN - Paquets Filtrés" in name)


def is_edn_root_filtered_deck(deck: Optional[dict]) -> bool:
    """Vérifie si un paquet est le conteneur racine 'EDN - Paquets Filtrés'."""
    if not deck or deck.get("dyn", False):
        return False
    return deck.get("name", "").strip().lower() == ROOT_DECK_NAME.lower()


def is_edn_subject_deck(deck: Optional[dict]) -> bool:
    """Vérifie si un paquet est un conteneur de matière directe sous 'EDN - Paquets Filtrés'."""
    if not deck or deck.get("dyn", False):
        return False
    name = deck.get("name", "")
    if not name.startswith(f"{ROOT_DECK_NAME}::"):
        return False
    return name.count("::") == 1


def extract_action_queries(deck: dict) -> Optional[Tuple[str, str, str]]:
    """
    Extrait les requêtes de recherche depuis les termes du paquet filtré :
    Retourne (query_browser, query_rank_a_suspended, query_all_suspended).
    """
    terms = deck.get("terms", [])
    if not terms or not terms[0] or not terms[0][0]:
        return None

    raw_query = terms[0][0]

    # 1. Nettoyer les clauses de statut / échéance
    base = re.sub(
        r'\(is:due\s+or\s+is:new\)|is:due|is:new|is:suspended',
        '',
        raw_query,
        flags=re.IGNORECASE
    )

    # 2. Nettoyer les filtres de rang préexistants pour retrouver la base neutre de l'item
    base_no_rank = re.sub(
        r'\(tag:Rang_[ABC]\*\s+or\s+tag:rang::[abc]\*\)',
        '',
        base,
        flags=re.IGNORECASE
    )

    clean_base = " ".join(base_no_rank.split())
    if not clean_base:
        return None

    query_browser = clean_base
    query_rank_a_suspended = f"{clean_base} (tag:Rang_A* or tag:rang::a*) is:suspended"
    query_all_suspended = f"{clean_base} is:suspended"

    return query_browser, query_rank_a_suspended, query_all_suspended


def get_suspended_counts(col, query_rank_a_suspended: str, query_all_suspended: str) -> Tuple[int, int]:
    """Compte le nombre de cartes suspendues pour les rangs A et pour tout l'item."""
    if not col:
        return (0, 0)
    try:
        count_a = len(col.find_cards(query_rank_a_suspended))
        count_all = len(col.find_cards(query_all_suspended))
        return (count_a, count_all)
    except Exception as e:
        log_error(f"Erreur calcul compteurs cartes suspendues: {e}")
        return (0, 0)


def get_new_active_cids(col, clean_base: str, did: int) -> List[int]:
    """
    Retourne les identifiants des cartes nouvelles actives (type=0, queue=0)
    correspondant à l'item (qu'elles soient déjà dans le paquet filtré ou dans le paquet EDN).
    """
    if not col:
        return []
    candidate_ids = set()
    try:
        if clean_base:
            candidate_ids.update(col.find_cards(f"{clean_base} is:new -is:suspended"))
    except Exception as e:
        log_error(f"Erreur recherche nouvelles cartes actives: {e}")
    try:
        if did:
            candidate_ids.update(
                col.db.list("SELECT id FROM cards WHERE did = ? AND type = 0 AND queue = 0", int(did))
            )
    except Exception as e:
        log_error(f"Erreur SQL nouvelles cartes paquet {did}: {e}")

    if not candidate_ids:
        return []

    placeholders = ",".join(str(int(c)) for c in sorted(candidate_ids))
    return col.db.list(
        f"SELECT id FROM cards WHERE id IN ({placeholders}) AND type = 0 AND queue = 0 ORDER BY due ASC, id ASC"
    )


def _shared_card_styles() -> str:
    """Feuille de style CSS partagée pour les encarts d'actions rapides Overview."""
    return """
<style>
.edn-actions-card {
  margin: 22px auto 12px auto;
  max-width: 640px;
  padding: 14px 18px;
  background-color: var(--canvas-elevated, #fcfcfc);
  border: 1px solid var(--border-subtle, #e0e0e0);
  border-radius: 8px;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.04);
  text-align: center;
  font-family: inherit;
}
.edn-actions-title {
  font-size: 11px;
  font-weight: 700;
  color: var(--fg-subtle, #737373);
  text-transform: uppercase;
  letter-spacing: 0.6px;
  margin-bottom: 10px;
}
.edn-actions-group {
  display: flex;
  justify-content: center;
  flex-wrap: wrap;
  gap: 8px;
}
.edn-btn {
  padding: 6px 12px;
  font-size: 13px;
  font-family: inherit;
  color: var(--fg, #020202);
  background-color: var(--button-bg, #fcfcfc);
  border: 1px solid var(--border, #c4c4c4);
  border-radius: 5px;
  cursor: pointer;
  transition: background-color 150ms ease, border-color 150ms ease;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  user-select: none;
}
.edn-btn:hover:not(:disabled) {
  background-color: var(--canvas, #f5f5f5);
  border-color: var(--button-hover-border, #999999);
}
.edn-btn:active:not(:disabled) {
  transform: translateY(1px);
}
.edn-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
  border-color: var(--border-subtle, #e4e4e4);
  background-color: var(--button-disabled, rgba(214, 214, 214, 0.5));
  color: var(--fg-disabled, #858585);
}
.edn-btn-primary {
  border-color: var(--button-primary-bg, #0969da);
  font-weight: 600;
}
.edn-resume-row {
  margin-bottom: 10px;
}
.edn-badge {
  font-size: 11px;
  font-weight: 600;
  padding: 1px 6px;
  border-radius: 10px;
  background-color: var(--canvas-inset, #f0f0f0);
  color: var(--fg-subtle, #737373);
}
.edn-actions-option {
  margin-top: 10px;
  font-size: 12px;
  color: var(--fg-subtle, #737373);
  display: inline-flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
  user-select: none;
}
.edn-finished-notice {
  margin: 16px auto 6px auto;
  font-size: 13px;
  color: var(--fg-subtle, #737373);
  font-style: italic;
  text-align: center;
}
</style>
"""


def get_quick_actions_visibility(settings: Optional[Dict[str, Any]] = None) -> Dict[str, bool]:
    """Retourne les drapeaux de visibilité des sous-éléments de l'encadré Actions rapides EDN."""
    cfg = settings if isinstance(settings, dict) else load_filtered_decks_settings()
    keys = (
        "browse",
        "unsuspend_a",
        "unsuspend_all",
        "scaffold_learn_now",
        "ordered_start",
        "sort_toggle",
        "ordered_options",
    )
    res: Dict[str, bool] = {}
    for k in keys:
        full_k = f"quick_actions_show_{k}"
        if full_k in cfg:
            res[k] = bool(cfg[full_k])
        elif k in cfg:
            res[k] = bool(cfg[k])
        else:
            res[k] = True
    return res


def _get_guided_shortcut_hint() -> str:
    """Retourne le raccourci actif pour commencer/reprendre la révision guidée."""
    try:
        from .ordered_subject_session import _get_start_resume_shortcut
        return _get_start_resume_shortcut()
    except Exception:
        return "Ctrl+Alt+G"


def render_action_panel(
    count_a: int,
    count_all: int,
    count_new: int = 0,
    resume_info: Optional[Dict[str, Any]] = None,
    visibility: Optional[Dict[str, bool]] = None,
) -> str:
    """Génère l'encart HTML/CSS sobre des actions rapides EDN (conforme kill-ai-slop)."""
    vis = get_quick_actions_visibility(visibility)

    disabled_a = 'disabled="disabled"' if count_a == 0 else ""
    disabled_all = 'disabled="disabled"' if count_all == 0 else ""
    disabled_scaff = 'disabled="disabled"' if count_new == 0 else ""

    title_a = "Aucune carte de rang A suspendue restante" if count_a == 0 else f"Dé-suspendre les {count_a} carte(s) de rang A"
    title_all = "Aucune carte suspendue restante" if count_all == 0 else f"Dé-suspendre les {count_all} carte(s) suspendue(s)"
    title_scaff = (
        "Aucune carte nouvelle active à trier"
        if count_new == 0
        else f"Trier intelligemment les {count_new} nouvelle(s) carte(s) active(s) et les placer en Learn Now"
    )

    resume_html = ""
    if resume_info and vis["ordered_start"]:
        r_label = html.escape(str(resume_info.get("label", "EDN")))
        r_idx = int(resume_info.get("index", 1))
        r_tot = int(resume_info.get("total", 1))
        guided_sc = html.escape(_get_guided_shortcut_hint())
        resume_html = (
            f'<div class="edn-resume-row" style="display:flex; justify-content:center; flex-wrap:wrap; gap:8px;">'
            f'<button type="button" class="edn-btn edn-btn-primary" '
            f'onclick="pycmd(\'edn_action:resume_ordered_session\')" '
            f'title="Reprendre l\'enchaînement automatique des paquets filtrés ({guided_sc})">'
            f'Reprendre l\'enchaînement ({r_label}) '
            f'<span class="edn-badge">{r_idx} / {r_tot}</span>'
            f'</button>'
            f'</div>'
        )

    action_buttons: List[str] = []
    if vis["browse"]:
        action_buttons.append(
            '<button type="button" class="edn-btn" onclick="pycmd(\'edn_action:browse\')" '
            'title="Ouvrir toutes les cartes de cet item dans l\'explorateur">Voir dans l\'explorateur</button>'
        )
    if vis["unsuspend_a"]:
        action_buttons.append(
            f'<button type="button" class="edn-btn" onclick="pycmd(\'edn_action:unsuspend_a\')" '
            f'{disabled_a} title="{title_a}">Dé-suspendre rangs A <span class="edn-badge">({count_a})</span></button>'
        )
    if vis["unsuspend_all"]:
        action_buttons.append(
            f'<button type="button" class="edn-btn" onclick="pycmd(\'edn_action:unsuspend_all\')" '
            f'{disabled_all} title="{title_all}">Dé-suspendre tout <span class="edn-badge">({count_all})</span></button>'
        )
    if vis["scaffold_learn_now"]:
        action_buttons.append(
            f'<button type="button" class="edn-btn" onclick="pycmd(\'edn_action:scaffold_learn_now\')" '
            f'{disabled_scaff} title="{title_scaff}">Tri intelligent + Learn Now <span class="edn-badge">({count_new})</span></button>'
        )

    if not resume_html and not action_buttons:
        return ""

    group_html = ""
    if action_buttons:
        joined = "\n    ".join(action_buttons)
        group_html = f"""
  <div class="edn-actions-group">
    {joined}
  </div>"""

    return _shared_card_styles() + f"""
<div class="edn-actions-card">
  <div class="edn-actions-title">Actions rapides EDN</div>
  {resume_html}{group_html}
</div>
"""


def _render_ordered_action_panel(
    panel_title: str,
    start_action: str,
    start_label: str,
    start_title: str,
    badge_text: str,
    total_cards: int,
    notify_enabled: bool,
    sort_by_cards: bool,
    ignore_subdecks: Optional[bool] = None,
    visibility: Optional[Dict[str, bool]] = None,
) -> str:
    """Génère l'encart d'actions rapides pour un conteneur EDN (racine ou matière)."""
    vis = get_quick_actions_visibility(visibility)

    if not vis["ordered_start"] and not vis["sort_toggle"] and not vis["ordered_options"]:
        return ""

    disabled_start = 'disabled="disabled"' if total_cards == 0 else ""
    checked_attr = 'checked="checked"' if notify_enabled else ""
    sort_label = "Tri : Cartes ↓" if sort_by_cards else "Tri : Numéro"

    guided_sc = html.escape(_get_guided_shortcut_hint())
    full_start_title = f"{start_title} ({guided_sc})"

    group_buttons: List[str] = []
    if vis["ordered_start"]:
        group_buttons.append(
            f'<button type="button" class="edn-btn" onclick="pycmd(\'{start_action}\')" '
            f'{disabled_start} title="{full_start_title}">{start_label} '
            f'<span class="edn-badge">{badge_text}</span></button>'
        )
    if vis["sort_toggle"]:
        group_buttons.append(
            f'<button type="button" class="edn-btn" onclick="pycmd(\'edn_action:toggle_sort_items\')" '
            f'title="Basculer l\'ordre des matières et items (du plus rempli au plus vide ou par numéro)">{sort_label}</button>'
        )

    group_html = ""
    if group_buttons:
        joined_btns = "\n    ".join(group_buttons)
        group_html = f"""
  <div class="edn-actions-group">
    {joined_btns}
  </div>"""

    options_html = ""
    if vis["ordered_options"]:
        ignore_subdecks_html = ""
        if ignore_subdecks is not None:
            ignore_checked_attr = 'checked="checked"' if ignore_subdecks else ""
            ignore_subdecks_html = f"""
    <label class="edn-actions-option" title="Enchaîne directement item par item sans regrouper par matière (au sein de chaque item : Généralités puis sous-items)">
      <input type="checkbox" {ignore_checked_attr} onchange="pycmd('edn_action:toggle_ordered_ignore_subdecks')" />
      Toutes matières confondues (item par item)
    </label>"""

        options_html = f"""
  <div style="display:flex; justify-content:center; flex-wrap:wrap; gap:14px;">
    <label class="edn-actions-option">
      <input type="checkbox" {checked_attr} onchange="pycmd('edn_action:toggle_ordered_notify')" />
      Notifier au changement d'item (bandeau intégré)
    </label>{ignore_subdecks_html}
  </div>"""

    return _shared_card_styles() + f"""
<div class="edn-actions-card">
  <div class="edn-actions-title">{panel_title}</div>{group_html}{options_html}
</div>
"""


def render_subject_action_panel(
    active_items_count: int,
    total_cards: int,
    notify_enabled: bool,
    sort_by_cards: bool,
    visibility: Optional[Dict[str, bool]] = None,
) -> str:
    """Génère l'encart d'actions rapides pour un paquet conteneur de matière EDN."""
    title_start = (
        "Aucune carte à réviser dans cette matière"
        if total_cards == 0
        else f"Réviser les {active_items_count} item(s) ({total_cards} carte(s)) en facilité décroissante sans retour au menu"
    )
    return _render_ordered_action_panel(
        panel_title="Actions rapides EDN — Matière",
        start_action="edn_action:start_ordered_subject",
        start_label="Révision ordonnée (item par item, facilité ↓)",
        start_title=title_start,
        badge_text=f"({active_items_count} • {total_cards})",
        total_cards=total_cards,
        notify_enabled=notify_enabled,
        sort_by_cards=sort_by_cards,
        visibility=visibility,
    )


def render_root_action_panel(
    active_subjects_count: int,
    active_items_count: int,
    total_cards: int,
    notify_enabled: bool,
    sort_by_cards: bool,
    ignore_subdecks: bool = True,
    visibility: Optional[Dict[str, bool]] = None,
) -> str:
    """Génère l'encart d'actions rapides pour le paquet racine 'EDN - Paquets Filtrés'."""
    title_start = (
        "Aucune carte à réviser dans EDN - Paquets Filtrés"
        if total_cards == 0
        else (
            f"Réviser les {active_subjects_count} matière(s) ({active_items_count} item(s), "
            f"{total_cards} carte(s)) en facilité décroissante sans retour au menu"
        )
    )
    start_label = (
        "Révision ordonnée (item par item, facilité ↓)"
        if ignore_subdecks
        else "Révision ordonnée (matières > items, facilité ↓)"
    )
    return _render_ordered_action_panel(
        panel_title="Actions rapides EDN — Toutes matières",
        start_action="edn_action:start_ordered_root",
        start_label=start_label,
        start_title=title_start,
        badge_text=f"({active_subjects_count} mat. • {active_items_count} • {total_cards})",
        total_cards=total_cards,
        notify_enabled=notify_enabled,
        sort_by_cards=sort_by_cards,
        ignore_subdecks=ignore_subdecks,
        visibility=visibility,
    )


def execute_unsuspend_and_rebuild_sync(col, did: int, cids: List[int]) -> int:
    """Exécution synchrone (utile pour les tests unitaires et opérations de fond)."""
    if not cids:
        return 0
    col.sched.unsuspend_cards(cids)
    res = col.sched.rebuild_filtered_deck(did)
    return getattr(res, "count", 0)


def execute_scaffold_and_learn_now_sync(col, did: int, cids: List[int]) -> Dict[str, int]:
    """
    Trie les nouvelles cartes actives de `cids` selon le Scaffolding pédagogique,
    les place en apprentissage immédiat (Learn Now) dans l'ordre exact,
    puis reconstruit le paquet filtré `did`.
    """
    if not col or not cids:
        return {"sorted_count": 0, "learn_now_count": 0, "rebuilt_count": 0}

    from .unlock_item import scaffolding_sort_cards, put_cards_in_learn_now

    sort_res = scaffolding_sort_cards(col=col, cids=cids, reposition=False)
    ordered = list(sort_res.get("sorted_cids", []))
    learn_now_count = put_cards_in_learn_now(col, ordered) if ordered else 0
    res = col.sched.rebuild_filtered_deck(did)
    return {
        "sorted_count": int(sort_res.get("sorted_count", 0)),
        "learn_now_count": int(learn_now_count),
        "rebuilt_count": int(getattr(res, "count", 0)),
    }


def unsuspend_and_rebuild_gui(parent_mw, did: int, cids: List[int], label: str):
    """Dé-suspend les cartes et reconstruit le paquet filtré via CollectionOp sécurisé."""
    if not cids:
        tooltip(f"Aucune carte suspendue pour {label}.")
        return

    from aqt.operations import CollectionOp

    def op(col):
        col.sched.unsuspend_cards(cids)
        return col.sched.rebuild_filtered_deck(did)

    def on_success(res):
        cnt = getattr(res, "count", 0)
        tooltip(f"{len(cids)} carte(s) dé-suspendue(s) ({cnt} carte(s) allouées au paquet).")
        if getattr(parent_mw, "overview", None):
            parent_mw.overview.refresh()
        else:
            parent_mw.reset()

    CollectionOp(parent=parent_mw, op=op).success(on_success).run_in_background()


def scaffold_and_learn_now_gui(parent_mw, did: int, cids: List[int]):
    """Applique Tri intelligent + Learn Now et reconstruit le paquet filtré via CollectionOp."""
    if not cids:
        tooltip("Aucune carte nouvelle active à trier.")
        return

    from aqt.operations import CollectionOp

    def op(col):
        return execute_scaffold_and_learn_now_sync(col, did, cids)

    def on_success(res: Dict[str, int]):
        ln_cnt = res.get("learn_now_count", 0)
        reb_cnt = res.get("rebuilt_count", 0)
        tooltip(f"{ln_cnt} carte(s) triée(s) et placée(s) en Learn Now ({reb_cnt} dans le paquet).")
        if getattr(parent_mw, "overview", None):
            parent_mw.overview.refresh()
        else:
            parent_mw.reset()

    CollectionOp(parent=parent_mw, op=op).success(on_success).run_in_background()


def open_browser_for_deck(parent_mw, deck: dict):
    """Ouvre l'explorateur Anki sur toutes les cartes de l'item / sous-partie."""
    queries = extract_action_queries(deck)
    if not queries:
        return
    query_browser = queries[0]
    from aqt import dialogs
    dialogs.open("Browser", parent_mw, search=(query_browser,))


def _toggle_setting_flag(key: str, default: bool = False) -> bool:
    """Inverse un booléen dans les réglages des paquets filtrés et le sauvegarde."""
    settings = load_filtered_decks_settings()
    new_val = not bool(settings.get(key, default))
    settings[key] = new_val
    save_filtered_decks_settings(settings)
    return new_val


def handle_overview_action(overview: Optional[Overview], action: str) -> None:
    """Traite les actions cliquées depuis la page Overview ou DeckBrowser."""
    target_mw = overview.mw if (overview and getattr(overview, "mw", None)) else mw
    if not target_mw or not getattr(target_mw, "col", None):
        return

    if action == "toggle_sort_items":
        new_val = _toggle_setting_flag("sort_items_by_cards", default=False)
        msg = "Tri des items : du plus rempli au plus vide." if new_val else "Tri des items : par numéro."
        tooltip(msg)
        if getattr(target_mw, "state", "") == "overview" and getattr(target_mw, "overview", None):
            target_mw.overview.refresh()
        else:
            target_mw.reset()
        return

    if action == "toggle_ordered_notify":
        new_val = _toggle_setting_flag("ordered_notify_item_change", default=True)
        tooltip("Notification au changement d'item activée." if new_val else "Notification au changement d'item désactivée.")
        if getattr(target_mw, "overview", None):
            target_mw.overview.refresh()
        return

    if action == "toggle_ordered_ignore_subdecks":
        new_val = _toggle_setting_flag("ordered_ignore_subdecks", default=True)
        tooltip(
            "Mode toutes matières confondues activé (item par item)."
            if new_val
            else "Regroupement par matière activé."
        )
        if getattr(target_mw, "overview", None):
            target_mw.overview.refresh()
        return

    if action == "ordered_skip_item":
        from .ordered_subject_session import session_manager
        session_manager.skip_current_item(target_mw)
        return

    if action == "ordered_skip_subject":
        from .ordered_subject_session import session_manager
        session_manager.skip_current_subject(target_mw)
        return

    col = target_mw.col
    deck = col.decks.current()

    if action == "start_ordered_subject" and is_edn_subject_deck(deck):
        from .ordered_subject_session import session_manager
        session_manager.start_session(target_mw, deck["id"])
        return

    if action == "start_ordered_root" and is_edn_root_filtered_deck(deck):
        from .ordered_subject_session import session_manager
        session_manager.start_session(target_mw, deck["id"])
        return

    if action == "resume_ordered_session":
        from .ordered_subject_session import session_manager
        session_manager.resume_session(target_mw)
        return

    if not is_edn_filtered_deck(deck):
        return

    queries = extract_action_queries(deck)
    if not queries:
        return

    q_browser, q_a, q_all = queries
    did = deck["id"]

    if action == "browse":
        open_browser_for_deck(target_mw, deck)

    elif action == "unsuspend_a":
        cids = col.find_cards(q_a)
        if not cids:
            tooltip("Aucune carte de rang A suspendue restante.")
            return
        unsuspend_and_rebuild_gui(target_mw, did, cids, label="Rangs A")

    elif action == "unsuspend_all":
        cids = col.find_cards(q_all)
        if not cids:
            tooltip("Aucune carte suspendue restante pour cet item.")
            return
        unsuspend_and_rebuild_gui(target_mw, did, cids, label="Item complet")

    elif action == "scaffold_learn_now":
        cids = get_new_active_cids(col, q_browser, did)
        if not cids:
            tooltip("Aucune carte nouvelle active à trier pour cet item.")
            return
        scaffold_and_learn_now_gui(target_mw, did, cids)


def on_overview_will_render_content(overview: Overview, content: OverviewContent) -> None:
    """Hook Anki : injecte l'encart d'actions dans le corps de la page Overview."""
    try:
        if not overview or not overview.mw or not overview.mw.col:
            return

        col = overview.mw.col
        deck = col.decks.current()

        if is_edn_root_filtered_deck(deck):
            settings = load_filtered_decks_settings()
            vis = get_quick_actions_visibility(settings)
            sort_by_cards = bool(settings.get("sort_items_by_cards", False))
            notify_enabled = bool(settings.get("ordered_notify_item_change", True))
            ignore_subdecks = bool(settings.get("ordered_ignore_subdecks", True))
            leaves = get_root_ordered_leaf_decks(
                col,
                deck["name"],
                sort_by_cards=sort_by_cards,
                ignore_subdecks=ignore_subdecks,
            )
            active_subjects = len({d["subject_short"] for d in leaves})
            active_items = len({d.get("item_key", d["short_label"]) for d in leaves})
            total_cards = sum(d["count"] for d in leaves)
            panel_html = render_root_action_panel(
                active_subjects_count=active_subjects,
                active_items_count=active_items,
                total_cards=total_cards,
                notify_enabled=notify_enabled,
                sort_by_cards=sort_by_cards,
                ignore_subdecks=ignore_subdecks,
                visibility=vis,
            )
            if panel_html:
                content.table += panel_html
            return

        if is_edn_subject_deck(deck):
            settings = load_filtered_decks_settings()
            vis = get_quick_actions_visibility(settings)
            sort_by_cards = bool(settings.get("sort_items_by_cards", False))
            notify_enabled = bool(settings.get("ordered_notify_item_change", True))
            leaves = get_subject_ordered_leaf_decks(col, deck["name"], sort_by_cards=sort_by_cards)
            active_items = len({d.get("item_key", d["short_label"]) for d in leaves})
            total_cards = sum(d["count"] for d in leaves)
            panel_html = render_subject_action_panel(
                active_items_count=active_items,
                total_cards=total_cards,
                notify_enabled=notify_enabled,
                sort_by_cards=sort_by_cards,
                visibility=vis,
            )
            if panel_html:
                content.table += panel_html
            return

        if not is_edn_filtered_deck(deck):
            return

        queries = extract_action_queries(deck)
        if not queries:
            return

        settings = load_filtered_decks_settings()
        vis = get_quick_actions_visibility(settings)
        q_browser, q_a, q_all = queries
        count_a, count_all = get_suspended_counts(col, q_a, q_all)
        count_new = len(get_new_active_cids(col, q_browser, deck["id"]))

        resume_info = None
        try:
            from .ordered_subject_session import session_manager
            resume_info = session_manager.get_resume_info(deck["id"])
        except Exception:
            resume_info = None

        panel_html = render_action_panel(
            count_a=count_a,
            count_all=count_all,
            count_new=count_new,
            resume_info=resume_info,
            visibility=vis,
        )
        if panel_html:
            content.table += panel_html
    except Exception as e:
        log_error(f"Erreur injection bandeau actions EDN: {e}")


def on_webview_did_receive_js_message(handled: Tuple[bool, Any], message: str, context: Any) -> Tuple[bool, Any]:
    """Hook Anki : intercepte les messages pycmd('edn_action:...') envoyés par les boutons."""
    if not isinstance(message, str) or not message.startswith("edn_action:"):
        return handled

    action = message.split(":", 1)[1]

    try:
        if isinstance(context, Overview):
            handle_overview_action(context, action)
            return (True, None)

        if hasattr(context, "overview") and isinstance(context.overview, Overview):
            handle_overview_action(context.overview, action)
            return (True, None)

        if mw and getattr(mw, "overview", None):
            handle_overview_action(mw.overview, action)
            return (True, None)

        handle_overview_action(None, action)
        return (True, None)
    except Exception as e:
        log_error(f"Erreur traitement action pycmd ({message}): {e}")

    return (True, None)


_RENDER_PAGE_WRAPPED = False


def setup_overview_render_page_wrapper() -> None:
    """
    Empêche la redirection vers l'écran 'congrats' Sveltekit vide pour les paquets
    filtrés EDN terminés ou vides, afin de toujours afficher la page et le bandeau d'actions.
    """
    global _RENDER_PAGE_WRAPPED
    if _RENDER_PAGE_WRAPPED:
        return

    orig_render_page = Overview._renderPage

    def wrapped_render_page(self: Overview) -> None:
        try:
            deck = self.mw.col.decks.current()
            if (
                (is_edn_filtered_deck(deck) or is_edn_subject_deck(deck) or is_edn_root_filtered_deck(deck))
                and self.mw.col.sched._is_finished()
            ):
                content = OverviewContent(
                    deck=deck["name"],
                    shareLink="",
                    desc=self._desc(deck),
                    table="<div class='edn-finished-notice'>Toutes les cartes actives de ce paquet ont été révisées.</div>",
                )
                gui_hooks.overview_will_render_content(self, content)
                content.deck = html.escape(content.deck)
                self.web.stdHtml(
                    self._body % content.__dict__,
                    css=["css/overview.css"],
                    js=["js/vendor/jquery.min.js"],
                    context=self,
                )
                return
        except Exception as e:
            log_error(f"Erreur rendu page overview EDN paquet terminé: {e}")

        return orig_render_page(self)

    Overview._renderPage = wrapped_render_page
    _RENDER_PAGE_WRAPPED = True
    log("Wrapper Overview._renderPage installé pour paquets filtrés EDN.")


# ── Tri des items dans le DeckBrowser principal d'Anki ──

def get_sorted_deck_node_children(node: Any, is_under_edn_root: bool, sort_by_cards: bool) -> List[Any]:
    """
    Retourne la liste des enfants d'un DeckTreeNode, triée par nombre décroissant
    de cartes restantes (du plus rempli en haut au plus vide en bas) lorsque `sort_by_cards`
    est actif sous la racine EDN - Paquets Filtrés (niveau >= 2 : matières et items).
    """
    children = list(getattr(node, "children", []))
    node_level = int(getattr(node, "level", 0))
    if sort_by_cards and is_under_edn_root and node_level >= 1:
        if node_level >= 3:
            children.sort(
                key=lambda c: (
                    0 if _is_generalites_label(str(getattr(c, "name", ""))) else 1,
                    -(
                        int(getattr(c, "new_count", 0))
                        + int(getattr(c, "learn_count", 0))
                        + int(getattr(c, "review_count", 0))
                    ),
                    str(getattr(c, "name", "")).lower(),
                )
            )
        else:
            children.sort(
                key=lambda c: (
                    -(
                        int(getattr(c, "new_count", 0))
                        + int(getattr(c, "learn_count", 0))
                        + int(getattr(c, "review_count", 0))
                    ),
                    str(getattr(c, "name", "")).lower(),
                )
            )
    return children


_DECK_BROWSER_SORT_WRAPPED = False
_DECK_BROWSER_SORT_BTN_ID = "edn-deckbrowser-sort-toggle"


def _render_deck_browser_sort_button(stats_html: str) -> str:
    """Injecte de façon idempotente un bouton discret de bascule de tri sur l'écran d'accueil."""
    if _DECK_BROWSER_SORT_BTN_ID in (stats_html or ""):
        return stats_html or ""

    settings = load_filtered_decks_settings()
    sort_by_cards = bool(settings.get("sort_items_by_cards", False))
    label = "Tri paquets EDN : Cartes ↓" if sort_by_cards else "Tri paquets EDN : Numéro"

    btn_html = f"""
<div id="{_DECK_BROWSER_SORT_BTN_ID}" style="margin: 6px auto 8px auto; text-align: center;">
  <button type="button"
          onclick="pycmd('edn_action:toggle_sort_items'); return false;"
          title="Trier les items sous EDN - Paquets Filtrés du plus rempli au plus vide (ou par numéro)"
          style="cursor: pointer; padding: 5px 12px; border-radius: 5px; border: 1px solid var(--border, #c4c4c4); background: var(--button-bg, #fcfcfc); color: var(--fg, inherit); font-size: 12px; font-weight: 500; font-family: inherit;">
    {label}
  </button>
</div>
"""
    return f"{btn_html}{stats_html or ''}"


def _on_deck_browser_will_render_sort_btn(deck_browser: Any, content: Any) -> None:
    """Affiche le bouton de tri sur le DeckBrowser uniquement si des paquets filtrés EDN existent."""
    try:
        if not get_edn_filtered_deck_ids():
            return
        if hasattr(content, "stats"):
            content.stats = _render_deck_browser_sort_button(content.stats or "")
    except Exception as e:
        log_error(f"Erreur injection bouton tri DeckBrowser EDN: {e}")


def setup_deck_browser_sort_hooks() -> None:
    """
    Enveloppe DeckBrowser._render_deck_node pour trier les items sous
    'EDN - Paquets Filtrés::<Matière>' par nombre de cartes décroissant sans muter les nœuds protobuf.
    """
    global _DECK_BROWSER_SORT_WRAPPED
    if _DECK_BROWSER_SORT_WRAPPED:
        return

    try:
        from aqt.deckbrowser import DeckBrowser
        orig_render_node = DeckBrowser._render_deck_node

        def wrapped_render_node(self: DeckBrowser, node: Any, ctx: Any) -> str:
            try:
                settings = load_filtered_decks_settings()
                sort_by_cards = bool(settings.get("sort_items_by_cards", False))
            except Exception:
                sort_by_cards = False

            node_name = str(getattr(node, "name", ""))
            node_level = int(getattr(node, "level", 0))
            in_edn_tree = getattr(ctx, "_edn_in_filtered_tree", False)
            if node_level == 1:
                in_edn_tree = (node_name == ROOT_DECK_NAME)

            if not sort_by_cards or not in_edn_tree:
                prev_flag = getattr(ctx, "_edn_in_filtered_tree", False)
                ctx._edn_in_filtered_tree = in_edn_tree
                try:
                    return orig_render_node(self, node, ctx)
                finally:
                    ctx._edn_in_filtered_tree = prev_flag

            # Rendu identique au natif mais avec les enfants triés par cartes décroissantes
            prefix = "+" if node.collapsed else "−"
            indent_str = "&nbsp;" * 6 * (node_level - 1)
            klass = "deck current" if node.deck_id == ctx.current_deck_id else "deck"

            buf = (
                "<tr class='%s' id='%d' onclick='if(event.shiftKey) return pycmd(\"select:%d\")'>"
                % (klass, node.deck_id, node.deck_id)
            )
            if node.children:
                collapse = (
                    "<a class=collapse href=# onclick='return pycmd(\"collapse:%d\")'>%s</a>"
                    % (node.deck_id, prefix)
                )
            else:
                collapse = "<span class=collapse></span>"
            extraclass = "filtered" if node.filtered else ""
            buf += """

        <td class=decktd colspan=5>%s%s<a class="deck %s"
        href=# onclick="return pycmd('open:%d')">%s</a></td>""" % (
                indent_str,
                collapse,
                extraclass,
                node.deck_id,
                html.escape(node.name),
            )

            def _nonzero(cnt: int, cls: str) -> str:
                return f'<span class="{cls if cnt else "zero-count"}">{cnt}</span>'

            buf += ("<td align=end>%s</td>" * 3) % (
                _nonzero(node.new_count, "new-count"),
                _nonzero(node.learn_count, "learn-count"),
                _nonzero(node.review_count, "review-count"),
            )
            buf += (
                "<td align=center class=opts><a onclick='return pycmd(\"opts:%d\");'>"
                "<img src='/_anki/imgs/gears.svg' class=gears></a></td></tr>" % node.deck_id
            )

            if not node.collapsed:
                prev_flag = getattr(ctx, "_edn_in_filtered_tree", False)
                ctx._edn_in_filtered_tree = in_edn_tree
                try:
                    sorted_children = get_sorted_deck_node_children(node, in_edn_tree, sort_by_cards)
                    for child in sorted_children:
                        buf += self._render_deck_node(child, ctx)
                finally:
                    ctx._edn_in_filtered_tree = prev_flag
            return buf

        DeckBrowser._render_deck_node = wrapped_render_node
        gui_hooks.deck_browser_will_render_content.append(_on_deck_browser_will_render_sort_btn)
        _DECK_BROWSER_SORT_WRAPPED = True
        log("Hooks de tri DeckBrowser EDN installés.")
    except Exception as e:
        log_error(f"Erreur installation hooks tri DeckBrowser EDN: {e}")


# ── Menu contextuel sur la roue de réglage (DeckBrowser) ──

def get_subject_filtered_deck_ids(col, subject_deck_name: str) -> List[int]:
    """Retourne les identifiants des paquets filtrés feuilles appartenant à une matière."""
    if not col or not subject_deck_name:
        return []
    prefix = f"{subject_deck_name}::"
    dids: List[int] = []
    try:
        for d in col.decks.all():
            if d.get("dyn", False) and str(d.get("name", "")).startswith(prefix):
                dids.append(int(d["id"]))
    except Exception as e:
        log_error(f"Erreur récupération paquets filtrés matière ({subject_deck_name}): {e}")
    return dids


def _gear_open_generator() -> None:
    """Ouvre le générateur de paquets filtrés EDN."""
    from .filtered_decks_dialog import open_filtered_decks_dialog
    open_filtered_decks_dialog()


def _gear_rebuild_decks(
    target_mw: Any,
    deck_ids: Optional[List[int]] = None,
    scope_label: Optional[str] = None,
) -> None:
    """Régénère les paquets filtrés EDN (tous ou ceux d'une matière) et rafraîchit l'UI."""
    if not target_mw or not getattr(target_mw, "col", None):
        return
    col = target_mw.col
    target_dids = deck_ids if deck_ids is not None else get_edn_filtered_deck_ids(col=col)
    if not target_dids:
        tooltip("Aucun paquet filtré EDN actif.")
        return

    res = rebuild_all_edn_filtered_decks(col=col, deck_ids=target_dids)
    target_mw.reset()
    count = res.get("count", 0)
    cards = res.get("total_cards", 0)
    suffix = f" ({scope_label})" if scope_label else ""
    tooltip(f"{count} paquet(s) filtré(s) régénéré(s){suffix} ({cards} carte(s) allouée(s)).")


def _gear_empty_decks(
    target_mw: Any,
    deck_ids: Optional[List[int]] = None,
    scope_label: Optional[str] = None,
) -> None:
    """Vide les paquets filtrés EDN (tous ou ceux d'une matière) et rafraîchit l'UI."""
    if not target_mw or not getattr(target_mw, "col", None):
        return
    col = target_mw.col
    if deck_ids is None:
        count = empty_all_edn_filtered_decks(col=col)
    else:
        count = 0
        for sub_did in deck_ids:
            try:
                col.sched.empty_filtered_deck(sub_did)
                count += 1
            except Exception as e:
                log_error(f"Erreur vidage paquet filtré ({sub_did}): {e}")
    target_mw.reset()
    suffix = f" ({scope_label})" if scope_label else ""
    tooltip(f"{count} paquet(s) filtré(s) vidé(s){suffix}.")


def _gear_delete_all_filtered(target_mw: Any) -> None:
    """Demande confirmation puis supprime toute l'arborescence 'EDN - Paquets Filtrés'."""
    if not target_mw or not getattr(target_mw, "col", None):
        return
    confirmed = askUser(
        "Voulez-vous vraiment vider et supprimer toute l'arborescence 'EDN - Paquets Filtrés' ?\n"
        "Aucune carte ne sera perdue."
    )
    if not confirmed:
        return
    delete_all_edn_filtered_decks(col=target_mw.col)
    target_mw.reset()
    tooltip("Arborescence des paquets filtrés EDN supprimée.")


def _gear_start_ordered_session(target_mw: Any, did: int) -> None:
    """Démarre une session de révision ordonnée pour le paquet racine ou une matière."""
    from .ordered_subject_session import session_manager
    session_manager.start_session(target_mw, did)


def _add_menu_action(sub_menu: Any, label: str, callback: Any, enabled: bool = True) -> Any:
    """Ajoute une action au sous-menu avec état d'activation et connexion sécurisée."""
    action = sub_menu.addAction(label)
    if hasattr(action, "setEnabled"):
        action.setEnabled(bool(enabled))
    action.triggered.connect(lambda *_args, cb=callback: cb())
    return action


def on_deck_browser_will_show_options_menu(menu: Any, did: int) -> None:
    """Hook Anki : ajoute un sous-menu 'Anki EDN' dans la roue de réglage des paquets."""
    try:
        if not mw or not getattr(mw, "col", None) or menu is None:
            return
        col = mw.col
        deck = col.decks.get(did, default=False)

        sub = getattr(menu, "_edn_gear_submenu", None)
        if sub is None:
            sub = menu.addMenu("Anki EDN")
            menu._edn_gear_submenu = sub

        if is_edn_root_filtered_deck(deck):
            _add_menu_action(sub, "Générateur de paquets filtrés...", _gear_open_generator)
            sub.addSeparator()
            _add_menu_action(
                sub,
                "Régénérer tous les paquets filtrés",
                lambda m=mw: _gear_rebuild_decks(m),
            )
            _add_menu_action(
                sub,
                "Vider tous les paquets filtrés",
                lambda m=mw: _gear_empty_decks(m),
            )
            _add_menu_action(
                sub,
                "Révision ordonnée (toutes matières)",
                lambda m=mw, d=did: _gear_start_ordered_session(m, d),
            )
            sub.addSeparator()
            _add_menu_action(
                sub,
                "Supprimer l'arborescence filtrée...",
                lambda m=mw: _gear_delete_all_filtered(m),
            )
            return

        if is_edn_subject_deck(deck):
            sub_dids = get_subject_filtered_deck_ids(col, deck["name"])
            has_sub_dids = bool(sub_dids)
            short_name = deck["name"].split("::")[-1]
            _add_menu_action(
                sub,
                "Régénérer les paquets de cette matière",
                lambda m=mw, ids=list(sub_dids), lbl=short_name: _gear_rebuild_decks(m, deck_ids=ids, scope_label=lbl),
                enabled=has_sub_dids,
            )
            _add_menu_action(
                sub,
                "Vider les paquets de cette matière",
                lambda m=mw, ids=list(sub_dids), lbl=short_name: _gear_empty_decks(m, deck_ids=ids, scope_label=lbl),
                enabled=has_sub_dids,
            )
            _add_menu_action(
                sub,
                "Révision ordonnée (cette matière)",
                lambda m=mw, d=did: _gear_start_ordered_session(m, d),
                enabled=has_sub_dids,
            )
            sub.addSeparator()
            _add_menu_action(sub, "Générateur de paquets filtrés...", _gear_open_generator)
            return

        if is_edn_filtered_deck(deck):
            queries = extract_action_queries(deck)
            if queries:
                q_browser, q_a, q_all = queries
                count_a, count_all = get_suspended_counts(col, q_a, q_all)
                new_cids = get_new_active_cids(col, q_browser, did)

                _add_menu_action(
                    sub,
                    "Voir dans l'explorateur",
                    lambda m=mw, dk=deck: open_browser_for_deck(m, dk),
                )
                _add_menu_action(
                    sub,
                    f"Dé-suspendre rangs A ({count_a})",
                    lambda m=mw, d=did, q=q_a: unsuspend_and_rebuild_gui(m, d, m.col.find_cards(q), label="Rangs A"),
                    enabled=(count_a > 0),
                )
                _add_menu_action(
                    sub,
                    f"Dé-suspendre tout ({count_all})",
                    lambda m=mw, d=did, q=q_all: unsuspend_and_rebuild_gui(m, d, m.col.find_cards(q), label="Item complet"),
                    enabled=(count_all > 0),
                )
                _add_menu_action(
                    sub,
                    f"Tri intelligent + Learn Now ({len(new_cids)})",
                    lambda m=mw, d=did, cids=list(new_cids): scaffold_and_learn_now_gui(m, d, cids),
                    enabled=bool(new_cids),
                )
                sub.addSeparator()
            _add_menu_action(sub, "Générateur de paquets filtrés...", _gear_open_generator)
            return

        _add_menu_action(sub, "Générateur de paquets filtrés...", _gear_open_generator)
        if get_edn_filtered_deck_ids(col=col):
            sub.addSeparator()
            _add_menu_action(
                sub,
                "Régénérer les paquets filtrés",
                lambda m=mw: _gear_rebuild_decks(m),
            )
            _add_menu_action(
                sub,
                "Vider les paquets filtrés",
                lambda m=mw: _gear_empty_decks(m),
            )
    except Exception as e:
        log_error(f"Erreur menu roue de réglage EDN: {e}")


_HOOKS_INITIALIZED = False


def init_filtered_deck_actions() -> None:
    """Installe tous les hooks et intercepteurs pour les actions de paquets filtrés EDN."""
    global _HOOKS_INITIALIZED
    if _HOOKS_INITIALIZED:
        return

    try:
        gui_hooks.overview_will_render_content.append(on_overview_will_render_content)
        gui_hooks.webview_did_receive_js_message.append(on_webview_did_receive_js_message)
        gui_hooks.deck_browser_will_show_options_menu.append(on_deck_browser_will_show_options_menu)
        setup_overview_render_page_wrapper()
        setup_deck_browser_sort_hooks()
        try:
            from .ordered_subject_session import init_ordered_subject_session_hooks
            init_ordered_subject_session_hooks()
        except Exception as e:
            log_error(f"Erreur initialisation session ordonnée EDN: {e}")
        _HOOKS_INITIALIZED = True
        log("Hooks d'actions rapides pour paquets filtrés EDN initialisés avec succès.")
    except Exception as e:
        log_error(f"Erreur initialisation actions paquets filtrés EDN: {e}")
