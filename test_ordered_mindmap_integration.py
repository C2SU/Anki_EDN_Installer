# -*- coding: utf-8 -*-
import pathlib
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

ADDONS_ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ADDONS_ROOT) not in sys.path:
    sys.path.insert(0, str(ADDONS_ROOT))

import Anki_EDN_Installer.filtered_deck_actions as fda
import Anki_EDN_Installer.filtered_decks as fd
import Anki_EDN_Installer.ordered_subject_session as oss


def test_ordered_mindmap_mode_setting_and_overview_action(monkeypatch):
    saved_store = {}
    monkeypatch.setattr(fda, "load_filtered_decks_settings", lambda: dict(fd.DEFAULT_FILTERED_DECKS_SETTINGS, **saved_store))
    monkeypatch.setattr(fda, "save_filtered_decks_settings", lambda cfg: saved_store.update(cfg) or True)
    monkeypatch.setattr(fda, "tooltip", lambda *_a, **_kw: None)

    refreshed = []
    fake_mw = SimpleNamespace(
        col=MagicMock(),
        state="overview",
        overview=SimpleNamespace(refresh=lambda: refreshed.append(True)),
        reset=lambda: None,
    )
    fda.handle_overview_action(SimpleNamespace(mw=fake_mw), "set_ordered_mindmap_mode:both")
    assert saved_store["ordered_mindmap_mode"] == "both"
    assert refreshed == [True]

    html_panel = fda.render_subject_action_panel(
        active_items_count=3,
        total_cards=12,
        notify_enabled=True,
        sort_by_cards=False,
        mindmap_mode="before",
        mindmap_available=True,
    )
    assert "edn_action:set_ordered_mindmap_mode:" in html_panel
    assert '<option value="before" selected="selected">' in html_panel

    html_subject_no_mm = fda.render_subject_action_panel(
        active_items_count=3,
        total_cards=12,
        notify_enabled=True,
        sort_by_cards=False,
        mindmap_mode="before",
        mindmap_available=False,
    )
    assert "edn_action:set_ordered_mindmap_mode:" not in html_subject_no_mm

    html_root_no_mm = fda.render_root_action_panel(
        active_subjects_count=2,
        active_items_count=3,
        total_cards=12,
        notify_enabled=True,
        sort_by_cards=False,
        mindmap_mode="before",
        mindmap_available=False,
    )
    assert "edn_action:set_ordered_mindmap_mode:" not in html_root_no_mm


def test_is_mindmap_addon_installed_detection(monkeypatch):
    import Anki_EDN_Installer.shared_menu as sm

    monkeypatch.setattr(sm, "is_module_enabled", lambda _m: True)
    monkeypatch.setattr(sm, "get_registered_modules", lambda: {})

    # 1. Non installé
    fake_mw = SimpleNamespace(
        addonManager=SimpleNamespace(
            allAddons=lambda: ["1957538407"],
            isEnabled=lambda _aid: True,
        )
    )
    monkeypatch.setattr(fda, "mw", fake_mw)
    assert fda.is_mindmap_addon_installed() is False

    # 2. Installé localement (Anki_EDN_Mindmap) et activé
    fake_mw.addonManager.allAddons = lambda: ["1957538407", "Anki_EDN_Mindmap"]
    assert fda.is_mindmap_addon_installed() is True

    # 3. Installé via AnkiWeb (2104016098) et activé
    fake_mw.addonManager.allAddons = lambda: ["2104016098"]
    assert fda.is_mindmap_addon_installed() is True

    # 4. Installé mais désactivé dans Anki
    fake_mw.addonManager.isEnabled = lambda _aid: False
    assert fda.is_mindmap_addon_installed() is False


def test_ordered_session_mindmap_before_and_after(monkeypatch):
    events = []
    fake_mm_ctrl = SimpleNamespace(
        open_for_ordered_item_before=lambda key, item_label="", on_start_review=None, full_window=True: events.append(
            ("before", key, item_label, on_start_review, full_window)
        ),
        open_for_ordered_item_after=lambda key, item_label="", next_label=None, on_continue=None, full_window=True: events.append(
            ("after", key, item_label, next_label, on_continue, full_window)
        ),
        clear_ordered_banner=lambda: events.append(("clear",)),
    )
    monkeypatch.setattr(oss, "_get_mindmap_controller", lambda: fake_mm_ctrl)
    monkeypatch.setattr(oss, "_safe_tooltip", lambda *_a, **_kw: None)

    settings_map = {"ordered_mindmap_mode": "both"}
    monkeypatch.setattr(oss, "load_filtered_decks_settings", lambda: dict(settings_map))

    col = MagicMock()
    col.db.first.return_value = None
    col.decks.get.side_effect = lambda did: {
        101: {"id": 101, "name": "EDN - Paquets Filtrés::Cardio::152 - Endocardite", "terms": [['"tag:EDN::item-152-Endocardite*"']]},
        102: {"id": 102, "name": "EDN - Paquets Filtrés::Cardio::233 - Valvulopathies", "terms": [['"tag:EDN::item-233-Valvulopathies*" -"tag:EDN::item-233-Valvulopathies::*"']]},
    }.get(int(did))
    col.sched._is_finished.return_value = True
    col.decks.selected.return_value = 101

    monkeypatch.setattr(oss, "get_deck_due_counts_map", lambda _col: {101: 0, 102: 4})

    moved = []
    fake_mw = SimpleNamespace(
        col=col,
        state="review",
        moveToState=lambda st: moved.append(st),
        reset=lambda: moved.append("reset"),
    )
    monkeypatch.setattr(oss, "mw", fake_mw)

    mgr = oss.OrderedSubjectSessionManager()
    mgr.active = True
    mgr.subject_did = 10
    mgr.subject_short_name = "Cardio"
    mgr.leaf_decks = [
        {"did": 101, "short_label": "152 - Endocardite", "item_label": "152 - Endocardite", "subject_short": "Cardio", "item_key": "Cardio::152 - Endocardite", "count": 2},
        {"did": 102, "short_label": "233 - Valvulopathies", "item_label": "233 - Valvulopathies", "subject_short": "Cardio", "item_key": "Cardio::233 - Valvulopathies", "count": 4},
    ]
    mgr.current_index = 0

    # End of item 152 -> should pause & open mindmap after with on_continue
    mgr.on_state_did_change("overview", "review")
    assert mgr.paused is True
    assert events[-1][0] == "after"
    assert events[-1][1] == "edn::item-152-endocardite"
    assert "233 - Valvulopathies" in events[-1][3]
    assert events[-1][5] is True

    # Triggering on_continue -> opens full-window mindmap before WITHOUT launching reviewer yet
    on_continue = events[-1][4]
    assert callable(on_continue)
    on_continue()
    assert mgr.active is True
    assert mgr.current_index == 1
    assert moved == []
    before_ev = [e for e in events if e[0] == "before"][-1]
    assert before_ev[1] == "edn::item-233-valvulopathies"
    assert before_ev[2] == "233 - Valvulopathies"
    assert before_ev[4] is True
    assert callable(before_ev[3])

    # Clicking "Passer en mode révision" launches the reviewer
    before_ev[3]()
    assert moved == ["reset"]

    mgr.stop_session()
    assert ("clear",) in events


def test_resolve_edn_item_key_for_entry_handles_quoted_wildcards_and_sql():
    col = MagicMock()
    col.db.first.return_value = ("EDN::item-152-Endocardite Rang-A",)
    assert oss._resolve_edn_item_key_for_entry(col, {"did": 101}) == "edn::item-152-endocardite"

    col.db.first.return_value = None
    col.decks.get.return_value = {
        "id": 102,
        "terms": [['("tag:EDN::item-233-Valvulopathies*" -"tag:EDN::item-233-Valvulopathies::*") is:due']],
    }
    assert oss._resolve_edn_item_key_for_entry(col, {"did": 102}) == "edn::item-233-valvulopathies"


def test_ordered_session_before_mode_on_state_change_and_same_item(monkeypatch):
    events = []
    fake_mm_ctrl = SimpleNamespace(
        open_for_ordered_item_before=lambda key, item_label="", on_start_review=None, full_window=True: events.append(
            ("before", key, item_label, on_start_review, full_window)
        ),
        clear_ordered_banner=lambda: events.append(("clear",)),
    )
    monkeypatch.setattr(oss, "_get_mindmap_controller", lambda: fake_mm_ctrl)
    monkeypatch.setattr(oss, "_safe_tooltip", lambda *_a, **_kw: None)
    monkeypatch.setattr(oss, "load_filtered_decks_settings", lambda: {"ordered_mindmap_mode": "before"})
    monkeypatch.setattr(oss, "get_deck_due_counts_map", lambda _col: {101: 0, 102: 3, 103: 5})

    col = MagicMock()
    col.db.first.return_value = None
    col.decks.get.side_effect = lambda did: {
        101: {"id": 101, "terms": [['"tag:EDN::item-152-Endocardite*" -"tag:EDN::item-152-Endocardite::*"']]},
        102: {"id": 102, "terms": [['"tag:EDN::item-152-Endocardite::Sous*"']]},
        103: {"id": 103, "terms": [['"tag:EDN::item-233-Valvulopathies*"']]},
    }.get(int(did))
    col.sched._is_finished.return_value = True
    col.decks.selected.return_value = 101

    moved = []
    scheduled = []
    monkeypatch.setattr(oss.QTimer, "singleShot", staticmethod(lambda _ms, fn: scheduled.append(fn)))
    fake_mw = SimpleNamespace(
        col=col,
        state="overview",
        moveToState=lambda st: moved.append(st),
        reset=lambda: moved.append("reset"),
    )
    monkeypatch.setattr(oss, "mw", fake_mw)

    mgr = oss.OrderedSubjectSessionManager()
    mgr.active = True
    mgr.subject_did = 10
    mgr.subject_short_name = "Cardio"
    mgr.leaf_decks = [
        {"did": 101, "short_label": "152 - Généralités", "item_label": "152 - Endocardite", "subject_short": "Cardio", "item_key": "Cardio::152 - Endocardite", "count": 2},
        {"did": 102, "short_label": "152 - Sous", "item_label": "152 - Endocardite", "subject_short": "Cardio", "item_key": "Cardio::152 - Endocardite", "count": 3},
        {"did": 103, "short_label": "233 - Valvulopathies", "item_label": "233 - Valvulopathies", "subject_short": "Cardio", "item_key": "Cardio::233 - Valvulopathies", "count": 5},
    ]
    mgr.current_index = 0

    # Same item (101 -> 102) must NOT open pre-item mindmap
    mgr.on_state_did_change("overview", "review")
    assert events == []
    assert len(scheduled) == 1

    # Different item (102 -> 103) in before mode opens full-window mindmap and waits for on_start_review
    col.decks.selected.return_value = 102
    mgr.on_state_did_change("overview", "review")
    assert len(events) == 1
    assert events[0][1] == "edn::item-233-valvulopathies"
    assert moved == []
    events[0][3]()
    assert moved == ["review"]
