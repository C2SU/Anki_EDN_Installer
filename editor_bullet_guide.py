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


def _strip_empty_containers_and_items(html: str) -> str:
    """Remove empty <li> items and empty <ul>/<ol> containers."""
    result = re.sub(r"<li(?:\s[^>]*)?>\s*</li>", "", html, flags=re.IGNORECASE)

    leading_re = re.compile(
        r"(<(?:ul|ol)(?:\s[^>]*)?>\s*)<li(?:\s[^>]*)?>(?:\s|<br\s*/?>|&nbsp;)*</li>",
        re.IGNORECASE,
    )
    trailing_re = re.compile(
        r"<li(?:\s[^>]*)?>(?:\s|<br\s*/?>|&nbsp;)*</li>(\s*</(?:ul|ol)>)",
        re.IGNORECASE,
    )
    empty_list_re = re.compile(
        r"<(ul|ol)(?:\s[^>]*)?>(?:\s|<br\s*/?>|&nbsp;)*</\1>",
        re.IGNORECASE,
    )
    while True:
        updated = leading_re.sub(r"\1", result)
        updated = trailing_re.sub(r"\1", updated)
        updated = empty_list_re.sub("", updated)
        if updated == result:
            break
        result = updated
    return result


_LIST_TAG_TOKEN_RE = re.compile(r"<(/?)(ul|ol|li)\b[^>]*>", re.IGNORECASE)
_TRIVIAL_WS_RE = re.compile(r"^(?:\s|<br\s*/?>|&nbsp;)*$", re.IGNORECASE)


def _find_matching_close_tag(html: str, search_from: int, tag_name: str) -> Optional[tuple[int, int]]:
    """Find the matching closing </tag_name> starting after an opening tag."""
    depth = 1
    target = tag_name.lower()
    for match in _LIST_TAG_TOKEN_RE.finditer(html, search_from):
        if match.group(2).lower() != target:
            continue
        if match.group(1) == "/":
            depth -= 1
            if depth == 0:
                return match.start(), match.end()
        else:
            depth += 1
    return None


def _normalize_orphan_nested_lists(html: str) -> str:
    """Normalize <li><ul>...</ul></li> double-bullet wrappers using a balanced scanner."""
    pos = 0
    while True:
        li_match = re.search(r"<li\b[^>]*>", html[pos:], re.IGNORECASE)
        if not li_match:
            return html
        li_start = pos + li_match.start()
        li_open_end = pos + li_match.end()
        li_close = _find_matching_close_tag(html, li_open_end, "li")
        if not li_close:
            return html
        li_close_start, li_close_end = li_close

        inner = html[li_open_end:li_close_start]
        lead_match = re.match(r"^(?:\s|<br\s*/?>|&nbsp;)*<(ul|ol)\b[^>]*>", inner, re.IGNORECASE)
        if lead_match:
            sub_tag = lead_match.group(1).lower()
            sub_open_start = inner.lower().find("<" + sub_tag)
            sub_open_end = lead_match.end()
            sub_close = _find_matching_close_tag(inner, sub_open_end, sub_tag)
            if sub_close and _TRIVIAL_WS_RE.match(inner[sub_close[1]:]):
                sub_list = inner[sub_open_start:sub_close[1]]
                before = html[:li_start]

                # Case A: Preceded by a sibling <li>...</li> -> move nested list inside it
                prev_li_close = re.search(r"</li>((?:\s|<br\s*/?>|&nbsp;)*)$", before, re.IGNORECASE)
                if prev_li_close:
                    insert_at = prev_li_close.start()
                    html = (
                        html[:insert_at]
                        + sub_list
                        + html[insert_at:li_start]
                        + html[li_close_end:]
                    )
                    pos = 0
                    continue

                # Case B: At the start of a matching parent <ul>/<ol> -> unwrap redundant <li><ul...>
                parent_open = re.search(
                    r"<(ul|ol)\b[^>]*>(?:\s|<br\s*/?>|&nbsp;)*$",
                    before,
                    re.IGNORECASE,
                )
                if parent_open and parent_open.group(1).lower() == sub_tag:
                    sub_inner = inner[sub_open_end:sub_close[0]]
                    html = html[:li_start] + sub_inner + html[li_close_end:]
                    pos = 0
                    continue

        pos = li_open_end


def strip_empty_list_items(html: str) -> str:
    """Remove ghost empty <li></li> items, empty <ul>/<ol>, and orphan double-bullet wrappers.

    Preserves any <li> containing text, media, <kbd> links, or nested <ul>/<ol> lists.
    """
    if not html or not _has_list_markup(html):
        return html

    result = html
    for _ in range(10):
        updated = _strip_empty_containers_and_items(result)
        updated = _normalize_orphan_nested_lists(updated)
        updated = _strip_empty_containers_and_items(updated)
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


def _clean_stray_empty_bullets_from_all_fields(note, exclude_target_fields: bool = False) -> bool:
    """Strip stray empty bullet placeholders copied into non-bullet notetypes or non-target fields."""
    if not note:
        return False

    changed = False
    for fld_name in note.keys():
        if exclude_target_fields and fld_name.strip().lower() in BULLET_TARGET_FIELDS:
            continue
        cur_val = (note[fld_name] or "").strip()
        if cur_val in EMPTY_BULLET_PATTERNS:
            note[fld_name] = ""
            changed = True
    return changed


def _handle_editor_note_init(editor: Editor, note: Any) -> None:
    """Sanitize stray empty bullet placeholders once per note instance in addMode.

    Note: Eager Python pre-fill of Verso/Description is intentionally avoided so
    pasting HTML lists, switching notetypes, or leaving fields blank never creates
    double bullets or premature dirty state; JS inserts the first bullet lazily
    on first typed character instead.
    """
    if not getattr(editor, "addMode", False) or not note:
        return
    if _is_note_already_initialized(editor, note):
        return
    _mark_note_initialized(editor, note)
    if is_bullet_guide_enabled():
        _clean_stray_empty_bullets_from_all_fields(
            note,
            exclude_target_fields=is_edn_notetype_for_bullets(note),
        )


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
    """Inject editor-side JavaScript to start a bullet list lazily on first typed character."""
    if (
        not is_bullet_guide_enabled()
        or not getattr(editor, "addMode", False)
        or not is_edn_notetype_for_bullets(note)
    ):
        reset_js = (
            "(function(){try{"
            "window._ednBulletTargetIndices=[];"
            "window._ednBulletNoteKey=\"\";"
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

    nt_id_or_name = ""
    try:
        nt = note.note_type() if hasattr(note, "note_type") else None
        if isinstance(nt, dict):
            nt_id_or_name = str(nt.get("id") or nt.get("name") or "")
    except Exception:
        pass

    target_json = json.dumps(target_indices)
    note_key_json = json.dumps(f"{id(note)}:{nt_id_or_name}")

    # Client-side listener: Lazily wrap an empty target field (Verso, Description)
    # in <ul><li></li></ul> only when the user actually types text (beforeinput
    # insertText / compositionstart), never on focus or paste.
    bullet_js = f"""
    (function() {{
        try {{
            window._ednBulletTargetIndices = {target_json};
            window._ednBulletNoteKey = {note_key_json};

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

            function getFieldIndex(editable) {{
                var root = editable.getRootNode ? editable.getRootNode() : document;
                var host = (root && root.host) ? root.host : editable;
                var container = host && host.closest ? host.closest('.field-container[data-index]') : null;
                if (!container && editable.closest) {{
                    container = editable.closest('.field-container[data-index]');
                }}
                if (!container) return -1;
                var idx = parseInt(container.getAttribute('data-index'), 10);
                return isNaN(idx) ? -1 : idx;
            }}

            function maybeStartBulletList(editable) {{
                var curIndices = window._ednBulletTargetIndices;
                if (!Array.isArray(curIndices) || curIndices.length === 0) return;
                var noteKey = window._ednBulletNoteKey || "";
                if (!noteKey || editable._ednBulletTouchedKey === noteKey) return;
                var idx = getFieldIndex(editable);
                if (curIndices.indexOf(idx) === -1) return;

                var root = editable.getRootNode ? editable.getRootNode() : document;
                if (root && root.activeElement !== editable) return;

                var text = (editable.textContent || "").replace(/\\u200b|\\u00a0/g, "").trim();
                if (text !== "") return;
                if (editable.querySelector("ul, ol, li, img, audio, video, iframe, svg, canvas, kbd")) return;
                if ((editable.innerHTML || "").indexOf("[sound:") !== -1) return;

                editable._ednBulletTouchedKey = noteKey;
                var ul = document.createElement("ul");
                var li = document.createElement("li");
                ul.appendChild(li);
                editable.innerHTML = "";
                editable.appendChild(ul);

                var sel = (root && typeof root.getSelection === "function")
                    ? root.getSelection()
                    : window.getSelection();
                if (sel) {{
                    var range = document.createRange();
                    range.setStart(li, 0);
                    range.collapse(true);
                    sel.removeAllRanges();
                    sel.addRange(range);
                }}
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
                        if (window._ednBulletNoteKey) {{
                            editable._ednBulletTouchedKey = window._ednBulletNoteKey;
                        }}
                    }}

                    editable.addEventListener("paste", markTouched);
                    editable.addEventListener("input", markTouched);
                    editable.addEventListener("keydown", function(ev) {{
                        if (ev.key === "Backspace" || ev.key === "Delete" || ev.key === "Enter") {{
                            markTouched();
                        }}
                    }});
                    editable.addEventListener("beforeinput", function(ev) {{
                        if (!ev || ev.inputType !== "insertText") return;
                        if (!ev.data || /^[\\r\\n]+$/.test(ev.data)) return;
                        maybeStartBulletList(editable);
                    }});
                    editable.addEventListener("compositionstart", function() {{
                        maybeStartBulletList(editable);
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
