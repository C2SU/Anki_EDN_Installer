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
    EDITOR_SYMBOL_JS,
    ESSENTIAL_EDN_SYMBOLS,
    build_insert_symbol_js,
    build_symbol_catalog,
    filter_symbols,
    format_insertion_tip,
    get_recent_symbols,
    init_editor_symbols_picker_hooks,
    insert_symbol_in_editor,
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
    js = build_insert_symbol_js('"/!\\"', field_index=2, should_focus=False)
    assert "_ednInsertSymbolText" in js
    assert '\\"/!\\\\\\"' in js
    assert ", 2, false)" in js

    js_default = build_insert_symbol_js("☐")
    assert ", null, true)" in js_default


def test_editor_symbol_js_supports_shadow_dom():
    """EDITOR_SYMBOL_JS uses Shadow DOM-safe connectivity, path bookmarks, and fieldIndex-first resolution."""
    assert "document.contains(targetEditable)" not in EDITOR_SYMBOL_JS
    assert "targetEditable.isConnected" in EDITOR_SYMBOL_JS
    assert "savedRange.startContainer.isConnected" in EDITOR_SYMBOL_JS
    assert "getRootNode" in EDITOR_SYMBOL_JS
    assert ".rich-text-editable" in EDITOR_SYMBOL_JS
    assert "_ednSymPickerVersion === 3" in EDITOR_SYMBOL_JS
    assert "_getNodePath" in EDITOR_SYMBOL_JS
    assert "_resolveNodePath" in EDITOR_SYMBOL_JS
    assert "_createRangeFromBookmark" in EDITOR_SYMBOL_JS
    assert EDITOR_SYMBOL_JS.index("_findEditableByFieldIndex(fieldIndex)") < EDITOR_SYMBOL_JS.index("window._ednSymSavedEditable;")


def test_insert_symbol_in_editor_passes_field_and_respects_focus():
    """insert_symbol_in_editor uses editor.currentField fallback and schedules/executes insertion."""
    mock_editor = MagicMock()
    mock_editor.currentField = 1
    mock_editor.web = MagicMock()

    # keep_popup_focus=True runs immediately without setFocus
    insert_symbol_in_editor(mock_editor, "☐", keep_popup_focus=True)
    mock_editor.web.setFocus.assert_not_called()
    mock_editor.web.eval.assert_called_once_with(EDITOR_SYMBOL_JS)
    mock_editor.web.evalWithCallback.assert_called_once()
    js_arg = mock_editor.web.evalWithCallback.call_args[0][0]
    assert ", 1, false)" in js_arg

    # keep_popup_focus=False calls setFocus and schedules via QTimer.singleShot
    mock_editor.reset_mock()
    with patch("Anki_EDN_Installer.editor_symbols_picker.QTimer.singleShot") as mock_timer:
        mock_timer.side_effect = lambda _ms, fn: fn()
        insert_symbol_in_editor(mock_editor, "→", keep_popup_focus=False, field_index=3)
        mock_editor.web.setFocus.assert_called_once()
        mock_timer.assert_called_once()
        assert mock_timer.call_args[0][0] == 40
        js_arg2 = mock_editor.web.evalWithCallback.call_args[0][0]
        assert ", 3, true)" in js_arg2


def test_insert_symbol_in_editor_on_result_and_activate_window():
    """insert_symbol_in_editor activates parentWindow and reports JS insertion outcome."""
    mock_editor = MagicMock()
    mock_editor.currentField = 0
    mock_editor.parentWindow = MagicMock()
    mock_editor.web = MagicMock()

    results = []

    def _eval_ok(_js, cb):
        cb(True)

    mock_editor.web.evalWithCallback.side_effect = _eval_ok
    with patch("Anki_EDN_Installer.editor_symbols_picker.QTimer.singleShot", side_effect=lambda _ms, fn: fn()):
        insert_symbol_in_editor(mock_editor, "☐", keep_popup_focus=False, on_result=results.append)

    mock_editor.parentWindow.activateWindow.assert_called_once()
    assert results == [True]

    results.clear()
    mock_editor.web.evalWithCallback.side_effect = lambda _js, cb: cb(False)
    insert_symbol_in_editor(mock_editor, "☐", keep_popup_focus=True, on_result=results.append)
    assert results == [False]


def test_init_editor_symbols_picker_hooks_registers_load_note():
    """init_editor_symbols_picker_hooks registers editor_did_init, editor_did_load_note, and buttons."""
    import Anki_EDN_Installer.editor_symbols_picker as mod

    fake_hooks = MagicMock()
    fake_hooks.editor_did_init = []
    fake_hooks.editor_did_load_note = []
    fake_hooks.editor_did_init_buttons = []

    old_registered = mod._HOOKS_REGISTERED
    try:
        mod._HOOKS_REGISTERED = False
        with patch.object(mod, "gui_hooks", fake_hooks):
            init_editor_symbols_picker_hooks()
            assert mod.on_editor_init in fake_hooks.editor_did_init
            assert mod.on_editor_did_load_note in fake_hooks.editor_did_load_note
            assert mod.on_editor_init_buttons in fake_hooks.editor_did_init_buttons
    finally:
        mod._HOOKS_REGISTERED = old_registered


def test_only_right_empty_set_symbol_and_chi_present():
    """Picker keeps only Ø (not ∅), merges :pas:/:jamais:/:emptyset:, and includes χ."""
    catalog = build_symbol_catalog(db_symbols=[])
    by_sym = {e.symbol: e for e in catalog}

    assert "Ø" in by_sym
    assert "∅" not in by_sym
    assert by_sym["Ø"].primary_shortcut == ":pas:"
    assert ":jamais:" in by_sym["Ø"].aliases
    assert ":emptyset:" in by_sym["Ø"].aliases

    assert "χ" in by_sym
    assert by_sym["χ"].is_essential is True
    assert by_sym["χ"].meaning == "Chirurgie / chirurgical"
    assert by_sym["χ"].primary_shortcut == ":chir:"
    assert ":chi:" in by_sym["χ"].aliases

    res_chir = filter_symbols(catalog, category="maths", query="chirurgie")
    assert any(e.symbol == "χ" for e in res_chir)


def test_card_styles_tooltips_and_subsup_js():
    """card_styles includes χ, new medical abbrs, chemical ions, and sub/sup tooltip pass."""
    from Anki_EDN_Installer.card_styles import (
        ABBR_TOOLTIPS_MAP,
        SYMBOL_TOOLTIPS_MAP,
        _build_symbol_tooltips_js,
    )

    assert SYMBOL_TOOLTIPS_MAP["χ"] == "Chirurgie / chirurgical"
    assert "Ø" in SYMBOL_TOOLTIPS_MAP
    assert "∅" in SYMBOL_TOOLTIPS_MAP

    for key in (
        "NH4+",
        "NH₄⁺",
        "H+",
        "H⁺",
        "PvCO2",
        "PvCO₂",
        "GNRP",
        "Anti-MB",
        "anti-MB",
        "Anti-MBG",
        "anti-MBG",
        "AAN",
        "GdS",
        "GDS",
    ):
        assert key in ABBR_TOOLTIPS_MAP, f"Missing {key} in ABBR_TOOLTIPS_MAP"

    js = _build_symbol_tooltips_js()
    assert "applySubSupTooltips();" in js
    assert "processSubSupRun" in js
    assert "NH4+" in js
    assert "PvCO2" in js


def test_card_styles_symbol_tooltip_click_popover_and_touch_css():
    """Le simple clic/tap sur .edn-sym-tip affiche un popover accessible et les images ont touch-action."""
    from Anki_EDN_Installer.card_styles import (
        DEFAULT_PREFS,
        _build_symbol_tooltips_js,
        _generate_dynamic_css,
    )

    js = _build_symbol_tooltips_js()
    assert "data-edn-tip" in js
    assert "edn-sym-tip-popover" in js
    assert "role" in js
    assert "Escape" in js
    assert "_ednSymTipClickBound" in js

    css_on = _generate_dynamic_css({**DEFAULT_PREFS, "showSymbolTooltips": True})
    assert ".card img" in css_on
    assert "touch-action: manipulation" in css_on
    assert "#edn-sym-tip-popover" in css_on

    css_off = _generate_dynamic_css({**DEFAULT_PREFS, "showSymbolTooltips": False})
    assert ".card img" in css_off
    assert "touch-action: manipulation" in css_off
    assert "#edn-sym-tip-popover" not in css_off
