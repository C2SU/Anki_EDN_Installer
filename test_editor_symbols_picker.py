# -*- coding: utf-8 -*-
"""
Unit tests for editor_symbols_picker (1-click EDN symbol palette & shortcut popularization).
"""
import os
import sys
from unittest.mock import MagicMock, patch

ADDON_DIR = os.path.dirname(os.path.abspath(__file__))
if ADDON_DIR not in sys.path:
    sys.path.insert(0, ADDON_DIR)

from Anki_EDN_Installer.editor_symbols_picker import (
    CONFIG_KEY_RECENT_SYMBOLS,
    CONFIG_KEY_SHOW_BUTTON,
    ESSENTIAL_EDN_SYMBOLS,
    build_insert_symbol_js,
    build_symbol_catalog,
    filter_symbols,
    format_insertion_tip,
    get_recent_symbols,
    on_editor_init_buttons,
    record_recent_symbol,
)


def test_build_symbol_catalog_merges_csv_without_duplicates():
    """Catalog merges raccourcis.csv into ESSENTIAL_EDN_SYMBOLS with unique symbol glyphs."""
    catalog = build_symbol_catalog(db_symbols=[])
    glyphs = [e.symbol for e in catalog]
    assert len(glyphs) == len(set(glyphs)), "Duplicate symbol entries found in catalog"

    by_sym = {e.symbol: e for e in catalog}
    assert by_sym["☐"].primary_shortcut == ":toujours:"
    assert ":box:" in by_sym["☐"].aliases
    assert by_sym["→"].primary_shortcut == "->"
    assert "-->" in by_sym["→"].aliases
    assert by_sym["◊"].primary_shortcut == ":parfois:"
    assert by_sym["⚠"].primary_shortcut == "/!\\"
    # Non-essential symbols from raccourcis.csv (e.g. fractions, currencies) are also included
    assert len(catalog) > len(ESSENTIAL_EDN_SYMBOLS)


def test_filter_symbols_by_category_and_accent_insensitive_search():
    """Filtering supports categories and accent-insensitive global search."""
    catalog = build_symbol_catalog(db_symbols=[])

    ess = filter_symbols(catalog, category="essentiels", query="")
    assert len(ess) == len(ESSENTIAL_EDN_SYMBOLS)
    assert all(e.is_essential for e in ess)

    arrows = filter_symbols(catalog, category="fleches", query="")
    assert any(e.symbol == "→" for e in arrows)
    assert all("fleches" in e.categories for e in arrows)

    # Search ignores current category and accents
    res_accent = filter_symbols(catalog, category="maths", query="fleche")
    assert any(e.symbol == "→" for e in res_accent)

    res_shortcut = filter_symbols(catalog, category="logique", query=":toujours:")
    assert len(res_shortcut) >= 1 and res_shortcut[0].symbol == "☐"

    res_alias = filter_symbols(catalog, category="essentiels", query=":always:")
    assert any(e.symbol == "☐" for e in res_alias)


def test_recent_symbols_mru_persistence():
    """Recent symbols maintain MRU order without duplicates and respect max_items."""
    store = {}

    def fake_get():
        return dict(store)

    def fake_save(cfg):
        store.clear()
        store.update(cfg)

    with patch("Anki_EDN_Installer.editor_symbols_picker.get_config", side_effect=fake_get), \
         patch("Anki_EDN_Installer.editor_symbols_picker.save_config", side_effect=fake_save):
        for sym in ["☐", "→", "◊", "⚠", "↑", "↓", "⇒"]:
            record_recent_symbol(sym, max_items=6)

        recents = get_recent_symbols(max_items=6)
        assert recents == ["⇒", "↓", "↑", "⚠", "◊", "→"]

        # Re-inserting an existing symbol moves it to the front without duplicating
        record_recent_symbol("◊", max_items=6)
        assert get_recent_symbols(max_items=6) == ["◊", "⇒", "↓", "↑", "⚠", "→"]
        assert len(store[CONFIG_KEY_RECENT_SYMBOLS]) == 6


def test_format_insertion_tip_teaches_shortcut():
    """Insertion tip promotes the keyboard shortcut for both installed and missing addon states."""
    tip_installed = format_insertion_tip("☐", ":toujours:", addon_installed=True)
    assert "☐ inséré" in tip_installed
    assert ":toujours:" in tip_installed
    assert "Astuce" in tip_installed

    tip_missing = format_insertion_tip("☐", ":toujours:", addon_installed=False)
    assert "☐ inséré" in tip_missing
    assert ":toujours:" in tip_missing
    assert "Symbols As You Type" in tip_missing


def test_on_editor_init_buttons_respects_config():
    """Toolbar button is added when enabled and skipped when disabled."""
    mock_editor = MagicMock()
    mock_editor.addButton.return_value = "<button>Symboles</button>"

    with patch("Anki_EDN_Installer.editor_symbols_picker.get_config", return_value={CONFIG_KEY_SHOW_BUTTON: True}):
        btns = on_editor_init_buttons(["existing"], mock_editor)
        assert len(btns) == 2
        mock_editor.addButton.assert_called_once()
        _, kwargs = mock_editor.addButton.call_args
        assert kwargs["cmd"] == "edn_symbols_picker"
        assert kwargs["label"] == "Symboles"

    mock_editor.addButton.reset_mock()
    with patch("Anki_EDN_Installer.editor_symbols_picker.get_config", return_value={CONFIG_KEY_SHOW_BUTTON: False}):
        btns = on_editor_init_buttons(["existing"], mock_editor)
        assert btns == ["existing"]
        mock_editor.addButton.assert_not_called()


def test_build_insert_symbol_js_escapes_safely():
    """JS insertion snippet safely JSON-encodes special characters like backslashes."""
    js = build_insert_symbol_js('"/!\\"')
    assert "_ednInsertSymbolText" in js
    assert '\\"/!\\\\\\"' in js
