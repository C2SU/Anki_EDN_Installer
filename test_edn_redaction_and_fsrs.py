# -*- coding: utf-8 -*-
"""
Tests for EDN Redaction tools (Symbols Importer, Editor Bullet Guide, Quick Tagger)
and improved FSRS notifications (configurable timer, optimal 1-week logic).
"""
import os
import sys
import time
import pytest
from unittest.mock import MagicMock, patch

# Ensure addon directory is in sys.path
ADDON_DIR = os.path.dirname(os.path.abspath(__file__))
if ADDON_DIR not in sys.path:
    sys.path.insert(0, ADDON_DIR)

from Anki_EDN_Installer.symbols_importer import (
    load_edn_symbols_from_csv,
    get_raccourcis_csv_path,
    import_edn_symbols,
    is_symbols_addon_installed,
)
from Anki_EDN_Installer.editor_bullet_guide import (
    is_cloze_note,
    is_edn_notetype_for_bullets,
    is_field_empty,
    strip_empty_list_items,
    apply_initial_bullet_to_note,
    clean_empty_bullets_from_note,
    _on_editor_set_note,
    _on_editor_load_note,
    _on_editor_will_load_note,
    _on_add_cards_will_add_note,
    BULLET_TARGET_FIELDS,
    DEFAULT_INITIAL_BULLET,
)
from Anki_EDN_Installer.quick_tagger import (
    clean_tag_name,
    get_quick_tag_shortcut,
    DEFAULT_TAG_SHORTCUT,
)
from Anki_EDN_Installer.fsrs import (
    get_effective_interval_days,
    record_optimization,
    format_timestamp,
    get_last_fsrs_optimization_timestamp,
    OPTIMAL_DETECTED_INTERVAL_DAYS,
)
from Anki_EDN_Installer.setup_assistant import (
    detect_edn_symbols_status,
    apply_edn_symbols_import,
)


# =============================================================================
# 1. Tests Symbols Importer & raccourcis.csv
# =============================================================================

def test_raccourcis_csv_exists_and_loads():
    """Verify that raccourcis.csv is properly bundled and parses > 100 entries."""
    path = get_raccourcis_csv_path()
    assert os.path.isfile(path), f"raccourcis.csv not found at {path}"
    symbols = load_edn_symbols_from_csv()
    assert len(symbols) >= 150
    # Verify key medical abbreviations
    keys = {k: v for k, v in symbols}
    assert "-->" in keys
    assert "//>" in keys
    assert "+/-" in keys or ":+/-:" in keys


def test_symbols_import_into_database():
    """Verify importing into an in-memory or mock collection database."""
    class MockDb:
        def __init__(self):
            self.tables = set()
            self.rows = []

        def execute(self, query, *args):
            q = query.strip().upper()
            if "CREATE TABLE" in q:
                self.tables.add("ins_symbols")
            elif "INSERT INTO" in q:
                self.rows.append((args[0], args[1]))
            elif "UPDATE" in q:
                val, key = args[0], args[1]
                self.rows = [(k, val if k == key else v) for k, v in self.rows]

        def all(self, query):
            return list(self.rows)

        def first(self, query):
            if "ins_symbols" in self.tables:
                return ("ins_symbols",)
            return None

    mock_mw = MagicMock()
    mock_mw.col.db = MockDb()

    with patch("Anki_EDN_Installer.symbols_importer.mw", mock_mw), \
         patch("Anki_EDN_Installer.symbols_importer.save_config"):
        ok, msg, changed = import_edn_symbols(force=True)
        assert ok is True
        assert changed >= 150
        assert "ins_symbols" in mock_mw.col.db.tables


# =============================================================================
# 2. Tests Editor Bullet Guide
# =============================================================================

class DummyNote:
    def __init__(self, notetype_name: str, fields: dict, tags=None):
        self._notetype_name = notetype_name
        self.fields_dict = dict(fields)
        self.tags = tags or []

    def note_type(self):
        return {"name": self._notetype_name}

    def keys(self):
        return list(self.fields_dict.keys())

    def items(self):
        return list(self.fields_dict.items())

    def __getitem__(self, key):
        return self.fields_dict.get(key, "")

    def __setitem__(self, key, value):
        self.fields_dict[key] = value


def test_is_edn_notetype_for_bullets():
    """Check detection of notetypes needing bullet list guidance."""
    n_basic_edn = DummyNote("Basique-EDN-Picat-8b691", {"Recto": "", "Verso": ""})
    assert is_edn_notetype_for_bullets(n_basic_edn) is True

    n_syndrome = DummyNote("Syndrome-EDN-Picat-a47eb", {"Nom": "", "Description": ""})
    assert is_edn_notetype_for_bullets(n_syndrome) is True

    n_semio = DummyNote("Sémiologie-EDN-Picat-f482c", {"Nom": "", "Description": ""})
    assert is_edn_notetype_for_bullets(n_semio) is True

    # Cloze / Texte à trous notes should NOT propose bullets even with EDN tags/name
    n_cloze_edn = DummyNote("Texte à trous-EDN-Picat-918aa", {"Texte": "", "Infos supplémentaires": ""}, tags=["EDN::Item"])
    assert is_cloze_note(n_cloze_edn) is True
    assert is_edn_notetype_for_bullets(n_cloze_edn) is False

    n_generic = DummyNote("Basic", {"Front": "", "Back": ""})
    assert is_edn_notetype_for_bullets(n_generic) is False


def test_apply_initial_bullet_to_note():
    """Verify pre-populating empty target fields (Verso, Description) with bullets."""
    note = DummyNote(
        "Basique-EDN-Picat-8b691",
        {"Recto": "Question text", "Verso": "", "Infos supplémentaires": "", "Erreurs faites": ""}
    )
    changed = apply_initial_bullet_to_note(note)
    assert changed is True
    assert note["Verso"] == DEFAULT_INITIAL_BULLET
    # Recto should not be modified
    assert note["Recto"] == "Question text"
    # Infos supplémentaires should never receive bullets on any note type
    assert note["Infos supplémentaires"] == ""
    # Personal field should not be modified
    assert note["Erreurs faites"] == ""


def test_clean_empty_bullets_from_note():
    """Verify stripping empty bullet markup before saving."""
    note = DummyNote(
        "Basique-EDN-Picat-8b691",
        {"Recto": "Test", "Verso": "<ul><li><br></li></ul>"}
    )
    changed = clean_empty_bullets_from_note(note)
    assert changed is True
    assert note["Verso"] == ""

    # If user actually wrote content, it must not be stripped
    note_with_text = DummyNote(
        "Basique-EDN-Picat-8b691",
        {"Recto": "Test", "Verso": "<ul><li>Ratio < 1.2</li></ul>"}
    )
    changed = clean_empty_bullets_from_note(note_with_text)
    assert changed is False
    assert "Ratio < 1.2" in note_with_text["Verso"]


def test_is_field_empty_preserves_media():
    """Verify that images and sounds are not treated as empty fields."""
    assert is_field_empty('<img src="paste-12345.png">') is False
    assert is_field_empty('<div><img src="scan.jpg"></div>') is False
    assert is_field_empty('[sound:rec123.mp3]') is False
    assert is_field_empty('<ul><li><img src="radio.png"></li></ul>') is False
    assert is_field_empty('   ') is True
    assert is_field_empty('<div><br></div>') is True


def test_on_add_cards_will_add_note_anki_filter_signature():
    """Verify Anki gui_hooks.add_cards_will_add_note compatibility (problem, note)."""
    # 1. Normal addition: problem is None, empty bullets cleaned, returns None
    note = DummyNote(
        "Basique-EDN-Picat-8b691",
        {"Recto": "Question", "Verso": "<ul><li><br></li></ul>"}
    )
    result = _on_add_cards_will_add_note(None, note)
    assert result is None  # Must NOT return note object, as truthy value signals rejection in Anki
    assert note["Verso"] == ""  # Empty bullets cleaned

    # 2. Existing rejection: problem is a string, preserved without change
    note2 = DummyNote(
        "Basique-EDN-Picat-8b691",
        {"Recto": "", "Verso": "Content"}
    )
    result2 = _on_add_cards_will_add_note("Premier champ vide", note2)
    assert result2 == "Premier champ vide"

    # 3. Media in Verso: must not be wiped out
    note_media = DummyNote(
        "Basique-EDN-Picat-8b691",
        {"Recto": "Question", "Verso": '<img src="radio.png">'}
    )
    result3 = _on_add_cards_will_add_note(None, note_media)
    assert result3 is None
    assert note_media["Verso"] == '<img src="radio.png">'


def test_apply_initial_bullet_does_not_overwrite_existing_list():
    """Existing <ul>/<ol>/<li> markup (even empty) must never be overwritten."""
    note_populated = DummyNote(
        "Basique-EDN-Picat-8b691",
        {"Recto": "Q", "Verso": "<ul><li>CAR-T cells</li><li>IL-2</li></ul>"}
    )
    assert apply_initial_bullet_to_note(note_populated) is False
    assert note_populated["Verso"] == "<ul><li>CAR-T cells</li><li>IL-2</li></ul>"

    note_empty_ol = DummyNote(
        "Basique-EDN-Picat-8b691",
        {"Recto": "Q", "Verso": "<ol><li><br></li></ol>"}
    )
    assert apply_initial_bullet_to_note(note_empty_ol) is False
    assert note_empty_ol["Verso"] == "<ol><li><br></li></ol>"


def test_repeated_load_note_does_not_reinsert_bullet_after_user_clears():
    """Editor set_note / loadNote must not eagerly pre-fill Verso or re-insert on reload."""
    editor = MagicMock()
    editor.addMode = True
    editor._edn_bullet_init_note_ref = None
    editor._edn_bullet_init_note_id = None

    note = DummyNote(
        "Basique-EDN-Picat-8b691",
        {"Recto": "Question", "Verso": "", "Infos supplémentaires": "<ul><li><br></li></ul>"},
    )
    editor.note = note

    with patch("Anki_EDN_Installer.editor_bullet_guide.is_bullet_guide_enabled", return_value=True):
        _on_editor_set_note(editor, note)
        assert note["Verso"] == ""
        assert note["Infos supplémentaires"] == ""

        # Editor reloads the same note instance (e.g. after focus/save/update)
        _on_editor_load_note(editor)
        assert note["Verso"] == ""


def test_notetype_switch_to_cloze_cleans_stray_empty_bullet():
    """Switching from Basique to Texte à trous (Cloze) in addMode cleans stray empty bullets."""
    editor = MagicMock()
    editor.addMode = True
    editor._edn_bullet_init_note_ref = None
    editor._edn_bullet_init_note_id = None

    # Simulate Anki's on_notetype_change copying Verso's empty bullet into Cloze's Infos supplémentaires
    cloze_note = DummyNote(
        "Texte à trous-EDN-Picat-918aa",
        {"Texte": "{{c1::Test}}", "Infos supplémentaires": "<ul><li><br></li></ul>"},
        tags=["EDN::Item"],
    )
    editor.note = cloze_note

    with patch("Anki_EDN_Installer.editor_bullet_guide.is_bullet_guide_enabled", return_value=True):
        _on_editor_load_note(editor)
        assert cloze_note["Infos supplémentaires"] == ""


def test_strip_empty_list_items_and_clean_ghost_bullets():
    """Ghost empty <li></li> and leading/trailing empty <li><br></li> are stripped on save."""
    # Exact pattern seen in session s_10153b at 14:34:58
    ghost_html = "<ul><li></li><li>CAR-T cells</li><li>IL-2</li></ul>"
    assert strip_empty_list_items(ghost_html) == "<ul><li>CAR-T cells</li><li>IL-2</li></ul>"

    # Leading & trailing empty <li><br></li>
    br_html = "<ul><li><br></li><li>Item 1</li><li>&nbsp;</li></ul>"
    assert strip_empty_list_items(br_html) == "<ul><li>Item 1</li></ul>"

    # Nested list inside a non-empty parent <li> must be preserved
    nested_html = "<ul><li>Médicaments<ul><li>CAR-T cells</li><li>IL-2</li></ul></li></ul>"
    assert strip_empty_list_items(nested_html) == nested_html

    # Media, <kbd> links, <sub>/<sup>, and '<' math comparisons must be preserved
    media_kbd_html = '<ul><li><img src="x.png"></li><li><kbd class="clickable_cards">123</kbd></li><li>PKD<sub>1</sub> &amp; Ca<sup>2+</sup> Ratio < 1.2</li></ul>'
    assert strip_empty_list_items(media_kbd_html) == media_kbd_html

    # Double-bullet wrapper after sibling <li> moves nested list inside preceding <li>
    double_after_sibling = "<ul><li>α FdR</li><li><ul><li>HTA</li><li>Tabac</li></ul></li></ul>"
    assert strip_empty_list_items(double_after_sibling) == "<ul><li>α FdR<ul><li>HTA</li><li>Tabac</li></ul></li></ul>"

    # Double-bullet wrapper at list start (paste-into-bullet) unwraps redundant outer <li><ul>
    double_at_start = "<ul><li><ul><li>HTA</li><li>Tabac</li></ul></li></ul>"
    assert strip_empty_list_items(double_at_start) == "<ul><li>HTA</li><li>Tabac</li></ul>"

    # Empty nested <ul><li><br></li></ul> is removed without leaving empty <ul></ul>
    empty_nested = "<ul><li>α FdR</li><li><ul><li><br></li></ul></li></ul>"
    assert strip_empty_list_items(empty_nested) == "<ul><li>α FdR</li></ul>"

    # Integration with clean_empty_bullets_from_note
    note = DummyNote(
        "Basique-EDN-Picat-8b691",
        {"Recto": "Q", "Verso": "<ul><li></li><li>CAR-T cells</li><li>IL-2</li></ul>"},
    )
    assert clean_empty_bullets_from_note(note) is True
    assert note["Verso"] == "<ul><li>CAR-T cells</li><li>IL-2</li></ul>"


def test_editor_will_load_note_js_guards():
    """Verify JS injection uses lazy beforeinput/compositionstart, dynamic data-index, and stable note key."""
    ed_browser = MagicMock()
    ed_browser.addMode = False
    n_basic = DummyNote("Basique-EDN-Picat-8b691", {"Recto": "", "Verso": ""})
    n_cloze = DummyNote("Texte à trous-EDN-Picat-918aa", {"Texte": "", "Infos supplémentaires": ""})

    with patch("Anki_EDN_Installer.editor_bullet_guide.is_bullet_guide_enabled", return_value=True):
        # 1. Browser / EditCurrent (addMode=False): resets target indices, no beforeinput/insertUnorderedList
        js_browser = _on_editor_will_load_note("/*base*/", n_basic, ed_browser)
        assert "window._ednBulletTargetIndices=[];" in js_browser
        assert 'window._ednBulletNoteKey="";' in js_browser
        assert "insertUnorderedList" not in js_browser
        assert "beforeinput" not in js_browser

        # 2. AddCards + Cloze: resets target indices, no beforeinput/insertUnorderedList
        ed_add = MagicMock()
        ed_add.addMode = True
        js_cloze = _on_editor_will_load_note("/*base*/", n_cloze, ed_add)
        assert "window._ednBulletTargetIndices=[];" in js_cloze
        assert 'window._ednBulletNoteKey="";' in js_cloze
        assert "insertUnorderedList" not in js_cloze
        assert "beforeinput" not in js_cloze

        # 3. AddCards + EDN Basique: lazy beforeinput/compositionstart, dynamic host data-index, no focus/execCommand
        js_add = _on_editor_will_load_note("/*base*/", n_basic, ed_add)
        assert "shadowRoot" in js_add
        assert "host" in js_add
        assert "data-index" in js_add
        assert "beforeinput" in js_add
        assert "insertText" in js_add
        assert "compositionstart" in js_add
        assert "_ednBulletNoteKey" in js_add
        assert "insertUnorderedList" not in js_add
        assert 'editable.addEventListener("focus"' not in js_add
        assert 'container.addEventListener("focusin"' not in js_add
        assert 'editable.addEventListener("click"' not in js_add

        # 4. Reloading the same note instance keeps the same _ednBulletNoteKey
        js_add_reload = _on_editor_will_load_note("/*base*/", n_basic, ed_add)
        expected_key = f'window._ednBulletNoteKey = "{id(n_basic)}:Basique-EDN-Picat-8b691";'
        assert expected_key in js_add
        assert expected_key in js_add_reload


# =============================================================================
# 3. Tests Quick Tagger
# =============================================================================

def test_clean_tag_name():
    """Verify tag name sanitation for Anki."""
    assert clean_tag_name("tag with spaces") == "tag_with_spaces"
    assert clean_tag_name('tag<bad>"chars"') == "tagbadchars"
    assert clean_tag_name("EDN::item-020") == "EDN::item-020"


def test_get_quick_tag_shortcut():
    """Verify shortcut configuration and fallback."""
    with patch("Anki_EDN_Installer.quick_tagger.get_config", return_value={"shortcuts": {"quick_tagger": "Ctrl+T"}}):
        assert get_quick_tag_shortcut() == "Ctrl+T"

    with patch("Anki_EDN_Installer.quick_tagger.get_config", return_value={}):
        assert get_quick_tag_shortcut() == DEFAULT_TAG_SHORTCUT


# =============================================================================
# 4. Tests Improved FSRS Notification Logic
# =============================================================================

def test_effective_interval_normal_vs_optimal():
    """
    Test the critical user requirement:
    - Default reminder: 3 weeks (21 days).
    - If 'optimal settings detected last time': reminder is shortened to 1 week (7 days).
    """
    # 1. Standard config: 3 weeks
    with patch("Anki_EDN_Installer.fsrs.get_config", return_value={"fsrs_reminder_interval_weeks": 3, "fsrs_last_was_optimal": False}):
        days, label = get_effective_interval_days()
        assert days == 21
        assert "3 semaines" in label

    # 2. Optimal detected: 1 week
    with patch("Anki_EDN_Installer.fsrs.get_config", return_value={"fsrs_reminder_interval_weeks": 3, "fsrs_last_was_optimal": True}):
        days, label = get_effective_interval_days()
        assert days == 7
        assert "1 semaine" in label


def test_record_optimization():
    """Verify saving optimization timestamp and optimal state."""
    mock_cfg = {}
    with patch("Anki_EDN_Installer.fsrs.get_config", return_value=mock_cfg), \
         patch("Anki_EDN_Installer.fsrs.save_config") as mock_save:
        record_optimization(was_optimal=True, custom_time=1700000000.0)
        assert mock_cfg["fsrs_last_was_optimal"] is True
        assert mock_cfg["fsrs_last_optimization_time"] == 1700000000.0
        assert mock_cfg["fsrs_snooze_until"] == 0
        mock_save.assert_called_once()


def test_format_timestamp():
    """Verify date formatting without emoji."""
    formatted = format_timestamp(1700000000.0)
    assert "/" in formatted
    assert "a" in formatted or ":" in formatted
    assert format_timestamp(None) == "Aucune date enregistrée"


# =============================================================================
# 5. Tests Setup Assistant Integration
# =============================================================================

def test_setup_assistant_detects_symbols_status():
    """Verify setup assistant detects symbol status correctly."""
    class MockCol:
        def __init__(self, has_symbols=False):
            self.has_symbols = has_symbols
            self.db = MagicMock()
            if has_symbols:
                self.db.first.return_value = ("ins_symbols",)
                self.db.all.return_value = [("-->",), ("//>",)]
            else:
                self.db.first.return_value = None
                self.db.all.return_value = []

    # Case 1: not imported yet
    status_missing = detect_edn_symbols_status(col=MockCol(has_symbols=False))
    assert status_missing["done"] is False
    assert "importer" in status_missing["badge"].lower()

    # Case 2: already imported
    with patch("Anki_EDN_Installer.symbols_importer.load_edn_symbols_from_csv", return_value=[("-->", "arr"), ("//>", "arr2")]):
        status_ok = detect_edn_symbols_status(col=MockCol(has_symbols=True))
        assert status_ok["done"] is True
        assert "configuré" in status_ok["badge"] or "jour" in status_ok["badge"]


def test_shared_menu_register_action_shortcut_key():
    """Verify register_action supports custom shortcut_key for 353547840 / 1762336370 shortcuts manager scanner."""
    from aqt.qt import QApplication, QMenu
    app = QApplication.instance() or QApplication([])
    from Anki_EDN_Installer.shared_menu import register_module, register_action, _get_registry
    mock_menu = QMenu()
    with patch("Anki_EDN_Installer.shared_menu.get_edn_menu", return_value=mock_menu), \
         patch("Anki_EDN_Installer.shared_menu.is_module_enabled", return_value=True):
        register_module("test_scanner_mod", "Test Scanner Mod")
        dummy_cb = lambda: None
        act = register_action(
            "test_scanner_mod",
            "Action Test (Revision)",
            dummy_cb,
            shortcut="T",
            shortcut_key="test_scanner_action_reviewer"
        )
        assert act is not None
        reg = _get_registry()
        assert "test_scanner_mod" in reg
        actions = reg["test_scanner_mod"]["actions"]
        found = [a for a in actions if a.get("label") == "Action Test (Revision)"]
        assert len(found) == 1
        assert found[0]["shortcut_key"] == "test_scanner_action_reviewer"


def test_fsrs_no_notification_before_3_weeks():
    """Verify FSRS reminder is suppressed during the first 3 weeks after installation."""
    from Anki_EDN_Installer import fsrs

    fake_mw = MagicMock()
    fake_mw.col.decks.all_config.return_value = [{"name": "Default", "mod": 0}]
    now = 1_800_000_000.0

    # 1. Fresh install (no fsrs_install_time, no optimization): records install time and does not pop up
    cfg_fresh = {"modules": {"fsrs_checker": True}}
    with patch.object(fsrs, "mw", fake_mw), \
         patch.object(fsrs, "get_config", return_value=cfg_fresh), \
         patch.object(fsrs, "save_config") as mock_save, \
         patch.object(fsrs, "_show_reminder_popup") as mock_popup, \
         patch("Anki_EDN_Installer.fsrs.time.time", return_value=now):
        fsrs.check_fsrs_status()
        assert cfg_fresh["fsrs_install_time"] == now
        mock_save.assert_called_once()
        mock_popup.assert_not_called()

    # 2. 10 days after install (< 21 days): still suppressed
    cfg_10d = {"modules": {"fsrs_checker": True}, "fsrs_install_time": now - (10 * 86400)}
    with patch.object(fsrs, "mw", fake_mw), \
         patch.object(fsrs, "get_config", return_value=cfg_10d), \
         patch.object(fsrs, "_show_reminder_popup") as mock_popup, \
         patch("Anki_EDN_Installer.fsrs.time.time", return_value=now):
        fsrs.check_fsrs_status()
        mock_popup.assert_not_called()

    # 3. 22 days after install (> 21 days): reminder triggers
    cfg_22d = {"modules": {"fsrs_checker": True}, "fsrs_install_time": now - (22 * 86400)}
    with patch.object(fsrs, "mw", fake_mw), \
         patch.object(fsrs, "get_config", return_value=cfg_22d), \
         patch.object(fsrs, "_show_reminder_popup") as mock_popup, \
         patch("Anki_EDN_Installer.fsrs.time.time", return_value=now):
        fsrs.check_fsrs_status()
        mock_popup.assert_called_once()


def test_fsrs_open_deck_options_uses_aqt_deckoptions():
    """Verify FSRSReminderDialog.on_open_deck_options uses aqt.deckoptions instead of mw.onDeckOptions."""
    from aqt.qt import QApplication
    import aqt.deckoptions as deckoptions
    from Anki_EDN_Installer import fsrs

    _app = QApplication.instance() or QApplication([])

    edn_deck = {"id": 101, "name": "Anki EDN", "dyn": 0}
    selected_deck = {"id": 202, "name": "Default", "dyn": 0}

    # Case 1: configured deck_name exists
    fake_mw = MagicMock()
    del fake_mw.onDeckOptions  # Ensure AnkiQt has no onDeckOptions attribute
    fake_mw.col.decks.id_for_name.return_value = 101
    fake_mw.col.decks.get.side_effect = lambda did: edn_deck if did == 101 else selected_deck

    with patch.object(fsrs, "mw", fake_mw), \
         patch.object(fsrs, "get_config", return_value={"deck_name": "Anki EDN"}), \
         patch.object(fsrs, "tooltip") as mock_tooltip, \
         patch.object(deckoptions, "display_options_for_deck") as mock_display:
        dlg = fsrs.FSRSReminderDialog()
        dlg.on_open_deck_options()
        mock_display.assert_called_once_with(edn_deck)
        mock_tooltip.assert_not_called()

    # Case 2: id_for_name returns None -> fallback to selected()
    fake_mw2 = MagicMock()
    del fake_mw2.onDeckOptions
    fake_mw2.col.decks.id_for_name.return_value = None
    fake_mw2.col.decks.selected.return_value = 202
    fake_mw2.col.decks.get.side_effect = lambda did: selected_deck if did == 202 else None

    with patch.object(fsrs, "mw", fake_mw2), \
         patch.object(fsrs, "get_config", return_value={"deck_name": "Anki EDN"}), \
         patch.object(fsrs, "tooltip") as mock_tooltip, \
         patch.object(deckoptions, "display_options_for_deck") as mock_display:
        dlg = fsrs.FSRSReminderDialog()
        dlg.on_open_deck_options()
        mock_display.assert_called_once_with(selected_deck)
        mock_tooltip.assert_not_called()



