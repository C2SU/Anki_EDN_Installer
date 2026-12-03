# -*- coding: utf-8 -*-
"""
Anki EDN Editor Bullet Guide
Pre-populates an initial bullet point (<ul><li><br></li></ul>) in fields that
conventionally require bulleted lists (such as 'Verso' / 'Answer' in Basique,
and 'Description' in Syndrome / Semiologie) to guide card creators.
"""
from __future__ import annotations

import re
import weakref
from typing import Any, Optional, Sequence

from aqt import mw, gui_hooks
from aqt.editor import Editor
from anki.hooks import wrap
try:
    from .logger import log
    from .shared_menu import get_config
except (ImportError, ValueError):
    try:
        from Anki_EDN_Installer.logger import log
        from Anki_EDN_Installer.shared_menu import get_config
    except (ImportError, ValueError):
        from logger import log
        from shared_menu import get_config

BULLET_TARGET_FIELDS = {
    "verso",
    "answer",
    "description",
}
EMPTY_BULLET_PATTERNS = {
    "<ul><li><br></li></ul>",
    "<ul><li></li></ul>",
    "<ul><li>&nbsp;</li></ul>",
    "<div><ul><li><br></li></ul></div>",
    "<div><ul><li></li></ul></div>",
    "<ul><li><br/></li></ul>",
}

DEFAULT_INITIAL_BULLET = "<ul><li><br></li></ul>"


def is_bullet_guide_enabled() -> bool:
    """Check if the editor bullet guide is enabled in user settings."""
    cfg = get_config()
    return bool(cfg.get("auto_bullet_in_editor", True))


def is_cloze_note(note) -> bool:
    """Return True if note belongs to a cloze (texte à trous) note type."""
    if not note:
        return False
    try:
        nt = note.note_type() if hasattr(note, "note_type") else None
        if nt:
            # Anki note type model: 1 indicates MODEL_CLOZE
            if nt.get("type") == 1:
                return True
            name = nt.get("name", "").lower()
            if any(k in name for k in ("trou", "trous", "cloze")):
                return True
    except Exception:
        pass
    return False


def is_edn_notetype_for_bullets(note) -> bool:
    """Check if note belongs to an EDN notetype where bullet lists are standard.
    Excludes cloze (texte à trous) cards.
    """
    if not note:
        return False
    if is_cloze_note(note):
        return False
    try:
        nt = note.note_type() if hasattr(note, "note_type") else None
        if nt:
            name = nt.get("name", "").lower()
            if any(k in name for k in ("edn", "picat", "syndrome", "sémiologie", "semiologie", "basique")):
                return True
    except Exception:
        pass
    # Check tags
    tags = getattr(note, "tags", [])
    if any(t.lower().startswith(("edn", "ankicollab")) for t in tags):
        return True
    return False


def is_field_empty(content: str) -> bool:
    """Return True if content has no meaningful text."""
    if not content:
        return True
    cleaned = content.strip()
    if cleaned in ("", "<br>", "<div><br></div>", "<p><br></p>", "<p></p>"):
        return True
    # If media (images, audio, video) exists, it is not empty
    if re.search(r"<(img|audio|video|iframe|svg|canvas)\b", cleaned, re.IGNORECASE) or "[sound:" in cleaned:
        return False
    # Strip basic html tags and whitespace
    text_only = re.sub(r"<[^>]+>", "", cleaned)
    text_only = text_only.replace("&nbsp;", "").strip()
    return len(text_only) == 0


def _has_list_markup(content: str) -> bool:
    """Return True if content already contains HTML list markup."""
    if not content:
        return False
    return bool(re.search(r"<(?:ul|ol|li)\b", content, re.IGNORECASE))


def _is_note_already_initialized(editor: Editor, note: Any) -> bool:
    """Return True if this exact note instance was already initialized in this editor."""
    if not editor or note is None:
        return False
    ref = getattr(editor, "_edn_bullet_init_note_ref", None)
    if ref is not None:
        try:
            if ref() is note:
                return True
        except Exception:
            pass
    fallback_id = getattr(editor, "_edn_bullet_init_note_id", None)
    if fallback_id is not None and fallback_id == id(note):
        return True
    return False


def _mark_note_initialized(editor: Editor, note: Any) -> None:
    """Record that this note instance has been initialized by the bullet guide."""
    if not editor or note is None:
        return
    try:
        editor._edn_bullet_init_note_ref = weakref.ref(note)
        editor._edn_bullet_init_note_id = None
    except TypeError:
        editor._edn_bullet_init_note_ref = None
        editor._edn_bullet_init_note_id = id(note)


def strip_empty_list_items(html: str) -> str:
    """Remove ghost empty <li></li> items and leading/trailing empty list items.

    Preserves any <li> containing text, media, <kbd> links, or nested <ul>/<ol> lists.
    """
    if not html or not _has_list_markup(html):
        return html

    result = re.sub(r"<li(?:\s[^>]*)?>\s*</li>", "", html, flags=re.IGNORECASE)

    leading_re = re.compile(
        r"(<(?:ul|ol)(?:\s[^>]*)?>\s*)<li(?:\s[^>]*)?>(?:\s|<br\s*/?>|&nbsp;)*</li>",
        re.IGNORECASE,
    )
    trailing_re = re.compile(
        r"<li(?:\s[^>]*)?>(?:\s|<br\s*/?>|&nbsp;)*</li>(\s*</(?:ul|ol)>)",
        re.IGNORECASE,
    )
    while True:
        updated = leading_re.sub(r"\1", result)
        updated = trailing_re.sub(r"\1", updated)
        if updated == result:
            break
        result = updated

    if is_field_empty(result):
        return ""
    return result


def apply_initial_bullet_to_note(note, editor: Optional[Editor] = None) -> bool:
    """
    If note is an EDN note and target fields (Verso, Description, Answer) are empty,
    prefill them with an initial bullet list.
    """
    if not is_bullet_guide_enabled() or not note:
        return False

    if not is_edn_notetype_for_bullets(note):
        return False

    changed = False
    for fld_name in note.keys():
        if fld_name.strip().lower() in BULLET_TARGET_FIELDS:
            cur_val = note[fld_name]
            if not _has_list_markup(cur_val) and is_field_empty(cur_val):
                note[fld_name] = DEFAULT_INITIAL_BULLET
                changed = True

    return changed


def clean_empty_bullets_from_note(note) -> bool:
    """
    Before saving, clean fields that only contain empty bullet tags and strip
    ghost empty <li> items so blank fields remain blank and lists stay clean.
    """
    if not note:
        return False

    changed = False
    for fld_name in note.keys():
        if fld_name.strip().lower() in BULLET_TARGET_FIELDS:
            raw_val = note[fld_name] or ""
            cur_val = raw_val.strip()
            if cur_val in EMPTY_BULLET_PATTERNS or (_has_list_markup(cur_val) and is_field_empty(cur_val)):
                if note[fld_name] != "":
                    note[fld_name] = ""
                    changed = True
            elif _has_list_markup(cur_val):
                cleaned = strip_empty_list_items(raw_val)
                if cleaned != raw_val:
                    note[fld_name] = cleaned
                    changed = True

    return changed


def _clean_stray_empty_bullets_from_all_fields(note) -> bool:
    """Strip stray empty bullet placeholders copied into non-bullet notetypes (e.g. Cloze)."""
    if not note:
        return False

    changed = False
    for fld_name in note.keys():
        cur_val = (note[fld_name] or "").strip()
        if cur_val in EMPTY_BULLET_PATTERNS:
            note[fld_name] = ""
            changed = True
    return changed


def _handle_editor_note_init(editor: Editor, note: Any) -> None:
    """Initialize or sanitize bullet placeholders once per note instance in addMode."""
    if not getattr(editor, "addMode", False) or not note:
        return
    if _is_note_already_initialized(editor, note):
        return
    _mark_note_initialized(editor, note)
    if is_edn_notetype_for_bullets(note):
        apply_initial_bullet_to_note(note, editor)
    elif is_bullet_guide_enabled():
        _clean_stray_empty_bullets_from_all_fields(note)


def _on_editor_set_note(editor: Editor, note: Any = None, *args, **kwargs) -> None:
    """Hook called when Editor.set_note is invoked (e.g. in Add Cards dialog)."""
    try:
        _handle_editor_note_init(editor, note)
    except Exception as e:
        log(f"[editor_bullet_guide] Erreur set_note: {e}")


def _on_editor_load_note(editor: Editor, *args, **kwargs) -> None:
    """Hook called before Editor.loadNote is invoked (e.g. when switching notetypes in Add Cards)."""
    try:
        _handle_editor_note_init(editor, getattr(editor, "note", None))
    except Exception as e:
        log(f"[editor_bullet_guide] Erreur load_note: {e}")


def _on_editor_will_load_note(js: str, note: Any, editor: Editor) -> str:
    """Inject editor-side JavaScript to guide list creation upon field focus in addMode."""
    if (
        not is_bullet_guide_enabled()
        or not getattr(editor, "addMode", False)
        or not is_edn_notetype_for_bullets(note)
    ):
        reset_js = (
            "(function(){try{"
            "window._ednBulletTargetIndices=[];"
            "window._ednBulletLoadSeq=(window._ednBulletLoadSeq||0)+1;"
            "}catch(e){}})();"
        )
        return js + "\n" + reset_js

    import json
    target_indices = []
    try:
        for idx, fld_name in enumerate(note.keys()):
            if fld_name.strip().lower() in BULLET_TARGET_FIELDS:
                target_indices.append(idx)
    except Exception:
        pass

    target_json = json.dumps(target_indices)

    # Client-side listener: When focusing an empty target field (Verso, Description)
    # in AddCards for the first time on this note load, initialize an unordered list.
    bullet_js = f"""
    (function() {{
        try {{
            window._ednBulletTargetIndices = {target_json};
            window._ednBulletLoadSeq = (window._ednBulletLoadSeq || 0) + 1;

            function findEditable(container) {{
                var rte = container.querySelector('.rich-text-editable');
                if (rte && rte.shadowRoot) {{
                    var shadowEd = rte.shadowRoot.querySelector('anki-editable[contenteditable="true"], [contenteditable="true"]');
                    if (shadowEd) return shadowEd;
                }}
                var fallback = container.querySelector('anki-editable[contenteditable="true"], .rich-text-editable[contenteditable="true"]');
                if (fallback && fallback.closest && fallback.closest('.CodeMirror')) {{
                    return null;
                }}
                return fallback;
            }}

            function attachBulletGuides() {{
                var indices = window._ednBulletTargetIndices;
                if (!Array.isArray(indices) || indices.length === 0) return;

                indices.forEach(function(idx) {{
                    var container = document.querySelector('.field-container[data-index="' + idx + '"]');
                    if (!container) return;
                    var editable = findEditable(container);
                    if (!editable || editable._ednBulletHooked) return;
                    editable._ednBulletHooked = true;

                    function markTouched() {{
                        editable._ednBulletTouchedSeq = window._ednBulletLoadSeq;
                    }}

                    editable.addEventListener("input", markTouched);
                    editable.addEventListener("keydown", function(ev) {{
                        if (ev.key === "Backspace" || ev.key === "Delete" || ev.key === "Enter") {{
                            markTouched();
                        }}
                    }});

                    editable.addEventListener("focus", function() {{
                        var curIndices = window._ednBulletTargetIndices;
                        if (!Array.isArray(curIndices) || curIndices.indexOf(idx) === -1) return;
                        if (editable._ednBulletTouchedSeq === window._ednBulletLoadSeq) return;
                        var root = editable.getRootNode ? editable.getRootNode() : document;
                        if (root && root.activeElement !== editable) return;

                        var text = (editable.textContent || "").replace(/\\u200b|\\u00a0/g, "").trim();
                        if (text !== "") return;
                        if (editable.querySelector("ul, ol, li, img, audio, video, iframe, svg, canvas, kbd")) return;
                        if ((editable.innerHTML || "").indexOf("[sound:") !== -1) return;

                        document.execCommand("insertUnorderedList", false, null);
                        editable._ednBulletTouchedSeq = window._ednBulletLoadSeq;
                    }});
                }});
            }}
            attachBulletGuides();
            setTimeout(attachBulletGuides, 100);
            setTimeout(attachBulletGuides, 300);
        }} catch(e) {{}}
    }})();
    """
    return js + "\n" + bullet_js


def _on_add_cards_will_add_note(*args, **kwargs) -> Any:
    """Clean empty bullet tags before card creation.

    Anki filter hook signature: (problem: str | None, note: Note) -> str | None.
    If note is valid, returns problem (typically None).
    If note was already rejected by a prior filter, preserves problem.
    """
    problem: Optional[str] = None
    note: Any = None

    if len(args) >= 2:
        problem = args[0]
        note = args[1]
    elif len(args) == 1:
        arg = args[0]
        if hasattr(arg, "fields") or hasattr(arg, "note_type") or hasattr(arg, "keys"):
            note = arg
        elif isinstance(arg, str):
            problem = arg

    if "note" in kwargs:
        note = kwargs["note"]
    if "problem" in kwargs:
        problem = kwargs["problem"]

    # If already rejected by a prior hook, do not interfere
    if problem is not None:
        return problem

    try:
        if note:
            clean_empty_bullets_from_note(note)
    except Exception as e:
        log(f"[editor_bullet_guide] Erreur will_add_note: {e}")

    return problem


def init_editor_bullet_guide_hooks() -> None:
    """Register all hooks for the editor bullet guide."""
    Editor.set_note = wrap(Editor.set_note, _on_editor_set_note, "before")
    Editor.loadNote = wrap(Editor.loadNote, _on_editor_load_note, "before")
    gui_hooks.editor_will_load_note.append(_on_editor_will_load_note)
    gui_hooks.add_cards_will_add_note.append(_on_add_cards_will_add_note)
    log("[editor_bullet_guide] Module de guidage des puces initialise.")
