# -*- coding: utf-8 -*-
"""
Anki EDN Editor Symbols Picker
1-click symbol palette in the Anki editor toolbar for beginners,
designed to teach and popularize the 'Symbols As You Type' (2040501954)
keyboard shortcuts from raccourcis.csv.
"""
from __future__ import annotations

import json
import sys
import unicodedata
from dataclasses import dataclass, field
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from aqt import gui_hooks, mw
from aqt.qt import *
from aqt.utils import tooltip

try:
    from .logger import log
    from .shared_menu import get_config, save_config
    from .symbols_importer import (
        SYMBOLS_ADDON_ID,
        import_edn_symbols,
        is_symbols_addon_installed,
        load_edn_symbols_from_csv,
    )
except (ImportError, ValueError):
    try:
        from Anki_EDN_Installer.logger import log
        from Anki_EDN_Installer.shared_menu import get_config, save_config
        from Anki_EDN_Installer.symbols_importer import (
            SYMBOLS_ADDON_ID,
            import_edn_symbols,
            is_symbols_addon_installed,
            load_edn_symbols_from_csv,
        )
    except (ImportError, ValueError):
        from logger import log
        from shared_menu import get_config, save_config
        from symbols_importer import (
            SYMBOLS_ADDON_ID,
            import_edn_symbols,
            is_symbols_addon_installed,
            load_edn_symbols_from_csv,
        )


CONFIG_KEY_SHOW_BUTTON = "show_editor_symbols_button"
CONFIG_KEY_RECENT_SYMBOLS = "editor_recent_symbols"
MAX_RECENT_SYMBOLS = 6

CATEGORY_ORDER: List[Tuple[str, str]] = [
    ("essentiels", "Essentiels"),
    ("logique", "Logique"),
    ("fleches", "Flèches"),
    ("clinique", "Clinique"),
    ("maths", "Maths"),
    ("tous", "Tous"),
]


@dataclass
class SymbolEntry:
    """Represents a medical/typography symbol and its typing shortcuts."""

    symbol: str
    meaning: str
    primary_shortcut: str
    aliases: List[str] = field(default_factory=list)
    categories: Tuple[str, ...] = ("tous",)
    keywords: str = ""
    is_essential: bool = False


# Curated core EDN symbols aligned with card_styles.SYMBOL_TOOLTIPS_MAP and raccourcis.csv
ESSENTIAL_EDN_SYMBOLS: List[SymbolEntry] = [
    # --- Logique & Fréquence EDN ---
    SymbolEntry(
        symbol="☐",
        meaning="Toujours / Il faut",
        primary_shortcut=":toujours:",
        aliases=[":box:", ":always:", ":carre:", ":carré:"],
        categories=("essentiels", "logique"),
        keywords="toujours il faut obligatoire systematique carre box always",
        is_essential=True,
    ),
    SymbolEntry(
        symbol="◊",
        meaning="Parfois / Possible",
        primary_shortcut=":parfois:",
        aliases=[],
        categories=("essentiels", "logique"),
        keywords="parfois possible losange optionnel",
        is_essential=True,
    ),
    SymbolEntry(
        symbol="∀",
        meaning="Pour tout / Tous",
        primary_shortcut=":tous:",
        aliases=[":forall:", ":A:", ":evry:"],
        categories=("essentiels", "logique"),
        keywords="pour tout tous chaque universel forall",
        is_essential=True,
    ),
    SymbolEntry(
        symbol="∃",
        meaning="Il existe",
        primary_shortcut=":exists:",
        aliases=[],
        categories=("essentiels", "logique"),
        keywords="il existe au moins un exists",
        is_essential=True,
    ),
    SymbolEntry(
        symbol="¬",
        meaning="Non / Sinon",
        primary_shortcut=":sinon:",
        aliases=[":neg:", ":else:", ":ou:"],
        categories=("essentiels", "logique"),
        keywords="non sinon contraire negation neg",
        is_essential=True,
    ),
    SymbolEntry(
        symbol="Ø",
        meaning="Aucun / Absence / Jamais",
        primary_shortcut=":pas:",
        aliases=[":jamais:", ":emptyset:"],
        categories=("essentiels", "logique"),
        keywords="aucun pas absence jamais vide zero barre emptyset",
        is_essential=True,
    ),
    SymbolEntry(
        symbol="∨",
        meaning="Et / ou",
        primary_shortcut=":V:",
        aliases=[":vee:"],
        categories=("essentiels", "logique"),
        keywords="et ou disjonction vee",
        is_essential=True,
    ),
    SymbolEntry(
        symbol="α",
        meaning="Proportionnel / Dépend",
        primary_shortcut=":a:",
        aliases=[":alpha:", ":_a:", ":__a:"],
        categories=("essentiels", "logique"),
        keywords="proportionnel depend fonction alpha",
        is_essential=True,
    ),
    SymbolEntry(
        symbol="⚠",
        meaning="Attention / Piège",
        primary_shortcut="/!\\",
        aliases=[":/!\\:"],
        categories=("essentiels", "logique"),
        keywords="attention piege danger alerte warning",
        is_essential=True,
    ),
    # --- Flèches & Évolution ---
    SymbolEntry(
        symbol="→",
        meaning="Entraîne / Donne",
        primary_shortcut="->",
        aliases=["-->", ":E:"],
        categories=("essentiels", "fleches"),
        keywords="entraine donne vers consequence fleche droite",
        is_essential=True,
    ),
    SymbolEntry(
        symbol="←",
        meaning="Causé par",
        primary_shortcut="<--",
        aliases=[":<--:", ":W:"],
        categories=("essentiels", "fleches"),
        keywords="cause par secondaire etiologie fleche gauche",
        is_essential=True,
    ),
    SymbolEntry(
        symbol="⇒",
        meaning="Implique",
        primary_shortcut="==>",
        aliases=[":E2:"],
        categories=("essentiels", "fleches"),
        keywords="implique entraine double fleche",
        is_essential=True,
    ),
    SymbolEntry(
        symbol="↔",
        meaning="Pendant / Durant",
        primary_shortcut="<->",
        aliases=[":durant:", ":pendant:", "<-->", ":<->:"],
        categories=("essentiels", "fleches"),
        keywords="pendant durant reciproque bidirectionnel",
        is_essential=True,
    ),
    SymbolEntry(
        symbol="↑",
        meaning="Augmentation / Élevé",
        primary_shortcut=":N:",
        aliases=[":uparrow:"],
        categories=("essentiels", "fleches"),
        keywords="augmentation eleve haut hausse up",
        is_essential=True,
    ),
    SymbolEntry(
        symbol="↓",
        meaning="Diminution / Bas",
        primary_shortcut=":S:",
        aliases=[":downarrow:"],
        categories=("essentiels", "fleches"),
        keywords="diminution bas baisse down",
        is_essential=True,
    ),
    SymbolEntry(
        symbol="↗",
        meaning="Hausse / Aggravation",
        primary_shortcut="//>",
        aliases=[":/>:", "://>:", ":nearrow:"],
        categories=("essentiels", "fleches"),
        keywords="hausse augmentation aggravation nearrow",
        is_essential=True,
    ),
    SymbolEntry(
        symbol="↘",
        meaning="Baisse / Amélioration",
        primary_shortcut="__>",
        aliases=[":_>:", ":__>:", ":searrow:"],
        categories=("essentiels", "fleches"),
        keywords="baisse diminution amelioration searrow",
        is_essential=True,
    ),
    # --- Chronologie & Clinique ---
    SymbolEntry(
        symbol="≫",
        meaning="Début",
        primary_shortcut=":debut:",
        aliases=[":début:", ":start:", ":>>:"],
        categories=("essentiels", "clinique"),
        keywords="debut commencement initial start",
        is_essential=True,
    ),
    SymbolEntry(
        symbol="›",
        meaning="Puis / Ensuite",
        primary_shortcut=":v:",
        aliases=[":next:", ":>:", ":w:"],
        categories=("essentiels", "clinique"),
        keywords="puis ensuite intention suivant etape",
        is_essential=True,
    ),
    SymbolEntry(
        symbol="↕",
        meaning="Arrêt",
        primary_shortcut=":stop:",
        aliases=[":updownarrow:"],
        categories=("essentiels", "clinique"),
        keywords="arret stop fin interruption",
        is_essential=True,
    ),
    SymbolEntry(
        symbol="♂",
        meaning="Homme",
        primary_shortcut=":hom:",
        aliases=[":homme:", ":male:"],
        categories=("essentiels", "clinique"),
        keywords="homme masculin garcon male",
        is_essential=True,
    ),
    SymbolEntry(
        symbol="♀",
        meaning="Femme",
        primary_shortcut=":fem:",
        aliases=[":femme:", ":female:"],
        categories=("essentiels", "clinique"),
        keywords="femme feminin fille female",
        is_essential=True,
    ),
    SymbolEntry(
        symbol="ψ",
        meaning="Psychiatrique",
        primary_shortcut=":psy:",
        aliases=[":psi:"],
        categories=("essentiels", "clinique"),
        keywords="psychiatrique psychiatrie psy psi",
        is_essential=True,
    ),
    SymbolEntry(
        symbol="χ",
        meaning="Chirurgie / chirurgical",
        primary_shortcut=":chir:",
        aliases=[":chi:"],
        categories=("essentiels", "clinique"),
        keywords="chirurgie chirurgical operation bloc chir chi",
        is_essential=True,
    ),
    # --- Maths & Unités ---
    SymbolEntry(
        symbol="±",
        meaning="Plus ou moins",
        primary_shortcut=":+-:",
        aliases=[":+/-:", ":pm:"],
        categories=("essentiels", "maths"),
        keywords="plus ou moins environ variable pm",
        is_essential=True,
    ),
    SymbolEntry(
        symbol="≠",
        meaning="Différent de",
        primary_shortcut="=/=",
        aliases=[":=/=:", ":/=:", ":neq:"],
        categories=("essentiels", "maths"),
        keywords="different pas egal neq",
        is_essential=True,
    ),
    SymbolEntry(
        symbol="≈",
        meaning="Environ / Analogue",
        primary_shortcut=":approx:",
        aliases=[],
        categories=("essentiels", "maths"),
        keywords="environ approximatif analogue approx",
        is_essential=True,
    ),
    SymbolEntry(
        symbol="≤",
        meaning="Inférieur ou égal",
        primary_shortcut=":<=:",
        aliases=[":leq:", ":=<:"],
        categories=("essentiels", "maths"),
        keywords="inferieur egal seuil maximum leq",
        is_essential=True,
    ),
    SymbolEntry(
        symbol="≥",
        meaning="Supérieur ou égal",
        primary_shortcut=":>=:",
        aliases=[":geq:", ":=>:"],
        categories=("essentiels", "maths"),
        keywords="superieur egal seuil minimum geq",
        is_essential=True,
    ),
    SymbolEntry(
        symbol="≡",
        meaning="Équivalent / Synonyme",
        primary_shortcut=":equiv:",
        aliases=[],
        categories=("essentiels", "maths"),
        keywords="equivalent synonyme identique equiv",
        is_essential=True,
    ),
    SymbolEntry(
        symbol="°",
        meaning="Degré",
        primary_shortcut=":deg:",
        aliases=[],
        categories=("essentiels", "maths"),
        keywords="degre temperature fievre angle deg",
        is_essential=True,
    ),
    SymbolEntry(
        symbol="‰",
        meaning="Pour mille",
        primary_shortcut=":%:",
        aliases=[":permil:"],
        categories=("essentiels", "maths"),
        keywords="pour mille permil proportion",
        is_essential=True,
    ),
    SymbolEntry(
        symbol="×",
        meaning="Multiplié / Fois",
        primary_shortcut=":times:",
        aliases=[],
        categories=("essentiels", "maths"),
        keywords="multiplie fois facteur times",
        is_essential=True,
    ),
    SymbolEntry(
        symbol="μ",
        meaning="Micro (μg, μmol)",
        primary_shortcut=":mu:",
        aliases=[],
        categories=("essentiels", "maths"),
        keywords="microgramme micromole unite mu",
        is_essential=True,
    ),
    SymbolEntry(
        symbol="Δ",
        meaning="Delta / Variation",
        primary_shortcut=":Delta:",
        aliases=[],
        categories=("essentiels", "maths"),
        keywords="delta variation ecart difference",
        is_essential=True,
    ),
]


def _normalize_text(text: str) -> str:
    """Lowercase and strip accents for forgiving French search."""
    if not text:
        return ""
    decomposed = unicodedata.normalize("NFD", text.lower())
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def _guess_extra_categories(symbol: str, shortcut: str) -> Tuple[str, ...]:
    """Assign sensible category tags to non-essential symbols from CSV/DB."""
    s_lower = shortcut.lower()
    if symbol in {"⇐", "⇑", "⇓", "←", "→", "↑", "↓", "↔", "↗", "↘"} or "arrow" in s_lower:
        return ("fleches",)
    if symbol in {"†", "‡", "§", "¶", "‒", "—"}:
        return ("clinique",)
    if any(
        k in s_lower
        for k in (
            "frac",
            "1/",
            "2/",
            "3/",
            "4/",
            "5/",
            "7/",
            "sqrt",
            "rt",
            "infty",
            "nabla",
            "partial",
            "integral",
            "subset",
            "supset",
            "cap",
            "cup",
            "div",
            "dot",
            "mp",
            "wedge",
            "propto",
            "angle",
            "hbar",
            "euro",
            "pound",
            "yen",
            "cent",
            "won",
            "peso",
            "rupee",
            "ruble",
            "lira",
        )
    ):
        return ("maths",)
    return ("tous",)


def _guess_extra_meaning(symbol: str, shortcut: str) -> str:
    """Generate a clean fallback label from a shortcut key."""
    clean = shortcut.strip(":")
    if clean:
        return clean.replace("_", " ").capitalize()
    return f"Symbole {symbol}"


def _pick_best_shortcut(keys: Sequence[str]) -> str:
    """Choose the cleanest, shortest shortcut for display."""
    if not keys:
        return ""
    return sorted(keys, key=lambda k: (len(k), k))[0]


def _load_db_symbols() -> List[Tuple[str, str]]:
    """Read ins_symbols from mw.col.db if Anki collection is open."""
    try:
        if mw and getattr(mw, "col", None) and getattr(mw.col, "db", None):
            rows = mw.col.db.all("SELECT key, value FROM ins_symbols")
            return [(str(r[0]), str(r[1])) for r in rows if r and r[0] and r[1]]
    except Exception:
        pass
    return []


def build_symbol_catalog(
    csv_symbols: Optional[Iterable[Tuple[str, str]]] = None,
    db_symbols: Optional[Iterable[Tuple[str, str]]] = None,
) -> List[SymbolEntry]:
    """
    Build the deduplicated symbol catalog by merging ESSENTIAL_EDN_SYMBOLS
    with shortcuts from raccourcis.csv and (optionally) ins_symbols DB table.
    """
    catalog: List[SymbolEntry] = []
    by_symbol: Dict[str, SymbolEntry] = {}

    for item in ESSENTIAL_EDN_SYMBOLS:
        entry = SymbolEntry(
            symbol=item.symbol,
            meaning=item.meaning,
            primary_shortcut=item.primary_shortcut,
            aliases=list(item.aliases),
            categories=tuple(item.categories),
            keywords=item.keywords,
            is_essential=True,
        )
        catalog.append(entry)
        by_symbol[entry.symbol] = entry

    if csv_symbols is None:
        csv_symbols = load_edn_symbols_from_csv()
    if db_symbols is None:
        db_symbols = _load_db_symbols()

    extra_keys_by_sym: Dict[str, List[str]] = {}
    for raw_key, raw_val in list(csv_symbols) + list(db_symbols):
        key = (raw_key or "").strip()
        val = raw_val or ""
        if not key or not val:
            continue
        if val in by_symbol:
            entry = by_symbol[val]
            if key != entry.primary_shortcut and key not in entry.aliases:
                entry.aliases.append(key)
        else:
            extra_keys_by_sym.setdefault(val, [])
            if key not in extra_keys_by_sym[val]:
                extra_keys_by_sym[val].append(key)

    for sym_val, keys in extra_keys_by_sym.items():
        primary = _pick_best_shortcut(keys)
        aliases = [k for k in keys if k != primary]
        entry = SymbolEntry(
            symbol=sym_val,
            meaning=_guess_extra_meaning(sym_val, primary),
            primary_shortcut=primary,
            aliases=aliases,
            categories=_guess_extra_categories(sym_val, primary),
            keywords=" ".join(keys),
            is_essential=False,
        )
        catalog.append(entry)
        by_symbol[sym_val] = entry

    return catalog


def filter_symbols(
    catalog: Sequence[SymbolEntry],
    category: str = "tous",
    query: str = "",
) -> List[SymbolEntry]:
    """
    Filter symbols by category or search query.
    When query is non-empty, searches across the full catalog regardless of category.
    """
    q_norm = _normalize_text(query.strip())
    if q_norm:
        results: List[SymbolEntry] = []
        for entry in catalog:
            haystack = " ".join(
                [
                    entry.symbol,
                    entry.meaning,
                    entry.primary_shortcut,
                    " ".join(entry.aliases),
                    entry.keywords,
                ]
            )
            if q_norm in _normalize_text(haystack):
                results.append(entry)
        return results

    cat = (category or "tous").lower()
    if cat == "tous":
        return list(catalog)
    if cat == "essentiels":
        return [e for e in catalog if e.is_essential]
    return [e for e in catalog if cat in e.categories]


def format_insertion_tip(
    symbol: str,
    primary_shortcut: str,
    addon_installed: Optional[bool] = None,
) -> str:
    """Format the pedagogical toast shown after a 1-click symbol insertion."""
    if addon_installed is None:
        addon_installed = is_symbols_addon_installed()
    if primary_shortcut:
        if addon_installed:
            return f"{symbol} inséré — Astuce : tapez {primary_shortcut} directement au clavier"
        return (
            f"{symbol} inséré — Activez « Symbols As You Type » (Paramètres EDN) "
            f"pour taper {primary_shortcut} directement"
        )
    return f"{symbol} inséré"


def is_editor_symbols_button_enabled() -> bool:
    """Return True if the 'Symboles' button should appear in the editor toolbar."""
    try:
        cfg = get_config()
        return bool(cfg.get(CONFIG_KEY_SHOW_BUTTON, True))
    except Exception:
        return True


def get_recent_symbols(max_items: int = MAX_RECENT_SYMBOLS) -> List[str]:
    """Return recently inserted symbols (most recent first)."""
    try:
        cfg = get_config()
        raw = cfg.get(CONFIG_KEY_RECENT_SYMBOLS, [])
        if not isinstance(raw, list):
            return []
        cleaned: List[str] = []
        for item in raw:
            if isinstance(item, str) and item and item not in cleaned:
                cleaned.append(item)
            if len(cleaned) >= max_items:
                break
        return cleaned
    except Exception:
        return []


def record_recent_symbol(symbol: str, max_items: int = MAX_RECENT_SYMBOLS) -> List[str]:
    """Prepend symbol to MRU list in shared config and return updated list."""
    if not symbol:
        return get_recent_symbols(max_items=max_items)
    try:
        cfg = get_config()
        current = cfg.get(CONFIG_KEY_RECENT_SYMBOLS, [])
        if not isinstance(current, list):
            current = []
        updated = [symbol] + [s for s in current if isinstance(s, str) and s and s != symbol]
        updated = updated[:max_items]
        cfg[CONFIG_KEY_RECENT_SYMBOLS] = updated
        save_config(cfg)
        return updated
    except Exception:
        return [symbol]


def is_dark_mode() -> bool:
    """Detect Anki night mode safely."""
    try:
        from aqt.theme import theme_manager

        if theme_manager and hasattr(theme_manager, "night_mode"):
            return bool(theme_manager.night_mode)
    except Exception:
        pass
    try:
        if mw and hasattr(mw, "theme_manager") and hasattr(mw.theme_manager, "night_mode"):
            return bool(mw.theme_manager.night_mode)
    except Exception:
        pass
    return False


# ---------------------------------------------------------------------------
# Editor JS Caret Tracking & Text Insertion (Anki 23-25 Shadow DOM compatible)
# ---------------------------------------------------------------------------

EDITOR_SYMBOL_JS = r"""
(function() {
    if (window._ednSymPickerVersion === 3) return;
    window._ednSymPickerVersion = 3;
    if (!window._ednSymSavedRange) window._ednSymSavedRange = null;
    if (!window._ednSymSavedEditable) window._ednSymSavedEditable = null;
    if (!window._ednSymSavedBookmark) window._ednSymSavedBookmark = null;

    function _getDeepActiveElement() {
        var el = document.activeElement;
        while (el && el.shadowRoot && el.shadowRoot.activeElement) {
            el = el.shadowRoot.activeElement;
        }
        return el;
    }

    function _findEditable(node) {
        var cur = node;
        while (cur) {
            if (cur.nodeType === 1) {
                if (cur.tagName === 'ANKI-EDITABLE' || cur.isContentEditable || cur.getAttribute('contenteditable') === 'true') {
                    return cur;
                }
            }
            if (cur.parentNode) {
                cur = cur.parentNode;
            } else if (cur.host) {
                cur = cur.host;
            } else {
                cur = null;
            }
        }
        return null;
    }

    function _getFieldIndexForEditable(editable) {
        var cur = editable;
        while (cur) {
            if (cur.nodeType === 1 && cur.classList && cur.classList.contains('field-container')) {
                var raw = cur.getAttribute('data-index');
                if (raw !== null && raw !== '') {
                    var parsed = parseInt(raw, 10);
                    if (!isNaN(parsed)) return parsed;
                }
            }
            if (cur.parentNode) {
                cur = cur.parentNode;
            } else if (cur.host) {
                cur = cur.host;
            } else {
                cur = null;
            }
        }
        var root = editable && editable.getRootNode ? editable.getRootNode() : null;
        var host = root && root.host ? root.host : null;
        var rtes = document.querySelectorAll('.rich-text-editable');
        for (var i = 0; i < rtes.length; i++) {
            if (rtes[i] === editable || rtes[i] === host) {
                return i;
            }
        }
        return null;
    }

    function _getNodePath(root, node) {
        if (!root || !node) return null;
        if (node === root) return [];
        var path = [];
        var cur = node;
        while (cur && cur !== root) {
            var parent = cur.parentNode;
            if (!parent) return null;
            var idx = Array.prototype.indexOf.call(parent.childNodes, cur);
            if (idx < 0) return null;
            path.unshift(idx);
            cur = parent;
        }
        return cur === root ? path : null;
    }

    function _resolveNodePath(root, path) {
        if (!root || !Array.isArray(path)) return null;
        var cur = root;
        for (var i = 0; i < path.length; i++) {
            var idx = path[i];
            if (!cur.childNodes || idx < 0 || idx >= cur.childNodes.length) {
                return null;
            }
            cur = cur.childNodes[idx];
        }
        return cur;
    }

    function _clampOffset(node, offset) {
        if (!node) return 0;
        var maxLen = node.nodeType === 3 ? (node.nodeValue ? node.nodeValue.length : 0) : node.childNodes.length;
        return Math.max(0, Math.min(offset || 0, maxLen));
    }

    function _createRangeFromBookmark(editable, bookmark) {
        if (!editable || !bookmark) return null;
        var startNode = _resolveNodePath(editable, bookmark.startPath);
        if (!startNode) return null;
        var endNode = _resolveNodePath(editable, bookmark.endPath) || startNode;
        try {
            var r = document.createRange();
            r.setStart(startNode, _clampOffset(startNode, bookmark.startOffset));
            r.setEnd(endNode, _clampOffset(endNode, bookmark.endOffset));
            return r;
        } catch (e) {
            return null;
        }
    }

    function _findEditableInContainer(container) {
        if (!container) return null;
        var rte = container.classList && container.classList.contains('rich-text-editable')
            ? container
            : container.querySelector('.rich-text-editable');
        if (rte && rte.shadowRoot) {
            var shadowEd = rte.shadowRoot.querySelector('anki-editable[contenteditable="true"], [contenteditable="true"]');
            if (shadowEd) return shadowEd;
        }
        var fallback = container.querySelector('anki-editable[contenteditable="true"], [contenteditable="true"]');
        if (fallback && fallback.closest && fallback.closest('.CodeMirror')) {
            return null;
        }
        return fallback;
    }

    function _findEditableByFieldIndex(fieldIndex) {
        if (fieldIndex === null || fieldIndex === undefined) return null;
        var container = document.querySelector('.field-container[data-index="' + fieldIndex + '"]');
        var found = _findEditableInContainer(container);
        if (found) return found;
        var rtes = document.querySelectorAll('.rich-text-editable');
        if (fieldIndex >= 0 && fieldIndex < rtes.length) {
            return _findEditableInContainer(rtes[fieldIndex]);
        }
        return null;
    }

    function _findFirstEditable() {
        var rtes = document.querySelectorAll('.rich-text-editable');
        for (var i = 0; i < rtes.length; i++) {
            var ed = _findEditableInContainer(rtes[i]);
            if (ed) return ed;
        }
        return document.querySelector('anki-editable[contenteditable="true"], [contenteditable="true"]');
    }

    function _findCodeMirror(fieldIndex) {
        var active = _getDeepActiveElement();
        var cmEl = active && active.closest ? active.closest('.CodeMirror') : null;
        if (!cmEl && fieldIndex !== null && fieldIndex !== undefined) {
            var container = document.querySelector('.field-container[data-index="' + fieldIndex + '"]');
            if (container) {
                var candidate = container.querySelector('.CodeMirror');
                if (candidate && candidate.offsetParent !== null) {
                    cmEl = candidate;
                }
            }
        }
        if (cmEl && cmEl.CodeMirror && typeof cmEl.CodeMirror.replaceSelection === 'function') {
            return cmEl.CodeMirror;
        }
        return null;
    }

    function _getActiveSelection() {
        var active = _getDeepActiveElement();
        if (active && active.getRootNode) {
            var root = active.getRootNode();
            if (root && typeof root.getSelection === 'function') {
                var s = root.getSelection();
                if (s && s.rangeCount > 0) return s;
            }
        }
        if (active && active.shadowRoot && typeof active.shadowRoot.getSelection === 'function') {
            var s2 = active.shadowRoot.getSelection();
            if (s2 && s2.rangeCount > 0) return s2;
        }
        return window.getSelection();
    }

    function _buildBookmark(editable, range) {
        if (!editable || !range) return null;
        var startPath = _getNodePath(editable, range.startContainer);
        var endPath = _getNodePath(editable, range.endContainer);
        if (!startPath || !endPath) return null;
        return {
            fieldIndex: _getFieldIndexForEditable(editable),
            startPath: startPath,
            startOffset: range.startOffset,
            endPath: endPath,
            endOffset: range.endOffset
        };
    }

    function _saveCaret() {
        if (window._ednSymRestoringFocus) return;
        try {
            var sel = _getActiveSelection();
            if (sel && sel.rangeCount > 0) {
                var range = sel.getRangeAt(0);
                var ed = _findEditable(range.startContainer);
                if (ed) {
                    window._ednSymSavedRange = range.cloneRange();
                    window._ednSymSavedEditable = ed;
                    var bm = _buildBookmark(ed, range);
                    if (bm) window._ednSymSavedBookmark = bm;
                    return;
                }
            }
            var activeEd = _findEditable(_getDeepActiveElement());
            if (activeEd) {
                window._ednSymSavedEditable = activeEd;
                if (
                    window._ednSymSavedRange &&
                    (!window._ednSymSavedRange.startContainer ||
                     !window._ednSymSavedRange.startContainer.isConnected ||
                     !activeEd.contains(window._ednSymSavedRange.startContainer))
                ) {
                    window._ednSymSavedRange = null;
                }
            }
        } catch (e) {}
    }

    window._ednSymSaveCaretFn = _saveCaret;
    function _onCaretEvent() {
        if (window._ednSymSaveCaretFn) window._ednSymSaveCaretFn();
    }

    if (!window._ednSymListenersAttached) {
        window._ednSymListenersAttached = true;
        document.addEventListener('selectionchange', _onCaretEvent, true);
        document.addEventListener('keyup', _onCaretEvent, true);
        document.addEventListener('mouseup', _onCaretEvent, true);
        document.addEventListener('focusin', _onCaretEvent, true);
    }
    if (!window._ednSymInputListenerAttached) {
        window._ednSymInputListenerAttached = true;
        document.addEventListener('input', _onCaretEvent, true);
    }

    function _dispatchInput(editable, text) {
        if (!editable) return;
        try {
            if (typeof InputEvent === 'function') {
                editable.dispatchEvent(new InputEvent('input', {
                    bubbles: true,
                    composed: true,
                    inputType: 'insertText',
                    data: text || ''
                }));
                return;
            }
        } catch (e) {}
        try {
            editable.dispatchEvent(new Event('input', { bubbles: true, composed: true }));
        } catch (e2) {}
    }

    function _createFallbackEndRange(focusTarget) {
        var r = document.createRange();
        var lastEl = focusTarget.lastElementChild;
        if (lastEl && (lastEl.tagName === 'UL' || lastEl.tagName === 'OL')) {
            var items = lastEl.querySelectorAll('li');
            if (items.length > 0) {
                var lastLi = items[items.length - 1];
                r.selectNodeContents(lastLi);
                r.collapse(false);
                return r;
            }
        }
        r.selectNodeContents(focusTarget);
        r.collapse(false);
        return r;
    }

    window._ednInsertSymbolText = function(text, fieldIndex, shouldFocus) {
        var cm = _findCodeMirror(fieldIndex);
        if (cm) {
            try {
                if (shouldFocus !== false && typeof cm.focus === 'function') {
                    cm.focus();
                }
                cm.replaceSelection(text);
                return true;
            } catch (e) {}
        }

        var targetEditable = null;
        if (fieldIndex !== null && fieldIndex !== undefined) {
            targetEditable = _findEditableByFieldIndex(fieldIndex);
        }
        if (!targetEditable) {
            targetEditable = _findEditable(_getDeepActiveElement());
        }
        if (!targetEditable || !targetEditable.isConnected) {
            targetEditable = window._ednSymSavedEditable;
        }
        if (!targetEditable || !targetEditable.isConnected) {
            targetEditable = _findFirstEditable();
        }
        if (!targetEditable) return false;

        var focusTarget = targetEditable;
        if (targetEditable.shadowRoot) {
            var inner = targetEditable.shadowRoot.querySelector('[contenteditable="true"]');
            if (inner) focusTarget = inner;
        }

        var range = null;
        if (window._ednSymSavedBookmark) {
            var bm = window._ednSymSavedBookmark;
            var targetIdx = _getFieldIndexForEditable(focusTarget);
            var sameField = (
                (bm.fieldIndex !== null && bm.fieldIndex !== undefined && bm.fieldIndex === targetIdx) ||
                window._ednSymSavedEditable === focusTarget ||
                window._ednSymSavedEditable === targetEditable
            );
            if (sameField) {
                range = _createRangeFromBookmark(focusTarget, bm);
            }
        }

        var savedRange = window._ednSymSavedRange;
        if (
            !range &&
            savedRange &&
            savedRange.startContainer &&
            savedRange.startContainer.isConnected &&
            focusTarget.contains(savedRange.startContainer)
        ) {
            range = savedRange.cloneRange();
        }

        window._ednSymRestoringFocus = true;
        try {
            if (shouldFocus !== false) {
                try {
                    focusTarget.focus();
                } catch (e) {}
            }

            var root = focusTarget.getRootNode ? focusTarget.getRootNode() : document;
            var sel = (root && typeof root.getSelection === 'function')
                ? root.getSelection()
                : window.getSelection();

            if (!range && sel && sel.rangeCount > 0) {
                var curRange = sel.getRangeAt(0);
                if (curRange && curRange.startContainer && focusTarget.contains(curRange.startContainer)) {
                    range = curRange.cloneRange();
                }
            }

            if (!range) {
                range = _createFallbackEndRange(focusTarget);
            }

            if (range && sel) {
                try {
                    sel.removeAllRanges();
                    sel.addRange(range);
                } catch (e) {}
            }
        } finally {
            window._ednSymRestoringFocus = false;
        }

        var beforeHtml = focusTarget.innerHTML;
        var beforeText = focusTarget.textContent;
        var inserted = false;

        if (shouldFocus !== false && document.hasFocus()) {
            try {
                document.execCommand('insertText', false, text);
                inserted = (focusTarget.innerHTML !== beforeHtml || focusTarget.textContent !== beforeText);
            } catch (e) {
                inserted = false;
            }
        }

        if (!inserted) {
            try {
                range.deleteContents();
                var textNode = document.createTextNode(text);
                range.insertNode(textNode);
                var afterRange = document.createRange();
                afterRange.setStartAfter(textNode);
                afterRange.collapse(true);
                if (sel) {
                    sel.removeAllRanges();
                    sel.addRange(afterRange);
                }
                window._ednSymSavedRange = afterRange.cloneRange();
                window._ednSymSavedEditable = focusTarget;
                var afterBm = _buildBookmark(focusTarget, afterRange);
                if (afterBm) window._ednSymSavedBookmark = afterBm;
                _dispatchInput(focusTarget, text);
                inserted = (focusTarget.innerHTML !== beforeHtml || focusTarget.textContent !== beforeText);
            } catch (e) {
                inserted = false;
            }
        } else {
            _saveCaret();
        }

        return inserted;
    };
})();
"""


def build_insert_symbol_js(
    symbol: str,
    field_index: Optional[int] = None,
    should_focus: bool = True,
) -> str:
    """Build safe JS call to insert a symbol at the saved editor caret."""
    focus_arg = "true" if should_focus else "false"
    return (
        "(function(){ if (window._ednInsertSymbolText) "
        f"return window._ednInsertSymbolText({json.dumps(symbol)}, {json.dumps(field_index)}, {focus_arg}); "
        "return false; })();"
    )


def insert_symbol_in_editor(
    editor,
    symbol: str,
    keep_popup_focus: bool = False,
    field_index: Optional[int] = None,
    on_result: Optional[Callable[[bool], None]] = None,
) -> None:
    """Inject helper JS if needed and insert symbol into the Anki editor."""
    if not editor or not getattr(editor, "web", None):
        if on_result is not None:
            on_result(False)
        return

    resolved_field = field_index if field_index is not None else getattr(editor, "currentField", None)
    should_focus = not keep_popup_focus

    def _do_insert() -> None:
        try:
            web = getattr(editor, "web", None)
            if not web:
                if on_result is not None:
                    on_result(False)
                return
            web.eval(EDITOR_SYMBOL_JS)
            js_call = build_insert_symbol_js(
                symbol,
                field_index=resolved_field,
                should_focus=should_focus,
            )
            if hasattr(web, "evalWithCallback"):
                def _on_done(res) -> None:
                    ok = bool(res)
                    if not ok:
                        log(
                            f"[editor_symbols_picker] Insertion symbole ignoree "
                            f"(aucun champ editable trouve) pour {symbol!r} (field={resolved_field})"
                        )
                    if on_result is not None:
                        try:
                            on_result(ok)
                        except Exception:
                            pass
                web.evalWithCallback(js_call, _on_done)
            else:
                web.eval(js_call)
                if on_result is not None:
                    on_result(True)
        except Exception as e:
            log(f"[editor_symbols_picker] Erreur insertion symbole: {e}")
            if on_result is not None:
                try:
                    on_result(False)
                except Exception:
                    pass

    if not keep_popup_focus:
        try:
            parent_win = getattr(editor, "parentWindow", None)
            if parent_win and hasattr(parent_win, "activateWindow"):
                parent_win.activateWindow()
        except Exception:
            pass
        try:
            editor.web.setFocus()
        except Exception:
            pass
        try:
            QTimer.singleShot(40, _do_insert)
            return
        except Exception:
            pass

    _do_insert()


# ---------------------------------------------------------------------------
# Qt Popup UI
# ---------------------------------------------------------------------------

_ACTIVE_POPUP = None


def _build_popup_stylesheet(dark: bool) -> str:
    """Build strictly scoped QSS for #ednSymbolsPopup with explicit tooltip rules."""
    try:
        from .ui_theme import get_edn_palette, build_tooltip_qss
    except ImportError:
        from ui_theme import get_edn_palette, build_tooltip_qss

    p = get_edn_palette(dark)
    bg = p["bg_dialog"]
    border = p["border"]
    surface = p["bg_card"]
    surface_hover = p["bg_hover"]
    text_main = p["text_main"]
    text_muted = p["text_muted"]
    accent = p["accent"]
    accent_text = p["accent_text"]
    accent_soft = p["accent_soft"]
    badge_bg = p["bg_subtle"]
    badge_fg = p["accent_link"]
    badge_border = p["border"]
    tooltip_qss = build_tooltip_qss(p)

    return f"""
    QDialog#ednSymbolsPopup {{
        background-color: {bg};
        border: 1px solid {border};
        border-radius: 8px;
    }}
    QDialog#ednSymbolsPopup QLabel#ednSymTitle {{
        color: {text_main};
        font-size: 13px;
        font-weight: 600;
    }}
    QDialog#ednSymbolsPopup QLabel#ednSymSubtitle {{
        color: {text_muted};
        font-size: 11px;
    }}
    QDialog#ednSymbolsPopup QLabel#ednSymSectionLabel {{
        color: {text_muted};
        font-size: 11px;
        font-weight: 600;
    }}
    QDialog#ednSymbolsPopup QLineEdit#ednSymSearch {{
        background-color: {surface};
        color: {text_main};
        border: 1px solid {border};
        border-radius: 6px;
        padding: 6px 10px;
        font-size: 12px;
    }}
    QDialog#ednSymbolsPopup QLineEdit#ednSymSearch:focus {{
        border: 1px solid {accent};
    }}
    QDialog#ednSymbolsPopup QPushButton.catBtn {{
        background-color: transparent;
        color: {text_muted};
        border: 1px solid transparent;
        border-radius: 5px;
        padding: 4px 8px;
        font-size: 11px;
        font-weight: 500;
    }}
    QDialog#ednSymbolsPopup QPushButton.catBtn:hover {{
        background-color: {surface};
        color: {text_main};
    }}
    QDialog#ednSymbolsPopup QPushButton.catBtn[active="true"] {{
        background-color: {accent};
        color: {accent_text};
    }}
    QDialog#ednSymbolsPopup QPushButton.catBtn:disabled {{
        color: {text_muted};
        background-color: transparent;
        opacity: 0.45;
    }}
    QDialog#ednSymbolsPopup QPushButton.recentPill {{
        background-color: {surface};
        color: {text_main};
        border: 1px solid {border};
        border-radius: 5px;
        padding: 3px 8px;
        font-size: 11px;
    }}
    QDialog#ednSymbolsPopup QPushButton.recentPill:hover {{
        background-color: {surface_hover};
        border-color: {accent};
    }}
    QDialog#ednSymbolsPopup QScrollArea#ednSymScroll {{
        background-color: transparent;
        border: none;
    }}
    QDialog#ednSymbolsPopup QWidget#ednSymGridContainer {{
        background-color: transparent;
    }}
    QDialog#ednSymbolsPopup QFrame.symTile {{
        background-color: {surface};
        border: 1px solid {border};
        border-radius: 6px;
    }}
    QDialog#ednSymbolsPopup QFrame.symTile:hover {{
        background-color: {surface_hover};
        border-color: {accent};
    }}
    QDialog#ednSymbolsPopup QFrame.symTile[selected="true"] {{
        background-color: {accent_soft};
        border: 1.5px solid {accent};
    }}
    QDialog#ednSymbolsPopup QLabel.symGlyph {{
        color: {text_main};
        font-size: 18px;
        font-weight: 600;
        background: transparent;
    }}
    QDialog#ednSymbolsPopup QLabel.symMeaning {{
        color: {text_muted};
        font-size: 10.5px;
        background: transparent;
    }}
    QDialog#ednSymbolsPopup QLabel.symShortcut {{
        background-color: {badge_bg};
        color: {badge_fg};
        border: 1px solid {badge_border};
        border-radius: 4px;
        padding: 1px 5px;
        font-family: Consolas, "Courier New", monospace;
        font-size: 10px;
    }}
    QDialog#ednSymbolsPopup QLabel#ednSymFooterHint {{
        color: {text_muted};
        font-size: 11px;
    }}
    QDialog#ednSymbolsPopup QPushButton#ednSymFooterAction {{
        background-color: transparent;
        color: {accent};
        border: none;
        font-size: 11px;
        font-weight: 600;
        padding: 2px 4px;
    }}
    QDialog#ednSymbolsPopup QPushButton#ednSymFooterAction:hover {{
        text-decoration: underline;
    }}
    {tooltip_qss}
    """


class _SymbolTile(QFrame):
    """Clickable symbol tile showing glyph, French meaning, and typing shortcut."""

    clicked = pyqtSignal(object)

    def __init__(self, entry: SymbolEntry, parent=None):
        super().__init__(parent)
        self.entry = entry
        self.setProperty("class", "symTile")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(74)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 5, 6, 5)
        layout.setSpacing(2)

        lbl_glyph = QLabel(entry.symbol, self)
        lbl_glyph.setProperty("class", "symGlyph")
        lbl_glyph.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_glyph.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout.addWidget(lbl_glyph)

        lbl_meaning = QLabel(entry.meaning, self)
        lbl_meaning.setProperty("class", "symMeaning")
        lbl_meaning.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_meaning.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout.addWidget(lbl_meaning)

        if entry.primary_shortcut:
            lbl_sc = QLabel(entry.primary_shortcut, self)
            lbl_sc.setProperty("class", "symShortcut")
            lbl_sc.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl_sc.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            layout.addWidget(lbl_sc, 0, Qt.AlignmentFlag.AlignCenter)

        tip_lines = [f"{entry.symbol} — {entry.meaning}"]
        if entry.primary_shortcut:
            tip_lines.append(f"Raccourci clavier : {entry.primary_shortcut}")
        if entry.aliases:
            tip_lines.append("Alias : " + ", ".join(entry.aliases[:5]))
        tip_lines.append("Clic : insérer • Shift+Clic : insérer plusieurs")
        self.setToolTip("\n".join(tip_lines))

    def set_selected(self, selected: bool) -> None:
        self.setProperty("selected", "true" if selected else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.entry)
            event.accept()
            return
        super().mousePressEvent(event)


class EditorSymbolsPopup(QDialog):
    """Floating 1-click symbol picker popup for the Anki editor."""

    def __init__(self, editor, parent=None):
        super().__init__(parent)
        self.editor = editor
        self._target_field_index = getattr(editor, "currentField", None)
        self.setObjectName("ednSymbolsPopup")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.setWindowFlags(
            Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint
        )
        self.setFixedWidth(440)
        self.setMaximumHeight(520)

        self._catalog: List[SymbolEntry] = build_symbol_catalog()
        self._by_symbol: Dict[str, SymbolEntry] = {e.symbol: e for e in self._catalog}
        self._current_category: str = "tous"
        self._current_filtered: List[SymbolEntry] = []
        self._tiles: List[_SymbolTile] = []
        self._selected_idx: int = 0
        self._cat_buttons: Dict[str, QPushButton] = {}
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(80)
        self._search_timer.timeout.connect(self._apply_search_refresh)

        self.setStyleSheet(_build_popup_stylesheet(is_dark_mode()))
        self._build_ui()
        self._refresh_recents()
        self._refresh_grid()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(8)

        # Header
        lbl_title = QLabel("Symboles EDN", self)
        lbl_title.setObjectName("ednSymTitle")
        root.addWidget(lbl_title)

        lbl_sub = QLabel(
            "Cliquez pour insérer — tapez le raccourci affiché pour aller plus vite",
            self,
        )
        lbl_sub.setObjectName("ednSymSubtitle")
        root.addWidget(lbl_sub)

        # Search bar
        self.search_input = QLineEdit(self)
        self.search_input.setObjectName("ednSymSearch")
        self.search_input.setPlaceholderText("Rechercher (ex: toujours, fleche, ->, alpha...)")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(self._on_search_changed)
        self.search_input.returnPressed.connect(self._on_enter_pressed)
        self.search_input.installEventFilter(self)
        root.addWidget(self.search_input)

        self.search_scope_hint = QLabel("Recherche globale dans tous les symboles (flèches + Entrée pour insérer)", self)
        self.search_scope_hint.setObjectName("ednSymSubtitle")
        self.search_scope_hint.setVisible(False)
        root.addWidget(self.search_scope_hint)

        # Recents row (hidden when empty)
        self.recents_container = QWidget(self)
        recents_layout = QHBoxLayout(self.recents_container)
        recents_layout.setContentsMargins(0, 0, 0, 0)
        recents_layout.setSpacing(5)
        lbl_rec = QLabel("Récents :", self.recents_container)
        lbl_rec.setObjectName("ednSymSectionLabel")
        recents_layout.addWidget(lbl_rec)
        self.recents_pills_layout = QHBoxLayout()
        self.recents_pills_layout.setContentsMargins(0, 0, 0, 0)
        self.recents_pills_layout.setSpacing(4)
        recents_layout.addLayout(self.recents_pills_layout)
        recents_layout.addStretch(1)
        root.addWidget(self.recents_container)

        # Category tabs
        cat_row = QHBoxLayout()
        cat_row.setContentsMargins(0, 0, 0, 0)
        cat_row.setSpacing(4)
        for cat_id, cat_label in CATEGORY_ORDER:
            btn = QPushButton(cat_label, self)
            btn.setProperty("class", "catBtn")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda checked=False, c=cat_id: self._select_category(c))
            self._cat_buttons[cat_id] = btn
            cat_row.addWidget(btn)
        cat_row.addStretch(1)
        root.addLayout(cat_row)
        self._update_category_buttons()

        # Scrollable grid
        self.scroll = QScrollArea(self)
        self.scroll.setObjectName("ednSymScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setMinimumHeight(240)
        self.scroll.setMaximumHeight(310)

        self.grid_container = QWidget(self.scroll)
        self.grid_container.setObjectName("ednSymGridContainer")
        self.grid_layout = QGridLayout(self.grid_container)
        self.grid_layout.setContentsMargins(0, 2, 4, 2)
        self.grid_layout.setSpacing(6)
        self.scroll.setWidget(self.grid_container)
        root.addWidget(self.scroll)

        # Footer
        footer = QHBoxLayout()
        footer.setContentsMargins(0, 2, 0, 0)
        lbl_hint = QLabel("Shift+Clic : insérer plusieurs", self)
        lbl_hint.setObjectName("ednSymFooterHint")
        footer.addWidget(lbl_hint)
        footer.addStretch(1)

        installed = is_symbols_addon_installed()
        action_text = "Gérer les raccourcis" if installed else "Activer les raccourcis..."
        btn_action = QPushButton(action_text, self)
        btn_action.setObjectName("ednSymFooterAction")
        btn_action.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_action.clicked.connect(lambda: self._on_footer_action(installed))
        footer.addWidget(btn_action)
        root.addLayout(footer)

    def eventFilter(self, obj, event):
        if obj is getattr(self, "search_input", None) and event.type() == QEvent.Type.KeyPress:
            key = event.key()
            cols = 3
            n = len(self._tiles)
            if n > 0 and key in (
                Qt.Key.Key_Left,
                Qt.Key.Key_Right,
                Qt.Key.Key_Up,
                Qt.Key.Key_Down,
            ):
                idx = self._selected_idx
                if key == Qt.Key.Key_Left:
                    idx = max(0, idx - 1)
                elif key == Qt.Key.Key_Right:
                    idx = min(n - 1, idx + 1)
                elif key == Qt.Key.Key_Up:
                    idx = max(0, idx - cols)
                elif key == Qt.Key.Key_Down:
                    idx = min(n - 1, idx + cols)
                self._set_selected_index(idx)
                return True
        return super().eventFilter(obj, event)

    def _set_selected_index(self, idx: int) -> None:
        if not self._tiles:
            self._selected_idx = 0
            return
        idx = max(0, min(idx, len(self._tiles) - 1))
        self._selected_idx = idx
        for i, tile in enumerate(self._tiles):
            tile.set_selected(i == idx)
        if hasattr(self, "scroll") and self._tiles:
            self.scroll.ensureWidgetVisible(self._tiles[idx], 10, 10)

    def _update_category_buttons(self) -> None:
        has_query = bool(self.search_input.text().strip()) if hasattr(self, "search_input") else False
        if hasattr(self, "search_scope_hint"):
            self.search_scope_hint.setVisible(has_query)
        for cat_id, btn in self._cat_buttons.items():
            btn.setEnabled(not has_query)
            btn.setProperty("active", "true" if (not has_query and cat_id == self._current_category) else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _select_category(self, cat_id: str) -> None:
        self._current_category = cat_id
        if hasattr(self, "search_input") and self.search_input.text():
            self.search_input.blockSignals(True)
            self.search_input.clear()
            self.search_input.blockSignals(False)
        self._update_category_buttons()
        self._refresh_grid()

    def _on_search_changed(self, _text: str) -> None:
        self._update_category_buttons()
        self._search_timer.start()

    def _apply_search_refresh(self) -> None:
        self._refresh_grid()

    def _on_enter_pressed(self) -> None:
        if self._current_filtered:
            idx = max(0, min(self._selected_idx, len(self._current_filtered) - 1))
            self._handle_symbol_click(self._current_filtered[idx])

    def _refresh_recents(self) -> None:
        while self.recents_pills_layout.count():
            item = self.recents_pills_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        recents = get_recent_symbols(max_items=6)
        entries = [self._by_symbol[s] for s in recents if s in self._by_symbol]
        self.recents_container.setVisible(bool(entries))
        for entry in entries:
            pill = QPushButton(entry.symbol, self.recents_container)
            pill.setProperty("class", "recentPill")
            pill.setCursor(Qt.CursorShape.PointingHandCursor)
            tip = f"{entry.symbol} — {entry.meaning}"
            if entry.primary_shortcut:
                tip += f"\nRaccourci : {entry.primary_shortcut}"
            pill.setToolTip(tip)
            pill.clicked.connect(lambda checked=False, e=entry: self._handle_symbol_click(e))
            self.recents_pills_layout.addWidget(pill)

    def _refresh_grid(self) -> None:
        while self.grid_layout.count():
            item = self.grid_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        self._tiles = []
        self._selected_idx = 0

        query = self.search_input.text() if hasattr(self, "search_input") else ""
        filtered = filter_symbols(self._catalog, category=self._current_category, query=query)
        self._current_filtered = filtered

        if not filtered:
            empty_lbl = QLabel("Aucun symbole correspondant.", self.grid_container)
            empty_lbl.setObjectName("ednSymSubtitle")
            empty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.grid_layout.addWidget(empty_lbl, 0, 0, 1, 3)
            return

        cols = 3
        for idx, entry in enumerate(filtered):
            tile = _SymbolTile(entry, self.grid_container)
            tile.clicked.connect(self._handle_symbol_click)
            self.grid_layout.addWidget(tile, idx // cols, idx % cols)
            self._tiles.append(tile)

        for col in range(cols):
            self.grid_layout.setColumnStretch(col, 1)

        self._set_selected_index(0)

    def _handle_symbol_click(self, entry: SymbolEntry) -> None:
        shift_held = bool(QApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier)
        record_recent_symbol(entry.symbol)

        def _show_feedback(ok: bool) -> None:
            try:
                if ok:
                    msg = format_insertion_tip(entry.symbol, entry.primary_shortcut)
                    tooltip(msg, period=2800)
                else:
                    tooltip(
                        "Impossible d'insérer le symbole : cliquez d'abord dans un champ de la carte.",
                        period=3000,
                    )
            except Exception:
                pass

        if not shift_held:
            self.close()
            insert_symbol_in_editor(
                self.editor,
                entry.symbol,
                keep_popup_focus=False,
                field_index=self._target_field_index,
                on_result=_show_feedback,
            )
        else:
            insert_symbol_in_editor(
                self.editor,
                entry.symbol,
                keep_popup_focus=True,
                field_index=self._target_field_index,
                on_result=_show_feedback,
            )
            self._refresh_recents()

    def _on_footer_action(self, installed: bool) -> None:
        self.close()
        if installed:
            try:
                mod_name = f"{SYMBOLS_ADDON_ID}.insert_symbols"
                if mod_name in sys.modules:
                    mod = sys.modules[mod_name]
                    win = getattr(mod, "ins_sym_window", None)
                    if win and hasattr(win, "show"):
                        win.show()
                        win.raise_()
                        return
                ok, msg, _ = import_edn_symbols(force=True)
                tooltip(msg, period=3000)
            except Exception as e:
                log(f"[editor_symbols_picker] Erreur ouverture Symbols As You Type: {e}")
        else:
            try:
                try:
                    from .settings_dialog import open_settings_dialog
                except (ImportError, ValueError):
                    from Anki_EDN_Installer.settings_dialog import open_settings_dialog
                open_settings_dialog()
            except Exception as e:
                log(f"[editor_symbols_picker] Erreur ouverture Parametres EDN: {e}")

    def show_near_cursor(self) -> None:
        """Position the popup near the mouse cursor, clamped to the current screen."""
        self.adjustSize()
        cursor_pos = QCursor.pos()
        screen = QApplication.screenAt(cursor_pos) or QApplication.primaryScreen()
        if screen:
            avail = screen.availableGeometry()
            x = min(max(avail.left() + 8, cursor_pos.x() - self.width() // 2), avail.right() - self.width() - 8)
            y = min(max(avail.top() + 8, cursor_pos.y() + 14), avail.bottom() - self.height() - 8)
            self.move(x, y)
        else:
            self.move(cursor_pos)
        self.show()
        self.search_input.setFocus()


def open_symbols_picker(editor) -> None:
    """Open the floating EDN symbol picker for the given editor."""
    global _ACTIVE_POPUP
    try:
        if _ACTIVE_POPUP is not None:
            try:
                _ACTIVE_POPUP.close()
            except Exception:
                pass
            _ACTIVE_POPUP = None

        parent_win = getattr(editor, "parentWindow", None)
        popup = EditorSymbolsPopup(editor, parent=parent_win)
        _ACTIVE_POPUP = popup
        popup.show_near_cursor()
    except Exception as e:
        log(f"[editor_symbols_picker] Erreur ouverture popup: {e}")


# ---------------------------------------------------------------------------
# Editor Hooks
# ---------------------------------------------------------------------------

_HOOKS_REGISTERED = False


def on_editor_init(editor) -> None:
    """Inject caret tracking & insertion JS into every editor WebView."""
    try:
        if editor and getattr(editor, "web", None):
            editor.web.eval(EDITOR_SYMBOL_JS)
    except Exception as e:
        log(f"[editor_symbols_picker] Erreur injection JS editor_did_init: {e}")


def on_editor_did_load_note(editor) -> None:
    """Ensure caret tracking & insertion JS is active once the note DOM is loaded."""
    on_editor_init(editor)


def on_editor_init_buttons(buttons: List[str], editor) -> List[str]:
    """Add the 'Symboles' button to the Anki editor toolbar when enabled."""
    if not is_editor_symbols_button_enabled():
        return buttons
    try:
        btn = editor.addButton(
            icon=None,
            cmd="edn_symbols_picker",
            func=lambda e=editor: open_symbols_picker(e),
            tip="Insérer un symbole EDN en 1 clic et découvrir son raccourci (ex: ->, :toujours:)",
            label="Symboles",
        )
        buttons.append(btn)
    except Exception as e:
        log(f"[editor_symbols_picker] Erreur ajout bouton editeur: {e}")
    return buttons


def init_editor_symbols_picker_hooks() -> None:
    """Register editor hooks idempotently."""
    global _HOOKS_REGISTERED
    if _HOOKS_REGISTERED:
        return
    gui_hooks.editor_did_init.append(on_editor_init)
    if hasattr(gui_hooks, "editor_did_load_note"):
        gui_hooks.editor_did_load_note.append(on_editor_did_load_note)
    gui_hooks.editor_did_init_buttons.append(on_editor_init_buttons)
    _HOOKS_REGISTERED = True
    log("[editor_symbols_picker] Palette symboles editeur initialisee.")
