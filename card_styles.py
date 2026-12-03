"""
Anki EDN Card Styles — Module
Gère les préférences visuelles des cartes : rang badge, pictos de matières.
Intégré en tant que module dans Anki_EDN_Installer.
Persiste les préférences via localStorage injecté dans le reviewer et via une note sentinelle.
"""
from __future__ import annotations
import os
import json
import re

from aqt import mw, gui_hooks
from aqt.qt import *
from aqt.utils import tooltip

# Import shared menu from the local package context
try:
    from .shared_menu import register_module, register_action
except ImportError:
    from shared_menu import register_module, register_action

ADDON_PATH = os.path.dirname(os.path.abspath(__file__))
PREFS_KEY = "edn_card_prefs"

DEFAULT_PREFS = {
    "showRankBadge": True,
    "rank_color_a": "#aa0000",
    "rank_color_b": "#3182CE",
    "rank_color_c": "#38A169",
    "showSpecialtyIcon": True,
    "showSpecialtyIconMobile": False,
    "showTombeStars": True,
    "showTombeStarsMobile": False,
    "maxTombeStars": 3,
    "showFlagBorders": True,
    "virtualBlueFlagForNewCards": False,
    "virtualBlueFlagForNewCardsMobile": False,
    "virtual_flag_color_new": "flag4",
    "virtual_flag_color_suspended": "flag1",
    "reviewDualFlags": False,
    "previewDualFlags": False,
    "flagAgainEnabled": True,
    "flagAgainCount": 7,
    "virtual_flag_color_leech": "flag2",
    "cleanDuplicateLineBreaks": True,
    "autoLineBreakLinkedCards": True,
    "autoCapitalizeFields": True,
    "autoCapitalizeLinkedCards": True,
    "cleanClipboardFormatting": True,
    "showSymbolTooltips": True,
    "enableUnlockItemTool": True,
}

SYMBOL_TOOLTIPS_MAP = {
    "››": "Début",
    "≫": "Début",
    "/|": "Ou",
    "☐": "Il faut / toujours",
    "◊": "Parfois / il est possible",
    "∀": "Pour tout / tous les",
    "∃": "Il existe / il est possible",
    "¬": "Pas / non / dans le cas contraire",
    "Ø": "Non / aucun / absence de",
    "∅": "Non / aucun / absence de",
    "‡": "Arrêt",
    "↕": "Arrêt",
    "›": "Puis / ensuite / en énième intention",
    "∨": "Et/ou",
    "α": "Est proportionnel à / en fonction de / dépend de",
    "♆": "Psychiatrique",
    "ψ": "Psychiatrique",
    "±": "Plus ou moins",
    "≈": "Environ / analogue à",
    "≠": "Différent de",
    "≡": "Équivalent à / synonyme",
    "→": "Entraîne / donne / vers",
    "↗": "Augmentation / hausse",
    "↘": "Diminution / baisse",
    "←": "Causé par / secondaire à",
    "↑": "Augmentation / élevé",
    "↓": "Diminution / bas",
    "↔": "Pendant / durant",
    "⇒": "Implique / entraîne",
}

ABBR_TOOLTIPS_MAP = {
    "PDCB": "Perte de conscience brève",
    "TMO": "Traitement médicamenteux optimal",
    "aTDM": "Scanner injecté (angio-TDM)",
    "ECR": "Essai contrôlé randomisé",
    "ITT": "Intention de traiter",
    "ATCD": "Antécédent",
    "FdR": "Facteur de risque",
    "FDR": "Facteur de risque",
    "svr": "Sévère",
    "ctrl": "Contrôle",
    "panpan": "Relation sexuelle",
    "vx": "Vaisseaux",
    "Ag": "Antigène",
    "Ac": "Anticorps",
    "sup.": "Superficiel ou supérieur",
    "inf.": "Inférieur",
    "lat.": "Latéral",
    "méd.": "Médian ou médial",
    "sem.": "Semaine",
    "spp.": "Espèces (species)",
    "vx.": "Vaisseaux",
    "v.": "Veine(s)",
    "fam.": "Familial(e)",
    "int.": "Interne / intérieur",
    "ext.": "Externe / extérieur",
    "d.": "Droit(e)",
    "ed.": "Édition",
    "NFS": "Numération formule sanguine",
    "AINS": "Anti-inflammatoire non stéroïdien",
    "SA": "Semaines d'aménorrhée",
    "CRP": "Protéine C-réactive",
    "VHB": "Virus de l'hépatite B",
    "PeC": "Prise en charge",
    "PA": "Pression artérielle",
    "IM": "Intramusculaire",
    "CI": "Contre-indication / contre-indiqué",
    "VHC": "Virus de l'hépatite C",
    "HTIC": "Hypertension intracrânienne",
    "PAS": "Pression artérielle systolique",
    "ECBU": "Examen cytobactériologique des urines",
    "CV": "Cardiovasculaire",
    "CMV": "Cytomégalovirus",
    "PNN": "Polynucléaires neutrophiles",
    "AMM": "Autorisation de mise sur le marché",
    "BU": "Bandelette urinaire",
    "MICI": "Maladie inflammatoire chronique de l'intestin",
    "IRC": "Insuffisance rénale chronique",
    "RR": "Risque relatif",
    "IC": "Insuffisance cardiaque / Intervalle de confiance",
    "CPAM": "Caisse primaire d'assurance maladie",
    "SST": "Service de Santé au Travail",
    "APA": "Allocation personnalisée d'autonomie",
    "PBR": "Ponction biopsie rénale",
    "SHU": "Syndrome hémolytique et urémique",
    "AT/MP": "Accident du travail / Maladie professionnelle",
    "SBAU": "Syndrome du bas appareil urinaire",
}


def _build_symbol_tooltips_js() -> str:
    """Construit le script JS d'infobulles natives pour les symboles et abréviations EDN."""
    sym_keys = sorted(SYMBOL_TOOLTIPS_MAP.keys(), key=len, reverse=True)
    abbr_keys = sorted(ABBR_TOOLTIPS_MAP.keys(), key=len, reverse=True)
    all_keys = sym_keys + abbr_keys
    pattern_src = "|".join(re.escape(k) for k in all_keys)
    sym_json = json.dumps(SYMBOL_TOOLTIPS_MAP, ensure_ascii=False)
    abbr_json = json.dumps(ABBR_TOOLTIPS_MAP, ensure_ascii=False)
    pattern_json = json.dumps(pattern_src, ensure_ascii=False)

    return (
        "(function() {\n"
        f"    var SYM_MAP = {sym_json};\n"
        f"    var ABBR_MAP = {abbr_json};\n"
        f"    var TOKEN_RE = new RegExp({pattern_json}, 'g');\n"
        "    var WORD_CH = /[A-Za-zÀ-ÖØ-öø-ÿ0-9_]/;\n"
        "    var SYM_JOIN_CH = /[A-Za-zÀ-ÖØ-öø-ÿ0-9_-]/;\n"
        "    var SKIP_TAGS = {SCRIPT:1, STYLE:1, TEXTAREA:1, INPUT:1, CODE:1, PRE:1, A:1, BUTTON:1, SVG:1};\n"
        "    function shouldSkip(node) {\n"
        "        var el = node.parentElement;\n"
        "        if (!el) return true;\n"
        "        if (el.closest && el.closest('.edn-sym-tip, .tags, .edn-tags, .edn-header, .bar, .barHider, .edn-specialty-icons, .edn-tombe-stars, a, button, code, pre, script, style, svg')) return true;\n"
        "        while (el) {\n"
        "            if (SKIP_TAGS[el.tagName]) return true;\n"
        "            el = el.parentElement;\n"
        "        }\n"
        "        return false;\n"
        "    }\n"
        "    window._ednApplySymbolTooltips = function() {\n"
        "        try {\n"
        "            if (window.edn_prefs && window.edn_prefs.showSymbolTooltips === false) return;\n"
        "            if (typeof document === 'undefined' || !document.body) return;\n"
        "            var walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, null, false);\n"
        "            var nodes = [];\n"
        "            var cur;\n"
        "            while ((cur = walker.nextNode())) {\n"
        "                if (!cur.nodeValue || shouldSkip(cur)) continue;\n"
        "                TOKEN_RE.lastIndex = 0;\n"
        "                if (TOKEN_RE.test(cur.nodeValue)) nodes.push(cur);\n"
        "            }\n"
        "            for (var i = 0; i < nodes.length; i++) {\n"
        "                var tn = nodes[i];\n"
        "                var txt = tn.nodeValue;\n"
        "                if (!txt || !tn.parentNode) continue;\n"
        "                TOKEN_RE.lastIndex = 0;\n"
        "                var frag = document.createDocumentFragment();\n"
        "                var last = 0;\n"
        "                var changed = false;\n"
        "                var m;\n"
        "                while ((m = TOKEN_RE.exec(txt)) !== null) {\n"
        "                    var tok = m[0];\n"
        "                    var idx = m.index;\n"
        "                    var tip = null;\n"
        "                    var endIdx = idx + tok.length;\n"
        "                    if (SYM_MAP[tok]) {\n"
        "                        var symPrevOk = (idx === 0) || !SYM_JOIN_CH.test(txt.charAt(idx - 1));\n"
        "                        var symNextOk = (endIdx >= txt.length) || !SYM_JOIN_CH.test(txt.charAt(endIdx));\n"
        "                        if (symPrevOk && symNextOk) tip = SYM_MAP[tok];\n"
        "                    } else {\n"
        "                        var prevOk = (idx === 0) || !WORD_CH.test(txt.charAt(idx - 1));\n"
        "                        var nextOk = (endIdx >= txt.length) || !WORD_CH.test(txt.charAt(endIdx));\n"
        "                        if (prevOk && nextOk) tip = ABBR_MAP[tok];\n"
        "                    }\n"
        "                    if (!tip) continue;\n"
        "                    if (idx > last) frag.appendChild(document.createTextNode(txt.slice(last, idx)));\n"
        "                    var span = document.createElement('span');\n"
        "                    span.className = 'edn-sym-tip';\n"
        "                    span.setAttribute('title', tip);\n"
        "                    span.textContent = tok;\n"
        "                    frag.appendChild(span);\n"
        "                    last = idx + tok.length;\n"
        "                    changed = true;\n"
        "                }\n"
        "                if (changed) {\n"
        "                    if (last < txt.length) frag.appendChild(document.createTextNode(txt.slice(last)));\n"
        "                    tn.parentNode.replaceChild(frag, tn);\n"
        "                }\n"
        "            }\n"
        "        } catch (e) {}\n"
        "    };\n"
        "    function scheduleTips() {\n"
        "        window._ednApplySymbolTooltips();\n"
        "        if (typeof setTimeout === 'function') setTimeout(window._ednApplySymbolTooltips, 40);\n"
        "    }\n"
        "    if (typeof document !== 'undefined') {\n"
        "        if (document.readyState === 'loading') {\n"
        "            document.addEventListener('DOMContentLoaded', scheduleTips);\n"
        "        } else {\n"
        "            scheduleTips();\n"
        "        }\n"
        "    }\n"
        "})();"
    )


_SYMBOL_TOOLTIPS_JS_CACHE = None


def get_symbol_tooltips_js() -> str:
    """Retourne le script JS mis en cache pour les infobulles symboles/abréviations."""
    global _SYMBOL_TOOLTIPS_JS_CACHE
    if _SYMBOL_TOOLTIPS_JS_CACHE is None:
        _SYMBOL_TOOLTIPS_JS_CACHE = _build_symbol_tooltips_js()
    return _SYMBOL_TOOLTIPS_JS_CACHE

ANKI_FLAGS = [
    ("flag1", "Rouge (Drapeau 1)"),
    ("flag2", "Orange (Drapeau 2)"),
    ("flag3", "Vert (Drapeau 3)"),
    ("flag4", "Bleu (Drapeau 4)"),
    ("flag5", "Rose (Drapeau 5)"),
    ("flag6", "Turquoise (Drapeau 6)"),
    ("flag7", "Violet (Drapeau 7)"),
]

FLAG_COLORS = {
    "flag1": {"name": "Rouge", "hex": "#E53E3E", "border": "#FCA5A5"},
    "flag2": {"name": "Orange", "hex": "#DD6B20", "border": "#FDBA74"},
    "flag3": {"name": "Vert", "hex": "#38A169", "border": "#86EFAC"},
    "flag4": {"name": "Bleu", "hex": "#3182CE", "border": "#93C5FD"},
    "flag5": {"name": "Rose", "hex": "#D53F8C", "border": "#F472B6"},
    "flag6": {"name": "Turquoise", "hex": "#00A3C4", "border": "#67E8F9"},
    "flag7": {"name": "Violet", "hex": "#805AD5", "border": "#D8B4FE"},
}


# ─────────────────────────────────────────────
#  Lecture / Écriture des préférences
# ─────────────────────────────────────────────

def _prefs_file() -> str:
    """Chemin vers le fichier JSON de préférences (dans le dossier profil)."""
    if mw.pm and mw.pm.name:
        return os.path.join(mw.pm.profileFolder(), "edn_card_prefs.json")
    return os.path.join(ADDON_PATH, "edn_card_prefs.json")


_CACHED_PREFS = None
_CACHED_PREFS_PATH = None
_CACHED_PREFS_MTIME = None


def load_prefs() -> dict:
    global _CACHED_PREFS, _CACHED_PREFS_PATH, _CACHED_PREFS_MTIME
    has_profile = bool(mw and getattr(mw, "pm", None) and mw.pm.name)
    if not has_profile:
        return dict(DEFAULT_PREFS)
    p = _prefs_file()
    try:
        if os.path.exists(p):
            mtime = os.path.getmtime(p)
            if (
                _CACHED_PREFS is not None
                and _CACHED_PREFS_PATH == p
                and _CACHED_PREFS_MTIME == mtime
            ):
                return dict(_CACHED_PREFS)
            with open(p, "r", encoding="utf-8") as f:
                _CACHED_PREFS = {**DEFAULT_PREFS, **json.load(f)}
            _CACHED_PREFS_PATH = p
            _CACHED_PREFS_MTIME = mtime
            return dict(_CACHED_PREFS)
    except Exception:
        pass
    return dict(DEFAULT_PREFS)


def _generate_dynamic_css(prefs: dict) -> str:
    """Génère le CSS dynamique pour les couleurs de rang, variables CSS et infobulles symboles."""
    css_parts = []
    if prefs.get("showRankBadge", False):
        color_a = prefs.get("rank_color_a", DEFAULT_PREFS["rank_color_a"])
        color_b = prefs.get("rank_color_b", DEFAULT_PREFS["rank_color_b"])
        color_c = prefs.get("rank_color_c", DEFAULT_PREFS["rank_color_c"])
        css_parts.append(f"""
        :root {{
            --edn-rang-a: {color_a};
            --edn-rang-b: {color_b};
            --edn-rang-c: {color_c};
        }}
        .bar.edn-rang-A, .barHider.edn-rang-A, .edn-rang-bar.edn-rang-A {{
            background-color: {color_a} !important;
        }}
        .edn-specialty-icons.edn-rang-A, .edn-tombe-stars.edn-rang-A {{
            border-color: {color_a} !important;
        }}
        .bar.edn-rang-B, .barHider.edn-rang-B, .edn-rang-bar.edn-rang-B {{
            background-color: {color_b} !important;
        }}
        .edn-specialty-icons.edn-rang-B, .edn-tombe-stars.edn-rang-B {{
            border-color: {color_b} !important;
        }}
        .bar.edn-rang-C, .barHider.edn-rang-C, .edn-rang-bar.edn-rang-C {{
            background-color: {color_c} !important;
        }}
        .edn-specialty-icons.edn-rang-C, .edn-tombe-stars.edn-rang-C {{
            border-color: {color_c} !important;
        }}
        """)

    if prefs.get("showSymbolTooltips", True):
        css_parts.append("""
        .edn-sym-tip {
            border-bottom: 1px dotted rgba(100, 116, 139, 0.55);
            cursor: help;
        }
        """)

    return "\n".join(css_parts)


def _write_prefs_to_media_folder(prefs: dict):
    try:
        if mw.col:
            media_dir = mw.col.media.dir()
            js_path = os.path.join(media_dir, "_edn_prefs.js")
            color_a = prefs.get("rank_color_a", DEFAULT_PREFS["rank_color_a"])
            color_b = prefs.get("rank_color_b", DEFAULT_PREFS["rank_color_b"])
            color_c = prefs.get("rank_color_c", DEFAULT_PREFS["rank_color_c"])
            show_rank = "true" if prefs.get("showRankBadge", False) else "false"
            show_tips = "true" if prefs.get("showSymbolTooltips", True) else "false"

            js_content = (
                f"var edn_prefs = {json.dumps(prefs, ensure_ascii=False)};\n"
                f"(function() {{\n"
                f"    if (typeof document === 'undefined') return;\n"
                f"    var cssText = '';\n"
                f"    if ({show_rank}) {{\n"
                f"        cssText += `:root {{ --edn-rang-a: {color_a}; --edn-rang-b: {color_b}; --edn-rang-c: {color_c}; }}` +\n"
                f"            `.bar.edn-rang-A, .barHider.edn-rang-A, .edn-rang-bar.edn-rang-A {{ background-color: {color_a} !important; }}` +\n"
                f"            `.edn-specialty-icons.edn-rang-A, .edn-tombe-stars.edn-rang-A {{ border-color: {color_a} !important; }}` +\n"
                f"            `.bar.edn-rang-B, .barHider.edn-rang-B, .edn-rang-bar.edn-rang-B {{ background-color: {color_b} !important; }}` +\n"
                f"            `.edn-specialty-icons.edn-rang-B, .edn-tombe-stars.edn-rang-B {{ border-color: {color_b} !important; }}` +\n"
                f"            `.bar.edn-rang-C, .barHider.edn-rang-C, .edn-rang-bar.edn-rang-C {{ background-color: {color_c} !important; }}` +\n"
                f"            `.edn-specialty-icons.edn-rang-C, .edn-tombe-stars.edn-rang-C {{ border-color: {color_c} !important; }}`;\n"
                f"    }}\n"
                f"    if ({show_tips}) {{\n"
                f"        cssText += '.edn-sym-tip {{ border-bottom: 1px dotted rgba(100, 116, 139, 0.55); cursor: help; }}';\n"
                f"    }}\n"
                f"    if (cssText) {{\n"
                f"        var s = document.getElementById('edn-dynamic-card-styles');\n"
                f"        if (!s) {{\n"
                f"            s = document.createElement('style');\n"
                f"            s.id = 'edn-dynamic-card-styles';\n"
                f"            document.head.appendChild(s);\n"
                f"        }}\n"
                f"        s.textContent = cssText;\n"
                f"    }}\n"
                f"}})();\n"
            )
            if prefs.get("showSymbolTooltips", True):
                js_content += "\n" + get_symbol_tooltips_js() + "\n"
            with open(js_path, "w", encoding="utf-8") as f:
                f.write(js_content)
            print(f"[EDN Card Styles] Prefs ecrites dans _edn_prefs.js")
    except Exception as e:
        print(f"[EDN Card Styles] Erreur ecriture _edn_prefs.js: {e}")


def save_prefs(prefs: dict):
    global _CACHED_PREFS, _CACHED_PREFS_PATH, _CACHED_PREFS_MTIME, _LAST_PUSHED_PREFS_JSON
    _CACHED_PREFS = dict(prefs)
    _LAST_PUSHED_PREFS_JSON = None
    try:
        p = _prefs_file()
        with open(p, "w", encoding="utf-8") as f:
            json.dump(prefs, f, ensure_ascii=False, indent=2)
        _CACHED_PREFS_PATH = p
        _CACHED_PREFS_MTIME = os.path.getmtime(p)
        # Également écrire dans le dossier média d'Anki pour les mobiles
        _write_prefs_to_media_folder(prefs)
    except Exception as e:
        print(f"[EDN Card Styles] Erreur sauvegarde: {e}")


# ─────────────────────────────────────────────
#  Injection localStorage dans le reviewer
# ─────────────────────────────────────────────

_LAST_PUSHED_PREFS_JSON = None


def _push_prefs_to_webview(card=None):
    """Écrit les préférences dans localStorage via eval JS et injecte isNewCard / isDifficultCard."""
    global _LAST_PUSHED_PREFS_JSON
    try:
        prefs = load_prefs()
        is_new_js = "false"
        is_diff_js = "false"
        lapses_val = 0
        
        target_card = card
        if target_card is None and mw and mw.reviewer and mw.reviewer.card:
            target_card = mw.reviewer.card
            
        if target_card is not None:
            reps = getattr(target_card, 'reps', 0)
            card_type = getattr(target_card, 'type', 0)
            queue = getattr(target_card, 'queue', 0)
            is_new = (reps == 0 and (card_type == 0 or queue == 0 or queue == 1))
            is_new_js = "true" if (is_new and prefs.get("virtualBlueFlagForNewCards", False)) else "false"
            
            lapses = getattr(target_card, 'lapses', 0)
            lapses_val = lapses
            again_threshold = prefs.get("flagAgainCount", 7)
            is_diff = (prefs.get("flagAgainEnabled", False) and lapses >= again_threshold)
            is_diff_js = "true" if is_diff else "false"

        prefs_json = json.dumps(prefs)
        storage_js = ""
        if prefs_json != _LAST_PUSHED_PREFS_JSON:
            _LAST_PUSHED_PREFS_JSON = prefs_json
            storage_js = (
                f"window.edn_prefs = {prefs_json}; "
                f"localStorage.setItem('edn_card_prefs', JSON.stringify({prefs_json}));"
            )

        tip_call = " if (window._ednApplySymbolTooltips) window._ednApplySymbolTooltips();" if prefs.get("showSymbolTooltips", True) else ""
        js = (
            f"window._ednIsNewCard = {is_new_js}; "
            f"window._ednIsDifficultCard = {is_diff_js}; "
            f"window._ednCardLapses = {lapses_val}; "
            f"{storage_js}"
            f"{tip_call}"
        )
        if mw and mw.reviewer and mw.reviewer.web:
            mw.reviewer.web.eval(js)
    except Exception as e:
        print(f"[EDN Card Styles] Erreur injection: {e}")


def _on_card_will_show(text: str, card, kind: str) -> str:
    """Injecte l'état is_new, is_difficult et le CSS dynamique dans le HTML de la carte avant son affichage."""
    try:
        # 1. Supprimer le script externe bloquant sur desktop pour éviter tout gel du reviewer
        if '_edn_prefs.js' in text:
            text = re.sub(r'<script\s+src=["\']_edn_prefs\.js["\']\s*>\s*</script>', '', text, flags=re.IGNORECASE)

        # 2. Éviter les injections redondantes si un autre module a déjà injecté les styles
        if "id='edn-dynamic-card-styles'" in text or 'id="edn-dynamic-card-styles"' in text:
            return text

        prefs = load_prefs()
        injections = []
        
        dynamic_css = _generate_dynamic_css(prefs)
        if dynamic_css:
            injections.append(f"<style id='edn-dynamic-card-styles'>{dynamic_css}</style>")
            
        reps = getattr(card, 'reps', 0)
        card_type = getattr(card, 'type', 0)
        queue = getattr(card, 'queue', 0)
        is_new = (reps == 0 and (card_type == 0 or queue == 0 or queue == 1))
        is_new_js = "true" if (is_new and prefs.get("virtualBlueFlagForNewCards", False)) else "false"
        
        lapses = getattr(card, 'lapses', 0)
        again_threshold = prefs.get("flagAgainCount", 7)
        is_diff = (prefs.get("flagAgainEnabled", False) and lapses >= again_threshold)
        is_diff_js = "true" if is_diff else "false"
        
        sentinel_tags = []
        if is_new and prefs.get("virtualBlueFlagForNewCards", False):
            sentinel_tags.append("<div id='ednVirtualFlagData' style='display:none;'>new</div>")
        if is_diff:
            sentinel_tags.append("<div id='ednDifficultFlagData' style='display:none;'>difficult</div>")
            
        injections.append(
            f"<script>"
            f"window.edn_prefs = {json.dumps(prefs)}; "
            f"window._ednIsNewCard = {is_new_js}; "
            f"window._ednIsDifficultCard = {is_diff_js}; "
            f"window._ednCardLapses = {lapses};"
            f"</script>"
        )
        if sentinel_tags:
            injections.append("".join(sentinel_tags))

        suffix = ""
        if prefs.get("showSymbolTooltips", True):
            suffix = f"<script>{get_symbol_tooltips_js()}</script>"

        if injections or suffix:
            return "".join(injections) + text + suffix
    except Exception as e:
        print(f"[EDN Card Styles] Erreur card_will_show: {e}")
    return text


def _on_reviewer_did_show_question(card) -> None:
    """Injecte les préférences au chargement de chaque question (recto)."""
    _push_prefs_to_webview(card)


# ─────────────────────────────────────────────
#  Dialog de réglages Cartes
# ─────────────────────────────────────────────

class NoWheelComboBox(QComboBox):
    """QComboBox qui ignore la molette de souris pour éviter les changements accidentels lors du défilement."""
    def wheelEvent(self, event):
        event.ignore()


class CardStylesDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        is_night = False
        try:
            from aqt.theme import theme_manager
            is_night = bool(theme_manager.night_mode)
        except Exception:
            try:
                is_night = bool(mw.theme_manager.night_mode)
            except Exception:
                pass

        muted_color = "#9ca3af" if is_night else "#64748b"
        tooltip_bg = "#0f172a" if is_night else "#feffc4"
        tooltip_text = "#f8fafc" if is_night else "#000000"
        tooltip_border = "#334155" if is_night else "#cbd5e1"
        self.setObjectName("ednCardStylesDialog")
        self.setWindowTitle("Réglages Cartes EDN")
        self.setMinimumWidth(420)
        self.setStyleSheet(f"""
            QToolTip, CustomLabel, QLabel[customTooltip="true"] {{
                background-color: {tooltip_bg};
                color: {tooltip_text};
                border: 1px solid {tooltip_border};
                border-radius: 6px;
                padding: 8px 12px;
                font-size: 12px;
            }}
        """)
        self.prefs = load_prefs()
        self._build_ui(is_night, muted_color)

    def _build_ui(self, is_night, muted_color):
        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        title = QLabel("<h3>Réglages visuels des cartes</h3>")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        desc = QLabel(
            "Ces réglages s'appliquent à toutes les cartes EDN. "
            "Ils sont persistants sur cet appareil (via localStorage).<br>"
            f"<small style='color:{muted_color}'>Rechargez la carte courante après modification.</small>"
        )
        desc.setWordWrap(True)
        desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(desc)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setFrameShadow(QFrame.Shadow.Sunken)
        layout.addWidget(sep)

        # Toggle 1 : Couleur de rang sur le premier champ
        self.cb_rank = QCheckBox("Colorer la barre d'icône du premier champ selon le rang")
        self.cb_rank.setChecked(self.prefs.get("showRankBadge", True))
        self.cb_rank.setToolTip(
            "Colore la barre verticale d'icône du premier champ en fonction du rang de la carte.\n"
            "Rouge = Rang A   Bleu = Rang B   Vert = Rang C   Gris = non classé"
        )
        layout.addWidget(self.cb_rank)

        rank_desc = QLabel(
            "  <small>La barre verticale d'icône (gauche) prend la couleur du rang.<br>"
            "  Rouge = Rang A (Essentiel) | Bleu = Rang B (Important) | Vert = Rang C.</small>"
        )
        rank_desc.setStyleSheet(f"color: {muted_color}; margin-left: 20px;")
        layout.addWidget(rank_desc)

        layout.addSpacing(8)

        # Toggle 2 : Pictogrammes de matière (Desktop)
        self.cb_icons = QCheckBox("Afficher les pictogrammes de matière sur cet ordinateur")
        self.cb_icons.setChecked(self.prefs.get("showSpecialtyIcon", True))
        self.cb_icons.setToolTip(
            "Affiche les icônes des matières médicales concernées par la carte,\n"
            "juste au-dessus du recto."
        )
        layout.addWidget(self.cb_icons)

        # Toggle 2b : Pictogrammes de matière (Mobile)
        self.cb_icons_mobile = QCheckBox("Afficher les pictogrammes de matière sur mobile")
        self.cb_icons_mobile.setChecked(self.prefs.get("showSpecialtyIconMobile", True))
        self.cb_icons_mobile.setToolTip(
            "Affiche les icônes des matières médicales concernées par la carte\n"
            "lorsque vous révisez sur mobile."
        )
        layout.addWidget(self.cb_icons_mobile)

        icons_desc = QLabel(
            "  <small>Ex : Cardiologie, Neurologie, Hématologie…<br>"
            "  Basé sur les tags de spécialité racine de la carte.</small>"
        )
        icons_desc.setStyleSheet(f"color: {muted_color}; margin-left: 20px;")
        layout.addWidget(icons_desc)

        layout.addSpacing(8)

        # Toggle 2b : Étoiles "tombé" (Desktop & Mobile)
        self.cb_tombe_stars = QCheckBox("Afficher les étoiles « tombé » sur cet ordinateur")
        self.cb_tombe_stars.setChecked(self.prefs.get("showTombeStars", True))
        self.cb_tombe_stars.setToolTip(
            "Affiche en haut à gauche des cartes (recto et verso) autant d'étoiles que d'occurrences\n"
            "d'annales où la carte est tombée (tag tombé::X-fois ; nombre maximal configurable, 3 par défaut ; sources dans Références)."
        )
        layout.addWidget(self.cb_tombe_stars)

        self.cb_tombe_stars_mobile = QCheckBox("Afficher les étoiles « tombé » sur mobile")
        self.cb_tombe_stars_mobile.setChecked(self.prefs.get("showTombeStarsMobile", True))
        self.cb_tombe_stars_mobile.setToolTip(
            "Affiche les étoiles « tombé » en haut à gauche des cartes lorsque vous révisez sur mobile."
        )
        layout.addWidget(self.cb_tombe_stars_mobile)

        max_stars_row = QHBoxLayout()
        max_stars_row.setContentsMargins(20, 0, 0, 0)
        max_stars_label = QLabel("Nombre maximal d'étoiles affichées :")
        self.spin_max_tombe_stars = QSpinBox()
        self.spin_max_tombe_stars.setRange(1, 20)
        self.spin_max_tombe_stars.setValue(int(self.prefs.get("maxTombeStars", 3)))
        self.spin_max_tombe_stars.setSuffix(" ★")
        self.spin_max_tombe_stars.setMaximumWidth(80)
        self.spin_max_tombe_stars.setToolTip(
            "Nombre maximal d'étoiles « tombé » affichées en haut à gauche des cartes (3 par défaut)."
        )
        max_stars_row.addWidget(max_stars_label)
        max_stars_row.addWidget(self.spin_max_tombe_stars)
        max_stars_row.addStretch()
        layout.addLayout(max_stars_row)

        def _update_tombe_stars_state():
            self.spin_max_tombe_stars.setEnabled(
                self.cb_tombe_stars.isChecked() or self.cb_tombe_stars_mobile.isChecked()
            )

        self.cb_tombe_stars.stateChanged.connect(lambda _s: _update_tombe_stars_state())
        self.cb_tombe_stars_mobile.stateChanged.connect(lambda _s: _update_tombe_stars_state())
        _update_tombe_stars_state()

        layout.addSpacing(8)

        # Toggle 3 : Encadrement selon drapeaux
        self.cb_flags = QCheckBox("Encadrer les cartes selon les drapeaux")
        self.cb_flags.setChecked(self.prefs.get("showFlagBorders", True))
        self.cb_flags.setToolTip(
            "Encadre la carte (recto et verso) de la couleur du drapeau Anki actif.\n"
            "Prend en charge les 7 drapeaux Anki (Rouge, Orange, Vert, Bleu, Rose, Turquoise, Violet)."
        )
        layout.addWidget(self.cb_flags)

        flags_desc = QLabel(
            "  <small>La bordure extérieure des sections hérite de la couleur du drapeau.<br>"
            "  Désactivez ce réglage pour conserver la bordure grise par défaut.</small>"
        )
        flags_desc.setStyleSheet(f"color: {muted_color}; margin-left: 20px;")
        layout.addWidget(flags_desc)

        # Toggle 3b : Drapeau virtuel pour les cartes inconnues (dépend de cb_flags)
        self.cb_virtual_flag = QCheckBox("    Drapeau virtuel pour les cartes inconnues")
        self.cb_virtual_flag.setChecked(self.prefs.get("virtualBlueFlagForNewCards", False))
        self.cb_virtual_flag.setToolTip(
            "Si activé, les cartes new (jamais vues) et suspendues affichent une bordure de couleur dans les previews.\n"
            "Nécessite que 'Encadrer les cartes selon les drapeaux' soit activé.\n"
            "Un flag Anki réel reste prioritaire sur ce flag virtuel."
        )
        layout.addWidget(self.cb_virtual_flag)

        # Conteneur pour le choix graphique des couleurs de drapeaux virtuels
        self.flag_colors_widget = QWidget()
        flag_colors_layout = QGridLayout(self.flag_colors_widget)
        flag_colors_layout.setContentsMargins(36, 4, 10, 4)
        flag_colors_layout.setHorizontalSpacing(10)
        flag_colors_layout.setVerticalSpacing(6)

        label_new = QLabel("Couleur cartes <b>New</b> :")
        self.combo_flag_new = QComboBox()
        for flag_id, label in ANKI_FLAGS:
            self.combo_flag_new.addItem(label, flag_id)
        current_new = self.prefs.get("virtual_flag_color_new", "flag4")
        idx_new = self.combo_flag_new.findData(current_new)
        if idx_new >= 0:
            self.combo_flag_new.setCurrentIndex(idx_new)

        label_sus = QLabel("Couleur cartes <b>Suspendues</b> :")
        self.combo_flag_sus = QComboBox()
        for flag_id, label in ANKI_FLAGS:
            self.combo_flag_sus.addItem(label, flag_id)
        current_sus = self.prefs.get("virtual_flag_color_suspended", "flag1")
        idx_sus = self.combo_flag_sus.findData(current_sus)
        if idx_sus >= 0:
            self.combo_flag_sus.setCurrentIndex(idx_sus)

        flag_colors_layout.addWidget(label_new, 0, 0)
        flag_colors_layout.addWidget(self.combo_flag_new, 0, 1)
        flag_colors_layout.addWidget(label_sus, 1, 0)
        flag_colors_layout.addWidget(self.combo_flag_sus, 1, 1)

        layout.addWidget(self.flag_colors_widget)

        self.cb_dual_flags_review = QCheckBox("    Double drapeau en révision : virtuel (50% gauche) + réel (50% droit)")
        self.cb_dual_flags_review.setChecked(self.prefs.get("reviewDualFlags", False))
        self.cb_dual_flags_review.setToolTip(
            "Pour les cartes ayant un drapeau réel ET un drapeau virtuel (nouvelle carte),\n"
            "divise l'encadrement en révision : drapeau virtuel à gauche (50%) et drapeau réel à droite (50%)."
        )
        layout.addWidget(self.cb_dual_flags_review)

        self.cb_preview_dual_flags = QCheckBox("    Double drapeau dans les aperçus : virtuel (50% gauche) + réel (50% droit)")
        self.cb_preview_dual_flags.setChecked(self.prefs.get("previewDualFlags", False))
        self.cb_preview_dual_flags.setToolTip(
            "Pour les cartes qui ont un drapeau réel ET un statut virtuel (nouvelle ou suspendue),\n"
            "divise l'encadrement en deux : drapeau virtuel à gauche (50%) et drapeau réel à droite (50%)."
        )
        layout.addWidget(self.cb_preview_dual_flags)

        def _update_virtual_flags_state():
            flags_enabled = self.cb_flags.isChecked()
            self.cb_virtual_flag.setEnabled(flags_enabled)
            vf_enabled = flags_enabled and self.cb_virtual_flag.isChecked()
            self.flag_colors_widget.setEnabled(vf_enabled)
            self.cb_dual_flags_review.setEnabled(vf_enabled)
            self.cb_preview_dual_flags.setEnabled(vf_enabled)

        self.cb_flags.stateChanged.connect(lambda state: _update_virtual_flags_state())
        self.cb_virtual_flag.stateChanged.connect(lambda state: _update_virtual_flags_state())
        _update_virtual_flags_state()

        virtual_flag_desc = QLabel(
            "      <small>Couleur utilisée pour les cartes sans drapeau ou en mode double drapeau.</small>"
        )
        virtual_flag_desc.setStyleSheet(f"color: {muted_color}; margin-left: 36px;")
        layout.addWidget(virtual_flag_desc)

        layout.addSpacing(8)

        # ── Groupe : Formatage visuel automatique ──
        sep_fmt = QFrame()
        sep_fmt.setFrameShape(QFrame.Shape.HLine)
        sep_fmt.setFrameShadow(QFrame.Shadow.Sunken)
        layout.addWidget(sep_fmt)

        fmt_title = QLabel("<b>Formatage visuel automatique</b>")
        layout.addWidget(fmt_title)

        fmt_desc = QLabel(
            "<small>Personnalisez ou désactivez les règles de mise en page automatique appliquées à vos cartes.</small>"
        )
        fmt_desc.setStyleSheet(f"color: {muted_color};")
        layout.addWidget(fmt_desc)

        self.cb_clean_duplicate_br = QCheckBox("Compresser les sauts de ligne multiples consécutifs")
        self.cb_clean_duplicate_br.setChecked(self.prefs.get("cleanDuplicateLineBreaks", True))
        self.cb_clean_duplicate_br.setToolTip(
            "Si activé (par défaut), remplace les suites de sauts de ligne consécutifs (<br><br>) par un saut unique.\n"
            "Si désactivé, préserve l'intégralité des sauts de ligne et lignes vides de vos cartes."
        )
        layout.addWidget(self.cb_clean_duplicate_br)

        self.cb_auto_lb_linked = QCheckBox("Saut de ligne automatique après chaque carte liée")
        self.cb_auto_lb_linked.setChecked(self.prefs.get("autoLineBreakLinkedCards", True))
        self.cb_auto_lb_linked.setToolTip(
            "Si activé, insère automatiquement un saut de ligne après chaque carte liée et nettoie les sauts en début/fin de section."
        )
        layout.addWidget(self.cb_auto_lb_linked)

        self.cb_auto_cap_fields = QCheckBox("Mettre en majuscule la première lettre des champs et des puces")
        self.cb_auto_cap_fields.setChecked(self.prefs.get("autoCapitalizeFields", True))
        self.cb_auto_cap_fields.setToolTip(
            "Si activé, met automatiquement en majuscule la première lettre de chaque champ et de chaque puce."
        )
        layout.addWidget(self.cb_auto_cap_fields)

        self.cb_auto_cap_linked = QCheckBox("Mettre en majuscule la première lettre des cartes liées")
        self.cb_auto_cap_linked.setChecked(self.prefs.get("autoCapitalizeLinkedCards", True))
        self.cb_auto_cap_linked.setToolTip(
            "Si activé, met automatiquement en majuscule le premier mot de chaque entrée de carte liée."
        )
        layout.addWidget(self.cb_auto_cap_linked)

        self.cb_clean_clipboard = QCheckBox("Nettoyer les styles de couleur et de fond au copier-coller")
        self.cb_clean_clipboard.setChecked(self.prefs.get("cleanClipboardFormatting", True))
        self.cb_clean_clipboard.setToolTip(
            "Si activé, supprime les couleurs et styles d'arrière-plan résiduels lors de la copie du texte d'une carte."
        )
        layout.addWidget(self.cb_clean_clipboard)

        self.cb_symbol_tooltips = QCheckBox("Infobulles explicatives au survol des symboles et abréviations")
        self.cb_symbol_tooltips.setChecked(self.prefs.get("showSymbolTooltips", True))
        self.cb_symbol_tooltips.setToolTip(
            "Entoure automatiquement les symboles (☐, ◊, ∀, ¬...) et abréviations médicales (PDCB, TMO, aTDM...)\n"
            "d'une infobulle explicative au survol de la souris pendant la révision."
        )
        layout.addWidget(self.cb_symbol_tooltips)

        layout.addSpacing(16)

        # Info note sentinelle
        sentinel_info = QLabel(
            "<small><b>Synchronisation multi-appareils :</b> les préférences sont sauvegardées "
            "localement et dans une note sentinelle (dans son champ personnel <b>Erreurs faites</b>). "
            "Elles seront chargées automatiquement sur les appareils mobiles lors de l'affichage.</small>"
        )
        sentinel_info.setWordWrap(True)
        if is_night:
            sentinel_info.setStyleSheet(
                "background: rgba(56, 189, 248, 0.12); border: 1px solid rgba(56, 189, 248, 0.3); border-radius: 4px; "
                "padding: 8px; color: #7dd3fc;"
            )
        else:
            sentinel_info.setStyleSheet(
                "background: #f0f4ff; border: 1px solid #c5d0e6; border-radius: 4px; "
                "padding: 8px; color: #1e293b;"
            )
        layout.addWidget(sentinel_info)

        layout.addSpacing(8)

        # Boutons
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        cancel_btn = QPushButton("Annuler")
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(cancel_btn)

        save_btn = QPushButton("Sauvegarder")
        save_btn.setDefault(True)
        save_btn.setStyleSheet("""
            QPushButton {
                background-color: #2c7bb6; color: white;
                padding: 8px 20px; border: none; border-radius: 5px;
                font-weight: bold;
            }
            QPushButton:hover { background-color: #1e5a8a; }
        """)
        save_btn.clicked.connect(self._save)
        btn_layout.addWidget(save_btn)

        layout.addLayout(btn_layout)

    def _save(self):
        self.prefs["showRankBadge"]     = self.cb_rank.isChecked()
        self.prefs["showSpecialtyIcon"] = self.cb_icons.isChecked()
        self.prefs["showSpecialtyIconMobile"] = self.cb_icons_mobile.isChecked()
        self.prefs["showTombeStars"] = self.cb_tombe_stars.isChecked()
        self.prefs["showTombeStarsMobile"] = self.cb_tombe_stars_mobile.isChecked()
        self.prefs["maxTombeStars"] = self.spin_max_tombe_stars.value()
        self.prefs["showFlagBorders"]   = self.cb_flags.isChecked()
        self.prefs["virtualBlueFlagForNewCards"] = self.cb_virtual_flag.isChecked()
        self.prefs["virtual_flag_color_new"] = self.combo_flag_new.currentData()
        self.prefs["virtual_flag_color_suspended"] = self.combo_flag_sus.currentData()
        self.prefs["reviewDualFlags"]   = self.cb_dual_flags_review.isChecked()
        self.prefs["previewDualFlags"]  = self.cb_preview_dual_flags.isChecked()
        self.prefs["cleanDuplicateLineBreaks"] = self.cb_clean_duplicate_br.isChecked()
        self.prefs["autoLineBreakLinkedCards"] = self.cb_auto_lb_linked.isChecked()
        self.prefs["autoCapitalizeFields"] = self.cb_auto_cap_fields.isChecked()
        self.prefs["autoCapitalizeLinkedCards"] = self.cb_auto_cap_linked.isChecked()
        self.prefs["cleanClipboardFormatting"] = self.cb_clean_clipboard.isChecked()
        self.prefs["showSymbolTooltips"] = self.cb_symbol_tooltips.isChecked()
        save_prefs(self.prefs)
        _push_prefs_to_webview()
        tooltip("Préférences cartes sauvegardées !")
        self.accept()


def open_card_styles_dialog():
    try:
        if __package__:
            from .settings_dialog import EDNSettingsDialog
        else:
            from settings_dialog import EDNSettingsDialog
        dlg = EDNSettingsDialog(mw, initial_tab=1)
        dlg.exec()
    except Exception:
        dlg = CardStylesDialog(mw)
        dlg.exec()


# ─────────────────────────────────────────────
#  Synchronisation multi-appareils via _edn_prefs.js
# ─────────────────────────────────────────────

def _sync_prefs_from_media_file():
    """
    Lit le fichier _edn_prefs.js dans le dossier média.
    N'écrase les préférences locales QUE si elles n'existent pas encore (premier démarrage/
    appareil sans JSON local). Si le JSON local existe, il est la source de vérité.
    """
    try:
        import re
        if not mw.col:
            return

        # Si le fichier JSON local existe déjà, il est prioritaire : on ne le remplace jamais.
        local_path = _prefs_file()
        if local_path and os.path.exists(local_path):
            return

        media_dir = mw.col.media.dir()
        js_path = os.path.join(media_dir, "_edn_prefs.js")
        if not os.path.exists(js_path):
            return

        with open(js_path, "r", encoding="utf-8") as f:
            content = f.read().strip()

        match = re.search(r"var\s+edn_prefs\s*=\s*(\{.*?\})\s*;?", content, re.DOTALL)
        if match:
            prefs_str = match.group(1)
            prefs = json.loads(prefs_str)
            if prefs:
                merged_prefs = {**DEFAULT_PREFS, **prefs}
                with open(local_path, "w", encoding="utf-8") as f:
                    json.dump(merged_prefs, f, ensure_ascii=False, indent=2)
                global _CACHED_PREFS
                _CACHED_PREFS = merged_prefs
                print(f"[EDN Card Styles] Prefs initialisees depuis _edn_prefs.js (premier demarrage)")
    except Exception as e:
        print(f"[EDN Card Styles] Erreur sync depuis _edn_prefs.js: {e}")


def setup_card_styles_menu():
    """Obsolète : Les réglages de cartes sont directement accessibles via Paramètres EDN."""
    pass

def _on_profile_opened():
    global _CACHED_PREFS, _CACHED_PREFS_PATH, _CACHED_PREFS_MTIME
    _CACHED_PREFS = None
    _CACHED_PREFS_PATH = None
    _CACHED_PREFS_MTIME = None
    # 1) Initialiser depuis _edn_prefs.js uniquement si le JSON local est absent (premier démarrage sur cet appareil)
    _sync_prefs_from_media_file()
    # 2) Toujours (ré)écrire le _edn_prefs.js depuis le JSON local — le JSON local est la source de vérité
    try:
        p = load_prefs()
        _write_prefs_to_media_folder(p)
    except Exception as e:
        print(f"[EDN Card Styles] Erreur ecriture demarrage: {e}")


def init_card_styles():
    """Initialise les hooks du reviewer."""
    if getattr(mw, "_edn_card_styles_hooks_registered", False):
        return
    mw._edn_card_styles_hooks_registered = True
    gui_hooks.reviewer_did_show_question.append(_on_reviewer_did_show_question)
    gui_hooks.card_will_show.append(_on_card_will_show)
    gui_hooks.profile_did_open.append(_on_profile_opened)
    gui_hooks.sync_did_finish.append(_sync_prefs_from_media_file)
    print("[EDN Card Styles] Hooks installes avec succes.")
