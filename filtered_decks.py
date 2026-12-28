"""
Module de génération automatisée et hiérarchique de paquets filtrés pour Anki EDN.
Garantit l'étanchéité totale vis-à-vis d'AnkiCollab et la gestion rigoureuse des cartes multi-taggées.
"""

import os
import re
import json
import shlex
import time
import unicodedata
from collections import defaultdict, Counter
from typing import Dict, List, Optional, Tuple, Any, Callable

from aqt import mw, gui_hooks
from aqt.utils import showInfo, showWarning, tooltip

from .logger import log, log_error

ROOT_DECK_NAME = "EDN - Paquets Filtrés"
ORDER_SMART_SORT = "smart_sort"

ITEM_SORT_NUMBER = "number"
ITEM_SORT_CARDS_DESC = "cards_desc"
ITEM_SORT_RATIO_UNSUSPENDED = "ratio_unsuspended"
ITEM_SORT_RATIO_TOTAL = "ratio_total"
VALID_ITEM_SORT_MODES = (
    ITEM_SORT_NUMBER,
    ITEM_SORT_CARDS_DESC,
    ITEM_SORT_RATIO_UNSUSPENDED,
    ITEM_SORT_RATIO_TOTAL,
)

ORDERED_MINDMAP_OFF = "off"
ORDERED_MINDMAP_AFTER = "after"
ORDERED_MINDMAP_BEFORE = "before"
ORDERED_MINDMAP_BOTH = "both"
VALID_ORDERED_MINDMAP_MODES = (
    ORDERED_MINDMAP_OFF,
    ORDERED_MINDMAP_AFTER,
    ORDERED_MINDMAP_BEFORE,
    ORDERED_MINDMAP_BOTH,
)
RATIO_SMOOTHING_PRIOR: float = 5.0


def compute_weighted_due_ratio(
    due: int,
    pool_size: int,
    prior_weight: float = RATIO_SMOOTHING_PRIOR,
) -> float:
    """
    Calcule un score de proportion lissé (lissage de Laplace) `due / (pool_size + prior_weight)`.
    Évite que les micro-items à 1/1 carte due (100%) ne passent devant les gros items en retard.
    """
    if due <= 0:
        return 0.0
    denom = max(int(pool_size), int(due)) + max(0.0, float(prior_weight))
    if denom <= 0.0:
        return 0.0
    return float(due) / denom


def resolve_item_sort_mode(
    settings: Optional[Dict[str, Any]] = None,
    sort_by_cards: Optional[bool] = None,
    sort_mode: Optional[str] = None,
) -> str:
    """
    Résout le mode de tri des items de manière rétrocompatible avec l'ancien booléen `sort_items_by_cards`.
    """
    if sort_mode is not None and sort_mode in VALID_ITEM_SORT_MODES:
        return sort_mode
    if sort_by_cards is not None:
        return ITEM_SORT_CARDS_DESC if sort_by_cards else ITEM_SORT_NUMBER

    cfg = settings if isinstance(settings, dict) else {}
    mode = cfg.get("item_sort_mode")
    legacy_bool = cfg.get("sort_items_by_cards")

    if mode in VALID_ITEM_SORT_MODES:
        if mode == ITEM_SORT_NUMBER and legacy_bool is True:
            return ITEM_SORT_CARDS_DESC
        if mode != ITEM_SORT_NUMBER and legacy_bool is False:
            return ITEM_SORT_NUMBER
        return mode

    return ITEM_SORT_CARDS_DESC if legacy_bool else ITEM_SORT_NUMBER

# Préfixes et mots-clés de tags à ignorer pour l'identification des spécialités
IGNORED_TAG_PREFIXES = (
    "années", "annee", "année", "1er-cycle", "2e-cycle", "3e-cycle",
    "dfasm1", "dfasm2", "dfasm3", "dfasm", "pass", "las", "paces",
    "d1", "d2", "d3", "d4", "r2c", "maj", "flag", "marked", "leech",
    "edn_nid", "source", "collèges", "colleges", "rang", "forme-compliquée",
    "grave", "iconographie", "new", "note", "img", "transport", "score", "scores",
    "edn", "ssdd", "sdd", "algorithme", "norme", "fondamentaux", "empty-nid",
    "trier", "incomplete", "dermato", "gestes", "nom-propre", "formule",
    "aigu-ou-chronique", "définition", "definition", "posologie", "marqueur",
    "ankicollab_protect", "mot-compliqué"
)

# Liste de référence des matières EDN (alignée sur le preset "Actu" d'Anki EDN Stats)
EDN_ACTU_SUBJECTS = [
    "Anatomie",
    "Anesthésie",
    "Antibiothérapie",
    "CMF",
    "Cardiologie",
    "Dermatologie",
    "Douleur",
    "Endocrinologie",
    "Gastro-entérologie",
    "Gynécologie",
    "Gériatrie",
    "Hématologie",
    "Imagerie",
    "Immunologie",
    "Infectiologie",
    "Locomoteur",
    "MPR",
    "Neurochirurgie",
    "Neurologie",
    "Nutrition",
    "Néphrologie",
    "ORL",
    "Oncologie",
    "Ophtalmologie",
    "Orthopédie",
    "Pharmacologie",
    "Physiologie",
    "Pneumologie",
    "Psychiatrie",
    "Pédiatrie",
    "Rhumatologie",
    "Réanimation",
    "Santé-publique",
    "Urgences",
    "Urologie",
]

# Liste canonique ordonnée des principales disciplines de l'internat / EDN (+ section ECOS pour les SDD)
CANONICAL_SPECIALTIES = EDN_ACTU_SUBJECTS + ["ECOS"]


def normalize_tag_key(tag: str) -> str:
    """Normalise un tag pour comparaison insensible à la casse, aux accents et à la forme Unicode."""
    s = unicodedata.normalize("NFKD", str(tag or "").strip())
    s = s.replace("œ", "oe").replace("Œ", "oe").replace("æ", "ae").replace("Æ", "ae")
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return s.lower()


def _strip_accents_preserve_case(text: str) -> str:
    """Retire les diacritiques et ligatures (NFKD) en préservant la casse."""
    s = unicodedata.normalize("NFKD", str(text or ""))
    s = s.replace("œ", "oe").replace("Œ", "OE").replace("æ", "ae").replace("Æ", "AE")
    return "".join(ch for ch in s if not unicodedata.combining(ch))


def _build_specialty_tag_clause(specialty: str, raw_variants: Optional[List[str]] = None) -> str:
    """
    Construit la clause de recherche Anki pour une spécialité, en couvrant
    automatiquement la forme accentuée et la forme désaccentuée (ex: Néphrologie / Nephrologie)
    ainsi que toute variante brute observée dans la collection.
    """
    spec_norm = specialty.replace(" ", "-")
    candidates: List[str] = [spec_norm]
    spec_ascii = _strip_accents_preserve_case(spec_norm)
    if spec_ascii and spec_ascii not in candidates:
        candidates.append(spec_ascii)

    if raw_variants:
        for rv in raw_variants:
            cleaned = str(rv or "").strip().replace(" ", "-")
            if not cleaned:
                continue
            if cleaned not in candidates:
                candidates.append(cleaned)
            cleaned_ascii = _strip_accents_preserve_case(cleaned)
            if cleaned_ascii and cleaned_ascii not in candidates:
                candidates.append(cleaned_ascii)

    # Dédupliquer en conservant l'ordre exact (NFKC/NFC pour éviter les doublons visuels)
    unique_terms: List[str] = []
    seen_lower = set()
    for cand in candidates:
        nfc = unicodedata.normalize("NFC", cand)
        # Dans Anki, la casse est ignorée mais les accents sont distincts :
        # dédupliquer par forme accentuée en minuscules
        accented_lower = nfc.lower()
        if accented_lower not in seen_lower:
            seen_lower.add(accented_lower)
            unique_terms.append(nfc)

    if len(unique_terms) == 1:
        return f"tag:{unique_terms[0]}*"
    return "(" + " or ".join(f"tag:{t}*" for t in unique_terms) + ")"


def _format_single_item_tag_clause(
    raw_tag: str,
    subtag: Optional[str] = None,
    exclude_children: bool = False,
) -> str:
    """
    Formate une clause de recherche Anki pour un tag d'item (ou sous-tag).
    Pour un tag nu se terminant par un chiffre (ex: 'EDN::item-264'), utilise
    'tag:EDN::item-264' sans '*' final afin de matcher 'EDN::item-264' et 'EDN::item-264::*'
    sans déborder sur 'EDN::item-2640'.
    """
    if subtag:
        base = f'"tag:{raw_tag}::{subtag}*"'
        if exclude_children:
            return f'{base} -"tag:{raw_tag}::{subtag}::*"'
        return base

    if re.search(r'\d$', raw_tag):
        base = f'"tag:{raw_tag}"'
    else:
        base = f'"tag:{raw_tag}*"'
    if exclude_children:
        return f'{base} -"tag:{raw_tag}::*"'
    return base


def _build_item_variants_tag_query(
    tag_variants: List[str],
    subtag_pairs: Optional[List[Tuple[str, str]]] = None,
    exclude_children: bool = False,
) -> str:
    """
    Construit une clause de recherche Anki couvrant toutes les variantes de tags d'un item
    (ex: avec/sans préfixe EDN::, avec/sans titre descriptif, avec/sans accents).
    """
    clauses: List[str] = []
    seen: set = set()

    if subtag_pairs is not None:
        for b_tag, sub in subtag_pairs:
            if not b_tag or not sub:
                continue
            clause = _format_single_item_tag_clause(b_tag, subtag=sub, exclude_children=exclude_children)
            if clause not in seen:
                seen.add(clause)
                clauses.append(clause)
    else:
        for vt in tag_variants:
            if not vt:
                continue
            clause = _format_single_item_tag_clause(vt, subtag=None, exclude_children=exclude_children)
            if clause not in seen:
                seen.add(clause)
                clauses.append(clause)

    if not clauses:
        return ""
    if len(clauses) == 1:
        return clauses[0]
    if exclude_children:
        # Pour les exclusions (ex: Généralités ou parent avec enfants), chaque clause contient
        # déjà son -"tag:...::*"; grouper chaque clause entre parenthèses avec OR.
        return "(" + " or ".join(f"({c})" for c in clauses) + ")"
    return "(" + " or ".join(clauses) + ")"


_ACTU_SUBJECT_KEYS = {normalize_tag_key(s): s for s in EDN_ACTU_SUBJECTS}


def is_specialty_tag(tag: str) -> bool:
    """Vérifie si un tag correspond à une matière EDN de référence (preset Actu)."""
    t = tag.lower().strip()
    if t.startswith("edn::") or t.startswith("item-") or t.startswith("item_") or t.startswith("item::"):
        return False
    for prefix in IGNORED_TAG_PREFIXES:
        if t == prefix or t.startswith(prefix + "::") or t.startswith(prefix + "-") or t.startswith(prefix + "_"):
            return False
    top = tag.split("::")[0].strip()
    return normalize_tag_key(top) in _ACTU_SUBJECT_KEYS


def clean_specialty_name(raw_tag: str) -> str:
    """Convertit un tag brut de spécialité en libellé canonique soigné."""
    top = raw_tag.split("::")[0].strip()
    top_norm = normalize_tag_key(top)
    if top_norm in _ACTU_SUBJECT_KEYS:
        return _ACTU_SUBJECT_KEYS[top_norm]
    return top.replace("-", " ").replace("_", " ").capitalize()


def format_medical_part(text: str) -> str:
    """Met en forme une partie de texte en préservant les acronymes médicaux usuels."""
    words = text.replace("-", " ").replace("_", " ").split()
    res = []
    for w in words:
        if w.isupper() and len(w) <= 6:
            res.append(w)
        else:
            res.append(w.capitalize())
    return " ".join(res)


def parse_item_tag(tag: str) -> Tuple[Optional[str], Optional[str]]:
    """
    Décompose un tag d'item en (base_item_tag, subtag).
    Exemple : 'EDN::item-236-Troubles-conduction::BAV' -> ('EDN::item-236-Troubles-conduction', 'BAV')
    Exemple : 'EDN::item::236-Troubles-conduction::BAV' -> ('EDN::item::236-Troubles-conduction', 'BAV')
    Exemple : 'EDN::item-224-HTA' -> ('EDN::item-224-HTA', None)
    Exemple : 'item-001' -> ('item-001', None)
    """
    t = tag.strip()
    m = re.match(r"^(?:edn::)?(item(?:[_-]|::)\d+[^:]*)(?:::+(.*))?$", t, re.IGNORECASE)
    if m:
        base_item = m.group(1)
        base_tag = f"EDN::{base_item}" if t.lower().startswith("edn::") else base_item
        subtag = m.group(2).strip() if m.group(2) else None
        return base_tag, subtag
    return None, None


def clean_subtag_label(subtag: str) -> str:
    """
    Génère un libellé soigné pour un sous-tag d'item en préservant les acronymes médicaux.
    Exemple : 'Syndrome-canalaire' -> 'Syndrome Canalaire'
    Exemple : 'GNRP::Maladie-de-Goodpasture' -> 'GNRP - Maladie De Goodpasture'
    Exemple : 'OAP' -> 'OAP'
    """
    if not subtag:
        return ""
    subparts = [p.strip() for p in subtag.split("::") if p.strip()]
    return " - ".join(format_medical_part(p) for p in subparts)


def clean_item_base_label(base_tag: str) -> Tuple[int, str]:
    """
    Extrait le numéro et génère le libellé propre de l'item de base (sans sous-tag).
    Exemple : 'EDN::item-224-HTA' -> (224, '224 - HTA')
    Exemple : 'EDN::item::224-HTA' -> (224, '224 - HTA')
    Exemple : 'EDN::item-236-Troubles-conduction' -> (236, '236 - Troubles Conduction')
    """
    tag = base_tag.strip()
    if tag.lower().startswith("edn::"):
        tag = tag[5:].strip()

    m = re.match(r"^item(?:[_-]|::)?0*(\d+)[_-]?(.*)$", tag, re.IGNORECASE)
    if m:
        item_num = int(m.group(1))
        rest = m.group(2).strip()
        if rest:
            subparts = [p.strip() for p in rest.split("::") if p.strip()]
            formatted_parts = [format_medical_part(p) for p in subparts]
            formatted_rest = " - ".join(formatted_parts)
            return item_num, f"{item_num:03d} - {formatted_rest}"
        return item_num, f"{item_num:03d}"
    
    subparts = [p.strip() for p in tag.split("::") if p.strip()]
    return 9999, " - ".join(format_medical_part(p) for p in subparts)


def clean_item_label(item_tag: str) -> Tuple[int, str]:
    """
    Extrait le numéro et génère un libellé propre d'item en préservant les acronymes médicaux.
    Exemple : 'EDN::item-224-HTA' -> (224, '224 - HTA')
    Exemple : 'EDN::item-236-Troubles-conduction::BAV' -> (236, '236 - Troubles Conduction - BAV')
    Exemple : 'EDN::SDD::001-Constipation' -> (1, 'SDD 001 - Constipation')
    """
    base_tag, subtag = parse_item_tag(item_tag)
    if not base_tag:
        base_sdd, sdd_sub = parse_sdd_tag(item_tag)
        if base_sdd:
            num, base_lbl = clean_sdd_base_label(base_sdd)
            if sdd_sub:
                return num, f"{base_lbl} - {clean_subtag_label(sdd_sub)}"
            return num, base_lbl
        return 9999, format_medical_part(item_tag)
    item_num, base_label = clean_item_base_label(base_tag)
    if subtag:
        sub_label = clean_subtag_label(subtag)
        return item_num, f"{base_label} - {sub_label}"
    return item_num, base_label


def parse_sdd_tag(tag: str) -> Tuple[Optional[str], Optional[str]]:
    """
    Décompose un tag SDD en (base_sdd_tag, subtag).
    Exemple : 'EDN::SDD::001-Constipation' -> ('EDN::SDD::001-Constipation', None)
    Exemple : 'EDN::SDD::Procédures::Ponction-lombaire' -> ('EDN::SDD::Procédures', 'Ponction-lombaire')
    Exemple : 'EDN::sdd-002-Diarrhee::arbre' -> ('EDN::SDD::002-Diarrhee', 'arbre')
    Exemple : 'EDN::SDD-200-Dyscalcémie' -> ('EDN::SDD::200-Dyscalcémie', None)
    """
    t = tag.strip()
    m = re.match(r"^(?:edn::)?(s{1,2}dd)(?:[_-]|::)(.*)$", t, re.IGNORECASE)
    if not m:
        return None, None
    sdd_prefix = m.group(1).upper()
    rest = m.group(2).strip()
    if "::" in rest:
        parts = rest.split("::")
        base = f"EDN::{sdd_prefix}::{parts[0]}"
        subtag = "::".join(parts[1:])
        return base, subtag
    return f"EDN::{sdd_prefix}::{rest}", None


def clean_sdd_base_label(base_tag: str) -> Tuple[int, str]:
    """
    Extrait le numéro et génère le libellé propre de la Situation de Départ (SDD).
    Exemple : 'EDN::SDD::001-Constipation' -> (1, 'SDD 001 - Constipation')
    Exemple : 'EDN::SDD::185-ECG' -> (185, 'SDD 185 - ECG')
    Exemple : 'EDN::SDD::Procédures' -> (9000, 'SDD Procédures')
    Exemple : 'EDN::SDD::Examen-clinique' -> (9000, 'SDD Examen Clinique')
    """
    tag = base_tag.strip()
    m_pfx = re.match(r"^(?:edn::)?(?:s{1,2}dd)(?:[_-]|::)(.*)$", tag, re.IGNORECASE)
    name = m_pfx.group(1).strip() if m_pfx else tag

    m_num = re.match(r"^0*(\d+)[_-]?(.*)$", name)
    if m_num:
        num = int(m_num.group(1))
        rest = m_num.group(2).strip()
        if rest:
            subparts = [p.strip() for p in rest.split("::") if p.strip()]
            formatted_rest = " - ".join(format_medical_part(p) for p in subparts)
            return num, f"SDD {num:03d} - {formatted_rest}"
        return num, f"SDD {num:03d}"

    subparts = [p.strip() for p in name.split("::") if p.strip()]
    formatted = " - ".join(format_medical_part(p) for p in subparts)
    return 9000, f"SDD {formatted}"


def find_edn_deck_name(col=None) -> str:
    """Détecte dynamiquement le nom du paquet EDN principal."""
    if col is None:
        if mw is None or mw.col is None:
            return "Anki EDN"
        col = mw.col

    try:
        candidate_names = ["Anki EDN", "EDN", "EDN DFASM", "Anki-EDN"]
        for d in col.decks.all():
            name = d.get("name", "")
            for cand in candidate_names:
                if name.lower() == cand.lower():
                    return name
        for d in col.decks.all():
            name = d.get("name", "")
            if "edn" in name.lower() and not d.get("dyn", False) and not name.startswith(ROOT_DECK_NAME):
                return name
    except Exception as e:
        log_error(f"Erreur recherche deck EDN: {e}")
    return "Anki EDN"


def get_edn_deck_and_config(col=None) -> Tuple[Optional[Dict[str, Any]], Optional[int], Optional[Dict[str, Any]]]:
    """
    Récupère le dictionnaire du deck EDN principal, son ID de configuration (conf)
    et le dictionnaire complet de la configuration de révision associée (preset).
    """
    if col is None:
        if mw is None or mw.col is None:
            return None, None, None
        col = mw.col

    edn_name = find_edn_deck_name(col)
    edn_did = col.decks.id_for_name(edn_name)
    if not edn_did:
        return None, None, None

    deck_dict = col.decks.get(edn_did)
    if not deck_dict:
        return None, None, None

    conf_id = deck_dict.get("conf")
    conf_dict = None
    if conf_id:
        try:
            conf_dict = col.decks.get_config(conf_id)
        except Exception:
            pass

    if not conf_dict:
        try:
            conf_dict = col.decks.config_dict_for_deck_id(edn_did)
        except Exception:
            pass

    return deck_dict, conf_id, conf_dict


def map_edn_review_order_to_filtered_order(edn_conf: Optional[Dict[str, Any]]) -> int:
    """
    Détermine l'ordre de tri pour le paquet filtré à partir des options de révision du deck EDN principal.
    Mapping officiel Anki ReviewCardOrder -> FilteredDeck SearchTerm Order :
      0: REVIEW_CARD_ORDER_DAY -> 6 (Order due)
      1: REVIEW_CARD_ORDER_DAY_THEN_DECK -> 6 (Order due)
      2: REVIEW_CARD_ORDER_DECK_THEN_DAY -> 6 (Order due)
      3: REVIEW_CARD_ORDER_INTERVALS_ASCENDING -> 2 (Increasing intervals)
      4: REVIEW_CARD_ORDER_INTERVALS_DESCENDING -> 3 (Decreasing intervals)
      5: REVIEW_CARD_ORDER_EASE_ASCENDING -> 0 (Oldest seen first)
      6: REVIEW_CARD_ORDER_EASE_DESCENDING -> 0 (Oldest seen first)
      7: REVIEW_CARD_ORDER_RETRIEVABILITY_ASCENDING -> 8 (Ascending retrievability)
      8: REVIEW_CARD_ORDER_RETRIEVABILITY_DESCENDING -> 9 (Descending retrievability)
      9: REVIEW_CARD_ORDER_RELATIVE_OVERDUENESS -> 10 (Relative overdueness)
      10: REVIEW_CARD_ORDER_RANDOM -> 1 (Random)
      11: REVIEW_CARD_ORDER_ADDED -> 5 (Order added)
      12: REVIEW_CARD_ORDER_REVERSE_ADDED -> 7 (Latest added first)
    """
    if not edn_conf:
        return 6  # Ordre d'échéance par défaut

    rev_order = edn_conf.get("reviewOrder", 0)
    mapping = {
        0: 6,
        1: 6,
        2: 6,
        3: 2,
        4: 3,
        5: 0,
        6: 0,
        7: 8,
        8: 9,
        9: 10,
        10: 1,
        11: 5,
        12: 7
    }
    return mapping.get(rev_order, 6)


def resolve_filtered_order(order_opt: Any, col=None, edn_conf: Optional[Dict[str, Any]] = None) -> int:
    """
    Résout l'option d'ordre d'un paquet filtré en entier compatible Anki SearchTerm Order.
    Gère 'ease_desc' (récupérabilité décroissante FSRS 9, ou intervalles décroissants 3 si FSRS inactif)
    et sécurise les ordres FSRS (8/9) lorsque FSRS est désactivé.
    """
    fsrs_enabled = False
    if col is not None:
        try:
            fsrs_enabled = bool(col.get_config("fsrs", False))
        except Exception:
            fsrs_enabled = False

    if order_opt == ORDER_SMART_SORT:
        return 6

    if order_opt == "ease_desc":
        return 9 if fsrs_enabled else 3

    if order_opt == "inherit":
        resolved = map_edn_review_order_to_filtered_order(edn_conf)
    else:
        try:
            resolved = int(order_opt)
        except (ValueError, TypeError):
            resolved = 6

    if not fsrs_enabled:
        if resolved == 8:
            return 2
        if resolved == 9:
            return 3
    return resolved


def apply_smart_sort_to_filtered_deck(
    col,
    did: int,
    scaffolding_context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Réordonne les cartes actuellement présentes dans un paquet filtré selon le tri
    pédagogique « Scaffolding » (Sommaire -> Définitions & Sémiologie -> Examens
    complémentaires -> Thérapeutique & Scores), sans altérer `odue` des cartes de révision.
    """
    empty_breakdown = {0: 0, 1: 0, 2: 0, 3: 0}
    if col is None:
        return {"sorted_count": 0, "sorted_cids": [], "tier_breakdown": empty_breakdown}

    deck = col.decks.get(did, default=False)
    if not deck or not deck.get("dyn", False):
        return {"sorted_count": 0, "sorted_cids": [], "tier_breakdown": empty_breakdown}

    rows = col.db.all(
        "SELECT id, type, queue, due, odue, odid FROM cards WHERE did = ?",
        int(did),
    )
    if not rows:
        return {"sorted_count": 0, "sorted_cids": [], "tier_breakdown": empty_breakdown}

    row_map = {
        int(r[0]): (int(r[1]), int(r[2]), int(r[3]), int(r[4]), int(r[5]))
        for r in rows
    }

    from .unlock_item import compute_scaffolding_order

    sorted_cids, breakdown = compute_scaffolding_order(
        col,
        list(row_map.keys()),
        scaffolding_context=scaffolding_context,
    )
    base_due = -max(100000, len(sorted_cids) + 1000)

    cards_to_update = []
    for idx, cid in enumerate(sorted_cids):
        c_type, c_queue, c_due, c_odue, c_odid = row_map.get(cid, (None, None, None, None, 0))
        if not c_odid:
            continue
        new_due = base_due + idx
        if c_odue != 0:
            card = col.get_card(cid)
            card.due = new_due
            cards_to_update.append(card)
        elif c_type == 0:
            # Anki v3 laisse odue=0 lorsqu'une nouvelle carte avait due=0 avant rebuild.
            # Fixer odue=1 évite qu'un vidage ne laisse due=-100000 sur cette carte.
            card = col.get_card(cid)
            card.odue = 1
            card.due = new_due
            cards_to_update.append(card)
        # Sinon (c_odue == 0 et c_type != 0, jour 0 d'une collection neuve) : ne pas toucher due.

    if cards_to_update:
        if hasattr(col, "update_cards"):
            col.update_cards(cards_to_update)
        else:
            for card in cards_to_update:
                col.update_card(card)

    return {
        "sorted_count": len(cards_to_update),
        "sorted_cids": sorted_cids,
        "tier_breakdown": breakdown,
    }


def apply_smart_sort_to_filtered_decks(
    col,
    dids: List[int],
    scaffolding_context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Applique le tri intelligent Scaffolding sur une liste de paquets filtrés en
    précalculant une seule fois le contexte partagé.
    """
    if col is None or not dids:
        return {"decks_sorted": 0, "cards_sorted": 0}

    ctx = scaffolding_context
    if ctx is None:
        from .unlock_item import build_scaffolding_context
        ctx = build_scaffolding_context(col)

    decks_sorted = 0
    cards_sorted = 0
    for did in dids:
        try:
            sr = apply_smart_sort_to_filtered_deck(col, did, scaffolding_context=ctx)
            cnt = int(sr.get("sorted_count", 0))
            if cnt > 0:
                decks_sorted += 1
                cards_sorted += cnt
        except Exception as e:
            log_error(f"Erreur tri intelligent paquet filtré {did}: {e}")

    return {"decks_sorted": decks_sorted, "cards_sorted": cards_sorted}


def sync_hierarchy_deck_options(root_name: str = ROOT_DECK_NAME, col=None) -> int:
    """
    Applique systématiquement le groupe d'options (preset / conf) du deck EDN principal
    à tous les paquets normaux conteneurs de l'arborescence (racine et dossiers de spécialité).
    Retourne le nombre de paquets mis à jour.
    """
    if col is None:
        if mw is None or mw.col is None:
            return 0
        col = mw.col

    _, edn_conf_id, _ = get_edn_deck_and_config(col)
    if not edn_conf_id:
        return 0

    updated = 0
    prefix = root_name.lower()
    for d in col.decks.all():
        name = d.get("name", "")
        name_lower = name.lower()
        if (name_lower == prefix or name_lower.startswith(prefix + "::")) and not d.get("dyn", False):
            if d.get("conf") != edn_conf_id:
                col.decks.set_config_id_for_deck_dict(d, edn_conf_id)
                updated += 1

    if updated > 0:
        log(f"Options de révision héritées : {updated} paquet(s) conteneur(s) synchronisé(s) sur le preset EDN #{edn_conf_id}.")
    return updated


def analyze_edn_curriculum(col=None, threshold_pct: float = 40.0) -> Dict[str, Any]:
    """
    Analyse les notes EDN dans SQLite et calcule pour chaque spécialité les items
    ayant >= threshold_pct de leurs cartes portant le tag de la spécialité.
    Identifie précisément les items de base et leurs sous-tags structurés pour permettre
    la création d'une arborescence dépliable sans perte des cartes sans sous-tag.
    """
    if col is None:
        if mw is None or mw.col is None:
            return {"specialties": {}, "total_items": 0, "total_notes": 0}
        col = mw.col

    db = col.db
    query = (
        "SELECT id, tags FROM notes WHERE tags LIKE '%item-%' OR tags LIKE '%item_%' "
        "OR tags LIKE '%item::%' OR tags LIKE '%sdd%' OR tags LIKE '%SDD%'"
    )
    rows = db.all(query)

    # Structures de données regroupées par item canonique (fusionne les variantes de tags perso)
    group_notes = defaultdict(set)
    group_spec_notes = defaultdict(lambda: defaultdict(set))
    group_raw_tag_counts = defaultdict(Counter)
    group_sub_spec_notes = defaultdict(lambda: defaultdict(lambda: defaultdict(set)))
    group_sub_raw_pairs = defaultdict(lambda: defaultdict(lambda: defaultdict(set)))
    group_sub_label_counts = defaultdict(lambda: defaultdict(Counter))
    group_baseonly_spec_notes = defaultdict(lambda: defaultdict(set))
    spec_raw_tag_variants = defaultdict(set)

    # Structures de données pour ECOS / SDD
    base_sdd_notes = defaultdict(set)
    base_sdd_all_subtags = defaultdict(set)
    base_sdd_sub_notes = defaultdict(lambda: defaultdict(set))
    base_sdd_baseonly_notes = defaultdict(set)
    ecos_all_notes = set()

    def _item_group_key(raw_b_tag: str) -> str:
        num, _ = clean_item_base_label(raw_b_tag)
        if num < 9999:
            return f"num:{num}"
        return f"norm:{normalize_tag_key(raw_b_tag)}"

    def _pick_canonical_b_tag(counts: Counter) -> str:
        def _rank(tag_val: str):
            has_edn = 1 if tag_val.lower().startswith("edn::") else 0
            # Un tag avec libellé descriptif (ex: EDN::item-264-IRC) est préféré à un tag nu (EDN::item-264)
            tail = tag_val[5:] if tag_val.lower().startswith("edn::") else tag_val
            has_desc = 1 if re.match(r"^item(?:[_-]|::)?0*\d+[_-]\S+", tail, re.IGNORECASE) else 0
            is_nfc = 1 if unicodedata.normalize("NFC", tag_val) == tag_val else 0
            return (has_edn, has_desc, counts[tag_val], is_nfc, tag_val)
        return max(counts.keys(), key=_rank)

    for nid, tags_str in rows:
        if not tags_str:
            continue
        tags = [t for t in tags_str.strip().split() if t]

        # Spécialités candidates sur la note (+ mémorisation des variantes brutes)
        spec_tags = set()
        for t in tags:
            if is_specialty_tag(t):
                sp_name = clean_specialty_name(t)
                spec_tags.add(sp_name)
                top_part = t.split("::")[0].strip()
                if top_part:
                    spec_raw_tag_variants[sp_name].add(top_part)

        # Extraction des items et sous-tags
        note_base_items = set()
        note_item_subtags = defaultdict(set)
        # Extraction des SDD et sous-tags
        note_sdd_items = set()
        note_sdd_subtags = defaultdict(set)

        for t in tags:
            b_tag, sub = parse_item_tag(t)
            if b_tag:
                note_base_items.add(b_tag)
                if sub:
                    note_item_subtags[b_tag].add(sub)

            b_sdd, sdd_sub = parse_sdd_tag(t)
            if b_sdd:
                note_sdd_items.add(b_sdd)
                if sdd_sub:
                    note_sdd_subtags[b_sdd].add(sdd_sub)
                    base_sdd_all_subtags[b_sdd].add(sdd_sub)

        # Regrouper les tags d'items de cette note par groupe canonique
        note_groups_subtags = defaultdict(list)  # gkey -> [(b_tag, sub), ...]
        note_groups_seen = set()
        for b_tag in note_base_items:
            gkey = _item_group_key(b_tag)
            note_groups_seen.add(gkey)
            group_notes[gkey].add(nid)
            group_raw_tag_counts[gkey][b_tag] += 1
            for s in note_item_subtags.get(b_tag, set()):
                note_groups_subtags[gkey].append((b_tag, s))

        for gkey in note_groups_seen:
            subs_for_note = note_groups_subtags.get(gkey, [])
            for sp in spec_tags:
                group_spec_notes[gkey][sp].add(nid)
                if subs_for_note:
                    for b_tag, s in subs_for_note:
                        s_norm = normalize_tag_key(s)
                        group_sub_spec_notes[gkey][sp][s_norm].add(nid)
                        group_sub_raw_pairs[gkey][sp][s_norm].add((b_tag, s))
                        group_sub_label_counts[gkey][s_norm][s] += 1
                else:
                    group_baseonly_spec_notes[gkey][sp].add(nid)

        for b_sdd in note_sdd_items:
            base_sdd_notes[b_sdd].add(nid)
            ecos_all_notes.add(nid)
            if note_sdd_subtags[b_sdd]:
                for s in note_sdd_subtags[b_sdd]:
                    base_sdd_sub_notes[b_sdd][s].add(nid)
            else:
                base_sdd_baseonly_notes[b_sdd].add(nid)

    # Qualification des items par spécialité
    specialties_data = {}
    for sp in CANONICAL_SPECIALTIES:
        specialties_data[sp] = {"item_count": 0, "total_cards": 0, "items": [], "tag_variants": []}

    for gkey, sp_dict in group_spec_notes.items():
        total_notes_in_item = len(group_notes[gkey])
        raw_counts = group_raw_tag_counts[gkey]
        canonical_b_tag = _pick_canonical_b_tag(raw_counts)
        tag_variants = [canonical_b_tag] + sorted(
            [vt for vt in raw_counts.keys() if vt != canonical_b_tag],
            key=lambda v: (-raw_counts[v], v),
        )
        item_num, base_label = clean_item_base_label(canonical_b_tag)

        for sp, spec_notes in sp_dict.items():
            count = len(spec_notes)
            pct = (count / total_notes_in_item) * 100.0 if total_notes_in_item > 0 else 0.0
            if pct >= threshold_pct:
                if sp not in specialties_data:
                    specialties_data[sp] = {"item_count": 0, "total_cards": 0, "items": [], "tag_variants": []}

                subtags_list = []
                sp_sub_norms = set(group_sub_spec_notes[gkey][sp].keys())
                if sp_sub_norms:
                    # Cartes de l'item sans sous-tag (Généralités)
                    base_only = group_baseonly_spec_notes[gkey].get(sp, set())
                    if base_only:
                        base_query = _build_item_variants_tag_query(tag_variants, exclude_children=True)
                        subtags_list.append({
                            "name": "Généralités",
                            "subtag": None,
                            "tag_query": base_query,
                            "spec_cards": len(base_only),
                            "is_base_only": True
                        })

                    # Cartes pour chaque sous-tag normalisé présent dans cette spécialité
                    for s_norm in sorted(sp_sub_norms):
                        s_notes = group_sub_spec_notes[gkey][sp].get(s_norm, set())
                        if s_notes:
                            s_counts = group_sub_label_counts[gkey][s_norm]
                            canonical_sub = max(s_counts.keys(), key=lambda x: (s_counts[x], x))
                            s_label = clean_subtag_label(canonical_sub)
                            has_children = any(other.startswith(s_norm + "::") for other in sp_sub_norms if other != s_norm)
                            pairs = sorted(group_sub_raw_pairs[gkey][sp][s_norm])
                            sub_query = _build_item_variants_tag_query(
                                tag_variants,
                                subtag_pairs=pairs,
                                exclude_children=has_children,
                            )
                            subtags_list.append({
                                "name": s_label,
                                "subtag": canonical_sub,
                                "tag_query": sub_query,
                                "spec_cards": len(s_notes),
                                "is_base_only": False
                            })

                has_subtags = bool(subtags_list)

                specialties_data[sp]["items"].append({
                    "tag": canonical_b_tag,
                    "tag_variants": tag_variants,
                    "label": base_label,
                    "item_num": item_num,
                    "total_cards": total_notes_in_item,
                    "spec_cards": count,
                    "pct": pct,
                    "has_subtags": has_subtags,
                    "subtags": subtags_list
                })

    # Construction de la section ECOS (Situations de Départ)
    if ecos_all_notes:
        ecos_items = []

        # 1. Option principale : Deck global ECOS complet regroupant toutes les SDD
        ecos_items.append({
            "tag": "EDN::SDD*",
            "label": "Deck ECOS (Toutes les SDD)",
            "item_num": 0,
            "total_cards": len(ecos_all_notes),
            "spec_cards": len(ecos_all_notes),
            "pct": 100.0,
            "has_subtags": False,
            "subtags": [],
            "is_ecos_global": True
        })

        # 2. Chaque Situation de Départ (SDD) individuelle
        for b_sdd, s_notes in base_sdd_notes.items():
            num, sdd_label = clean_sdd_base_label(b_sdd)
            all_subs = base_sdd_all_subtags.get(b_sdd, set())
            subtags_list = []
            if all_subs:
                base_only = base_sdd_baseonly_notes.get(b_sdd, set())
                if base_only:
                    base_query = f'"tag:{b_sdd}*" -"tag:{b_sdd}::*"'
                    subtags_list.append({
                        "name": "Généralités",
                        "subtag": None,
                        "tag_query": base_query,
                        "spec_cards": len(base_only),
                        "is_base_only": True
                    })
                for s in sorted(all_subs):
                    sub_n = base_sdd_sub_notes[b_sdd].get(s, set())
                    if sub_n:
                        s_label = clean_subtag_label(s)
                        has_children = any(other.startswith(s + "::") for other in all_subs if other != s)
                        if has_children:
                            sub_query = f'"tag:{b_sdd}::{s}*" -"tag:{b_sdd}::{s}::*"'
                        else:
                            sub_query = f'"tag:{b_sdd}::{s}*"'
                        subtags_list.append({
                            "name": s_label,
                            "subtag": s,
                            "tag_query": sub_query,
                            "spec_cards": len(sub_n),
                            "is_base_only": False
                        })
            has_subtags = bool(subtags_list)
            ecos_items.append({
                "tag": b_sdd,
                "label": sdd_label,
                "item_num": num,
                "total_cards": len(s_notes),
                "spec_cards": len(s_notes),
                "pct": 100.0,
                "has_subtags": has_subtags,
                "subtags": subtags_list
            })

        ecos_items.sort(key=lambda x: (x["item_num"], x["label"]))
        specialties_data["ECOS"] = {
            "item_count": len(ecos_items),
            "total_cards": len(ecos_all_notes),
            "items": ecos_items
        }

    # Nettoyage et tri des spécialités
    final_specialties = {}
    for sp, data in specialties_data.items():
        if data["items"]:
            if sp != "ECOS":
                # Trier les items par numéro d'item
                data["items"].sort(key=lambda x: (x["item_num"], x["label"]))
                data["item_count"] = len(data["items"])
                data["total_cards"] = sum(it["spec_cards"] for it in data["items"])
                data["tag_variants"] = sorted(spec_raw_tag_variants.get(sp, set()))
            final_specialties[sp] = data

    return {
        "specialties": final_specialties,
        "total_items": len(group_notes) + len(base_sdd_notes),
        "total_notes": len(rows)
    }


def build_filtered_query(
    edn_deck: str,
    item_tag: str,
    specialty: Optional[str] = None,
    scope: str = "volet_matiere",
    card_filter: str = "due_only",
    rank_filter: str = "all",
    tag_query: Optional[str] = None,
    tag_variants: Optional[List[str]] = None,
    specialty_variants: Optional[List[str]] = None,
) -> str:
    """
    Construit la syntaxe exacte de la requête de recherche pour un paquet filtré.
    Le statut par défaut est 'due_only' : is:due (révisions du jour uniquement).
    Si tag_query est fourni, il est injecté directement pour le ciblage des tags.
    """
    parts = [f'deck:"{edn_deck}"']

    if tag_query:
        parts.append(tag_query)
    elif specialty == "ECOS" and (item_tag == "EDN::SDD*" or item_tag == "ECOS"):
        parts.append('(tag:EDN::SDD* or tag:EDN::sdd* or tag:EDN::SSDD* or tag:EDN::ssdd*)')
    elif tag_variants and len(tag_variants) > 1:
        parts.append(_build_item_variants_tag_query(tag_variants))
    else:
        parts.append(_format_single_item_tag_clause(item_tag))

    # Volet matière de l'item vs Item complet (ECOS ne filtre pas par spécialité)
    if scope == "volet_matiere" and specialty and specialty != "ECOS":
        parts.append(_build_specialty_tag_clause(specialty, specialty_variants))

    # Rangs A/B/C
    if rank_filter == "A":
        parts.append('(tag:Rang_A* or tag:rang::a*)')
    elif rank_filter == "B":
        parts.append('(tag:Rang_B* or tag:rang::b*)')
    elif rank_filter == "C":
        parts.append('(tag:Rang_C* or tag:rang::c*)')

    # Filtre d'échéance / statut
    if card_filter == "due_and_new":
        # Valeur par défaut essentielle : préserve à la fois les révisions dues et les bleues (nouvelles)
        parts.append('(is:due or is:new)')
    elif card_filter == "due_only":
        parts.append('is:due')
    elif card_filter == "new_only":
        parts.append('is:new')
    # Si card_filter == "all", aucune restriction d'état n'est ajoutée

    return " ".join(parts)


def sort_specialties_by_priority(
    specialties: List[str],
    priority_order: Optional[List[str]] = None
) -> List[str]:
    """
    Déduplique et ordonne une liste de spécialités selon `priority_order`.
    Les matières présentes dans `priority_order` passent en premier dans leur ordre exact,
    suivies des matières restantes ('ECOS' en premier si présente, puis ordre alphabétique).
    """
    seen = set()
    unique_specs: List[str] = []
    for sp in specialties:
        if sp and sp not in seen:
            seen.add(sp)
            unique_specs.append(sp)

    if not priority_order:
        return (["ECOS"] if "ECOS" in seen else []) + sorted(sp for sp in unique_specs if sp != "ECOS")

    norm_to_actual: Dict[str, str] = {normalize_tag_key(sp): sp for sp in unique_specs}
    ordered: List[str] = []
    placed = set()

    for p in priority_order:
        if not p:
            continue
        actual = p if p in seen else norm_to_actual.get(normalize_tag_key(p))
        if actual and actual not in placed:
            ordered.append(actual)
            placed.add(actual)

    remaining = [sp for sp in unique_specs if sp not in placed]
    if "ECOS" in remaining:
        ordered.append("ECOS")
        remaining = [sp for sp in remaining if sp != "ECOS"]
    ordered.extend(sorted(remaining))
    return ordered


def sort_filtered_deck_ids_by_priority(
    col,
    deck_ids: List[int],
    root_name: str = ROOT_DECK_NAME,
    priority_order: Optional[List[str]] = None
) -> List[int]:
    """
    Trie une liste d'identifiants de paquets filtrés selon l'ordre de priorité des matières.
    Si `priority_order` est None, charge `specialty_priority_order` depuis les réglages sauvegardés.
    """
    if not col or not deck_ids:
        return list(deck_ids)

    if priority_order is None:
        try:
            priority_order = load_filtered_decks_settings().get("specialty_priority_order", [])
        except Exception:
            priority_order = []

    priority_index: Dict[str, int] = {}
    if isinstance(priority_order, list):
        for idx, sp in enumerate(priority_order):
            if sp:
                key = normalize_tag_key(str(sp))
                if key not in priority_index:
                    priority_index[key] = idx

    prefix = root_name.lower() + "::"

    def _sort_key(did: int):
        deck = col.decks.get(did, default=False)
        name = deck.get("name", "") if deck else ""
        if name.lower().startswith(prefix):
            rel = name[len(root_name) + 2:]
        else:
            rel = name
        parts = rel.split("::", 1)
        sp = parts[0]
        remainder = parts[1] if len(parts) > 1 else ""
        sp_key = normalize_tag_key(sp)
        if sp_key in priority_index:
            return (0, priority_index[sp_key], remainder.lower(), did)
        return (1, 0 if sp == "ECOS" else 1, sp.lower(), remainder.lower(), did)

    return sorted(deck_ids, key=_sort_key)


def generate_filtered_hierarchy(
    selected_specialties: List[str],
    curriculum_data: Dict[str, Any],
    options: Optional[Dict[str, Any]] = None,
    col=None,
    progress_callback=None,
    selected_items: Optional[Dict[str, List[str]]] = None
) -> Dict[str, Any]:
    """
    Génère l'arborescence complète des paquets :
    - Paquet racine normal conteneur : 'EDN - Paquets Filtrés'
    - Paquets dossiers normaux : 'EDN - Paquets Filtrés::{Specialty}'
    - Si l'item n'a pas de sous-tag : paquet filtré feuille direct 'EDN - Paquets Filtrés::{Specialty}::{Item_Label}'
    - Si l'item a des sous-tags :
        - Paquet normal conteneur 'EDN - Paquets Filtrés::{Specialty}::{Item_Label}'
        - Paquets filtrés feuilles pour chaque sous-partie (ex: Généralités, OAP, Traitement...)
    Si selected_items est fourni ({specialty: [item_tag, ...]}), génère uniquement les éléments cochés.
    """
    if col is None:
        if mw is None or mw.col is None:
            return {"success": False, "error": "Collection non disponible"}
        col = mw.col

    opts = options or {}
    root_name = opts.get("root_name", ROOT_DECK_NAME)
    scope = opts.get("scope", "volet_matiere")  # 'volet_matiere' ou 'item_complet'
    card_filter = opts.get("card_filter", "due_only")  # 'due_only' par défaut
    rank_filter = opts.get("rank_filter", "all")
    resched = opts.get("resched", True)
    rebuild = opts.get("rebuild", True)
    limit = opts.get("limit", 9999)

    edn_deck = find_edn_deck_name(col)
    edn_deck_dict, edn_conf_id, edn_conf = get_edn_deck_and_config(col)
    specialties_dict = curriculum_data.get("specialties", {})

    priority_order = opts.get("specialty_priority_order")
    if isinstance(priority_order, list) and priority_order:
        selected_specialties = sort_specialties_by_priority(selected_specialties, priority_order)

    # Résolution de l'ordre de révision (hérité du deck EDN principal si 'inherit')
    order_opt = opts.get("order", "inherit")
    is_smart_sort = (order_opt == ORDER_SMART_SORT)
    resolved_order = resolve_filtered_order(order_opt, col=col, edn_conf=edn_conf)

    scaffolding_ctx = None
    if is_smart_sort and rebuild:
        from .unlock_item import build_scaffolding_context
        scaffolding_ctx = build_scaffolding_context(col)

    created_decks = 0
    rebuilt_cards = 0
    smart_sorted_cards = 0

    try:
        # 0. Si rebuild=True, vider au préalable les paquets filtrés existants des matières sélectionnées
        # pour permettre la réattribution des cartes multi-taggées selon le nouvel ordre de priorité
        if rebuild and selected_specialties:
            selected_prefixes = [f"{root_name}::{sp}".lower() for sp in selected_specialties]
            for d in col.decks.all():
                if not d.get("dyn", False):
                    continue
                d_name_lower = d.get("name", "").lower()
                if any(d_name_lower == p or d_name_lower.startswith(p + "::") for p in selected_prefixes):
                    try:
                        col.sched.empty_filtered_deck(d["id"])
                    except Exception as e:
                        log_error(f"Erreur vidage préalable paquet filtré {d['id']}: {e}")

        # 1. Création sécurisée du paquet racine normal conteneur (dyn: 0)
        col.decks.add_normal_deck_with_name(root_name)
        root_did = col.decks.id_for_name(root_name)
        if root_did and edn_conf_id:
            root_deck = col.decks.get(root_did)
            if root_deck and root_deck.get("conf") != edn_conf_id:
                col.decks.set_config_id_for_deck_dict(root_deck, edn_conf_id)

        # Calculer le nombre total de paquets filtrés effectifs à traiter
        total_items_to_process = 0
        for sp in selected_specialties:
            sp_data = specialties_dict.get(sp)
            if not sp_data or not sp_data.get("items"):
                continue
            if sp == "ECOS":
                allowed = set(selected_items[sp]) if (selected_items and sp in selected_items) else set()
                has_global = (not selected_items) or (not allowed) or any(
                    it.get("is_ecos_global") or it["tag"] in allowed or it["label"] in allowed
                    for it in sp_data["items"] if it.get("is_ecos_global")
                )
                if has_global:
                    total_items_to_process += 1
                    continue
            for it in sp_data["items"]:
                b_tag = it["tag"]
                it_variants = it.get("tag_variants") or [b_tag]
                has_sub = it.get("has_subtags", False)
                sub_list = it.get("subtags", [])
                if selected_items and sp in selected_items:
                    allowed = set(selected_items[sp])
                    item_matched = (it["label"] in allowed) or any(vt in allowed for vt in it_variants)
                    if not has_sub:
                        if item_matched:
                            total_items_to_process += 1
                    else:
                        for s in sub_list:
                            sub_matched = (
                                item_matched
                                or s["name"] in allowed
                                or any(f"{vt}::{s['name']}" in allowed for vt in it_variants)
                            )
                            if sub_matched:
                                total_items_to_process += 1
                else:
                    if not has_sub:
                        total_items_to_process += 1
                    else:
                        total_items_to_process += len(sub_list)

        processed = 0

        for sp in selected_specialties:
            sp_data = specialties_dict.get(sp)
            if not sp_data or not sp_data.get("items"):
                continue

            items_to_process = sp_data["items"]
            if selected_items and sp in selected_items:
                allowed_entries = set(selected_items[sp])
                filtered_items = []
                for it in items_to_process:
                    b_tag = it["tag"]
                    it_variants = it.get("tag_variants") or [b_tag]
                    has_sub = it.get("has_subtags", False)
                    item_matched = (it["label"] in allowed_entries) or any(vt in allowed_entries for vt in it_variants)
                    if not has_sub:
                        if item_matched:
                            filtered_items.append(it)
                    else:
                        checked_subs = [
                            s for s in it.get("subtags", [])
                            if item_matched
                            or s["name"] in allowed_entries
                            or any(f"{vt}::{s['name']}" in allowed_entries for vt in it_variants)
                        ]
                        if checked_subs or item_matched:
                            it_copy = dict(it)
                            if checked_subs:
                                it_copy["subtags"] = checked_subs
                            filtered_items.append(it_copy)
                items_to_process = filtered_items

            if not items_to_process:
                continue

            # Cas particulier ECOS : si le Deck global ECOS ou l'ensemble est demandé
            if sp == "ECOS":
                has_global_deck = any(it.get("is_ecos_global") or it.get("tag") == "EDN::SDD*" for it in items_to_process)
                if has_global_deck or not selected_items or (selected_items and sp in selected_items and not selected_items[sp]):
                    leaf_deck_name = f"{root_name}::ECOS"
                    did = col.decks.id_for_name(leaf_deck_name)
                    if did:
                        if not col.decks.is_filtered(did):
                            col.decks.remove([did])
                            did = col.decks.new_filtered(leaf_deck_name)
                    else:
                        did = col.decks.new_filtered(leaf_deck_name)

                    query = build_filtered_query(
                        edn_deck=edn_deck,
                        item_tag="EDN::SDD*",
                        specialty="ECOS",
                        scope=scope,
                        card_filter=card_filter,
                        rank_filter=rank_filter,
                        tag_query='(tag:EDN::SDD* or tag:EDN::sdd* or tag:EDN::SSDD* or tag:EDN::ssdd*)'
                    )

                    deck = col.decks.get(did)
                    deck["terms"] = [[query, limit, resolved_order]]
                    deck["resched"] = bool(resched)
                    deck["delays"] = None
                    col.decks.save(deck)
                    created_decks += 1

                    if rebuild:
                        try:
                            res = col.sched.rebuild_filtered_deck(did)
                            rebuilt_cards += getattr(res, "count", 0)
                            if is_smart_sort:
                                sr = apply_smart_sort_to_filtered_deck(col, did, scaffolding_context=scaffolding_ctx)
                                smart_sorted_cards += int(sr.get("sorted_count", 0))
                        except Exception as e:
                            log_error(f"Erreur reconstruction paquet {leaf_deck_name}: {e}")

                    processed += 1
                    if progress_callback:
                        progress_callback(processed, total_items_to_process, leaf_deck_name)
                    continue

            # 2. Création du dossier de spécialité normal conteneur (dyn: 0)
            sp_deck_name = f"{root_name}::{sp}"
            old_sp_did = col.decks.id_for_name(sp_deck_name)
            if old_sp_did and col.decks.is_filtered(old_sp_did):
                col.sched.empty_filtered_deck(old_sp_did)
                col.decks.remove([old_sp_did])

            col.decks.add_normal_deck_with_name(sp_deck_name)
            sp_did = col.decks.id_for_name(sp_deck_name)
            if sp_did and edn_conf_id:
                sp_deck = col.decks.get(sp_did)
                if sp_deck and sp_deck.get("conf") != edn_conf_id:
                    col.decks.set_config_id_for_deck_dict(sp_deck, edn_conf_id)

            for item_info in items_to_process:
                has_subtags = item_info.get("has_subtags", False)
                subtags = item_info.get("subtags", [])

                if not has_subtags or not subtags:
                    # Item simple sans sous-tag : paquet filtré feuille direct
                    leaf_deck_name = f"{sp_deck_name}::{item_info['label']}"
                    did = col.decks.id_for_name(leaf_deck_name)
                    if did:
                        if not col.decks.is_filtered(did):
                            col.decks.remove([did])
                            did = col.decks.new_filtered(leaf_deck_name)
                    else:
                        did = col.decks.new_filtered(leaf_deck_name)

                    query = build_filtered_query(
                        edn_deck=edn_deck,
                        item_tag=item_info["tag"],
                        specialty=sp,
                        scope=scope,
                        card_filter=card_filter,
                        rank_filter=rank_filter,
                        tag_variants=item_info.get("tag_variants"),
                        specialty_variants=sp_data.get("tag_variants"),
                    )

                    deck = col.decks.get(did)
                    deck["terms"] = [[query, limit, resolved_order]]
                    deck["resched"] = bool(resched)
                    deck["delays"] = None  # Hérite des pas d'apprentissage du deck principal
                    col.decks.save(deck)
                    created_decks += 1

                    if rebuild:
                        try:
                            res = col.sched.rebuild_filtered_deck(did)
                            rebuilt_cards += res.count
                            if is_smart_sort:
                                sr = apply_smart_sort_to_filtered_deck(col, did, scaffolding_context=scaffolding_ctx)
                                smart_sorted_cards += int(sr.get("sorted_count", 0))
                        except Exception as e:
                            log_error(f"Erreur reconstruction paquet {leaf_deck_name}: {e}")

                    processed += 1
                    if progress_callback:
                        progress_callback(processed, total_items_to_process, leaf_deck_name)
                else:
                    # Item avec sous-tags :
                    # 1. Créer le conteneur normal pour l'item (dyn: 0)
                    item_container_name = f"{sp_deck_name}::{item_info['label']}"
                    old_did = col.decks.id_for_name(item_container_name)
                    if old_did and col.decks.is_filtered(old_did):
                        col.sched.empty_filtered_deck(old_did)
                        col.decks.remove([old_did])

                    col.decks.add_normal_deck_with_name(item_container_name)
                    item_did = col.decks.id_for_name(item_container_name)
                    if item_did and edn_conf_id:
                        it_deck = col.decks.get(item_did)
                        if it_deck and it_deck.get("conf") != edn_conf_id:
                            col.decks.set_config_id_for_deck_dict(it_deck, edn_conf_id)

                    # 2. Pour chaque sous-partie (Généralités et sous-tags spécifiques)
                    for sub in subtags:
                        sub_deck_name = f"{item_container_name}::{sub['name']}"
                        did = col.decks.id_for_name(sub_deck_name)
                        if did:
                            if not col.decks.is_filtered(did):
                                col.decks.remove([did])
                                did = col.decks.new_filtered(sub_deck_name)
                        else:
                            did = col.decks.new_filtered(sub_deck_name)

                        query = build_filtered_query(
                            edn_deck=edn_deck,
                            item_tag=item_info["tag"],
                            specialty=sp,
                            scope=scope,
                            card_filter=card_filter,
                            rank_filter=rank_filter,
                            tag_query=sub["tag_query"],
                            specialty_variants=sp_data.get("tag_variants"),
                        )

                        deck = col.decks.get(did)
                        deck["terms"] = [[query, limit, resolved_order]]
                        deck["resched"] = bool(resched)
                        deck["delays"] = None
                        col.decks.save(deck)
                        created_decks += 1

                        if rebuild:
                            try:
                                res = col.sched.rebuild_filtered_deck(did)
                                rebuilt_cards += res.count
                                if is_smart_sort:
                                    sr = apply_smart_sort_to_filtered_deck(col, did, scaffolding_context=scaffolding_ctx)
                                    smart_sorted_cards += int(sr.get("sorted_count", 0))
                            except Exception as e:
                                log_error(f"Erreur reconstruction sous-paquet {sub_deck_name}: {e}")

                        processed += 1
                        if progress_callback:
                            progress_callback(processed, total_items_to_process, sub_deck_name)

        # Harmonisation finale des options de tous les paquets conteneurs de l'arborescence
        sync_hierarchy_deck_options(root_name, col)

        preset_name = edn_conf.get("name", "Par défaut") if edn_conf else "Par défaut"
        log(f"Génération terminée : {created_decks} paquets créés/mis à jour, {rebuilt_cards} cartes réparties (Preset hérité : {preset_name}).")
        return {
            "success": True,
            "created_decks": created_decks,
            "rebuilt_cards": rebuilt_cards,
            "root_name": root_name,
            "inherited_conf_id": edn_conf_id,
            "inherited_preset_name": preset_name,
            "order_used": resolved_order,
            "order_mode": order_opt,
            "smart_sorted_cards": smart_sorted_cards,
        }

    except Exception as e:
        log_error(f"Erreur lors de la génération de l'arborescence : {e}")
        return {"success": False, "error": str(e)}


def generate_ecos_deck(
    options: Optional[Dict[str, Any]] = None,
    col=None
) -> Dict[str, Any]:
    """
    Génère spécifiquement le paquet filtré 'ECOS' regroupant l'ensemble
    des cartes balisées avec les Situations de Départ (EDN::SDD).
    Garantit l'étanchéité totale vis-à-vis d'AnkiCollab et hérite des options EDN.
    """
    if col is None:
        if mw is None or mw.col is None:
            return {"success": False, "error": "Collection non disponible"}
        col = mw.col

    opts = options or {}
    root_name = opts.get("root_name", ROOT_DECK_NAME)
    card_filter = opts.get("card_filter", "due_only")
    rank_filter = opts.get("rank_filter", "all")
    resched = opts.get("resched", True)
    rebuild = opts.get("rebuild", True)
    limit = opts.get("limit", 9999)

    edn_deck = find_edn_deck_name(col)
    edn_deck_dict, edn_conf_id, edn_conf = get_edn_deck_and_config(col)

    order_opt = opts.get("order", "inherit")
    resolved_order = resolve_filtered_order(order_opt, col=col, edn_conf=edn_conf)

    try:
        # Création du conteneur racine si nécessaire
        col.decks.add_normal_deck_with_name(root_name)
        root_did = col.decks.id_for_name(root_name)
        if root_did and edn_conf_id:
            root_deck = col.decks.get(root_did)
            if root_deck and root_deck.get("conf") != edn_conf_id:
                col.decks.set_config_id_for_deck_dict(root_deck, edn_conf_id)

        ecos_deck_name = f"{root_name}::ECOS"
        did = col.decks.id_for_name(ecos_deck_name)
        if did:
            if not col.decks.is_filtered(did):
                col.decks.remove([did])
                did = col.decks.new_filtered(ecos_deck_name)
        else:
            did = col.decks.new_filtered(ecos_deck_name)

        query = build_filtered_query(
            edn_deck=edn_deck,
            item_tag="EDN::SDD*",
            specialty="ECOS",
            scope="item_complet",
            card_filter=card_filter,
            rank_filter=rank_filter,
            tag_query='(tag:EDN::SDD* or tag:EDN::sdd* or tag:EDN::SSDD* or tag:EDN::ssdd*)'
        )

        deck = col.decks.get(did)
        deck["terms"] = [[query, limit, resolved_order]]
        deck["resched"] = bool(resched)
        deck["delays"] = None
        col.decks.save(deck)

        rebuilt_cards = 0
        if rebuild:
            res = col.sched.rebuild_filtered_deck(did)
            rebuilt_cards = getattr(res, "count", 0)
            if order_opt == ORDER_SMART_SORT:
                apply_smart_sort_to_filtered_deck(col, did)

        sync_hierarchy_deck_options(root_name, col)
        log(f"Paquet filtré ECOS généré avec succès : {ecos_deck_name} ({rebuilt_cards} cartes allouées).")

        return {
            "success": True,
            "did": did,
            "deck_name": ecos_deck_name,
            "query": query,
            "cards_count": rebuilt_cards,
            "root_name": root_name
        }
    except Exception as e:
        log_error(f"Erreur lors de la génération du Deck ECOS : {e}")
        return {"success": False, "error": str(e)}


def get_edn_filtered_deck_ids(root_name: str = ROOT_DECK_NAME, col=None) -> List[int]:
    """Renvoie la liste des identifiants des paquets filtrés sous l'arborescence EDN."""
    if col is None:
        import aqt
        if getattr(aqt, "mw", None) and getattr(aqt.mw, "col", None):
            col = aqt.mw.col
        elif mw and hasattr(mw, "col") and mw.col:
            col = mw.col
        else:
            return []

    prefix = root_name.lower()
    filtered_dids = []
    for d in col.decks.all():
        name = d.get("name", "").lower()
        if (name == prefix or name.startswith(prefix + "::")) and d.get("dyn", False):
            filtered_dids.append(d["id"])
    return filtered_dids


def get_active_edn_filtered_deck_ids(root_name: str = ROOT_DECK_NAME, col=None) -> List[int]:
    """
    Renvoie la liste des identifiants des paquets filtrés EDN qui contiennent
    actuellement au moins une carte (non vides).
    """
    if col is None:
        import aqt
        if getattr(aqt, "mw", None) and getattr(aqt.mw, "col", None):
            col = aqt.mw.col
        elif mw and hasattr(mw, "col") and mw.col:
            col = mw.col
        else:
            return []

    filtered_dids = get_edn_filtered_deck_ids(root_name, col)
    if not filtered_dids:
        return []

    active_ids = set()
    # Découpage par lots de 500 pour sécurité SQLite absolue
    batch_size = 500
    for i in range(0, len(filtered_dids), batch_size):
        batch = filtered_dids[i:i + batch_size]
        placeholders = ",".join("?" for _ in batch)
        res = col.db.list(
            f"SELECT DISTINCT did FROM cards WHERE did IN ({placeholders})",
            *batch
        )
        active_ids.update(res)

    return [int(did) for did in filtered_dids if did in active_ids]


def get_deck_due_counts_map(col=None) -> Dict[int, int]:
    """
    Parcourt l'arbre des paquets dus (deck_due_tree) et retourne
    {deck_id: new_count + learn_count + review_count} pour chaque paquet.
    """
    if col is None:
        return {}
    counts: Dict[int, int] = {}
    try:
        tree = col.sched.deck_due_tree()
    except Exception:
        return counts

    def _walk(node):
        did = getattr(node, "deck_id", 0)
        if did:
            total = (
                int(getattr(node, "new_count", 0))
                + int(getattr(node, "learn_count", 0))
                + int(getattr(node, "review_count", 0))
            )
            counts[int(did)] = total
        for ch in getattr(node, "children", []):
            _walk(ch)

    _walk(tree)
    return counts


def _is_generalites_label(label: str) -> bool:
    """Retourne True si le libellé correspond à 'Généralités' (insensible à la casse/accents)."""
    if not label:
        return False
    normalized = unicodedata.normalize("NFKD", str(label).strip())
    ascii_text = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    return ascii_text.lower() == "generalites"


def _extract_filtered_deck_base_query(deck: Optional[dict]) -> str:
    """
    Extrait la requête de base d'un paquet filtré en retirant uniquement les clauses
    d'état/échéance (is:due, is:new, is:suspended) tout en conservant le deck,
    les tags d'item, la spécialité et le filtre de rang éventuel.
    """
    if not deck or not isinstance(deck, dict):
        return ""
    terms = deck.get("terms", [])
    if not terms or not terms[0] or not terms[0][0]:
        return ""
    raw_query = str(terms[0][0])
    cleaned = re.sub(
        r'\(is:due\s+or\s+is:new\)|-?is:due|-?is:new|-?is:suspended',
        '',
        raw_query,
        flags=re.IGNORECASE,
    )
    return " ".join(cleaned.split())


_CARD_POOLS_CACHE: Dict[Tuple[int, int, Tuple[int, ...]], Tuple[float, Dict[int, Tuple[set, set]]]] = {}
_CARD_POOLS_CACHE_GEN: int = 0
_CARD_POOLS_CACHE_TTL_SEC: float = 5.0


def invalidate_filtered_decks_cache() -> None:
    """Invalide le cache en mémoire des pools de cartes des paquets filtrés."""
    global _CARD_POOLS_CACHE_GEN
    _CARD_POOLS_CACHE_GEN += 1
    _CARD_POOLS_CACHE.clear()


def _parse_simple_deck_tag_query(base_query: str) -> Optional[Tuple[List[str], List[str], List[str]]]:
    """
    Parse une requête EDN simple composée uniquement de `deck:...` et de clauses
    `tag:...` / `-tag:...`. Retourne `(deck_names, pos_tags, neg_tags)` ou `None`
    si la syntaxe sort du sous-ensemble sûr.
    """
    if not base_query or not base_query.strip():
        return None
    try:
        tokens = shlex.split(base_query)
    except ValueError:
        return None
    if not tokens:
        return None

    deck_names: List[str] = []
    pos_tags: List[str] = []
    neg_tags: List[str] = []

    for tok in tokens:
        low = tok.lower()
        if low in ("or", "and", "-") or "(" in tok or ")" in tok:
            return None
        if low.startswith("deck:"):
            val = tok[5:].strip()
            if not val or "*" in val:
                return None
            deck_names.append(val.lower())
        elif low.startswith("-deck:"):
            return None
        elif low.startswith("tag:"):
            val = tok[4:].strip().lower()
            if not val or ("*" in val[:-1]):
                return None
            pos_tags.append(val)
        elif low.startswith("-tag:"):
            val = tok[5:].strip().lower()
            if not val or ("*" in val[:-1]):
                return None
            neg_tags.append(val)
        else:
            return None

    return (deck_names, pos_tags, neg_tags)


def _tag_matches(note_tags_lower: List[str], pattern: str) -> bool:
    """Reproduit la sémantique Anki de `tag:pattern` (exact/hiérarchique ou suffixe `*`)."""
    if pattern.endswith("*"):
        prefix = pattern[:-1]
        return any(t.startswith(prefix) for t in note_tags_lower)
    sub_prefix = pattern + "::"
    return any(t == pattern or t.startswith(sub_prefix) for t in note_tags_lower)


def _get_filtered_decks_card_pools_fast_sql(
    col,
    deck_ids: List[int],
) -> Optional[Dict[int, Tuple[set, set]]]:
    """
    Fast-path SQLite en une seule passe pour `get_filtered_decks_card_pools`.
    Retourne `None` si le fast-path n'est pas applicable (mock sans `col.db.all`,
    requête complexe, etc.) afin de retomber sur `col.find_cards`.
    """
    db = getattr(col, "db", None)
    db_all = getattr(db, "all", None) if db is not None else None
    decks_mgr = getattr(col, "decks", None)
    if not callable(db_all) or decks_mgr is None:
        return None

    parsed_by_did: Dict[int, Tuple[List[str], List[str], List[str]]] = {}
    for raw_did in deck_ids:
        did = int(raw_did)
        deck = decks_mgr.get(did, default=False)
        base_query = _extract_filtered_deck_base_query(deck)
        if not base_query:
            return None
        parsed = _parse_simple_deck_tag_query(base_query)
        if parsed is None:
            return None
        parsed_by_did[did] = parsed

    if not parsed_by_did:
        return {}

    try:
        all_decks = decks_mgr.all()
    except Exception:
        return None

    # Résoudre pour chaque nom de paquet demandé l'ensemble des dids (lui + ses sous-paquets)
    deck_name_to_dids: Dict[str, set] = {}
    all_deck_names_lower: List[Tuple[str, int]] = []
    for d in all_decks:
        if d.get("dyn", False):
            continue
        dname = str(d.get("name", "")).lower()
        if dname:
            all_deck_names_lower.append((dname, int(d["id"])))

    for _, (dnames, _, _) in parsed_by_did.items():
        for dn in dnames:
            if dn not in deck_name_to_dids:
                sub_prefix = dn + "::"
                matched = {
                    did_val
                    for name_val, did_val in all_deck_names_lower
                    if name_val == dn or name_val.startswith(sub_prefix)
                }
                deck_name_to_dids[dn] = matched

    # Pré-compiler les prédicats par did filtré et dédupliquer par requête canonique
    query_groups: Dict[
        Tuple[Tuple[str, ...], Tuple[str, ...], Tuple[str, ...]],
        Tuple[Optional[set], List[str], List[str], List[int]],
    ] = {}
    for did, (dnames, pos_tags, neg_tags) in parsed_by_did.items():
        qkey = (tuple(sorted(dnames)), tuple(sorted(pos_tags)), tuple(sorted(neg_tags)))
        if qkey not in query_groups:
            allowed_dids: Optional[set] = None
            if dnames:
                allowed_dids = set()
                for dn in dnames:
                    allowed_dids.update(deck_name_to_dids.get(dn, set()))
            query_groups[qkey] = (allowed_dids, pos_tags, neg_tags, [])
        query_groups[qkey][3].append(did)

    try:
        rows = db_all("SELECT c.id, c.did, c.odid, c.queue, n.tags FROM cards c JOIN notes n ON c.nid = n.id")
    except Exception:
        return None

    group_results: List[Tuple[List[int], set, set]] = [
        (dids, set(), set()) for _, _, _, dids in query_groups.values()
    ]
    group_specs = list(query_groups.values())

    # Indexer les groupes par leur premier tag positif (anchor) pour éviter O(N_cartes * N_groupes)
    exact_anchor_groups: Dict[str, List[int]] = defaultdict(list)
    wildcard_anchor_by_len: Dict[int, Dict[str, List[int]]] = defaultdict(lambda: defaultdict(list))
    unanchored_groups: List[int] = []

    for idx, (_, pos_tags, _, _) in enumerate(group_specs):
        if not pos_tags:
            unanchored_groups.append(idx)
        else:
            anchor = pos_tags[0]
            if anchor.endswith("*"):
                pref = anchor[:-1]
                wildcard_anchor_by_len[len(pref)][pref].append(idx)
            else:
                exact_anchor_groups[anchor].append(idx)

    wildcard_lengths = sorted(wildcard_anchor_by_len.keys())

    for cid_raw, did_raw, odid_raw, queue_raw, tags_raw in rows:
        cid = int(cid_raw)
        home_did = int(odid_raw) if odid_raw else int(did_raw)
        is_unsuspended = int(queue_raw) != -1
        note_tags_lower = str(tags_raw or "").lower().split()

        candidate_indices: set = set(unanchored_groups)
        for tag in note_tags_lower:
            # 1. Exact/hiérarchique: un pattern `foo` matche le tag `foo` ou `foo::bar`
            if exact_anchor_groups:
                if tag in exact_anchor_groups:
                    candidate_indices.update(exact_anchor_groups[tag])
                pos_sep = tag.find("::")
                while pos_sep != -1:
                    parent_tag = tag[:pos_sep]
                    if parent_tag in exact_anchor_groups:
                        candidate_indices.update(exact_anchor_groups[parent_tag])
                    pos_sep = tag.find("::", pos_sep + 2)
            # 2. Préfixes wildcard `*`
            tlen = len(tag)
            for plen in wildcard_lengths:
                if plen > tlen:
                    break
                bucket = wildcard_anchor_by_len[plen].get(tag[:plen])
                if bucket:
                    candidate_indices.update(bucket)

        for idx in candidate_indices:
            allowed_dids, pos_tags, neg_tags, _ = group_specs[idx]
            if allowed_dids is not None and home_did not in allowed_dids:
                continue
            if len(pos_tags) > 1 and not all(_tag_matches(note_tags_lower, pt) for pt in pos_tags[1:]):
                continue
            if neg_tags and any(_tag_matches(note_tags_lower, nt) for nt in neg_tags):
                continue
            total_set, unsusp_set = group_results[idx][1], group_results[idx][2]
            total_set.add(cid)
            if is_unsuspended:
                unsusp_set.add(cid)

    result: Dict[int, Tuple[set, set]] = {}
    for dids, total_set, unsusp_set in group_results:
        for did in dids:
            result[did] = (set(total_set), set(unsusp_set))
    return result


def get_filtered_decks_card_pools(col, deck_ids: List[int]) -> Dict[int, Tuple[set, set]]:
    """
    Retourne pour chaque paquet filtré `did` un tuple `(total_cids_set, unsuspended_cids_set)`
    correspondant à toutes les cartes de l'item/volet couvert par ce paquet.
    """
    if col is None or not deck_ids:
        return {}

    now = time.monotonic()
    cache_key = (id(col), _CARD_POOLS_CACHE_GEN, tuple(sorted({int(d) for d in deck_ids})))
    cached_entry = _CARD_POOLS_CACHE.get(cache_key)
    if cached_entry is not None:
        ts, cached_res = cached_entry
        if (now - ts) < _CARD_POOLS_CACHE_TTL_SEC:
            return {did: (set(t), set(u)) for did, (t, u) in cached_res.items()}
        _CARD_POOLS_CACHE.pop(cache_key, None)

    fast_res = _get_filtered_decks_card_pools_fast_sql(col, deck_ids)
    if fast_res is not None:
        _CARD_POOLS_CACHE[cache_key] = (
            now,
            {did: (set(t), set(u)) for did, (t, u) in fast_res.items()},
        )
        return fast_res

    query_cache: Dict[str, set] = {}
    deck_cids_map: Dict[int, set] = {}
    all_cids: set = set()

    for raw_did in deck_ids:
        did = int(raw_did)
        deck = col.decks.get(did, default=False)
        base_query = _extract_filtered_deck_base_query(deck)
        cids_set: set = set()
        if base_query:
            if base_query in query_cache:
                cids_set = set(query_cache[base_query])
            else:
                try:
                    found = col.find_cards(base_query)
                    cids_set = {int(c) for c in found}
                    query_cache[base_query] = cids_set
                except Exception as e:
                    log_error(f"Erreur recherche pool cartes ({base_query}): {e}")
                    cids_set = set()
        if not cids_set:
            try:
                cids_set = {int(c) for c in col.db.list("SELECT id FROM cards WHERE did = ?", did)}
            except Exception as e:
                log_error(f"Erreur SQL fallback pool cartes paquet {did}: {e}")
                cids_set = set()

        deck_cids_map[did] = cids_set
        all_cids.update(cids_set)

    unsuspended_cids: set = set()
    if all_cids:
        sorted_cids = sorted(all_cids)
        batch_size = 500
        for i in range(0, len(sorted_cids), batch_size):
            batch = sorted_cids[i:i + batch_size]
            placeholders = ",".join("?" for _ in batch)
            try:
                res = col.db.list(
                    f"SELECT id FROM cards WHERE id IN ({placeholders}) AND queue != -1",
                    *batch,
                )
                unsuspended_cids.update(int(c) for c in res)
            except Exception as e:
                log_error(f"Erreur SQL cartes désuspendues: {e}")

    result = {
        did: (cids_set, cids_set & unsuspended_cids)
        for did, cids_set in deck_cids_map.items()
    }
    _CARD_POOLS_CACHE[cache_key] = (
        now,
        {did: (set(t), set(u)) for did, (t, u) in result.items()},
    )
    return result


def _group_and_sort_item_leaves(
    leaves: List[Dict[str, Any]],
    sort_by_cards: bool = False,
    sort_mode: Optional[str] = None,
    deck_pools: Optional[Dict[int, Tuple[set, set]]] = None,
    item_all_dids: Optional[Dict[str, List[int]]] = None,
) -> List[Dict[str, Any]]:
    """
    Regroupe les paquets filtrés feuilles par item parent (quantifié sur la somme de ses cartes),
    trie les items selon `sort_mode` (numéro, cartes dues, part due / désuspendues, part due / total),
    et trie les sous-items au sein de chaque item en plaçant toujours 'Généralités' en premier.
    """
    if not leaves:
        return []

    effective_mode = resolve_item_sort_mode(sort_by_cards=sort_by_cards, sort_mode=sort_mode)
    is_ratio_mode = effective_mode in (ITEM_SORT_RATIO_UNSUSPENDED, ITEM_SORT_RATIO_TOTAL)
    pools = deck_pools or {}

    groups_map: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for entry in leaves:
        item_key = f"{entry['subject_short']}::{entry['item_label']}"
        groups_map[item_key].append(entry)

    groups: List[Dict[str, Any]] = []
    for item_key, group_entries in groups_map.items():
        if is_ratio_mode:
            for e in group_entries:
                tot_cids, unsusp_cids = pools.get(int(e["did"]), (set(), set()))
                e_pool_total = max(len(tot_cids), int(e["count"]))
                e_pool_unsusp = max(len(unsusp_cids), int(e["count"]))
                e_score = (
                    compute_weighted_due_ratio(int(e["count"]), e_pool_unsusp)
                    if effective_mode == ITEM_SORT_RATIO_UNSUSPENDED
                    else compute_weighted_due_ratio(int(e["count"]), e_pool_total)
                )
                e["_leaf_ratio"] = e_score
            group_entries.sort(
                key=lambda e: (
                    0 if _is_generalites_label(e.get("sub_label", "")) else 1,
                    -e.get("_leaf_ratio", 0.0),
                    -e["count"],
                    e.get("sub_label", "").lower(),
                )
            )
        elif effective_mode == ITEM_SORT_CARDS_DESC:
            group_entries.sort(
                key=lambda e: (
                    0 if _is_generalites_label(e.get("sub_label", "")) else 1,
                    -e["count"],
                    e.get("sub_label", "").lower(),
                )
            )
        else:
            group_entries.sort(
                key=lambda e: (
                    0 if _is_generalites_label(e.get("sub_label", "")) else 1,
                    e.get("sub_label", "").lower(),
                )
            )

        item_total_cards = sum(e["count"] for e in group_entries)

        if is_ratio_mode:
            dids_for_item = (item_all_dids or {}).get(item_key) or [int(e["did"]) for e in group_entries]
            union_total: set = set()
            union_unsusp: set = set()
            for did in dids_for_item:
                t_set, u_set = pools.get(int(did), (set(), set()))
                union_total.update(t_set)
                union_unsusp.update(u_set)
            item_pool_total = max(len(union_total), item_total_cards)
            item_pool_unsusp = max(len(union_unsusp), item_total_cards)
            ratio_total = item_total_cards / item_pool_total if item_pool_total > 0 else 0.0
            ratio_unsusp = item_total_cards / item_pool_unsusp if item_pool_unsusp > 0 else 0.0
            active_ratio = (
                ratio_unsusp
                if effective_mode == ITEM_SORT_RATIO_UNSUSPENDED
                else ratio_total
            )
            active_pool = (
                item_pool_unsusp
                if effective_mode == ITEM_SORT_RATIO_UNSUSPENDED
                else item_pool_total
            )
            sort_score = compute_weighted_due_ratio(item_total_cards, active_pool)
        else:
            item_pool_total = item_total_cards
            item_pool_unsusp = item_total_cards
            active_ratio = 0.0
            sort_score = 0.0

        groups.append({
            "item_key": item_key,
            "item_label": group_entries[0]["item_label"],
            "subject_short": group_entries[0]["subject_short"],
            "item_total_cards": item_total_cards,
            "item_due_ratio": active_ratio,
            "item_sort_score": sort_score,
            "item_pool_total": item_pool_total,
            "item_pool_unsuspended": item_pool_unsusp,
            "entries": group_entries,
        })

    if is_ratio_mode:
        groups.sort(
            key=lambda g: (
                -g["item_sort_score"],
                -g["item_due_ratio"],
                -g["item_total_cards"],
                g["item_label"].lower(),
                g["subject_short"].lower(),
            )
        )
    elif effective_mode == ITEM_SORT_CARDS_DESC:
        groups.sort(
            key=lambda g: (
                -g["item_total_cards"],
                g["item_label"].lower(),
                g["subject_short"].lower(),
            )
        )
    else:
        groups.sort(
            key=lambda g: (
                g["item_label"].lower(),
                g["subject_short"].lower(),
            )
        )

    total_items = len(groups)
    ordered: List[Dict[str, Any]] = []
    for item_idx, grp in enumerate(groups, start=1):
        sub_total = len(grp["entries"])
        for sub_idx, entry in enumerate(grp["entries"], start=1):
            enriched = dict(entry)
            enriched.pop("_leaf_ratio", None)
            enriched["item_key"] = grp["item_key"]
            enriched["item_total_cards"] = grp["item_total_cards"]
            enriched["item_due_ratio"] = grp["item_due_ratio"]
            enriched["item_sort_score"] = grp["item_sort_score"]
            enriched["item_pool_total"] = grp["item_pool_total"]
            enriched["item_pool_unsuspended"] = grp["item_pool_unsuspended"]
            enriched["item_index"] = item_idx
            enriched["item_total_count"] = total_items
            enriched["sub_index"] = sub_idx
            enriched["sub_total"] = sub_total
            ordered.append(enriched)

    return ordered


def get_subject_ordered_leaf_decks(
    col,
    subject_deck_name: str,
    sort_by_cards: bool = False,
    sort_mode: Optional[str] = None,
    compute_ratios: bool = True,
) -> List[Dict[str, Any]]:
    """
    Retourne la liste des sous-paquets filtrés non vides appartenant à une matière EDN,
    quantifiés par item (somme des sous-items) et triés selon `sort_mode` avec 'Généralités' en premier.
    """
    if col is None or not subject_deck_name:
        return []

    effective_mode = resolve_item_sort_mode(sort_by_cards=sort_by_cards, sort_mode=sort_mode)
    prefix = subject_deck_name.lower() + "::"
    counts_map = get_deck_due_counts_map(col)
    leaves: List[Dict[str, Any]] = []
    item_all_dids: Dict[str, List[int]] = defaultdict(list)

    for d in col.decks.all():
        if not d.get("dyn", False):
            continue
        name = d.get("name", "")
        if not name.lower().startswith(prefix):
            continue
        did = int(d["id"])
        short_raw = name[len(subject_deck_name) + 2:]
        parts = short_raw.split("::")
        short_label = short_raw.replace("::", " — ")
        item_label = parts[0]
        sub_label = " — ".join(parts[1:]) if len(parts) > 1 else ""
        subject_short = subject_deck_name.split("::")[-1]
        item_key = f"{subject_short}::{item_label}"
        item_all_dids[item_key].append(did)

        cnt = counts_map.get(did, 0)
        if cnt <= 0:
            continue
        leaves.append({
            "did": did,
            "name": name,
            "subject_short": subject_short,
            "short_label": short_label,
            "item_label": item_label,
            "sub_label": sub_label,
            "count": cnt,
        })

    if not leaves:
        return []

    deck_pools: Optional[Dict[int, Tuple[set, set]]] = None
    if compute_ratios and effective_mode in (ITEM_SORT_RATIO_UNSUSPENDED, ITEM_SORT_RATIO_TOTAL):
        active_item_keys = {f"{e['subject_short']}::{e['item_label']}" for e in leaves}
        relevant_dids = [
            did
            for ikey in active_item_keys
            for did in item_all_dids.get(ikey, [])
        ]
        deck_pools = get_filtered_decks_card_pools(col, relevant_dids)

    return _group_and_sort_item_leaves(
        leaves,
        sort_by_cards=sort_by_cards,
        sort_mode=effective_mode if compute_ratios or effective_mode not in (ITEM_SORT_RATIO_UNSUSPENDED, ITEM_SORT_RATIO_TOTAL) else ITEM_SORT_CARDS_DESC,
        deck_pools=deck_pools,
        item_all_dids=item_all_dids,
    )


def get_root_ordered_leaf_decks(
    col,
    root_name: str = ROOT_DECK_NAME,
    sort_by_cards: bool = False,
    ignore_subdecks: bool = True,
    sort_mode: Optional[str] = None,
    compute_ratios: bool = True,
) -> List[Dict[str, Any]]:
    """
    Retourne la liste des sous-paquets filtrés non vides sous la racine EDN.
    - Si `ignore_subdecks` est True (défaut) : enchaîne item par item toutes matières confondues.
    - Si `ignore_subdecks` est False : groupe par matière puis par item en leur sein.
    Dans les deux modes, chaque item est quantifié sur l'ensemble de ses sous-items et trié
    selon `sort_mode` en plaçant toujours 'Généralités' en premier.
    """
    if col is None or not root_name:
        return []

    effective_mode = resolve_item_sort_mode(sort_by_cards=sort_by_cards, sort_mode=sort_mode)
    prefix = root_name.lower() + "::"
    counts_map = get_deck_due_counts_map(col)
    leaves: List[Dict[str, Any]] = []
    by_subject: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    item_all_dids: Dict[str, List[int]] = defaultdict(list)

    for d in col.decks.all():
        if not d.get("dyn", False):
            continue
        name = d.get("name", "")
        if not name.lower().startswith(prefix):
            continue
        did = int(d["id"])

        rel = name[len(root_name) + 2:]
        parts = rel.split("::")
        subject_short = parts[0]
        short_raw = "::".join(parts[1:]) if len(parts) > 1 else parts[0]
        short_label = short_raw.replace("::", " — ")
        item_label = parts[1] if len(parts) > 1 else parts[0]
        sub_label = " — ".join(parts[2:]) if len(parts) > 2 else ""
        item_key = f"{subject_short}::{item_label}"
        item_all_dids[item_key].append(did)

        cnt = counts_map.get(did, 0)
        if cnt <= 0:
            continue

        entry = {
            "did": did,
            "name": name,
            "subject_short": subject_short,
            "short_label": short_label,
            "item_label": item_label,
            "sub_label": sub_label,
            "count": cnt,
        }
        leaves.append(entry)
        by_subject[subject_short].append(entry)

    if not leaves:
        return []

    deck_pools: Optional[Dict[int, Tuple[set, set]]] = None
    is_ratio_mode = compute_ratios and effective_mode in (ITEM_SORT_RATIO_UNSUSPENDED, ITEM_SORT_RATIO_TOTAL)
    effective_group_mode = (
        effective_mode
        if compute_ratios or effective_mode not in (ITEM_SORT_RATIO_UNSUSPENDED, ITEM_SORT_RATIO_TOTAL)
        else ITEM_SORT_CARDS_DESC
    )
    if is_ratio_mode:
        active_item_keys = {f"{e['subject_short']}::{e['item_label']}" for e in leaves}
        relevant_dids = [
            did
            for ikey in active_item_keys
            for did in item_all_dids.get(ikey, [])
        ]
        deck_pools = get_filtered_decks_card_pools(col, relevant_dids)

    if ignore_subdecks:
        return _group_and_sort_item_leaves(
            leaves,
            sort_by_cards=sort_by_cards,
            sort_mode=effective_group_mode,
            deck_pools=deck_pools,
            item_all_dids=item_all_dids,
        )

    subject_entries = []
    for subj, subj_leaves in by_subject.items():
        grouped_items = _group_and_sort_item_leaves(
            subj_leaves,
            sort_by_cards=sort_by_cards,
            sort_mode=effective_group_mode,
            deck_pools=deck_pools,
            item_all_dids=item_all_dids,
        )
        subject_total = sum(e["count"] for e in grouped_items)
        if is_ratio_mode:
            subj_union_total: set = set()
            subj_union_unsusp: set = set()
            subj_item_keys = {e["item_key"] for e in grouped_items}
            for ikey in subj_item_keys:
                for did in item_all_dids.get(ikey, []):
                    t_set, u_set = (deck_pools or {}).get(int(did), (set(), set()))
                    subj_union_total.update(t_set)
                    subj_union_unsusp.update(u_set)
            denom = (
                max(len(subj_union_unsusp), subject_total)
                if effective_mode == ITEM_SORT_RATIO_UNSUSPENDED
                else max(len(subj_union_total), subject_total)
            )
            subject_ratio = compute_weighted_due_ratio(subject_total, denom)
        else:
            subject_ratio = 0.0
        subject_entries.append((subj, subject_total, subject_ratio, grouped_items))

    if is_ratio_mode:
        subject_entries.sort(key=lambda t: (-t[2], -t[1], t[0].lower()))
    elif effective_mode == ITEM_SORT_CARDS_DESC:
        subject_entries.sort(key=lambda t: (-t[1], t[0].lower()))
    else:
        subject_entries.sort(key=lambda t: (t[0].lower(),))

    ordered_leaves: List[Dict[str, Any]] = []
    seen_item_keys: List[str] = []
    item_key_to_index: Dict[str, int] = {}
    for _, _, _, items in subject_entries:
        for entry in items:
            ikey = entry["item_key"]
            if ikey not in item_key_to_index:
                seen_item_keys.append(ikey)
                item_key_to_index[ikey] = len(seen_item_keys)
            ordered_leaves.append(entry)

    total_items = len(seen_item_keys)
    for entry in ordered_leaves:
        entry["item_index"] = item_key_to_index[entry["item_key"]]
        entry["item_total_count"] = total_items

    return ordered_leaves


def prepare_ordered_subject_decks(
    col,
    leaf_dids: List[int],
    order_mode: Optional[Any] = None,
) -> int:
    """
    Configure chaque sous-paquet filtré d'item sur l'ordre 'tri intelligent' (Scaffolding)
    si `order_mode` (ou le réglage sauvegardé `order`) vaut ORDER_SMART_SORT, sinon sur
    'facilité décroissante' (FSRS retrievability descending ou intervalles décroissants).
    """
    if col is None or not leaf_dids:
        return 0

    effective_order = (
        order_mode
        if order_mode is not None
        else load_filtered_decks_settings().get("order", "inherit")
    )
    if effective_order == ORDER_SMART_SORT:
        res = apply_smart_sort_to_filtered_decks(col, leaf_dids)
        return int(res.get("decks_sorted", 0))

    ease_order = resolve_filtered_order("ease_desc", col=col)
    updated = 0
    for did in leaf_dids:
        try:
            deck = col.decks.get(did, default=False)
            if not deck or not deck.get("dyn", False):
                continue
            terms = deck.get("terms", [])
            if not terms or not terms[0]:
                continue
            if len(terms[0]) >= 3 and terms[0][2] != ease_order:
                terms[0][2] = ease_order
                deck["terms"] = terms
                col.decks.save(deck)
                col.sched.rebuild_filtered_deck(did)
                updated += 1
        except Exception as e:
            log_error(f"Erreur préparation ordre facilité décroissante paquet {did}: {e}")
    return updated


def empty_all_edn_filtered_decks(root_name: str = ROOT_DECK_NAME, col=None) -> int:
    """
    Vide tous les paquets filtrés sous ROOT_DECK_NAME.
    Restaure instantanément l'ensemble des cartes dans le deck principal (odid=0).
    """
    global _EVACUATED_FILTERED_DECK_IDS
    _EVACUATED_FILTERED_DECK_IDS = None

    if col is None:
        import aqt
        if getattr(aqt, "mw", None) and getattr(aqt.mw, "col", None):
            col = aqt.mw.col
        elif mw and hasattr(mw, "col") and mw.col:
            col = mw.col
        else:
            return 0

    filtered_dids = get_edn_filtered_deck_ids(root_name, col)
    count = 0
    for did in filtered_dids:
        try:
            col.sched.empty_filtered_deck(did)
            count += 1
        except Exception as e:
            log_error(f"Erreur vidage paquet filtré {did}: {e}")

    log(f"Vidage automatique : {count} paquets filtrés EDN vidés.")
    return count


def rebuild_all_edn_filtered_decks(
    root_name: str = ROOT_DECK_NAME,
    col=None,
    progress_callback: Optional[Callable[[int, int, int], None]] = None,
    deck_ids: Optional[List[int]] = None,
    priority_order: Optional[List[str]] = None,
    order: Optional[Any] = None,
) -> Dict[str, Any]:
    """
    Reconstruit les paquets filtrés sous ROOT_DECK_NAME selon l'ordre de priorité des matières.
    Si deck_ids est fourni, reconstruit uniquement ces paquets spécifiques.
    Si `order` (ou le réglage sauvegardé) vaut ORDER_SMART_SORT, réapplique le tri Scaffolding.
    """
    if col is None:
        import aqt
        if getattr(aqt, "mw", None) and getattr(aqt.mw, "col", None):
            col = aqt.mw.col
        elif mw and hasattr(mw, "col") and mw.col:
            col = mw.col
        else:
            return {"count": 0, "total_cards": 0, "smart_sorted_cards": 0}

    if deck_ids is not None:
        filtered_dids = list(deck_ids)
    else:
        filtered_dids = get_edn_filtered_deck_ids(root_name, col)

    filtered_dids = sort_filtered_deck_ids_by_priority(
        col, filtered_dids, root_name=root_name, priority_order=priority_order
    )

    effective_order = (
        order
        if order is not None
        else load_filtered_decks_settings().get("order", "inherit")
    )
    is_smart_sort = (effective_order == ORDER_SMART_SORT)
    scaffolding_ctx = None
    if is_smart_sort and filtered_dids:
        from .unlock_item import build_scaffolding_context
        scaffolding_ctx = build_scaffolding_context(col)

    # Vider préalablement les paquets ciblés pour garantir la réattribution selon la priorité
    for did in filtered_dids:
        try:
            deck = col.decks.get(did, default=False)
            if deck and deck.get("dyn", False):
                col.sched.empty_filtered_deck(did)
        except Exception as e:
            log_error(f"Erreur vidage préalable paquet {did}: {e}")

    rebuilt_count = 0
    total_cards = 0
    smart_sorted_cards = 0
    total_decks = len(filtered_dids)
    for idx, did in enumerate(filtered_dids, 1):
        try:
            deck = col.decks.get(did, default=False)
            if not deck or not deck.get("dyn", False):
                continue
            res = col.sched.rebuild_filtered_deck(did)
            rebuilt_count += 1
            total_cards += res.count
            if is_smart_sort:
                sr = apply_smart_sort_to_filtered_deck(col, did, scaffolding_context=scaffolding_ctx)
                smart_sorted_cards += int(sr.get("sorted_count", 0))
        except Exception as e:
            log_error(f"Erreur reconstruction paquet {did}: {e}")
        if progress_callback:
            progress_callback(idx, total_decks, did)

    # Synchronisation des options de révision sur l'ensemble des conteneurs
    sync_hierarchy_deck_options(root_name, col)

    log(f"Reconstruction : {rebuilt_count} paquets reconstruits ({total_cards} cartes).")
    return {
        "count": rebuilt_count,
        "total_cards": total_cards,
        "smart_sorted_cards": smart_sorted_cards,
    }


def delete_all_edn_filtered_decks(root_name: str = ROOT_DECK_NAME, col=None) -> bool:
    """
    Supprime entièrement l'arborescence des paquets filtrés.
    Vide impérativement les paquets au préalable pour garantir qu'aucune carte n'est perdue.
    """
    global _EVACUATED_FILTERED_DECK_IDS
    _EVACUATED_FILTERED_DECK_IDS = None

    if col is None:
        import aqt
        if getattr(aqt, "mw", None) and getattr(aqt.mw, "col", None):
            col = aqt.mw.col
        elif mw and hasattr(mw, "col") and mw.col:
            col = mw.col
        else:
            return False

    try:
        # 1. Vider d'abord tous les paquets filtrés pour réintégrer les cartes
        empty_all_edn_filtered_decks(root_name, col)

        # 2. Trouver et supprimer le paquet racine
        root_id = col.decks.id_for_name(root_name)
        if root_id:
            col.decks.remove([root_id])
            log(f"Suppression réussie de l'arborescence '{root_name}'.")
            return True
        return False
    except Exception as e:
        log_error(f"Erreur suppression arborescence '{root_name}': {e}")
        return False


# ── Persistance des Réglages Utilisateur ──

CONFIG_KEY = "filtered_decks_settings"

DEFAULT_FILTERED_DECKS_SETTINGS: Dict[str, Any] = {
    "threshold": 40,
    "scope": "volet_matiere",
    "card_filter": "due_only",
    "rank_filter": "all",
    "order": "inherit",
    "previous_non_smart_order": "inherit",
    "resched": True,
    "filter_only_selected": False,
    "item_sort_mode": ITEM_SORT_NUMBER,
    "sort_items_by_cards": False,
    "ordered_notify_item_change": True,
    "ordered_ignore_subdecks": True,
    "ordered_mindmap_mode": ORDERED_MINDMAP_OFF,
    "quick_actions_show_browse": True,
    "quick_actions_show_unsuspend_a": True,
    "quick_actions_show_unsuspend_all": True,
    "quick_actions_show_smart_sort": True,
    "quick_actions_show_scaffold_learn_now": True,
    "quick_actions_show_ordered_start": True,
    "quick_actions_show_sort_toggle": True,
    "quick_actions_show_ordered_options": True,
    "selected_specs": [],
    "selected_items": {},
    "fully_checked_specs": [],
    "specialty_priority_order": []
}


def load_filtered_decks_settings() -> Dict[str, Any]:
    """
    Charge les derniers réglages utilisateur pour les paquets filtrés.
    Consulte en priorité la configuration partagée EDN, avec secours local.
    """
    settings = dict(DEFAULT_FILTERED_DECKS_SETTINGS)
    try:
        from .shared_menu import get_config
        cfg = get_config()
        if cfg and isinstance(cfg, dict) and CONFIG_KEY in cfg:
            stored = cfg[CONFIG_KEY]
            if isinstance(stored, dict):
                settings.update(stored)
                return settings
    except Exception as e:
        log_error(f"Erreur chargement réglages paquets filtrés (shared_menu): {e}")

    try:
        cur_dir = os.path.dirname(os.path.abspath(__file__))
        user_files_dir = os.path.join(cur_dir, "user_files")
        fallback_file = os.path.join(user_files_dir, "filtered_decks_settings.json")
        if os.path.exists(fallback_file):
            with open(fallback_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    settings.update(data)
    except Exception as e:
        log_error(f"Erreur chargement réglages paquets filtrés (fallback): {e}")

    return settings


def save_filtered_decks_settings(settings: Dict[str, Any]) -> bool:
    """
    Enregistre les derniers réglages utilisateur pour les paquets filtrés.
    Sauvegarde dans la configuration partagée EDN et en miroir dans user_files.
    """
    saved = False
    try:
        from .shared_menu import get_config, save_config
        cfg = get_config()
        if isinstance(cfg, dict):
            cfg[CONFIG_KEY] = dict(settings)
            save_config(cfg)
            saved = True
    except Exception as e:
        log_error(f"Erreur sauvegarde réglages paquets filtrés (shared_menu): {e}")

    try:
        cur_dir = os.path.dirname(os.path.abspath(__file__))
        user_files_dir = os.path.join(cur_dir, "user_files")
        os.makedirs(user_files_dir, exist_ok=True)
        fallback_file = os.path.join(user_files_dir, "filtered_decks_settings.json")
        with open(fallback_file, "w", encoding="utf-8") as f:
            json.dump(settings, f, indent=2, ensure_ascii=False)
        saved = True
    except Exception as e:
        log_error(f"Erreur sauvegarde réglages paquets filtrés (fallback): {e}")

    return saved


# ── Hooks de Synchronisation Sécurisée ──

_EVACUATED_FILTERED_DECK_IDS: Optional[List[int]] = None


def on_sync_will_start(col=None):
    """
    Garde-fou AnkiCollab/AnkiWeb : vider temporairement les paquets filtrés
    qui contiennent des cartes actives avant la synchronisation.
    Si les sous-paquets sont déjà vides (ex. vidés par l'utilisateur), rien n'est évacué.
    """
    global _EVACUATED_FILTERED_DECK_IDS
    _EVACUATED_FILTERED_DECK_IDS = None
    try:
        settings = load_filtered_decks_settings()
        if not settings.get("auto_sync", False):
            log("Protection AnkiCollab désactivée : vidage avant synchronisation ignoré.")
            return

        import aqt
        target_col = col or (aqt.mw.col if getattr(aqt, "mw", None) and getattr(aqt.mw, "col", None) else None)
        if target_col is None and mw and hasattr(mw, "col") and mw.col:
            target_col = mw.col
        if target_col:
            active_dids = get_active_edn_filtered_deck_ids(col=target_col)
            _EVACUATED_FILTERED_DECK_IDS = active_dids
            if active_dids:
                log(f"Synchronisation : {len(active_dids)} paquet(s) filtré(s) avec cartes actives détecté(s), vidage préventif...")
                for did in active_dids:
                    try:
                        target_col.sched.empty_filtered_deck(did)
                    except Exception as e:
                        log_error(f"Erreur vidage préventif paquet filtré {did}: {e}")
            else:
                log("Synchronisation : aucun paquet filtré actif (tous déjà vides). Aucun vidage ni reconstruction nécessaire.")
    except Exception as e:
        log_error(f"Erreur hook on_sync_will_start: {e}")


def on_sync_did_finish(col=None):
    """
    Restauration automatique : reconstruire UNIQUEMENT les paquets filtrés
    qui contenaient des cartes et avaient été évacués lors du début de la synchro.
    Si l'utilisateur avait vidé ses sous-paquets, aucun n'est reconstruit.
    """
    global _EVACUATED_FILTERED_DECK_IDS
    try:
        evacuated = _EVACUATED_FILTERED_DECK_IDS
        _EVACUATED_FILTERED_DECK_IDS = None

        if not evacuated:
            log("Fin de synchronisation : aucun paquet filtré à restaurer (arborescence vide ou vidée par l'utilisateur).")
            return

        settings = load_filtered_decks_settings()
        if not settings.get("auto_sync", False):
            return

        import aqt
        target_col = col or (aqt.mw.col if getattr(aqt, "mw", None) and getattr(aqt.mw, "col", None) else None)
        if target_col is None and mw and hasattr(mw, "col") and mw.col:
            target_col = mw.col
        if target_col:
            res = rebuild_all_edn_filtered_decks(col=target_col, deck_ids=evacuated)
            count = res.get("count", 0)
            if count > 0 and getattr(mw, "app", None):
                tooltip(f"Paquets filtrés EDN restaurés après synchronisation ({count} paquet(s)).", period=2000)
    except Exception as e:
        log_error(f"Erreur hook on_sync_did_finish: {e}")


def _install_ankicollab_pull_guard():
    """Garde-fou : vider les paquets filtrés actifs avant un pull AnkiCollab direct et reconstruire après."""
    try:
        import sys
        for mod_name in ("1957538407.import_manager", "AnkiCollab.import_manager"):
            im = sys.modules.get(mod_name)
            if im and hasattr(im, "handle_pull") and not hasattr(im, "_edn_orig_handle_pull"):
                orig = im.handle_pull
                im._edn_orig_handle_pull = orig
                def wrapped_pull(*args, **kwargs):
                    active_dids = []
                    import aqt
                    target_col = getattr(aqt.mw, "col", None) if getattr(aqt, "mw", None) else getattr(mw, "col", None)
                    try:
                        if target_col:
                            active_dids = get_active_edn_filtered_deck_ids(col=target_col)
                            if active_dids:
                                for did in active_dids:
                                    try:
                                        target_col.sched.empty_filtered_deck(did)
                                    except Exception as e:
                                        log_error(f"Erreur vidage avant pull AnkiCollab ({did}): {e}")
                    except Exception as e:
                        log_error(f"Erreur vérification/vidage avant pull AnkiCollab: {e}")

                    try:
                        return orig(*args, **kwargs)
                    finally:
                        try:
                            if active_dids and target_col:
                                rebuild_all_edn_filtered_decks(col=target_col, deck_ids=active_dids)
                        except Exception as e:
                            log_error(f"Erreur reconstruction après pull AnkiCollab: {e}")
                im.handle_pull = wrapped_pull
                log("Garde-fou AnkiCollab installé sur import_manager.handle_pull.")
                break
    except Exception as e:
        log_error(f"Erreur installation pull guard AnkiCollab: {e}")


def setup_browser_filtered_deck_hooks():
    """
    Installe l'intercepteur à l'ouverture du navigateur :
    Lorsqu'on ouvre le navigateur depuis un paquet filtré, inclut automatiquement
    les cartes suspendues correspondantes à ce paquet/item/filtre.
    """
    def on_browser_will_show(browser):
        try:
            col = getattr(browser, "col", None)
            if not col:
                return
            curr_did = col.decks.selected()
            deck = col.decks.get(curr_did)
            if not deck or not deck.get("dyn", False):
                return

            deck_name = deck.get("name", "")
            terms = deck.get("terms", [])
            if not terms or not terms[0] or not terms[0][0]:
                return

            terms_query = terms[0][0]
            # Nettoyer les clauses temporelles/d'échéance (is:due, is:new)
            base_query = re.sub(r'\(is:due\s+or\s+is:new\)|is:due|is:new', '', terms_query).strip()
            base_query = " ".join(base_query.split())
            if not base_query:
                return

            extended_query = f'deck:"{deck_name}" or ({base_query} is:suspended)'

            orig_default_search = browser._default_search
            def custom_default_search(card=None):
                browser.search_for(extended_query, extended_query)
                if card:
                    try:
                        browser.table.select_single_card(card.id)
                    except Exception:
                        pass
            browser._default_search = custom_default_search
        except Exception as e:
            log_error(f"Erreur hook ouverture navigateur sur paquet filtré: {e}")

    try:
        gui_hooks.browser_will_show.append(on_browser_will_show)
        log("Hook d'inclusion des cartes suspendues au navigateur installé.")
    except Exception as e:
        log_error(f"Erreur installation hook navigateur: {e}")


_HOOKS_INSTALLED = False

def init_filtered_decks():
    """Initialise le module et installe le garde-fou AnkiCollab et les hooks du navigateur."""
    global _HOOKS_INSTALLED
    if _HOOKS_INSTALLED:
        return
    
    # Garde-fou AnkiCollab direct sur handle_pull (sans impacter la synchronisation normale AnkiWeb/mobile)
    _install_ankicollab_pull_guard()
    try:
        gui_hooks.main_window_did_init.append(_install_ankicollab_pull_guard)
    except Exception:
        pass
    setup_browser_filtered_deck_hooks()
    try:
        from .filtered_deck_actions import init_filtered_deck_actions
        init_filtered_deck_actions()
    except Exception as e:
        log_error(f"Erreur initialisation actions paquets filtrés: {e}")
    _HOOKS_INSTALLED = True
    log("Module Paquets Filtrés EDN initialisé (garde-fou AnkiCollab, navigateur et actions rapides actifs).")
