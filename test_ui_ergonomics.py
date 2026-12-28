# -*- coding: utf-8 -*-
"""
Tests unitaires ciblés pour l'ergonomie UI/Qt d'Anki_EDN_Installer.
"""
from unittest.mock import MagicMock, patch

import pytest
from aqt.qt import QEvent, QFrame, QKeyEvent, QMouseEvent, QPointF, Qt

from Anki_EDN_Installer.ui_theme import (
    build_tooltip_qss,
    get_edn_palette,
    hex_to_rgba,
)
from Anki_EDN_Installer.key_sequence_widget import KeySequenceEdit
from Anki_EDN_Installer.settings_dialog import EDNSettingsDialog


def test_ui_theme_helpers():
    assert hex_to_rgba("#0969da", 0.4) == "rgba(9, 105, 218, 0.40)"
    assert hex_to_rgba("#abc", 0.5) == "rgba(170, 187, 204, 0.50)"
    light = get_edn_palette(dark=False)
    dark = get_edn_palette(dark=True)
    assert light["tooltip_bg"] == "#ffffff"
    assert light["tooltip_text"] == "#000000"
    assert dark["tooltip_bg"] == "#0f172a"
    assert dark["tooltip_text"] == "#f8fafc"
    qss = build_tooltip_qss(light)
    assert "QToolTip, CustomLabel, QLabel[customTooltip=\"true\"]" in qss
    scoped_qss = build_tooltip_qss(light, "ednSettingsDialog")
    assert "QDialog#ednSettingsDialog CustomLabel" in scoped_qss
    assert 'QDialog#ednSettingsDialog QLabel[customTooltip="true"]' in scoped_qss


def test_key_sequence_edit_esc_and_enter(qtbot):
    w = KeySequenceEdit()
    qtbot.addWidget(w)
    w.set_shortcut("Ctrl+Alt+F")

    # Simulate FocusIn so _previous_shortcut is captured
    w.eventFilter(w.display, QEvent(QEvent.Type.FocusIn))

    # Press a new shortcut Ctrl+K
    ev_k = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_K, Qt.KeyboardModifier.ControlModifier)
    w.eventFilter(w.display, ev_k)
    assert w.shortcut() == "Ctrl+K"

    # Press Escape -> restores previous shortcut ("Ctrl+Alt+F"), does not record "Esc"
    ev_esc = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier)
    w.eventFilter(w.display, ev_esc)
    assert w.shortcut() == "Ctrl+Alt+F"

    # Focus again, press Ctrl+K, then Enter -> keeps "Ctrl+K", does not record "Return"
    w.eventFilter(w.display, QEvent(QEvent.Type.FocusIn))
    w.eventFilter(w.display, ev_k)
    ev_ret = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier)
    w.eventFilter(w.display, ev_ret)
    assert w.shortcut() == "Ctrl+K"


def test_settings_dialog_sidebar_and_complete_reset(monkeypatch, qtbot):
    mock_mw = MagicMock()
    mock_mw.addonManager.allAddons.return_value = ["1957538407"]
    mock_mw.addonManager.isEnabled.return_value = True
    mock_mw.pm.profile = {}
    mock_mw.pm.name = "TestProfile"
    mock_mw.col = MagicMock()
    monkeypatch.setattr("Anki_EDN_Installer.settings_dialog.mw", mock_mw)

    dlg = EDNSettingsDialog()
    qtbot.addWidget(dlg)
    dlg.show()
    qtbot.wait(20)

    # 4-section sidebar + permanent shortcuts/links in sidebar
    assert dlg.sidebar_list.count() == 4
    assert dlg.section_stack.count() == 4
    assert dlg.sidebar_list.item(0).text() == "Add-ons"
    assert dlg.sidebar_list.item(1).text() == "Outils & Maintenance"
    assert dlg.sidebar_list.item(2).text() == "Réglages Cartes"
    assert dlg.sidebar_list.item(3).text() == "Lier les cartes"

    from aqt.qt import QFrame, QPushButton
    sidebar_panel = dlg.findChild(QFrame, "ednSidebarPanel")
    assert sidebar_panel is not None
    assert dlg.sidebar_shortcuts_btn.parent() is sidebar_panel
    assert dlg.sidebar_discord_btn in sidebar_panel.findChildren(QPushButton)
    assert dlg.sidebar_website_btn in sidebar_panel.findChildren(QPushButton)
    assert dlg.sidebar_github_btn in sidebar_panel.findChildren(QPushButton)

    # Old duplicate buttons are not present inside Add-ons or Outils & Maintenance tabs
    addons_page = dlg.section_stack.widget(0)
    tools_page = dlg.section_stack.widget(1)
    assert not any(b.text() in ("Discord", "Tutoriel / Site", "GitHub") for b in addons_page.findChildren(QPushButton))
    assert not any("raccourcis clavier" in b.text().lower() for b in tools_page.findChildren(QPushButton))

    # Scoped tooltip rule appears after QDialog#ednSettingsDialog QLabel
    qss_text = dlg.styleSheet()
    assert qss_text.index("QDialog#ednSettingsDialog CustomLabel") > qss_text.index("QDialog#ednSettingsDialog QLabel")

    # Modify controls that were previously missed by reset_to_defaults
    dlg.cb_protect_user_edits.setChecked(True)
    dlg.cb_fsrs_checker.setChecked(False)
    dlg.spin_fsrs_weeks.setValue(8)
    dlg.cb_auto_bullet.setChecked(False)

    with patch("aqt.utils.askUser", return_value=True), patch("aqt.utils.tooltip"):
        dlg.reset_to_defaults()

    assert dlg.cb_protect_user_edits.isChecked() is False
    assert dlg.cb_fsrs_checker.isChecked() is True
    assert dlg.spin_fsrs_weeks.value() == 3
    assert dlg.cb_auto_bullet.isChecked() is True


def test_settings_dialog_link_click_does_not_download(monkeypatch, qtbot):
    mock_mw = MagicMock()
    mock_mw.addonManager.allAddons.return_value = ["1957538407"]
    mock_mw.addonManager.isEnabled.return_value = True
    mock_mw.pm.profile = {}
    mock_mw.pm.name = "TestProfile"
    mock_mw.col = MagicMock()
    monkeypatch.setattr("Anki_EDN_Installer.settings_dialog.mw", mock_mw)

    download_mock = MagicMock()
    monkeypatch.setattr("aqt.addons.download_addons", download_mock)

    dlg = EDNSettingsDialog()
    qtbot.addWidget(dlg)
    dlg.show()
    qtbot.wait(20)

    uninstalled = next(r for r in dlg.addon_rows if r["status"] == "not_installed")
    cb = uninstalled["checkbox"]
    card_frame = cb.parentWidget()
    # Find the QLabel with AnkiWeb link inside card_frame
    link_lbl = next(
        lbl for lbl in card_frame.findChildren(type(dlg.lbl_fsrs_last_date))
        if "href=" in (lbl.text() or "")
    )
    center = link_lbl.mapTo(card_frame, link_lbl.rect().center())
    ev = QMouseEvent(
        QEvent.Type.MouseButtonPress,
        QPointF(center),
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    card_frame.mousePressEvent(ev)
    assert not download_mock.called
    assert cb.isChecked() is False


def test_setup_assistant_rebuild_no_ghost_widgets(qtbot):
    from Anki_EDN_Installer.setup_assistant import EDNSetupAssistantDialog
    from aqt.qt import QPushButton

    dlg = EDNSetupAssistantDialog(parent=None, is_startup=False, col=None)
    qtbot.addWidget(dlg)
    dlg._switch_page(2)

    initial_btn_count = len(dlg.presets_widget.findChildren(QPushButton))
    dlg._rebuild_presets_page()
    qtbot.wait(20)
    rebuilt_btn_count = len(dlg.presets_widget.findChildren(QPushButton))
    assert rebuilt_btn_count == initial_btn_count


def test_settings_dialog_live_card_preview(monkeypatch, qtbot):
    """Vérifie que l'aperçu en direct de Réglages Cartes réagit aux options et au reset."""
    mock_mw = MagicMock()
    mock_mw.addonManager.allAddons.return_value = ["1957538407"]
    mock_mw.addonManager.isEnabled.return_value = True
    mock_mw.pm.profile = {}
    mock_mw.pm.name = "TestProfile"
    mock_mw.col = MagicMock()
    monkeypatch.setattr("Anki_EDN_Installer.settings_dialog.mw", mock_mw)

    dlg = EDNSettingsDialog()
    qtbot.addWidget(dlg)
    dlg.show()
    qtbot.wait(20)

    assert hasattr(dlg, "preview_card_outer")
    assert hasattr(dlg, "preview_rank_bar")

    # Ensure there is only one live preview panel and it belongs to Réglages Cartes (index 2)
    preview_panels = dlg.findChildren(QFrame, "ednCardPreviewPanel")
    assert len(preview_panels) == 1
    cards_tab = dlg.section_stack.widget(2)
    linked_tab = dlg.section_stack.widget(3)
    assert cards_tab.isAncestorOf(preview_panels[0])
    assert cards_tab.isAncestorOf(dlg.preview_card_outer)
    assert cards_tab.isAncestorOf(dlg.combo_preview_rank)
    assert cards_tab.isAncestorOf(dlg.combo_preview_state)
    assert not linked_tab.isAncestorOf(preview_panels[0])

    # Rank bar color changes with rank toggle and rank selector
    dlg.cb_rank.setChecked(True)
    assert dlg.rank_color_a in dlg.preview_rank_bar.styleSheet()
    idx_rank_b = dlg.combo_preview_rank.findData("B")
    dlg.combo_preview_rank.setCurrentIndex(idx_rank_b)
    assert dlg.rank_color_b in dlg.preview_rank_bar.styleSheet()

    # Icons and tombe stars visibility toggles
    dlg.cb_icons.setChecked(False)
    assert dlg.preview_icons_lbl.isHidden() is True
    dlg.cb_icons.setChecked(True)
    assert dlg.preview_icons_lbl.isHidden() is False

    dlg.cb_tombe_stars.setChecked(False)
    assert dlg.preview_tombe_lbl.isHidden() is True
    dlg.cb_tombe_stars.setChecked(True)
    dlg.spin_max_tombe_stars.setValue(2)
    assert dlg.preview_tombe_lbl.text() == "★★"

    # Symbol tooltips underline toggle
    dlg.cb_symbol_tooltips.setChecked(True)
    assert "border-bottom" in dlg.preview_text_lbl.text()
    dlg.cb_symbol_tooltips.setChecked(False)
    assert "border-bottom" not in dlg.preview_text_lbl.text()

    # Dual flag gradient when both new + real flag active
    dlg.cb_flags.setChecked(True)
    dlg.cb_virtual_new_pc.setChecked(True)
    dlg.cb_dual_flags_review.setChecked(True)
    idx_both = dlg.combo_preview_state.findData("both")
    dlg.combo_preview_state.setCurrentIndex(idx_both)
    assert "qlineargradient" in dlg.preview_card_outer.styleSheet()

    # Reset restores preview defaults
    with patch("aqt.utils.askUser", return_value=True), patch("aqt.utils.tooltip"):
        dlg.reset_to_defaults()
    assert "border-bottom" in dlg.preview_text_lbl.text()
    assert dlg.preview_tombe_lbl.text() == "★★★"

