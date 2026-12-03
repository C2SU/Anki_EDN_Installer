"""
Module de génération automatisée et hiérarchique de paquets filtrés pour Anki EDN.
Garantit l'étanchéité totale vis-à-vis d'AnkiCollab et la gestion rigoureuse des cartes multi-taggées.
"""

import os
import re
import json
import unicodedata
from collections import defaultdict, Counter
from typing import Dict, List, Optional, Tuple, Any, Callable

from aqt import mw, gui_hooks
from aqt.utils import showInfo, showWarning, tooltip

from .logger import log, log_error

ROOT_DECK_NAME = "EDN - Paquets Filtrés"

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
    """Normalise un tag pour comparaison insensible à la casse et aux accents."""
    t = tag.lower().strip()
    t = t.replace("é", "e").replace("è", "e").replace("ê", "e").replace("ë", "e")
    t = t.replace("à", "a").replace("â", "a").replace("î", "i").replace("ï", "i")
    t = t.replace("ô", "o").replace("ù", "u").replace("û", "u").replace("ç", "c")
    return t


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

    base_item_notes = defaultdict(set)
    base_item_spec_notes = defaultdict(lambda: defaultdict(set))
    base_item_all_subtags = defaultdict(set)
    base_item_sub_spec_notes = defaultdict(lambda: defaultdict(lambda: defaultdict(set)))
    base_item_baseonly_spec_notes = defaultdict(lambda: defaultdict(set))

    # Structures de données pour ECOS / SDD
    base_sdd_notes = defaultdict(set)
    base_sdd_all_subtags = defaultdict(set)
    base_sdd_sub_notes = defaultdict(lambda: defaultdict(set))
    base_sdd_baseonly_notes = defaultdict(set)
    ecos_all_notes = set()

    for nid, tags_str in rows:
        if not tags_str:
            continue
        tags = [t for t in tags_str.strip().split() if t]

        # Spécialités candidates sur la note
        spec_tags = set(clean_specialty_name(t) for t in tags if is_specialty_tag(t))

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
                    base_item_all_subtags[b_tag].add(sub)

            b_sdd, sdd_sub = parse_sdd_tag(t)
            if b_sdd:
                note_sdd_items.add(b_sdd)
                if sdd_sub:
                    note_sdd_subtags[b_sdd].add(sdd_sub)
                    base_sdd_all_subtags[b_sdd].add(sdd_sub)

        for b_tag in note_base_items:
            base_item_notes[b_tag].add(nid)
            for sp in spec_tags:
                base_item_spec_notes[b_tag][sp].add(nid)
                if note_item_subtags[b_tag]:
                    for s in note_item_subtags[b_tag]:
                        base_item_sub_spec_notes[b_tag][sp][s].add(nid)
                else:
                    base_item_baseonly_spec_notes[b_tag][sp].add(nid)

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
        specialties_data[sp] = {"item_count": 0, "total_cards": 0, "items": []}

    for b_tag, sp_dict in base_item_spec_notes.items():
        total_notes_in_item = len(base_item_notes[b_tag])
        item_num, base_label = clean_item_base_label(b_tag)
        all_subs = base_item_all_subtags.get(b_tag, set())

        for sp, spec_notes in sp_dict.items():
            count = len(spec_notes)
            pct = (count / total_notes_in_item) * 100.0 if total_notes_in_item > 0 else 0.0
            if pct >= threshold_pct:
                if sp not in specialties_data:
                    specialties_data[sp] = {"item_count": 0, "total_cards": 0, "items": []}

                subtags_list = []
                if all_subs:
                    # Cartes de l'item sans sous-tag (Généralités)
                    base_only = base_item_baseonly_spec_notes[b_tag].get(sp, set())
                    if base_only:
                        base_query = f'"tag:{b_tag}*" -"tag:{b_tag}::*"'
                        subtags_list.append({
                            "name": "Généralités",
                            "subtag": None,
                            "tag_query": base_query,
                            "spec_cards": len(base_only),
                            "is_base_only": True
                        })

                    # Cartes pour chaque sous-tag
                    for s in sorted(all_subs):
                        s_notes = base_item_sub_spec_notes[b_tag][sp].get(s, set())
                        if s_notes:
                            s_label = clean_subtag_label(s)
                            has_children = any(other.startswith(s + "::") for other in all_subs if other != s)
                            if has_children:
                                sub_query = f'"tag:{b_tag}::{s}*" -"tag:{b_tag}::{s}::*"'
                            else:
                                sub_query = f'"tag:{b_tag}::{s}*"'
                            subtags_list.append({
                                "name": s_label,
                                "subtag": s,
                                "tag_query": sub_query,
                                "spec_cards": len(s_notes),
                                "is_base_only": False
                            })

                has_subtags = bool(subtags_list)

                specialties_data[sp]["items"].append({
                    "tag": b_tag,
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
            final_specialties[sp] = data

    return {
        "specialties": final_specialties,
        "total_items": len(base_item_notes) + len(base_sdd_notes),
        "total_notes": len(rows)
    }


def build_filtered_query(
    edn_deck: str,
    item_tag: str,
    specialty: Optional[str] = None,
    scope: str = "volet_matiere",
    card_filter: str = "due_only",
    rank_filter: str = "all",
    tag_query: Optional[str] = None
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
    else:
        parts.append(f'"tag:{item_tag}*"')

    # Volet matière de l'item vs Item complet (ECOS ne filtre pas par spécialité)
    if scope == "volet_matiere" and specialty and specialty != "ECOS":
        spec_norm = specialty.replace(" ", "-")
        parts.append(f'tag:{spec_norm}*')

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
    resolved_order = resolve_filtered_order(order_opt, col=col, edn_conf=edn_conf)

    created_decks = 0
    rebuilt_cards = 0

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
                has_sub = it.get("has_subtags", False)
                sub_list = it.get("subtags", [])
                if selected_items and sp in selected_items:
                    allowed = set(selected_items[sp])
                    if not has_sub:
                        if b_tag in allowed or it["label"] in allowed:
                            total_items_to_process += 1
                    else:
                        for s in sub_list:
                            if b_tag in allowed or it["label"] in allowed or s["name"] in allowed or f"{b_tag}::{s['name']}" in allowed:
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
                    has_sub = it.get("has_subtags", False)
                    if not has_sub:
                        if b_tag in allowed_entries or it["label"] in allowed_entries:
                            filtered_items.append(it)
                    else:
                        checked_subs = [
                            s for s in it.get("subtags", [])
                            if b_tag in allowed_entries or it["label"] in allowed_entries or s["name"] in allowed_entries or f"{b_tag}::{s['name']}" in allowed_entries
                        ]
                        if checked_subs or b_tag in allowed_entries or it["label"] in allowed_entries:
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
                        rank_filter=rank_filter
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
                            tag_query=sub["tag_query"]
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
            "order_used": resolved_order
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


def _group_and_sort_item_leaves(
    leaves: List[Dict[str, Any]],
    sort_by_cards: bool = False,
) -> List[Dict[str, Any]]:
    """
    Regroupe les paquets filtrés feuilles par item parent (quantifié sur la somme de ses cartes),
    trie les items par total de cartes décroissant ou par numéro/nom,
    et trie les sous-items au sein de chaque item en plaçant toujours 'Généralités' en premier.
    """
    if not leaves:
        return []

    groups_map: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for entry in leaves:
        item_key = f"{entry['subject_short']}::{entry['item_label']}"
        groups_map[item_key].append(entry)

    groups: List[Dict[str, Any]] = []
    for item_key, group_entries in groups_map.items():
        if sort_by_cards:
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
        groups.append({
            "item_key": item_key,
            "item_label": group_entries[0]["item_label"],
            "subject_short": group_entries[0]["subject_short"],
            "item_total_cards": item_total_cards,
            "entries": group_entries,
        })

    if sort_by_cards:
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
            enriched["item_key"] = grp["item_key"]
            enriched["item_total_cards"] = grp["item_total_cards"]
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
) -> List[Dict[str, Any]]:
    """
    Retourne la liste des sous-paquets filtrés non vides appartenant à une matière EDN,
    quantifiés par item (somme des sous-items) et triés avec 'Généralités' en premier au sein de chaque item.
    """
    if col is None or not subject_deck_name:
        return []

    prefix = subject_deck_name.lower() + "::"
    counts_map = get_deck_due_counts_map(col)
    leaves: List[Dict[str, Any]] = []

    for d in col.decks.all():
        if not d.get("dyn", False):
            continue
        name = d.get("name", "")
        if not name.lower().startswith(prefix):
            continue
        did = int(d["id"])
        cnt = counts_map.get(did, 0)
        if cnt <= 0:
            continue
        short_raw = name[len(subject_deck_name) + 2:]
        parts = short_raw.split("::")
        short_label = short_raw.replace("::", " — ")
        item_label = parts[0]
        sub_label = " — ".join(parts[1:]) if len(parts) > 1 else ""
        subject_short = subject_deck_name.split("::")[-1]
        leaves.append({
            "did": did,
            "name": name,
            "subject_short": subject_short,
            "short_label": short_label,
            "item_label": item_label,
            "sub_label": sub_label,
            "count": cnt,
        })

    return _group_and_sort_item_leaves(leaves, sort_by_cards=sort_by_cards)


def get_root_ordered_leaf_decks(
    col,
    root_name: str = ROOT_DECK_NAME,
    sort_by_cards: bool = False,
    ignore_subdecks: bool = True,
) -> List[Dict[str, Any]]:
    """
    Retourne la liste des sous-paquets filtrés non vides sous la racine EDN.
    - Si `ignore_subdecks` est True (défaut) : enchaîne item par item toutes matières confondues.
    - Si `ignore_subdecks` est False : groupe par matière puis par item en leur sein.
    Dans les deux modes, chaque item est quantifié sur l'ensemble de ses sous-items et trié
    en plaçant toujours 'Généralités' en premier.
    """
    if col is None or not root_name:
        return []

    prefix = root_name.lower() + "::"
    counts_map = get_deck_due_counts_map(col)
    leaves: List[Dict[str, Any]] = []
    by_subject: Dict[str, List[Dict[str, Any]]] = defaultdict(list)

    for d in col.decks.all():
        if not d.get("dyn", False):
            continue
        name = d.get("name", "")
        if not name.lower().startswith(prefix):
            continue
        did = int(d["id"])
        cnt = counts_map.get(did, 0)
        if cnt <= 0:
            continue

        rel = name[len(root_name) + 2:]
        parts = rel.split("::")
        subject_short = parts[0]
        short_raw = "::".join(parts[1:]) if len(parts) > 1 else parts[0]
        short_label = short_raw.replace("::", " — ")
        item_label = parts[1] if len(parts) > 1 else parts[0]
        sub_label = " — ".join(parts[2:]) if len(parts) > 2 else ""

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

    if ignore_subdecks:
        return _group_and_sort_item_leaves(leaves, sort_by_cards=sort_by_cards)

    subject_entries = []
    for subj, subj_leaves in by_subject.items():
        grouped_items = _group_and_sort_item_leaves(subj_leaves, sort_by_cards=sort_by_cards)
        subject_total = sum(e["count"] for e in grouped_items)
        subject_entries.append((subj, subject_total, grouped_items))

    if sort_by_cards:
        subject_entries.sort(key=lambda t: (-t[1], t[0].lower()))
    else:
        subject_entries.sort(key=lambda t: (t[0].lower(),))

    ordered_leaves: List[Dict[str, Any]] = []
    seen_item_keys: List[str] = []
    item_key_to_index: Dict[str, int] = {}
    for _, _, items in subject_entries:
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


def prepare_ordered_subject_decks(col, leaf_dids: List[int]) -> int:
    """
    Configure chaque sous-paquet filtré d'item sur l'ordre 'facilité décroissante'
    (FSRS retrievability descending ou intervalles décroissants) et le reconstruit si besoin.
    """
    if col is None or not leaf_dids:
        return 0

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
    priority_order: Optional[List[str]] = None
) -> Dict[str, Any]:
    """
    Reconstruit les paquets filtrés sous ROOT_DECK_NAME selon l'ordre de priorité des matières.
    Si deck_ids est fourni, reconstruit uniquement ces paquets spécifiques.
    """
    if col is None:
        import aqt
        if getattr(aqt, "mw", None) and getattr(aqt.mw, "col", None):
            col = aqt.mw.col
        elif mw and hasattr(mw, "col") and mw.col:
            col = mw.col
        else:
            return {"count": 0, "total_cards": 0}

    if deck_ids is not None:
        filtered_dids = list(deck_ids)
    else:
        filtered_dids = get_edn_filtered_deck_ids(root_name, col)

    filtered_dids = sort_filtered_deck_ids_by_priority(
        col, filtered_dids, root_name=root_name, priority_order=priority_order
    )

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
    total_decks = len(filtered_dids)
    for idx, did in enumerate(filtered_dids, 1):
        try:
            deck = col.decks.get(did, default=False)
            if not deck or not deck.get("dyn", False):
                continue
            res = col.sched.rebuild_filtered_deck(did)
            rebuilt_count += 1
            total_cards += res.count
        except Exception as e:
            log_error(f"Erreur reconstruction paquet {did}: {e}")
        if progress_callback:
            progress_callback(idx, total_decks, did)

    # Synchronisation des options de révision sur l'ensemble des conteneurs
    sync_hierarchy_deck_options(root_name, col)

    log(f"Reconstruction : {rebuilt_count} paquets reconstruits ({total_cards} cartes).")
    return {"count": rebuilt_count, "total_cards": total_cards}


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
    "resched": True,
    "filter_only_selected": False,
    "sort_items_by_cards": False,
    "ordered_notify_item_change": True,
    "ordered_ignore_subdecks": True,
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
