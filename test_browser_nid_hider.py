import os
import sys
import types
from types import SimpleNamespace
from unittest.mock import MagicMock

os.environ["QT_QPA_PLATFORM"] = "offscreen"

_ADDONS_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _ADDONS_ROOT not in sys.path:
    sys.path.insert(0, _ADDONS_ROOT)


def _install_anki_stubs():
    """Minimal stubs for aqt when running pytest outside Anki."""
    if "aqt" in sys.modules and getattr(sys.modules["aqt"], "_edn_nid_hider_test_stub", False):
        return

    from PyQt6 import QtCore, QtGui, QtWidgets

    aqt_mod = types.ModuleType("aqt")
    aqt_mod._edn_nid_hider_test_stub = True
    aqt_mod.mw = MagicMock()
    aqt_mod.mw.col = None

    gui_hooks_mod = types.ModuleType("aqt.gui_hooks")
    gui_hooks_mod.profile_did_open = []
    gui_hooks_mod.browser_did_fetch_row = []
    aqt_mod.gui_hooks = gui_hooks_mod

    qt_mod = types.ModuleType("aqt.qt")
    for mod in (QtCore, QtGui, QtWidgets):
        for attr in dir(mod):
            if not attr.startswith("_"):
                setattr(qt_mod, attr, getattr(mod, attr))

    utils_mod = types.ModuleType("aqt.utils")
    utils_mod.showInfo = MagicMock()
    utils_mod.tooltip = MagicMock()
    aqt_mod.utils = utils_mod

    sys.modules["aqt"] = aqt_mod
    sys.modules["aqt.gui_hooks"] = gui_hooks_mod
    sys.modules["aqt.qt"] = qt_mod
    sys.modules["aqt.utils"] = utils_mod


_install_anki_stubs()

import Anki_EDN_Installer.shared_menu as sm


def test_is_text_column_for_nid_masking():
    assert sm._is_text_column_for_nid_masking("noteFld") is True
    assert sm._is_text_column_for_nid_masking("question") is True
    assert sm._is_text_column_for_nid_masking("answer") is True
    assert sm._is_text_column_for_nid_masking("_field_Texte") is True
    assert sm._is_text_column_for_nid_masking("_field_Extra") is True

    # Excluded fields
    assert sm._is_text_column_for_nid_masking("_field_Cartes liées") is False
    assert sm._is_text_column_for_nid_masking("_field_cartes liees") is False
    assert sm._is_text_column_for_nid_masking("_field_NID") is False
    assert sm._is_text_column_for_nid_masking("_field_id") is False
    assert sm._is_text_column_for_nid_masking("_field_Note ID") is False
    assert sm._is_text_column_for_nid_masking("_field_Card ID") is False

    # Builtin non-text metadata columns
    assert sm._is_text_column_for_nid_masking("noteId") is False
    assert sm._is_text_column_for_nid_masking("cardId") is False
    assert sm._is_text_column_for_nid_masking("deck") is False


def test_extract_hidden_hyperlink_nids():
    fields = [
        # Standard inline hyperlink with display:none
        'Voir <kbd class="clickable_cards" contenteditable="false" tabindex="0" data-nid="1666776050088">'
        '<span class="edn-nid" style="display:none;font-size:0;line-height:0">1666776050088</span>hyperkaliémie</kbd> ici.',
        # AnkiCollab-sanitized inline hyperlink (no data-nid, no style, but visible text inside kbd)
        'Et <kbd class="clickable_cards"><span class="edn-nid">1700000000123</span>hyponatrémie</kbd>.',
        # Standalone display:none span outside kbd
        'Autre <span class="edn-nid" style="display: none;">1711111111222</span>texte',
        # Standalone numeric badge (e.g. Cartes liées): MUST NOT be extracted
        '<span class="edn-desc">Card A</span>&nbsp;—&nbsp;<kbd class="clickable_cards"><span class="edn-nid">1669544461685</span></kbd>',
        # Plain 13-digit number not in edn-nid: MUST NOT be extracted
        'Référence 1799999999999 dans le texte.',
    ]
    hidden = sm._extract_hidden_hyperlink_nids(fields)
    assert hidden == {"1666776050088", "1700000000123", "1711111111222"}


def _make_row(texts):
    return SimpleNamespace(cells=[SimpleNamespace(text=t) for t in texts])


def test_mask_hyperlink_nids_in_browser_row_card_and_note_modes():
    note = SimpleNamespace(
        fields=[
            'Voir <kbd class="clickable_cards" data-nid="1666776050088">'
            '<span class="edn-nid" style="display:none;font-size:0;line-height:0">1666776050088</span>hyperkaliémie</kbd> '
            'et 1799999999999',
            'Card B — 1669544461685',
        ]
    )
    fake_col = MagicMock()
    fake_col.get_note.return_value = note
    fake_col.get_card.return_value = SimpleNamespace(note=lambda: note)

    orig_mw = sm.mw
    try:
        sm.mw = SimpleNamespace(col=fake_col)

        # Card mode (is_notes_mode=False)
        cols = ["noteFld", "question", "_field_Texte", "_field_Cartes liées", "noteId"]
        row_card = _make_row([
            "Voir 1666776050088hyperkaliémie et 1799999999999",
            "Voir 1666776050088hyperkaliémie",
            "Voir 1666776050088hyperkaliémie",
            "Card B — 1666776050088",
            "1666776050088",
        ])
        sm._mask_hyperlink_nids_in_browser_row(42, False, row_card, cols)
        fake_col.get_card.assert_called_once_with(42)
        assert row_card.cells[0].text == "Voir hyperkaliémie et 1799999999999"
        assert row_card.cells[1].text == "Voir hyperkaliémie"
        assert row_card.cells[2].text == "Voir hyperkaliémie"
        assert row_card.cells[3].text == "Card B — 1666776050088"
        assert row_card.cells[4].text == "1666776050088"

        # Note mode (is_notes_mode=True)
        row_note = _make_row([
            "Voir 1666776050088hyperkaliémie",
            "",
            "1666776050088hyperkaliémie",
            "1666776050088",
            "1666776050088",
        ])
        sm._mask_hyperlink_nids_in_browser_row(99, True, row_note, cols)
        fake_col.get_note.assert_called_once_with(99)
        assert row_note.cells[0].text == "Voir hyperkaliémie"
        assert row_note.cells[2].text == "hyperkaliémie"
        assert row_note.cells[3].text == "1666776050088"
        assert row_note.cells[4].text == "1666776050088"
    finally:
        sm.mw = orig_mw


def test_mask_fast_path_skips_db_when_no_nid_candidate():
    fake_col = MagicMock()
    orig_mw = sm.mw
    try:
        sm.mw = SimpleNamespace(col=fake_col)
        cols = ["noteFld", "question", "_field_Texte", "noteId"]
        row = _make_row(["Texte normal sans nid 12345", "Question simple", "Champ court", "1666776050088"])
        sm._mask_hyperlink_nids_in_browser_row(1, False, row, cols)
        fake_col.get_card.assert_not_called()
        fake_col.get_note.assert_not_called()
    finally:
        sm.mw = orig_mw


def test_mask_handles_missing_col_and_exceptions():
    orig_mw = sm.mw
    try:
        sm.mw = SimpleNamespace(col=None)
        row = _make_row(["1666776050088hyperkaliémie"])
        sm._mask_hyperlink_nids_in_browser_row(1, False, row, ["noteFld"])
        assert row.cells[0].text == "1666776050088hyperkaliémie"

        sm.mw = None
        sm._mask_hyperlink_nids_in_browser_row(1, False, row, ["noteFld"])
        assert row.cells[0].text == "1666776050088hyperkaliémie"

        fake_col = MagicMock()
        fake_col.get_note.side_effect = RuntimeError("db closed")
        sm.mw = SimpleNamespace(col=fake_col)
        sm._mask_hyperlink_nids_in_browser_row(1, True, row, ["noteFld"])
        assert row.cells[0].text == "1666776050088hyperkaliémie"
    finally:
        sm.mw = orig_mw


def test_install_browser_nid_hider_idempotent():
    gui_hooks = sys.modules["aqt.gui_hooks"]
    orig_flag = getattr(sys, "_edn_browser_nid_hider_installed", False)
    orig_hooks = list(gui_hooks.browser_did_fetch_row)
    try:
        if hasattr(sys, "_edn_browser_nid_hider_installed"):
            delattr(sys, "_edn_browser_nid_hider_installed")
        gui_hooks.browser_did_fetch_row.clear()

        sm._install_browser_nid_hider()
        sm._install_browser_nid_hider()

        assert getattr(sys, "_edn_browser_nid_hider_installed", False) is True
        assert gui_hooks.browser_did_fetch_row == [sm._mask_hyperlink_nids_in_browser_row]
    finally:
        gui_hooks.browser_did_fetch_row[:] = orig_hooks
        if orig_flag:
            sys._edn_browser_nid_hider_installed = orig_flag
        elif hasattr(sys, "_edn_browser_nid_hider_installed"):
            delattr(sys, "_edn_browser_nid_hider_installed")


def test_mask_hyperlink_guid_tokens_and_unlock_item_extraction():
    import base64
    import Anki_EDN_Installer.unlock_item as ui

    guid_inline = "g_" + base64.urlsafe_b64encode(b"guidInline1").decode("ascii").rstrip("=")
    guid_bare = "g_" + base64.urlsafe_b64encode(b"guidBare2").decode("ascii").rstrip("=")

    note = SimpleNamespace(
        fields=[
            f'Voir <kbd class="clickable_cards"><span class="edn-nid" style="display:none">{guid_inline}</span>hyperkaliémie</kbd>',
            f'<span class="edn-desc">Card B</span>&nbsp;—&nbsp;<kbd class="clickable_cards"><span class="edn-nid">{guid_bare}</span></kbd>',
        ]
    )
    hidden = sm._extract_hidden_hyperlink_nids(note.fields)
    assert hidden == {guid_inline}

    fake_col = MagicMock()
    fake_col.get_note.return_value = note
    orig_mw = sm.mw
    try:
        sm.mw = SimpleNamespace(col=fake_col)
        row = _make_row([f"{guid_inline}hyperkaliémie", f"Card B — {guid_bare}"])
        sm._mask_hyperlink_nids_in_browser_row(1, True, row, ["noteFld", "_field_Cartes liées"])
        assert row.cells[0].text == "hyperkaliémie"
        assert row.cells[1].text == f"Card B — {guid_bare}"
    finally:
        sm.mw = orig_mw

    flds_str = (
        f'Voir <kbd class="clickable_cards"><span class="edn-nid">{guid_inline}</span>hyperkaliémie</kbd>'
        f'\x1fMain — <kbd class="clickable_cards"><span class="edn-nid">{guid_bare}</span></kbd>'
    )
    out_nids, main_nids = ui._extract_clickable_links_and_main(
        flds_str,
        guid_to_nid={"guidInline1": 1700000001001, "guidBare2": 1700000001002},
    )
    assert out_nids == {1700000001001, 1700000001002}
    assert main_nids == {1700000001002}

