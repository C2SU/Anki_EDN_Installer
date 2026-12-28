# -*- coding: utf-8 -*-
"""
Anki EDN Setup Assistant & Tutorial Defaults
Consolidates the automated installation workflow into a unified, guided, and lightweight assistant:
1. Pre-installation AnkiWeb sync to prevent "device / AnkiWeb" conflicts (`sync_first_then`).
2. Automatic check & 1-click installation of required AnkiWeb add-ons (`missing_addons`, `install_addons`).
3. Guided AnkiCollab subscription (share code copied, settings auto-applied, live deck polling).
4. Recommended global options (AnkiCollab pull on startup, auto-suspend new cards, auto-sync).
5. Recommended review options preset (FSRS 88%, bury siblings, leech threshold) assigned to EDN deck.
6. Initial suspension of EDN-tagged cards for progressive study (distinguishes new users vs existing reviewers).
7. NID repair for linked cards + AnkiWeb synchronization.
8. Import of medical abbreviations & symbols (`raccourcis.csv`) into Insert Symbols As You Type.
"""
from __future__ import annotations

import os
import json
import time
import importlib
import webbrowser
from typing import Optional, Tuple, Dict, Any, List, Callable

from aqt import mw, gui_hooks
from aqt.addons import download_addons
from aqt.operations import CollectionOp
from aqt.qt import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QCheckBox, QPushButton,
    QFrame, QTimer, QApplication, Qt, QPalette, QWidget, QAction, QStackedWidget,
    QScrollArea, QProgressBar, QCursor, QMessageBox,
)
from aqt.utils import tooltip, showInfo

try:
    from .ui_theme import is_dark_mode, get_edn_palette, build_tooltip_qss, clamp_dialog_size
except ImportError:
    from ui_theme import is_dark_mode, get_edn_palette, build_tooltip_qss, clamp_dialog_size

STATE_KEY = "anki_edn_setup"
TITLE = "Anki EDN"

DEFAULT_SETUP_CONFIG: Dict[str, Any] = {
    "deck_name": "Anki EDN",
    "share_code": "mango-may-georgia-eleven-moon-orange",
    "addons": [
        1957538407,
        1052724801,
        2040501954,
        1674438508,
        445658251,
    ],
    "preset_name": "Anki EDN",
    "options": {
        "new_per_day": 50,
        "reviews_per_day": 9999,
        "desired_retention": 0.88,
        "leech_threshold": 12,
    },
}

ADDON_NAMES: Dict[int, str] = {
    1957538407: "AnkiCollab (synchronisation collaborative du paquet)",
    1052724801: "BetterSearch (recherche avancée par étiquette)",
    2040501954: "Symbols As You Type (symboles médicaux)",
    353547840: "Customize Keyboard Shortcuts (gestionnaire de raccourcis clavier)",
    1674438508: "EDN Stat (statistiques d'avancement par item)",
    445658251: "Anki EDN Lier les cartes (navigation entre cartes liées)",
}

ADDON_LOCAL_ALIASES: Dict[int, Tuple[str, ...]] = {
    445658251: ("445658251", "Anki_EDN_Lier_les_cartes", "Lier_cartes_anki_EDN"),
    1674438508: ("1674438508", "1201122026", "Anki_EDN_Stats"),
    1201122026: ("1674438508", "1201122026", "Anki_EDN_Stats"),
    2135076010: ("2135076010", "Anki_EDN_nid", "Anki_EDN_NID"),
    1957538407: ("1957538407", "AnkiCollab"),
    2040501954: ("2040501954", "Symbols As You Type"),
    353547840: ("353547840", "1762336370", "Customize Keyboard Shortcuts", "Customize Keyboard Shortcuts (Enhanced Edition)"),
}

ANKICOLLAB_WINDOW_HINTS = (
    "ankicollab",
    "subscription",
    "global settings",
    "help improve the deck",
)

_poll_timer: Optional[QTimer] = None
_sync_callback: Optional[Callable] = None
_fallback_state: Dict[str, Any] = {}


# -----------------------------------------------------------------------------
# 0. Profile State & Pre-Installation Sync
# -----------------------------------------------------------------------------

def cfg() -> dict:
    """Return merged addon configuration with defaults."""
    merged = dict(DEFAULT_SETUP_CONFIG)
    merged["options"] = dict(DEFAULT_SETUP_CONFIG["options"])
    try:
        mgr = getattr(mw, "addonManager", None) if mw else None
        if mgr and hasattr(mgr, "getConfig"):
            pkg = __name__.split(".")[0]
            raw = mgr.getConfig(pkg) or mgr.getConfig(__name__)
            if isinstance(raw, dict):
                for k, v in raw.items():
                    if k == "options" and isinstance(v, dict):
                        merged["options"].update(v)
                    else:
                        merged[k] = v
    except Exception:
        pass
    return merged


def get_state() -> dict:
    """Retrieve setup state stored in local profile (never in collection)."""
    defaults = {
        "stage": "start",
        "already_studied": False,
    }
    try:
        if mw and hasattr(mw, "pm") and isinstance(getattr(mw.pm, "profile", None), dict):
            raw = mw.pm.profile.get(STATE_KEY)
            if isinstance(raw, dict):
                merged = dict(defaults)
                merged.update(raw)
                return merged
            return dict(defaults)
    except Exception:
        pass
    merged = dict(defaults)
    merged.update(_fallback_state)
    return merged


def set_state(**changes) -> None:
    """Persist setup state in local profile."""
    st = get_state()
    st.update(changes)
    _fallback_state.update(st)
    try:
        if mw and hasattr(mw, "pm") and isinstance(getattr(mw.pm, "profile", None), dict):
            mw.pm.profile[STATE_KEY] = st
            try:
                mw.pm.save()
            except Exception:
                pass
    except Exception:
        pass


def is_logged_in_ankiweb() -> bool:
    try:
        return bool(mw and hasattr(mw, "pm") and mw.pm.sync_auth() is not None)
    except Exception:
        return False


def _on_sync_finished() -> None:
    global _sync_callback
    cb = _sync_callback
    _sync_callback = None
    try:
        gui_hooks.sync_did_finish.remove(_on_sync_finished)
    except ValueError:
        pass
    set_state(synced_once=True)
    if cb:
        QTimer.singleShot(1000, cb)


def sync_first_then(callback: Callable) -> None:
    """
    Synchronize with AnkiWeb before modifying the collection, then continue.
    Prevents 'device / AnkiWeb' full-sync conflicts during initial installation.
    """
    global _sync_callback
    if not is_logged_in_ankiweb() or get_state().get("synced_once"):
        callback()
        return
    if _sync_callback is not None:
        return
    _sync_callback = callback
    gui_hooks.sync_did_finish.append(_on_sync_finished)
    # Safety cleanup if sync fails or is aborted without emitting sync_did_finish
    def _sync_timeout_cleanup():
        global _sync_callback
        if _sync_callback is callback:
            _sync_callback = None
            try:
                gui_hooks.sync_did_finish.remove(_on_sync_finished)
            except ValueError:
                pass
    QTimer.singleShot(90000, _sync_timeout_cleanup)
    if getattr(mw, "app", None):
        tooltip("Synchronisation avec AnkiWeb avant l'installation…")
    sync = getattr(mw, "on_sync_button_clicked", None) or getattr(mw, "onSync", None)
    if callable(sync):
        sync()
    else:
        _on_sync_finished()


def deck_name() -> str:
    return str(cfg().get("deck_name", "Anki EDN"))


def deck_id(col=None):
    if col is None and mw:
        col = getattr(mw, "col", None)
    if not col:
        return None
    target = deck_name()
    did = col.decks.id_for_name(target)
    if did is not None:
        return did
    try:
        target_low = target.lower()
        for d in col.decks.all():
            dname = (d.get("name") or "").lower()
            if target_low in dname and not dname.startswith("edn - paquets filtr"):
                return d.get("id")
    except Exception:
        pass
    return None


def deck_card_count(col=None) -> int:
    if col is None and mw:
        col = getattr(mw, "col", None)
    if not col:
        return 0
    did = deck_id(col)
    if did is not None:
        try:
            d_obj = col.decks.get(did)
            actual_name = (d_obj or {}).get("name") or deck_name()
            cnt = len(col.find_cards(f'deck:"{actual_name}"'))
            if cnt > 0:
                return cnt
        except Exception:
            pass
    try:
        return len(col.find_cards("tag:EDN*"))
    except Exception:
        return 0


def find_menu_action(menu_name: str, keyword: str) -> Optional[QAction]:
    """Find a QAction in the main menu bar by menu title and action keyword."""
    try:
        if not mw or not getattr(mw, "form", None) or not getattr(mw.form, "menubar", None):
            return None
        for action in mw.form.menubar.actions():
            menu = action.menu()
            title = (action.text() or "").replace("&", "").lower()
            if menu is None or menu_name.lower() not in title:
                continue
            for sub in menu.actions():
                if keyword.lower() in (sub.text() or "").replace("&", "").lower():
                    return sub
    except Exception:
        pass
    return None


def trigger_nid_repair() -> bool:
    """Trigger NID repair via direct module function."""
    try:
        from .nid_repair import migrate_nids
        updated, _ = migrate_nids(silent=False, trigger_sync=True)
        return True
    except Exception:
        return False


# -----------------------------------------------------------------------------
# 1. Step 1: Required Add-ons Installation & Status
# -----------------------------------------------------------------------------

def missing_addons() -> List[int]:
    """Return list of required AnkiWeb add-on IDs not currently installed."""
    try:
        mgr = getattr(mw, "addonManager", None) if mw else None
        installed = set(mgr.allAddons()) if (mgr and hasattr(mgr, "allAddons")) else set()
    except Exception:
        installed = set()

    missing: List[int] = []
    for raw_id in cfg().get("addons", DEFAULT_SETUP_CONFIG["addons"]):
        try:
            aid = int(raw_id)
        except (ValueError, TypeError):
            continue
        aliases = ADDON_LOCAL_ALIASES.get(aid, (str(aid),))
        if not any(alias in installed for alias in aliases) and str(aid) not in installed:
            missing.append(aid)
    return missing


def install_addons(on_complete: Optional[Callable] = None) -> None:
    """Download and install missing required add-ons from AnkiWeb."""
    missing = missing_addons()
    if not missing:
        try:
            from .symbols_importer import import_edn_symbols
            import_edn_symbols(force=True)
        except Exception:
            pass
        set_state(stage="addons_installed", banner_dismissed=False)
        if on_complete:
            on_complete()
        return

    def on_done(log) -> None:
        try:
            from .symbols_importer import import_edn_symbols
            import_edn_symbols(force=True)
        except Exception:
            pass
        set_state(stage="addons_installed", banner_dismissed=False)
        if on_complete:
            on_complete()
        else:
            showInfo(
                "Les greffons nécessaires ont été installés avec succès.\n\n"
                "Fermez puis rouvrez Anki pour poursuivre l'installation.",
                title=TITLE,
            )

    download_addons(mw, mw.addonManager, missing, on_done)


def detect_required_addons_status() -> dict:
    """Detect whether all required AnkiWeb add-ons from config are installed."""
    all_req = cfg().get("addons", DEFAULT_SETUP_CONFIG["addons"])
    missing = missing_addons()
    total = len(all_req)
    installed_cnt = total - len(missing)
    if not missing:
        return {
            "done": True,
            "badge": "Déjà configuré",
            "details": f"Tous les greffons requis sont installés ({total}/{total})",
            "missing": [],
        }
    return {
        "done": False,
        "badge": f"{len(missing)} à installer",
        "details": f"{installed_cnt}/{total} greffons installés ({len(missing)} manquant(s) sur AnkiWeb)",
        "missing": missing,
    }


# -----------------------------------------------------------------------------
# 2. Step 2: AnkiCollab Direct Subscription & Deck Polling
# -----------------------------------------------------------------------------

def ankicollab_window_open() -> bool:
    """Return True if any AnkiCollab dialog/window is currently visible."""
    try:
        for w in QApplication.topLevelWidgets():
            if w.isVisible() and any(
                h in (w.windowTitle() or "").lower() for h in ANKICOLLAB_WINDOW_HINTS
            ):
                return True
    except Exception:
        pass
    return False


def is_ankicollab_logged_in() -> bool:
    """Return True if the user is currently authenticated in AnkiCollab (1957538407)."""
    try:
        am_mod = importlib.import_module("1957538407.auth_manager")
        return bool(am_mod.auth_manager.is_logged_in())
    except Exception:
        return False


def open_ankicollab_subscription_window() -> bool:
    """Open the standard AnkiCollab Manage Subscriptions dialog as manual fallback."""
    action = find_menu_action("AnkiCollab", "subscription") or find_menu_action(
        "AnkiCollab", "settings"
    )
    if action:
        action.trigger()
        return True
    return False


def subscribe_ankicollab_directly(
    code: Optional[str] = None, parent: Optional[QWidget] = None
) -> Tuple[bool, str]:
    """
    Register the Anki EDN subscription directly via AnkiCollab's Python API (1957538407)
    and start pulling the deck, prompting LoginDialog first if not yet signed in.
    """
    c = cfg()
    sub_code = (
        code
        or c.get("share_code")
        or c.get("ankicollab_code")
        or DEFAULT_SETUP_CONFIG["share_code"]
    ).strip()

    try:
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(sub_code)
    except Exception:
        pass

    try:
        apply_global_ankicollab_settings()
    except Exception:
        pass

    try:
        am_mod = importlib.import_module("1957538407.auth_manager")
        cm = importlib.import_module("1957538407.config_manager")
        id_mod = importlib.import_module("1957538407.identifier")
        im_mod = importlib.import_module("1957538407.import_manager")
        vd_mod = importlib.import_module("1957538407.var_defs")
    except Exception as exc:
        print(f"[setup_assistant] API AnkiCollab indisponible ({exc}), repli manuel.")
        open_ankicollab_subscription_window()
        return False, f"api_unavailable: {exc}"

    if not am_mod.auth_manager.is_logged_in():
        try:
            dialogs_mod = importlib.import_module("1957538407.dialogs")
            login_dlg = dialogs_mod.LoginDialog(parent or mw)
            login_dlg.exec()
        except Exception as exc:
            print(f"[setup_assistant] Erreur LoginDialog AnkiCollab: {exc}")
            open_ankicollab_subscription_window()
            return False, f"login_dialog_error: {exc}"

        if am_mod.auth_manager.is_logged_in():
            try:
                menu_mod = importlib.import_module("1957538407.menu")
                if hasattr(menu_mod, "update_ui_for_login_state"):
                    menu_mod.update_ui_for_login_state()
            except Exception:
                pass
        else:
            return False, "not_logged_in"

    try:
        strings_data = cm.get_stored_config() or {}
        if sub_code not in strings_data:
            default_tags = list(
                getattr(vd_mod, "DEFAULT_PROTECTED_TAGS", ["leech", "marked", "missing-media"])
            )
            strings_data[sub_code] = {
                "timestamp": "2022-12-31 23:59:59",
                "deckId": 0,
                "optional_tags": {},
                "personal_tags": default_tags,
            }
            if hasattr(cm, "write_config"):
                cm.write_config(strings_data)
            elif hasattr(cm, "save_config_to_file"):
                cm.save_config_to_file(strings_data)
            id_mod.subscribe_to_deck(sub_code)
        im_mod.handle_pull(sub_code)
        return True, "subscribed_and_pulled"
    except Exception as exc:
        print(f"[setup_assistant] Erreur abonnement direct AnkiCollab: {exc}")
        open_ankicollab_subscription_window()
        return False, str(exc)


def guide_ankicollab(deck_present: bool = False) -> None:
    """
    Configure global AnkiCollab settings, subscribe directly if logged in
    (prompting AnkiCollab login if needed), or fall back to opening Manage Subscriptions.
    """
    code = (
        cfg().get("share_code")
        or cfg().get("ankicollab_code")
        or DEFAULT_SETUP_CONFIG["share_code"]
    )
    ok, _ = subscribe_ankicollab_directly(code=code, parent=mw)
    if not ok:
        open_ankicollab_subscription_window()
    wait_for_deck()


def wait_for_deck(timeout_s: int = 1800, on_ready: Optional[Callable] = None) -> None:
    """Poll for the arrival of the Anki EDN deck."""
    global _poll_timer
    if _poll_timer is not None:
        return
    started = time.time()
    last_count = {"n": -1}

    def stop() -> None:
        global _poll_timer
        if _poll_timer:
            _poll_timer.stop()
            _poll_timer = None

    def tick() -> None:
        if mw is None or getattr(mw, "col", None) is None:
            stop()
            return
        n = deck_card_count()
        if n > 0 and n == last_count["n"] and not ankicollab_window_open():
            stop()
            if on_ready:
                on_ready()
            else:
                finalize()
        elif time.time() - started > timeout_s:
            stop()
        last_count["n"] = n

    _poll_timer = QTimer(mw)
    _poll_timer.timeout.connect(tick)
    _poll_timer.start(5_000)


def apply_preset(did, col=None) -> None:
    """Apply the Anki EDN review options preset to the given deck ID and enable FSRS."""
    if col is None and mw:
        col = mw.col
    if not col or did is None:
        return

    c = cfg()
    opts = c.get("options", {})
    name = c.get("preset_name", "Anki EDN")

    existing = next(
        (x for x in col.decks.all_config() if x.get("name") == name), None
    )
    if existing:
        conf_id = existing["id"]
        conf = col.decks.get_config(conf_id)
    elif hasattr(col.decks, "add_config_returning_id"):
        conf_id = col.decks.add_config_returning_id(name)
        conf = col.decks.get_config(conf_id)
    else:
        base_conf = col.decks.get_config(1) or col.decks.all_config()[0]
        conf = col.decks.add_config(name, clone_from=base_conf)
        conf_id = conf["id"]

    conf.setdefault("new", {})["perDay"] = opts.get("new_per_day", 50)
    conf.setdefault("rev", {})["perDay"] = opts.get("reviews_per_day", 9999)
    conf["new"]["bury"] = True
    conf["rev"]["bury"] = True
    conf.setdefault("lapse", {})["leechFails"] = opts.get("leech_threshold", 12)
    conf["lapse"]["leechAction"] = 0  # 0 = Suspendre
    conf["desiredRetention"] = opts.get("desired_retention", 0.88)
    col.decks.update_config(conf)

    deck = col.decks.get(did)
    if deck:
        deck["conf"] = conf_id
        col.decks.save(deck)

    col.set_config("fsrs", True)


def finalize(col=None) -> None:
    """Finalize initial Anki EDN installation cleanly."""
    if col is None and mw:
        col = getattr(mw, "col", None)
    if not col:
        return
    did = col.decks.id_for_name(deck_name())
    if did is None:
        return

    st = get_state()
    already_studied = bool(st.get("already_studied")) or (
        len(col.find_cards(f'deck:"{deck_name()}" -is:new')) > 0
    )

    _, current_confs, _ = _get_edn_decks_and_presets(col)
    has_existing_fsrs = bool(col.get_config("fsrs")) or any(
        _has_custom_fsrs_params(c) for c in current_confs
    )
    if not (already_studied and has_existing_fsrs):
        apply_preset(did, col=col)
        try:
            apply_edn_deck_preset(col=col)
        except Exception:
            pass
    try:
        apply_edn_symbols_import()
    except Exception:
        pass

    def done(_=None) -> None:
        trigger_nid_repair()
        set_state(stage="done", banner_dismissed=False)
        try:
            from .shared_menu import get_config, save_config
            shared_cfg = get_config()
            shared_cfg["setup_assistant_shown"] = True
            shared_cfg["setup_assistant_completed"] = True
            shared_cfg.setdefault("fsrs_install_time", time.time())
            if not already_studied:
                shared_cfg["initial_suspension_done"] = True
            save_config(shared_cfg)
        except Exception:
            pass
        if mw and getattr(mw, "deckBrowser", None):
            mw.deckBrowser.refresh()
        try:
            if getattr(mw, "app", None):
                tooltip("Configuration Anki EDN finalisée avec succès.")
        except Exception:
            pass

    if not already_studied:
        cids = list(col.find_cards(f'deck:"{deck_name()}" -is:suspended'))
        if mw and getattr(mw, "col", None) is col:
            try:
                CollectionOp(mw, lambda c: c.sched.suspend_cards(cids)).success(
                    done
                ).run_in_background()
                return
            except Exception:
                pass
        col.sched.suspend_cards(cids)
        done()
    else:
        done()


def continue_setup() -> None:
    """Entry point to launch or resume setup assistant."""
    open_setup_assistant_dialog(mw)


def on_setup_menu() -> None:
    """Handle 'Lancer / reprendre l'installation' menu action."""
    open_setup_assistant_dialog(mw)


# -----------------------------------------------------------------------------
# 4. Action: Global Options (AnkiCollab + AnkiWeb)
# -----------------------------------------------------------------------------

def apply_global_ankicollab_settings() -> Tuple[bool, str]:
    """Configure recommended global options for AnkiCollab and AnkiWeb."""
    updated_items = []
    try:
        mgr = getattr(mw, "addonManager", None) if mw else None
        if mgr and hasattr(mgr, "getConfig") and hasattr(mgr, "writeConfig"):
            ac_cfg = mgr.getConfig("1957538407") or {}
            settings = ac_cfg.setdefault("settings", {})
            settings["pull_on_startup"] = True
            settings["suspend_new_cards"] = True
            mgr.writeConfig("1957538407", ac_cfg)
            updated_items.append("AnkiCollab (mises à jour au démarrage, suspension des nouvelles cartes)")
        try:
            cm = importlib.import_module("1957538407.config_manager")
            cur = cm.get_stored_config() or {}
            cur_settings = cur.setdefault("settings", {})
            cur_settings["pull_on_startup"] = True
            cur_settings["suspend_new_cards"] = True
            if hasattr(cm, "write_config"):
                cm.write_config(cur)
            elif hasattr(cm, "save_config_to_file"):
                cm.save_config_to_file(cur)
        except Exception:
            pass
    except Exception as e:
        print(f"[setup_assistant] Erreur config AnkiCollab: {e}")

    try:
        if mw and hasattr(mw, "pm") and hasattr(mw.pm, "profile"):
            prof = mw.pm.profile
            prof["autoSync"] = "always"
            prof["syncMedia"] = True
            mw.pm.save()
            updated_items.append("AnkiWeb (synchronisation automatique collection et médias)")
    except Exception as e:
        print(f"[setup_assistant] Erreur config AnkiWeb: {e}")

    if updated_items:
        return True, "Options globales configurées : " + ", ".join(updated_items) + "."
    return False, "Impossible de modifier les réglages AnkiCollab / AnkiWeb."


def detect_global_settings_status() -> dict:
    """
    Detect whether recommended global options are already applied:
    - AnkiCollab: pull_on_startup and suspend_new_cards
    - AnkiWeb: autoSync and syncMedia
    """
    collab_installed = False
    collab_ok = False
    ankiweb_ok = False

    try:
        mgr = getattr(mw, "addonManager", None) if mw else None
        if mgr and hasattr(mgr, "allAddons"):
            all_addons = set(mgr.allAddons())
            if "1957538407" in all_addons:
                collab_installed = True
                cfg = mgr.getConfig("1957538407") or {}
                s = cfg.get("settings", {})
                if bool(s.get("pull_on_startup")) and bool(s.get("suspend_new_cards")):
                    collab_ok = True
    except Exception:
        pass

    if not collab_ok:
        try:
            import importlib
            cm = importlib.import_module("1957538407.config_manager")
            cur = cm.get_stored_config() or {}
            s = cur.get("settings", {})
            collab_installed = True
            if bool(s.get("pull_on_startup")) and bool(s.get("suspend_new_cards")):
                collab_ok = True
        except Exception:
            pass

    try:
        if mw and hasattr(mw, "pm") and getattr(mw.pm, "profile", None) is not None:
            prof = mw.pm.profile
            if bool(prof.get("autoSync")) and bool(prof.get("syncMedia")):
                ankiweb_ok = True
    except Exception:
        pass

    if collab_installed:
        if collab_ok and ankiweb_ok:
            return {"done": True, "badge": "Déjà configuré", "details": "AnkiCollab et AnkiWeb synchronisés"}
        elif collab_ok:
            return {"done": False, "badge": "Partiellement configuré", "details": "AnkiCollab ok, synchronisation AnkiWeb inactive"}
        elif ankiweb_ok:
            return {"done": False, "badge": "Partiellement configuré", "details": "AnkiWeb ok, options AnkiCollab inactives"}
        else:
            return {"done": False, "badge": "À configurer", "details": "Options recommandées non activées"}
    else:
        if ankiweb_ok:
            return {"done": True, "badge": "Déjà configuré", "details": "Synchronisation AnkiWeb active (AnkiCollab non installé)"}
        else:
            return {"done": False, "badge": "À configurer", "details": "Synchronisation automatique inactive"}


# -----------------------------------------------------------------------------
# 5. Action: Repair NIDs & Sync
# -----------------------------------------------------------------------------

def _get_nid_mapping_path() -> Optional[str]:
    from .nid_repair import get_nid_mapping_path as _get
    return _get()


def repair_nids_and_sync(col=None) -> Tuple[bool, str]:
    """Execute NID repair on the collection and trigger AnkiWeb synchronization."""
    from .nid_repair import migrate_nids
    mapping_file = _get_nid_mapping_path()
    updated, msg = migrate_nids(col=col, auto=False, silent=False, trigger_sync=True, mapping_file=mapping_file)
    return True, msg


def detect_nid_repair_status(col=None) -> dict:
    """Detect whether note IDs for linked cards are already aligned with admin mapping."""
    from .nid_repair import detect_nid_repair_status as _detect
    mapping_file = _get_nid_mapping_path()
    return _detect(col=col, mapping_file=mapping_file)


# -----------------------------------------------------------------------------
# 6. Action: Review Options Preset (FSRS)
# -----------------------------------------------------------------------------

def _has_custom_fsrs_params(conf: Optional[dict]) -> bool:
    """Return True if a deck config contains non-empty FSRS weights/parameters."""
    if not isinstance(conf, dict):
        return False
    for key in ("fsrsWeights", "fsrsParams5", "fsrsParams6"):
        val = conf.get(key)
        if isinstance(val, (list, tuple)) and len(val) > 0:
            return True
    return False


def _get_edn_decks_and_presets(col) -> Tuple[List[dict], List[dict], bool]:
    """Return (edn_decks, unique_assigned_configs, already_studied) for EDN decks."""
    edn_decks: List[dict] = []
    confs_by_id: Dict[Any, dict] = {}
    for d in col.decks.all():
        dname = d.get("name", "")
        if d.get("dyn") or dname.startswith("EDN - Paquets Filtr"):
            continue
        if "EDN" in dname.upper():
            edn_decks.append(d)
            cid = d.get("conf")
            if cid is not None and cid not in confs_by_id:
                try:
                    cobj = col.decks.get_config(cid)
                    if isinstance(cobj, dict):
                        confs_by_id[cid] = cobj
                except Exception:
                    pass

    already_studied = False
    try:
        if len(col.find_cards(f'deck:"{deck_name()}" -is:new')) > 0:
            already_studied = True
    except Exception:
        pass
    if not already_studied:
        try:
            if len(col.find_cards("tag:EDN* -is:new")) > 0:
                already_studied = True
        except Exception:
            pass

    return edn_decks, list(confs_by_id.values()), already_studied


def apply_edn_deck_preset(
    col=None,
    new_per_day: Optional[int] = None,
    reviews_per_day: Optional[int] = None,
    leech_threshold: Optional[int] = None,
) -> Tuple[bool, str]:
    """Configure or update the 'Anki EDN' deck options preset with recommended FSRS settings."""
    if col is None and mw:
        col = mw.col
    if not col:
        return False, "Collection Anki non disponible."

    c = cfg()
    preset_name = c.get("preset_name", "Anki EDN")
    opts = c.get("options", {})

    new_val = int(new_per_day if new_per_day is not None else opts.get("new_per_day", 50))
    rev_val = int(reviews_per_day if reviews_per_day is not None else opts.get("reviews_per_day", 9999))
    leech_val = int(leech_threshold if leech_threshold is not None else opts.get("leech_threshold", 12))

    target_conf = None
    for conf in col.decks.all_config():
        if conf.get("name") == preset_name:
            target_conf = conf
            break

    if target_conf is None:
        if hasattr(col.decks, "add_config_returning_id"):
            conf_id = col.decks.add_config_returning_id(preset_name)
            target_conf = col.decks.get_config(conf_id)
        else:
            base_conf = col.decks.get_config(1) or col.decks.all_config()[0]
            target_conf = col.decks.add_config(preset_name, clone_from=base_conf)

    target_conf.setdefault("new", {})["perDay"] = new_val
    target_conf["new"]["bury"] = True
    target_conf.setdefault("rev", {})["perDay"] = rev_val
    target_conf["rev"]["bury"] = True
    target_conf.setdefault("lapse", {})["leechFails"] = leech_val
    target_conf["lapse"]["leechAction"] = 0  # 0 = Suspendre
    target_conf["desiredRetention"] = opts.get("desired_retention", 0.88)
    col.decks.update_config(target_conf)

    try:
        col.set_config("fsrs", True)
    except Exception:
        pass

    assigned_count = 0
    prev_names: List[str] = []
    try:
        for deck in col.decks.all():
            dname = deck.get("name", "")
            if deck.get("dyn") or dname.startswith("EDN - Paquets Filtr"):
                continue
            if "EDN" in dname.upper():
                old_cid = deck.get("conf")
                if old_cid is not None and old_cid != target_conf["id"]:
                    try:
                        old_conf = col.decks.get_config(old_cid)
                        old_name = (old_conf or {}).get("name")
                        if old_name and old_name != preset_name and old_name not in prev_names:
                            prev_names.append(old_name)
                    except Exception:
                        pass
                deck["conf"] = target_conf["id"]
                col.decks.save(deck)
                assigned_count += 1
    except Exception as e:
        print(f"[setup_assistant] Erreur affectation préréglage aux paquets: {e}")

    extra_note = ""
    if prev_names:
        extra_note = (
            f" (Ancien préréglage « {', '.join(prev_names)} » conservé intact "
            "dans Options du paquet > Préréglage.)"
        )

    return True, (
        f"Préréglage '{preset_name}' configuré (FSRS, cartes sœurs enfouies, max {new_val} nlles/jour, "
        f"sangsue à {leech_val} avec suspension) et assigné à {assigned_count} paquet(s) EDN.{extra_note}"
    )


def detect_edn_preset_status(col=None) -> dict:
    """
    Detect whether preset 'Anki EDN' is configured with FSRS enabled, or whether an existing
    user already has FSRS configured on another preset (which should be preserved by default).
    """
    if col is None and mw:
        col = mw.col
    if not col:
        return {"done": False, "badge": "Non disponible", "details": "Collection non disponible"}

    try:
        fsrs_enabled = bool(col.get_config("fsrs"))
        if not fsrs_enabled:
            return {"done": False, "badge": "À activer", "details": "FSRS non activé"}

        preset_name = cfg().get("preset_name", "Anki EDN")
        edn_decks, current_confs, already_studied = _get_edn_decks_and_presets(col)

        other_confs = [c for c in current_confs if c.get("name") != preset_name]
        other_names = [str(c.get("name") or "Inconnu") for c in other_confs]
        any_custom_fsrs = any(_has_custom_fsrs_params(c) for c in other_confs)

        if other_confs and (any_custom_fsrs or already_studied):
            names_str = ", ".join(other_names)
            first_ret = other_confs[0].get("desiredRetention", 0.88)
            ret_str = f"rétention {int(round(float(first_ret) * 100))} %" if first_ret else "FSRS actif"
            fsrs_note = ", paramètres FSRS personnalisés" if any_custom_fsrs else ""
            return {
                "done": True,
                "custom_preset": True,
                "has_custom_fsrs": any_custom_fsrs,
                "current_preset_names": other_names,
                "badge": "Préréglage perso détecté",
                "details": (
                    f"Préréglage actuel « {names_str} » ({ret_str}{fsrs_note}) — "
                    "décoché pour préserver vos réglages FSRS"
                ),
            }

        edn_conf = None
        for c in col.decks.all_config():
            if c.get("name") == preset_name:
                edn_conf = c
                break

        if not edn_conf:
            if other_confs:
                names_str = ", ".join(other_names)
                return {
                    "done": False,
                    "badge": "À configurer",
                    "current_preset_names": other_names,
                    "details": f"Préréglage 'Anki EDN' absent (paquet actuellement sur « {names_str} »)",
                }
            return {"done": False, "badge": "À configurer", "details": "Préréglage 'Anki EDN' absent"}

        conf_id = edn_conf.get("id")
        new_bury = edn_conf.get("new", {}).get("bury")
        rev_bury = edn_conf.get("rev", {}).get("bury")
        has_custom_fsrs = _has_custom_fsrs_params(edn_conf)

        params_ok = fsrs_enabled and bool(new_bury) and bool(rev_bury)
        if not params_ok:
            return {
                "done": False,
                "badge": "Partiellement configuré",
                "details": "Cartes sœurs non enfouies",
                "has_custom_fsrs": has_custom_fsrs,
                "current_preset_names": [preset_name],
            }

        retention_val = edn_conf.get("desiredRetention", 0.88)
        retention_str = f"{int(round(float(retention_val) * 100))}%" if retention_val else "88%"

        if not edn_decks:
            return {
                "done": True,
                "badge": "Déjà configuré",
                "details": f"FSRS {retention_str} prêt (aucun paquet EDN)",
                "has_custom_fsrs": has_custom_fsrs,
                "current_preset_names": [preset_name],
            }

        all_assigned = all(d.get("conf") == conf_id for d in edn_decks)
        if all_assigned:
            return {
                "done": True,
                "badge": "Déjà configuré",
                "details": f"FSRS {retention_str}, cartes sœurs enfouies ({len(edn_decks)} paquet(s))",
                "has_custom_fsrs": has_custom_fsrs,
                "current_preset_names": [preset_name],
            }
        else:
            return {
                "done": False,
                "badge": "À assigner",
                "details": "Préréglage non assigné à tous les paquets EDN",
                "has_custom_fsrs": has_custom_fsrs,
                "current_preset_names": [preset_name],
            }
    except Exception as e:
        return {"done": False, "badge": "Erreur", "details": f"Erreur détection: {e}"}


# -----------------------------------------------------------------------------
# 7. Action: Initial Suspension of EDN Cards
# -----------------------------------------------------------------------------

def suspend_initial_edn_cards(col=None) -> Tuple[bool, str]:
    """
    Suspend new cards tagged EDN so the student can unsuspend them progressively.
    Never suspends cards already reviewed or in learning.
    """
    if col is None and mw:
        col = mw.col
    if not col:
        return False, "Collection Anki non disponible."

    search_prefix = "tag:EDN*"
    cids = col.find_cards(f"{search_prefix} is:new -is:suspended")
    if not cids:
        search_prefix = '"deck:*EDN*"'
        cids = col.find_cards(f"{search_prefix} is:new -is:suspended")

    if not cids:
        try:
            from .shared_menu import get_config, save_config
            shared_cfg = get_config()
            shared_cfg["initial_suspension_done"] = True
            save_config(shared_cfg)
        except Exception:
            pass
        return True, "Aucune nouvelle carte EDN à suspendre (déjà suspendues ou en révision)."

    try:
        col.sched.suspend_cards(cids)
        try:
            from .shared_menu import get_config, save_config
            shared_cfg = get_config()
            shared_cfg["initial_suspension_done"] = True
            save_config(shared_cfg)
        except Exception:
            pass
        return True, f"{len(cids)} carte(s) EDN suspendue(s) pour débuter l'apprentissage pas-à-pas."
    except Exception as e:
        return False, f"Erreur lors de la suspension des cartes : {e}"


def detect_initial_suspension_status(col=None) -> dict:
    """Detect whether initial suspension has been completed or if the deck is already initialized."""
    if col is None and mw:
        col = mw.col
    if not col:
        return {"done": False, "badge": "Non disponible", "details": "Collection non disponible"}

    try:
        from .shared_menu import get_config
        shared_cfg = get_config()
        if shared_cfg.get("initial_suspension_done"):
            return {
                "done": True,
                "badge": "Déjà configuré",
                "details": "Suspension initiale déjà validée sur ce profil"
            }

        edn_cids = col.find_cards("tag:EDN*")
        search_prefix = "tag:EDN*"
        if not edn_cids:
            edn_cids = col.find_cards('"deck:*EDN*"')
            search_prefix = '"deck:*EDN*"'

        if not edn_cids:
            return {"done": True, "badge": "À jour", "details": "Aucune carte EDN dans la collection"}

        total_edn = len(edn_cids)
        unsuspended_new = col.find_cards(f"{search_prefix} is:new -is:suspended")
        count_unsuspended_new = len(unsuspended_new)

        suspended = col.find_cards(f"{search_prefix} is:suspended")
        count_suspended = len(suspended)

        learned = col.find_cards(f"{search_prefix} -is:new")
        count_learned = len(learned)

        if count_unsuspended_new == 0:
            return {
                "done": True,
                "badge": "Déjà configuré",
                "details": f"Toutes les cartes sont suspendues ou apprises ({count_suspended} susp., {count_learned} apprises)"
            }

        managed_count = count_suspended + count_learned
        if managed_count > 0:
            ratio_managed = managed_count / total_edn
            if ratio_managed >= 0.50 or count_learned >= 30 or count_suspended >= 100:
                return {
                    "done": True,
                    "badge": "Déjà configuré",
                    "details": f"Deck déjà initialisé ({count_suspended} suspendues, {count_learned} apprises, {count_unsuspended_new} actives)"
                }

        return {
            "done": False,
            "badge": "À appliquer",
            "details": f"{count_unsuspended_new} nouvelle(s) carte(s) à suspendre pour débuter"
        }
    except Exception as e:
        return {"done": False, "badge": "Erreur", "details": f"Erreur détection: {e}"}


def detect_all_setup_statuses(col=None) -> Dict[str, dict]:
    """Run all detection checks and return status dictionary for each move."""
    return {
        "options": detect_global_settings_status(),
        "nids": detect_nid_repair_status(col=col),
        "preset": detect_edn_preset_status(col=col),
        "suspend": detect_initial_suspension_status(col=col),
        "symbols": detect_edn_symbols_status(col=col),
    }


# -----------------------------------------------------------------------------
# 8. Action: Import EDN Symbols
# -----------------------------------------------------------------------------

def _ensure_symbols_imported_when_ready(col=None, addons_status: Optional[dict] = None) -> None:
    """Import medical symbols from raccourcis.csv automatically once 2040501954 and col are ready."""
    target_col = col if col is not None else (getattr(mw, "col", None) if mw else None)
    if target_col is None or not hasattr(target_col, "db") or target_col.db is None:
        return
    try:
        missing = (addons_status or detect_required_addons_status()).get("missing", [])
        if 2040501954 in missing:
            return
        sym_status = detect_edn_symbols_status(col=target_col)
        if sym_status.get("done", False):
            return
        if mw is not None and getattr(mw, "col", None) is target_col:
            from .symbols_importer import import_edn_symbols
            import_edn_symbols(force=True)
    except Exception:
        pass


def apply_edn_symbols_import() -> Tuple[bool, str]:
    """Import medical abbreviations and symbols from raccourcis.csv into Anki collection."""
    try:
        from .symbols_importer import import_edn_symbols
        ok, msg, _ = import_edn_symbols(force=True)
        return ok, msg
    except Exception as e:
        return False, f"Erreur import symboles : {e}"


def detect_edn_symbols_status(col=None) -> dict:
    """Detect whether symbols from raccourcis.csv are already in table ins_symbols."""
    if col is None and mw:
        col = mw.col
    if not col or not hasattr(col, "db"):
        return {"done": False, "badge": "Non disponible", "details": "Collection non accessible"}
    try:
        from .symbols_importer import load_edn_symbols_from_csv
        symbols = load_edn_symbols_from_csv()
        if not symbols:
            return {"done": True, "badge": "À jour", "details": "Fichier de symboles vide"}

        tbl = col.db.first("SELECT name FROM sqlite_master WHERE type='table' AND name='ins_symbols'")
        if not tbl:
            return {
                "done": False,
                "badge": "À importer",
                "details": f"{len(symbols)} symboles médicaux à importer (Insert Symbols)"
            }

        rows = col.db.all("SELECT key FROM ins_symbols")
        existing_keys = {r[0] for r in rows}
        missing = [k for k, _ in symbols if k not in existing_keys]
        if not missing:
            return {
                "done": True,
                "badge": "Déjà configuré",
                "details": f"{len(symbols)} symboles et raccourcis importés"
            }
        elif len(missing) < len(symbols):
            return {
                "done": False,
                "badge": "Partiellement configuré",
                "details": f"{len(symbols) - len(missing)}/{len(symbols)} symboles présents ({len(missing)} manquants)"
            }
        else:
            return {
                "done": False,
                "badge": "À importer",
                "details": f"{len(symbols)} symboles à importer pour la saisie médicale"
            }
    except Exception as e:
        return {"done": False, "badge": "Erreur", "details": f"Erreur détection: {e}"}


# -----------------------------------------------------------------------------
# 9. Unified Multi-Step Assistant UI Dialog
# -----------------------------------------------------------------------------

class EDNSetupAssistantDialog(QDialog):
    """
    Unified, adaptive setup assistant:
    - Step 1: Missing add-ons installation.
    - Step 2: Guided AnkiCollab subscription.
    - Step 3: Recommended tutorial options application.
    """

    def __init__(self, parent=None, is_startup: bool = False, col=None):
        dlg_parent = parent if parent is not None else (mw if isinstance(mw, QWidget) else None)
        super().__init__(dlg_parent)
        self.setObjectName("ednSetupAssistantDialog")
        self.is_startup = is_startup
        self.active_col = col if col is not None else (getattr(mw, "col", None) if mw else None)
        self.addons_status = detect_required_addons_status()
        self._started_without_missing_addons = not bool(self.addons_status.get("missing", []))
        self._came_from_ankicollab = False
        _ensure_symbols_imported_when_ready(self.active_col, self.addons_status)
        self.statuses = detect_all_setup_statuses(col=self.active_col)
        self.setWindowTitle("Assistant d'installation — Anki EDN")
        self.setMinimumSize(560, 480)
        clamp_dialog_size(self, 680, 620)
        self._poll_timer: Optional[QTimer] = None
        self._last_poll_card_count: int = -1
        self._stable_poll_ticks: int = 0

        if self.is_startup:
            self._persist_shown_flag()

        self._init_ui()

    def _persist_shown_flag(self):
        try:
            from .shared_menu import get_config, save_config
            shared_cfg = get_config()
            shared_cfg["setup_assistant_shown"] = True
            save_config(shared_cfg)
        except Exception:
            pass

    def _init_ui(self):
        T = get_edn_palette()
        dark = T["dark"]
        self.T = T
        tooltip_qss = build_tooltip_qss(T, "ednSetupAssistantDialog")

        self.setStyleSheet(f"""
            QDialog#ednSetupAssistantDialog {{
                background-color: {T["bg_dialog"]};
                color: {T["text_main"]};
                font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif;
                font-size: 13px;
            }}
            QDialog#ednSetupAssistantDialog QLabel {{
                color: {T["text_main"]};
                background: transparent;
                border: none;
            }}
            QDialog#ednSetupAssistantDialog QCheckBox {{
                spacing: 8px;
                color: {T["text_main"]};
                font-size: 13px;
                background: transparent;
                border: none;
            }}
            QDialog#ednSetupAssistantDialog QCheckBox:disabled {{
                color: {T["text_muted"]};
            }}
            QDialog#ednSetupAssistantDialog QPushButton {{
                background-color: {T["btn_sec_bg"]};
                color: {T["text_main"]};
                border: 1px solid {T["btn_sec_border"]};
                padding: 7px 14px;
                border-radius: 5px;
                font-weight: 600;
                font-size: 12px;
            }}
            QDialog#ednSetupAssistantDialog QPushButton:hover {{
                background-color: {T["btn_sec_hover"]};
            }}
            QDialog#ednSetupAssistantDialog QPushButton:disabled {{
                color: {T["text_muted"]};
                opacity: 0.6;
            }}
            QDialog#ednSetupAssistantDialog QPushButton[primary="true"] {{
                background-color: {T["accent"]};
                color: {T["accent_text"]};
                border: none;
                padding: 8px 18px;
                font-weight: 700;
            }}
            QDialog#ednSetupAssistantDialog QPushButton[primary="true"]:hover {{
                background-color: {T["accent_hover"]};
            }}
            QDialog#ednSetupAssistantDialog QPushButton[primary="true"]:disabled {{
                background-color: {T["bg_subtle"]};
                color: {T["text_muted"]};
                border: 1px solid {T["border"]};
            }}
            QDialog#ednSetupAssistantDialog QProgressBar {{
                border: 1px solid {T["border"]};
                border-radius: 4px;
                background-color: {T["bg_subtle"]};
                height: 8px;
                text-align: center;
            }}
            QDialog#ednSetupAssistantDialog QProgressBar::chunk {{
                background-color: {T["accent"]};
                border-radius: 3px;
            }}
            {tooltip_qss}
        """)

        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(20, 18, 20, 18)
        self.main_layout.setSpacing(10)

        # Header title
        self.header_title = QLabel(
            f"<b style='font-size: 15px; color: {T['accent_link']};'>"
            "Configuration recommandée — Anki EDN"
            "</b>"
        )
        self.main_layout.addWidget(self.header_title)

        # Visual 3-step stepper bar
        stepper_frame = QFrame()
        stepper_frame.setStyleSheet(f"background: {T['bg_card']}; border: 1px solid {T['border']}; border-radius: 6px;")
        stepper_layout = QHBoxLayout(stepper_frame)
        stepper_layout.setContentsMargins(12, 6, 12, 6)
        stepper_layout.setSpacing(8)
        self._step_labels: List[QLabel] = []
        for idx_s, name_s in enumerate(["1. Extensions", "2. Paquet AnkiCollab", "3. Réglages"], start=0):
            if idx_s > 0:
                arrow = QLabel("›")
                arrow.setStyleSheet(f"color: {T['text_muted']}; font-weight: 700;")
                stepper_layout.addWidget(arrow)
            slbl = QLabel(name_s)
            slbl.setStyleSheet(f"font-size: 12px; color: {T['text_muted']};")
            self._step_labels.append(slbl)
            stepper_layout.addWidget(slbl)
        stepper_layout.addStretch()
        self.main_layout.addWidget(stepper_frame)

        # Stacked pages for the 3 steps
        self.stack = QStackedWidget(self)

        # Page 1: Addons
        self.page_addons = self._create_addons_page(dark)
        self.stack.addWidget(self.page_addons)

        # Page 2: AnkiCollab
        self.page_ankicollab = self._create_ankicollab_page(dark)
        self.stack.addWidget(self.page_ankicollab)

        # Page 3: Presets & moves
        self.page_presets = self._create_presets_page(dark)
        self.stack.addWidget(self.page_presets)

        self.main_layout.addWidget(self.stack)

        # Determine starting page
        missing = self.addons_status.get("missing", [])
        deck_count = deck_card_count(self.active_col)

        if missing and getattr(mw, "col", None) is not None:
            self._switch_page(0)
        elif deck_count == 0 and getattr(mw, "col", None) is not None:
            self._switch_page(1)
        else:
            self._switch_page(2)

    def _switch_page(self, idx: int):
        self.stack.setCurrentIndex(idx)
        T = getattr(self, "T", None) or get_edn_palette()
        accent = T["accent_link"]
        no_missing = getattr(self, "_started_without_missing_addons", False)
        if idx == 0:
            self.header_title.setText(f"<b style='font-size: 15px; color: {accent};'>Étape 1 sur 3 : Extensions indispensables</b>")
        elif idx == 1:
            self._came_from_ankicollab = True
            if no_missing:
                self.header_title.setText(
                    f"<b style='font-size: 15px; color: {accent};'>"
                    "Étape 1 sur 2 : Connexion AnkiCollab et téléchargement du paquet"
                    "</b>"
                )
            else:
                self.header_title.setText(
                    f"<b style='font-size: 15px; color: {accent};'>"
                    "Étape 2 sur 3 : Téléchargement du paquet officiel (AnkiCollab)"
                    "</b>"
                )
        else:
            if no_missing and getattr(self, "_came_from_ankicollab", False):
                self.header_title.setText(
                    f"<b style='font-size: 15px; color: {accent};'>"
                    "Étape 2 sur 2 : Finalisation des réglages — Anki EDN"
                    "</b>"
                )
            else:
                self.header_title.setText(
                    f"<b style='font-size: 15px; color: {accent};'>"
                    "Configuration recommandée — Anki EDN"
                    "</b>"
                )

        # Update visual 3-step stepper bar
        step_names = ["Extensions", "Paquet AnkiCollab", "Réglages"]
        for s_i, slbl in enumerate(getattr(self, "_step_labels", [])):
            if s_i < idx or (s_i == 0 and no_missing):
                slbl.setText(f"✓ {step_names[s_i]}")
                slbl.setStyleSheet(f"font-size: 12px; font-weight: 600; color: {T['success']};")
            elif s_i == idx:
                slbl.setText(f"{s_i + 1}. {step_names[s_i]}")
                slbl.setStyleSheet(f"font-size: 12px; font-weight: 700; color: {T['accent_link']};")
            else:
                slbl.setText(f"{s_i + 1}. {step_names[s_i]}")
                slbl.setStyleSheet(f"font-size: 12px; color: {T['text_muted']};")

    # --- Page 1: Addons ---
    def _create_addons_page(self, dark: bool) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 5, 0, 0)
        layout.setSpacing(12)

        desc = QLabel(
            "Pour faire fonctionner le paquet Anki EDN (synchronisation collaborative, "
            "liaison de cartes, recherche rapide et symboles médicaux), les extensions "
            "suivantes doivent être installées depuis AnkiWeb :"
        )
        desc.setWordWrap(True)
        layout.addWidget(desc)

        T = getattr(self, "T", None) or get_edn_palette(dark)
        list_frame = QFrame()
        list_frame.setObjectName("missingAddonsFrame")
        list_frame.setStyleSheet(f"""
            QFrame#missingAddonsFrame {{
                background-color: {T["bg_card"]};
                border: 1px solid {T["border"]};
                border-radius: 6px;
                padding: 10px;
            }}
            #missingAddonsFrame QLabel {{ border: none; background: transparent; }}
        """)
        list_layout = QVBoxLayout(list_frame)
        list_layout.setSpacing(6)

        missing = self.addons_status.get("missing", [])
        for aid in missing:
            name = ADDON_NAMES.get(aid, f"Extension AnkiWeb #{aid}")
            lbl = QLabel(f"• <b>{name}</b> (code : {aid})")
            lbl.setWordWrap(True)
            list_layout.addWidget(lbl)
        layout.addWidget(list_frame)

        self.addons_progress = QProgressBar()
        self.addons_progress.setRange(0, 0)
        self.addons_progress.setVisible(False)
        layout.addWidget(self.addons_progress)

        self.addons_status_lbl = QLabel(
            f"<span style='font-size: 12px; color: {T['text_muted']};'>"
            "Cliquez sur le bouton ci-dessous pour lancer le téléchargement automatique."
            "</span>"
        )
        self.addons_status_lbl.setWordWrap(True)
        layout.addWidget(self.addons_status_lbl)

        layout.addStretch()

        btn_row = QHBoxLayout()
        cancel_btn = QPushButton("Plus tard" if self.is_startup else "Fermer")
        cancel_btn.clicked.connect(self._on_cancel)
        btn_row.addWidget(cancel_btn)

        btn_row.addStretch()

        self.install_addons_btn = QPushButton("Télécharger et installer les extensions")
        self.install_addons_btn.setProperty("primary", True)
        self.install_addons_btn.clicked.connect(self._on_install_addons_clicked)
        btn_row.addWidget(self.install_addons_btn)

        layout.addLayout(btn_row)
        return widget

    def _on_install_addons_clicked(self):
        missing = missing_addons()
        if not missing:
            self._switch_page(1)
            return

        T = getattr(self, "T", None) or get_edn_palette()
        self.install_addons_btn.setEnabled(False)
        self.addons_progress.setVisible(True)
        self.addons_status_lbl.setText("<b>Téléchargement des extensions en cours depuis AnkiWeb...</b>")

        def on_done(log):
            self.addons_progress.setVisible(False)
            still_missing = missing_addons()
            if still_missing:
                names = ", ".join(ADDON_NAMES.get(a, str(a)) for a in still_missing)
                self.addons_status_lbl.setText(
                    f"<span style='color: {T['danger']}; font-weight: bold;'>"
                    f"Certaines extensions n'ont pas pu être installées ({names}). "
                    "Vérifiez votre connexion Internet et réessayez."
                    "</span>"
                )
                self.install_addons_btn.setText("Réessayer")
                self.install_addons_btn.setEnabled(True)
                return

            set_state(stage="addons_installed", banner_dismissed=False)
            try:
                from .symbols_importer import import_edn_symbols
                import_edn_symbols(force=True)
            except Exception:
                pass
            self.addons_status_lbl.setText(
                f"<span style='color: {T['success']}; font-weight: bold;'>"
                "Extensions installées avec succès ! Redémarrez Anki pour poursuivre."
                "</span>"
            )
            self.install_addons_btn.setText("Redémarrer Anki")
            self.install_addons_btn.setEnabled(True)
            try:
                self.install_addons_btn.clicked.disconnect()
            except Exception:
                pass
            self.install_addons_btn.clicked.connect(self._restart_or_close)

        download_addons(mw, mw.addonManager, missing, on_done)

    def _restart_or_close(self):
        self.accept()
        restart_fn = getattr(mw, "unload_and_restart", None)
        if callable(restart_fn):
            restart_fn()
        else:
            showInfo("Veuillez fermer et relancer Anki pour charger les nouvelles extensions.", parent=mw)

    # --- Page 2: AnkiCollab ---
    def _create_ankicollab_page(self, dark: bool) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 5, 0, 0)
        layout.setSpacing(12)

        desc = QLabel(
            "Toutes les extensions requises sont en place. L'étape suivante consiste à récupérer "
            "le paquet officiel Anki EDN sur AnkiCollab.<br><br>"
            "Dès que vous êtes connecté à AnkiCollab dans Anki, l'assistant abonne automatiquement "
            "votre profil au paquet et applique les réglages recommandés (mises à jour au lancement, "
            "suspension initiale des nouvelles cartes), sans avoir à coller de code manuellement."
        )
        desc.setWordWrap(True)
        layout.addWidget(desc)

        T = getattr(self, "T", None) or get_edn_palette(dark)
        code_frame = QFrame()
        code_frame.setObjectName("shareCodeFrame")
        code_frame.setStyleSheet(f"""
            QFrame#shareCodeFrame {{
                background-color: {T["bg_card"]};
                border: 1px solid {T["border"]};
                border-radius: 6px;
                padding: 10px;
            }}
            #shareCodeFrame QLabel {{ border: none; background: transparent; }}
        """)
        code_layout = QHBoxLayout(code_frame)
        code_layout.setContentsMargins(6, 4, 6, 4)
        code_layout.setSpacing(8)
        code = cfg().get("share_code", DEFAULT_SETUP_CONFIG["share_code"])
        code_lbl = QLabel(
            f"Code de partage : "
            f"<code style='font-size: 13px; font-weight: bold; color: {T['accent_link']};'>{code}</code>"
        )
        code_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        code_lbl.setWordWrap(True)
        code_layout.addWidget(code_lbl, 1)

        copy_code_btn = QPushButton("Copier")
        copy_code_btn.setToolTip("Copier le code de partage dans le presse-papiers.")
        def _copy_code():
            cb_clip = QApplication.clipboard()
            if cb_clip:
                cb_clip.setText(code)
            copy_code_btn.setText("Copié !")
            QTimer.singleShot(1800, lambda: copy_code_btn.setText("Copier"))
        copy_code_btn.clicked.connect(_copy_code)
        code_layout.addWidget(copy_code_btn)
        layout.addWidget(code_frame)

        logged_in = is_ankicollab_logged_in()
        if logged_in:
            status_text = (
                "<b>Session AnkiCollab détectée.</b><br>"
                "Cliquez sur le bouton ci-dessous pour abonner votre compte et télécharger "
                "automatiquement le paquet Anki EDN."
            )
            btn_text = "Télécharger le paquet EDN"
        else:
            status_text = (
                "1. Si vous n'avez pas encore de compte, inscrivez-vous sur "
                "<a href='https://www.ankicollab.com/signup'>ankicollab.com</a>.<br>"
                "2. Cliquez ensuite sur <b>Se connecter et télécharger</b> : la fenêtre AnkiCollab "
                "affichera un code à approuver dans votre navigateur (<i>Approve in your browser</i>, "
                "ou connexion par mot de passe). Une fois validé, le téléchargement démarrera automatiquement."
            )
            btn_text = "Se connecter et télécharger le paquet EDN"

        self.ankicollab_status_lbl = QLabel(status_text)
        self.ankicollab_status_lbl.setOpenExternalLinks(True)
        self.ankicollab_status_lbl.setWordWrap(True)
        layout.addWidget(self.ankicollab_status_lbl)

        self.ankicollab_progress = QProgressBar()
        self.ankicollab_progress.setRange(0, 0)
        self.ankicollab_progress.setVisible(False)
        layout.addWidget(self.ankicollab_progress)

        recovery_row = QHBoxLayout()
        recovery_row.setSpacing(8)
        self.check_deck_now_btn = QPushButton("Vérifier maintenant")
        self.check_deck_now_btn.setVisible(False)
        self.check_deck_now_btn.setToolTip("Vérifie immédiatement si le paquet Anki EDN a fini d'être importé.")
        self.check_deck_now_btn.clicked.connect(lambda: self._check_deck_arrival(force_check=True))
        recovery_row.addWidget(self.check_deck_now_btn)

        self.reopen_ankicollab_btn = QPushButton("Réouvrir AnkiCollab")
        self.reopen_ankicollab_btn.setVisible(False)
        self.reopen_ankicollab_btn.setToolTip("Relance la fenêtre AnkiCollab si le téléchargement n'a pas démarré.")
        self.reopen_ankicollab_btn.clicked.connect(self._on_open_ankicollab_clicked)
        recovery_row.addWidget(self.reopen_ankicollab_btn)
        recovery_row.addStretch()
        layout.addLayout(recovery_row)

        layout.addStretch()

        btn_row = QHBoxLayout()
        cancel_btn = QPushButton("Plus tard" if self.is_startup else "Fermer")
        cancel_btn.clicked.connect(self._on_cancel)
        btn_row.addWidget(cancel_btn)

        if not logged_in:
            signup_btn = QPushButton("S'inscrire sur AnkiCollab")
            signup_btn.clicked.connect(lambda: webbrowser.open("https://www.ankicollab.com/signup"))
            btn_row.addWidget(signup_btn)

        btn_row.addStretch()

        self.open_ankicollab_btn = QPushButton(btn_text)
        self.open_ankicollab_btn.setProperty("primary", True)
        self.open_ankicollab_btn.clicked.connect(self._on_open_ankicollab_clicked)
        btn_row.addWidget(self.open_ankicollab_btn)

        layout.addLayout(btn_row)
        return widget

    def _on_open_ankicollab_clicked(self):
        code = cfg().get("share_code", DEFAULT_SETUP_CONFIG["share_code"])
        ok, status = subscribe_ankicollab_directly(code=code, parent=self)

        if ok:
            self.ankicollab_status_lbl.setText(
                "<b>Abonnement enregistré et téléchargement lancé.</b><br>"
                "<i>En attente de la réception complète du paquet Anki EDN...</i>"
            )
            self.open_ankicollab_btn.setEnabled(False)
        elif status == "not_logged_in":
            self.ankicollab_status_lbl.setText(
                "<b>Connexion AnkiCollab non finalisée.</b><br>"
                "Si vous venez de créer votre compte, approuvez ensuite la connexion dans votre navigateur "
                "(<i>Approve in your browser</i>) puis cliquez à nouveau sur le bouton ci-dessous."
            )
            self.open_ankicollab_btn.setEnabled(True)
            return
        else:
            self.ankicollab_status_lbl.setText(
                "<b>Fenêtre AnkiCollab ouverte en mode manuel.</b><br>"
                "Collez le code (Ctrl+V) dans « Share code » et validez.<br>"
                "<i>En attente du téléchargement du paquet Anki EDN...</i>"
            )
            self.open_ankicollab_btn.setEnabled(False)

        self.ankicollab_progress.setVisible(True)
        self.check_deck_now_btn.setVisible(True)
        self.reopen_ankicollab_btn.setVisible(True)
        self._last_poll_card_count = deck_card_count(self.active_col)
        self._stable_poll_ticks = 0

        # Start live polling
        if self._poll_timer is None:
            self._poll_timer = QTimer(self)
            self._poll_timer.timeout.connect(self._check_deck_arrival)
            self._poll_timer.start(2500)

    def _check_deck_arrival(self, force_check: bool = False):
        cnt = deck_card_count(self.active_col)
        if cnt > 0:
            if cnt == self._last_poll_card_count:
                self._stable_poll_ticks += 1
            else:
                self._last_poll_card_count = cnt
                self._stable_poll_ticks = 0
            self.ankicollab_status_lbl.setText(
                f"<b>Réception du paquet Anki EDN en cours...</b> ({cnt} cartes détectées)"
            )

        if cnt > 0 and not ankicollab_window_open() and (force_check or self._stable_poll_ticks >= 3):
            if self._poll_timer:
                self._poll_timer.stop()
                self._poll_timer = None
            self.ankicollab_progress.setVisible(False)
            try:
                from .nid_repair import migrate_nids
                migrate_nids(col=self.active_col, auto=True, silent=True, trigger_sync=False)
            except Exception:
                pass
            self.statuses = detect_all_setup_statuses(col=self.active_col)
            self._rebuild_presets_page()
            self._switch_page(2)
        elif force_check and cnt == 0:
            tooltip("Le paquet Anki EDN n'est pas encore détecté dans la collection.", parent=self)

    # --- Page 3: Presets & Tutorial Moves ---
    def _create_presets_page(self, dark: bool) -> QWidget:
        self.presets_widget = QWidget()
        self.presets_layout = QVBoxLayout(self.presets_widget)
        self.presets_layout.setContentsMargins(0, 5, 0, 0)
        self.presets_layout.setSpacing(10)

        self._populate_presets_content(dark)
        return self.presets_widget

    @staticmethod
    def _clear_layout(layout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
            elif item.layout() is not None:
                EDNSetupAssistantDialog._clear_layout(item.layout())
                item.layout().deleteLater()

    def _rebuild_presets_page(self):
        dark = is_dark_mode()
        self._clear_layout(self.presets_layout)
        self._populate_presets_content(dark)

    def _populate_presets_content(self, dark: bool):
        T = getattr(self, "T", None) or get_edn_palette(dark)
        all_done = all(s.get("done", False) for s in self.statuses.values())
        if all_done:
            desc_text = (
                "Le paquet Anki EDN est présent et déjà configuré selon les recommandations "
                "du tutoriel officiel. Vous pouvez fermer cet assistant."
            )
        else:
            desc_text = (
                "Le paquet Anki EDN est présent dans votre collection. "
                "Appliquez en un clic les réglages recommandés par le tutoriel officiel :"
            )

        desc = QLabel(desc_text)
        desc.setWordWrap(True)
        self.presets_layout.addWidget(desc)

        if all_done:
            banner = QLabel(
                f"<div style='background-color: {T['success_bg']}; border: 1px solid {T['success_border']}; "
                f"border-radius: 5px; padding: 7px 12px; color: {T['success']}; font-size: 11.5px; font-weight: 600;'>"
                "Tous les réglages recommandés sont déjà configurés sur ce profil."
                "</div>"
            )
            banner.setWordWrap(True)
            self.presets_layout.addWidget(banner)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")

        # Frame with options
        frame = QFrame()
        frame.setObjectName("presetOptionsFrame")
        frame.setStyleSheet(f"""
            QFrame#presetOptionsFrame {{
                background-color: {T["bg_card"]};
                border: 1px solid {T["border"]};
                border-radius: 6px;
                padding: 10px;
            }}
            #presetOptionsFrame QLabel {{ border: none; background: transparent; }}
            #presetOptionsFrame QWidget {{ border: none; background: transparent; }}
        """)
        frame_layout = QVBoxLayout(frame)
        frame_layout.setSpacing(10)

        # Options (libellés accessibles aux débutants ; détails techniques en sous-texte/infobulle)
        self.cb_options, row_opt = self._create_option_row(
            "Mises à jour automatiques & synchronisation AnkiWeb",
            "Active le téléchargement des mises à jour AnkiCollab au démarrage, la suspension automatique des nouvelles cartes et la synchronisation AnkiWeb.",
            self.statuses.get("options", {}),
            dark
        )
        frame_layout.addWidget(row_opt)

        preset_status = self.statuses.get("preset", {})
        self.cb_preset, row_pre = self._create_option_row(
            "Appliquer le préréglage « Anki EDN » (FSRS 88 % — remplace le préréglage du paquet)",
            "Crée et assigne le préréglage « Anki EDN » (FSRS 88 %, 50 nlles/jour, sangsue à 12, cartes sœurs enfouies) "
            "aux paquets EDN. Laissez décoché si vous utilisez déjà vos propres paramètres FSRS ; votre ancien préréglage n'est jamais supprimé.",
            preset_status,
            dark
        )
        frame_layout.addWidget(row_pre)

        cur_names = ", ".join(preset_status.get("current_preset_names") or []) or "actuel"
        if preset_status.get("custom_preset") or preset_status.get("has_custom_fsrs"):
            preset_note = QLabel(
                f"Attention : si vous avez déjà vos propres paramètres FSRS (préréglage « {cur_names} »), "
                "laissez cette case décochée. L'appliquer bascule vos paquets EDN sur le préréglage « Anki EDN » "
                "(votre ancien préréglage reste toutefois intact dans Options du paquet > Préréglage)."
            )
            preset_note.setStyleSheet(
                f"background-color: {T['warning_bg']}; border: 1px solid {T['warning_border']}; "
                f"border-radius: 5px; padding: 6px 10px; font-size: 11px; color: {T['warning']};"
            )
        else:
            preset_note = QLabel(
                "Décocher si vous avez déjà configuré vos propres paramètres FSRS sur un autre préréglage."
            )
            preset_note.setStyleSheet(f"font-size: 11px; color: {T['text_muted']};")
        preset_note.setWordWrap(True)
        preset_note.setContentsMargins(22, 0, 0, 2)
        frame_layout.addWidget(preset_note)

        self.cb_suspend, row_sus = self._create_option_row(
            "Démarrer proprement item par item (suspension initiale)",
            "Met toutes les nouvelles cartes en pause au départ pour débloquer uniquement les items étudiés. Décoché automatiquement si vous avez déjà commencé.",
            self.statuses.get("suspend", {}),
            dark
        )
        frame_layout.addWidget(row_sus)

        self.cb_nids, row_nid = self._create_option_row(
            "Activer la navigation entre cartes liées (réparation des liens)",
            "Aligne les identifiants locaux (NID) des notes pour que les liens cliquables et aperçus entre cartes fonctionnent immédiatement.",
            self.statuses.get("nids", {}),
            dark
        )
        frame_layout.addWidget(row_nid)

        self.cb_symbols, row_sym = self._create_option_row(
            "Raccourcis de saisie des symboles médicaux",
            "Importe le dictionnaire raccourcis.csv (flèches, unités, abréviations) dans Symbols As You Type.",
            self.statuses.get("symbols", {}),
            dark
        )
        frame_layout.addWidget(row_sym)
        frame_layout.addStretch()

        scroll.setWidget(frame)
        self.presets_layout.addWidget(scroll, 1)

        # Action Buttons
        btn_layout = QHBoxLayout()
        cancel_text = "Plus tard" if self.is_startup else "Fermer"
        self.cancel_btn = QPushButton(cancel_text)
        self.cancel_btn.clicked.connect(self._on_cancel)
        btn_layout.addWidget(self.cancel_btn)

        btn_layout.addStretch()

        self.apply_btn = QPushButton("Appliquer la configuration recommandée")
        self.apply_btn.setProperty("primary", True)
        self.apply_btn.clicked.connect(self._on_apply)
        btn_layout.addWidget(self.apply_btn)

        self.presets_layout.addLayout(btn_layout)
        self._update_button_state()

    def _create_option_row(self, title: str, tooltip_text: str, status: dict, dark: bool) -> Tuple[QCheckBox, QWidget]:
        row_widget = QWidget()
        row_layout = QVBoxLayout(row_widget)
        row_layout.setContentsMargins(0, 2, 0, 2)
        row_layout.setSpacing(2)

        top_layout = QHBoxLayout()
        top_layout.setContentsMargins(0, 0, 0, 0)
        top_layout.setSpacing(8)

        cb = QCheckBox(title)
        cb.setToolTip(tooltip_text)
        is_done = status.get("done", False)
        cb.setChecked(not is_done)
        top_layout.addWidget(cb, 1)

        badge_text = status.get("badge", "Déjà configuré" if is_done else "À appliquer")
        if is_done:
            b_bg = "#1b3320" if dark else "#e6f4ea"
            b_text = "#73c991" if dark else "#137333"
            b_border = "#2d5a37" if dark else "#ceead6"
        else:
            b_bg = "#172554" if dark else "#e0f2fe"
            b_text = "#60a5fa" if dark else "#0369a1"
            b_border = "#1d4ed8" if dark else "#bae6fd"

        badge_lbl = QLabel(
            f"<span style='padding: 2px 7px; border-radius: 4px; font-size: 10.5px; "
            f"font-weight: 600; background: {b_bg}; color: {b_text}; border: 1px solid {b_border};'>"
            f"{badge_text}</span>"
        )
        badge_lbl.setStyleSheet("border: none; background: transparent;")
        top_layout.addWidget(badge_lbl, 0)
        row_layout.addLayout(top_layout)

        detail_text = status.get("details", "")
        if detail_text:
            text_muted = "#7f848e" if dark else "#6c757d"
            detail_lbl = QLabel(f"<span style='font-size: 11px; color: {text_muted};'>• {detail_text}</span>")
            detail_lbl.setStyleSheet("border: none; background: transparent; padding: 2px 0;")
            detail_lbl.setContentsMargins(22, 0, 0, 0)
            detail_lbl.setWordWrap(True)
            row_layout.addWidget(detail_lbl)

        cb.toggled.connect(self._update_button_state)
        return cb, row_widget

    def _update_button_state(self):
        if not hasattr(self, "apply_btn"):
            return
        has_checked = bool(
            (hasattr(self, "cb_options") and self.cb_options.isChecked()) or
            (hasattr(self, "cb_preset") and self.cb_preset.isChecked()) or
            (hasattr(self, "cb_suspend") and self.cb_suspend.isChecked()) or
            (hasattr(self, "cb_nids") and self.cb_nids.isChecked()) or
            (hasattr(self, "cb_symbols") and self.cb_symbols.isChecked())
        )
        if has_checked:
            self.apply_btn.setText("Appliquer les réglages sélectionnés")
            self.apply_btn.setEnabled(True)
            if hasattr(self, "cancel_btn"):
                self.cancel_btn.setVisible(True)
        else:
            self.apply_btn.setText("Fermer")
            if hasattr(self, "cancel_btn"):
                self.cancel_btn.setVisible(False)

    def reject(self):
        self._persist_shown_flag()
        if self._poll_timer:
            self._poll_timer.stop()
            self._poll_timer = None
        super().reject()

    def closeEvent(self, event):
        self._persist_shown_flag()
        if self._poll_timer:
            self._poll_timer.stop()
            self._poll_timer = None
        super().closeEvent(event)

    def _on_cancel(self):
        if get_state().get("stage") == "addons_installed":
            set_state(stage="ankicollab_dismissed")
        self.reject()
        if self.is_startup and getattr(mw, "app", None):
            tooltip(
                "Assistant reporté. Retrouvez-le à tout moment dans Anki EDN > Assistant d'installation & réglages du tuto...",
                period=3500
            )

    def _on_apply(self):
        has_checked = bool(
            (hasattr(self, "cb_options") and self.cb_options.isChecked()) or
            (hasattr(self, "cb_preset") and self.cb_preset.isChecked()) or
            (hasattr(self, "cb_suspend") and self.cb_suspend.isChecked()) or
            (hasattr(self, "cb_nids") and self.cb_nids.isChecked()) or
            (hasattr(self, "cb_symbols") and self.cb_symbols.isChecked())
        )
        if not has_checked:
            self.accept()
            return

        reports: List[Tuple[str, bool, str]] = []
        self.apply_btn.setEnabled(False)
        self.apply_btn.setText("Application en cours...")
        QApplication.setOverrideCursor(QCursor(Qt.CursorShape.WaitCursor))
        try:
            QApplication.processEvents()
            if hasattr(self, "cb_options") and self.cb_options.isChecked():
                ok, msg = apply_global_ankicollab_settings()
                reports.append(("Options AnkiCollab", bool(ok), msg))

            if hasattr(self, "cb_preset") and self.cb_preset.isChecked():
                preset_st = self.statuses.get("preset", {})
                apply_preset_confirmed = True
                if preset_st.get("custom_preset") or preset_st.get("has_custom_fsrs"):
                    cur_names = ", ".join(preset_st.get("current_preset_names") or []) or "actuel"
                    msg_box = QMessageBox(self)
                    msg_box.setIcon(QMessageBox.Icon.Warning)
                    msg_box.setWindowTitle("Confirmer le changement de préréglage FSRS")
                    msg_box.setText(
                        f"Vos paquets EDN utilisent actuellement le préréglage « {cur_names} ».\n\n"
                        "Appliquer le préréglage « Anki EDN » (FSRS 88 %, 50 nouvelles cartes/jour) "
                        "va basculer ces paquets vers ce nouveau préréglage.\n\n"
                        "Votre ancien préréglage ne sera pas supprimé : il restera disponible dans "
                        "Options du paquet > Préréglage."
                    )
                    keep_btn = msg_box.addButton(
                        "Conserver mon préréglage actuel", QMessageBox.ButtonRole.RejectRole
                    )
                    replace_btn = msg_box.addButton(
                        "Remplacer par « Anki EDN »", QMessageBox.ButtonRole.AcceptRole
                    )
                    msg_box.setDefaultButton(keep_btn)
                    msg_box.exec()
                    if msg_box.clickedButton() != replace_btn:
                        apply_preset_confirmed = False

                if apply_preset_confirmed:
                    ok, msg = apply_edn_deck_preset(col=self.active_col)
                    reports.append(("Préréglage FSRS", bool(ok), msg))
                else:
                    reports.append(("Préréglage FSRS", True, "Préréglage actuel conservé (non modifié)."))

            if hasattr(self, "cb_suspend") and self.cb_suspend.isChecked():
                ok, msg = suspend_initial_edn_cards(col=self.active_col)
                reports.append(("Suspension initiale", bool(ok), msg))

            if hasattr(self, "cb_nids") and self.cb_nids.isChecked():
                ok, msg = repair_nids_and_sync(col=self.active_col)
                reports.append(("Réparation NID", bool(ok), msg))

            if hasattr(self, "cb_symbols") and self.cb_symbols.isChecked():
                ok, msg = apply_edn_symbols_import()
                reports.append(("Symboles médicaux", bool(ok), msg))
        finally:
            QApplication.restoreOverrideCursor()
            self.apply_btn.setEnabled(True)

        all_ok = all(ok for _, ok, _ in reports)
        if all_ok:
            try:
                set_state(stage="done", banner_dismissed=False)
                from .shared_menu import get_config, save_config
                shared_cfg = get_config()
                shared_cfg["setup_assistant_shown"] = True
                shared_cfg["setup_assistant_completed"] = True
                shared_cfg.setdefault("fsrs_install_time", time.time())
                save_config(shared_cfg)
            except Exception:
                pass
            if mw and getattr(mw, "deckBrowser", None):
                try:
                    mw.deckBrowser.refresh()
                except Exception:
                    pass
            self.accept()
            lines = [f"• [OK] {label} : {msg}" for label, _, msg in reports]
            report_txt = "\n".join(lines) if lines else "Aucune option sélectionnée."
            if isinstance(mw, QWidget):
                _show_setup_done_dialog(report_txt, parent=self.parent())
            else:
                showInfo(
                    f"Configuration terminée avec succès !\n\n{report_txt}",
                    parent=self.parent(),
                    title="Assistant Anki EDN"
                )
        else:
            self.statuses = detect_all_setup_statuses(col=self.active_col)
            self._rebuild_presets_page()
            lines = [f"• [{'OK' if ok else 'Erreur'}] {label} : {msg}" for label, ok, msg in reports]
            showInfo(
                "Certaines étapes ont rencontré une erreur :\n\n" + "\n".join(lines),
                parent=self,
                title="Assistant Anki EDN"
            )


def _show_setup_done_dialog(report_txt: str, parent=None) -> None:
    """Affiche un écran de fin sobre et orienté action pour débloquer le premier item."""
    T = get_edn_palette()
    dlg = QDialog(parent or mw)
    dlg.setObjectName("ednSetupDoneDialog")
    dlg.setWindowTitle("Anki EDN — Installation terminée")
    dlg.setMinimumWidth(460)
    clamp_dialog_size(dlg, 540, 420)
    tooltip_qss = build_tooltip_qss(T, "ednSetupDoneDialog")

    dlg.setStyleSheet(f"""
        QDialog#ednSetupDoneDialog {{
            background-color: {T["bg_dialog"]};
            color: {T["text_main"]};
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif;
            font-size: 13px;
        }}
        #ednSetupDoneDialog QLabel {{
            color: {T["text_main"]};
            background: transparent;
            border: none;
        }}
        #ednSetupDoneDialog QPushButton {{
            background-color: {T["btn_sec_bg"]};
            color: {T["text_main"]};
            border: 1px solid {T["btn_sec_border"]};
            padding: 7px 14px;
            border-radius: 5px;
            font-weight: 600;
            font-size: 12px;
        }}
        #ednSetupDoneDialog QPushButton:hover {{
            background-color: {T["btn_sec_hover"]};
        }}
        #ednSetupDoneDialog QPushButton[primary="true"] {{
            background-color: {T["accent"]};
            color: {T["accent_text"]};
            border: none;
            padding: 8px 18px;
            font-weight: 700;
        }}
        #ednSetupDoneDialog QPushButton[primary="true"]:hover {{
            background-color: {T["accent_hover"]};
        }}
        {tooltip_qss}
    """)

    layout = QVBoxLayout(dlg)
    layout.setContentsMargins(20, 18, 20, 18)
    layout.setSpacing(12)

    title_lbl = QLabel(
        f"<b style='font-size: 15px; color: {T['success']};'>Configuration terminée avec succès</b>"
    )
    layout.addWidget(title_lbl)

    report_lbl = QLabel(report_txt.replace("\n", "<br>"))
    report_lbl.setWordWrap(True)
    report_lbl.setStyleSheet(
        f"background-color: {T['bg_card']}; border: 1px solid {T['border']}; "
        f"border-radius: 6px; padding: 10px 12px; font-size: 12px; color: {T['text_main']};"
    )
    layout.addWidget(report_lbl)

    next_lbl = QLabel(
        "Votre paquet <b>Anki EDN</b> est prêt. Pour démarrer sans être submergé, "
        "débloquez maintenant votre premier item étudié (Ctrl+Alt+U)."
    )
    next_lbl.setWordWrap(True)
    layout.addWidget(next_lbl)

    btn_row = QHBoxLayout()
    close_btn = QPushButton("Fermer")
    close_btn.clicked.connect(dlg.reject)
    btn_row.addWidget(close_btn)
    btn_row.addStretch()

    unlock_btn = QPushButton("Débloquer mon premier item maintenant")
    unlock_btn.setProperty("primary", True)

    def _launch_unlock():
        dlg.accept()
        try:
            from .unlock_item import show_unlock_item_dialog
            show_unlock_item_dialog(parent=mw)
        except Exception:
            pass

    unlock_btn.clicked.connect(_launch_unlock)
    btn_row.addWidget(unlock_btn)
    layout.addLayout(btn_row)

    dlg.exec()


def open_setup_assistant_dialog(parent=None, is_startup: bool = False, col=None) -> None:
    """Open the setup assistant modal dialog."""
    if is_startup:
        try:
            from .shared_menu import get_config, save_config
            shared_cfg = get_config()
            shared_cfg["setup_assistant_shown"] = True
            save_config(shared_cfg)
        except Exception:
            pass
    d = EDNSetupAssistantDialog(parent=parent or mw, is_startup=is_startup, col=col)
    d.exec()


def check_startup_assistant() -> None:
    """
    On profile open:
    Check once at installation if the tutorial setup is needed.
    Never spams update notifications at startup.
    """
    if not mw:
        return
    try:
        from .shared_menu import get_config, save_config
        shared_cfg = get_config()
        st = get_state()

        resume_after_addons = st.get("stage") == "addons_installed" and deck_card_count() == 0
        if not resume_after_addons and (
            shared_cfg.get("setup_assistant_shown", False)
            or shared_cfg.get("setup_assistant_completed", False)
            or st.get("stage") == "done"
        ):
            if st.get("stage") != "done" and deck_card_count() > 0:
                set_state(stage="done")
            return

        col = getattr(mw, "col", None)
        addons_st = detect_required_addons_status()
        _ensure_symbols_imported_when_ready(col, addons_st)
        statuses = detect_all_setup_statuses(col=col)
        if all(s.get("done", False) for s in statuses.values()) and addons_st.get("done", True):
            shared_cfg["setup_assistant_shown"] = True
            shared_cfg["setup_assistant_completed"] = True
            save_config(shared_cfg)
            set_state(stage="done")
            return

        timer = QTimer(mw)

        def tick():
            if mw.col is None:
                timer.stop()
            elif not mw.progress.busy() and QApplication.activeModalWidget() is None:
                timer.stop()
                sync_first_then(lambda: open_setup_assistant_dialog(parent=mw, is_startup=True))

        timer.timeout.connect(tick)
        QTimer.singleShot(3500, lambda: timer.start(1000))
    except Exception as e:
        print(f"[setup_assistant] Erreur vérification démarrage: {e}")


SETUP_BANNER_ELEMENT_ID = "edn-setup-resume-banner"
_SETUP_BANNER_HOOKS_INSTALLED = False


def get_incomplete_setup_info(col=None) -> Optional[dict]:
    """Return current unfinished setup step metadata, or None if complete or dismissed."""
    try:
        from .shared_menu import get_config
        shared_cfg = get_config()
    except Exception:
        shared_cfg = {}

    st = get_state()
    if (
        st.get("stage") == "done"
        or shared_cfg.get("setup_assistant_completed", False)
        or st.get("banner_dismissed", False)
    ):
        return None

    missing = detect_required_addons_status().get("missing", [])
    if missing:
        return {
            "step": 1,
            "total": 3,
            "label": "Extensions indispensables à installer",
            "cta": "Reprendre l'installation",
        }

    target_col = col if col is not None else (getattr(mw, "col", None) if mw else None)
    if deck_card_count(target_col) == 0:
        return {
            "step": 2,
            "total": 3,
            "label": "Téléchargement du paquet Anki EDN (AnkiCollab)",
            "cta": "Reprendre l'installation",
        }

    statuses = detect_all_setup_statuses(col=target_col)
    if not all(s.get("done", False) for s in statuses.values()):
        return {
            "step": 3,
            "total": 3,
            "label": "Finalisation des réglages recommandés",
            "cta": "Finaliser l'installation",
        }

    return None


def render_deck_browser_setup_banner(
    stats_html: str,
    col=None,
    info: Optional[dict] = None,
) -> str:
    """Prepend a sober resume banner to DeckBrowser stats when EDN setup is unfinished."""
    existing = stats_html or ""
    if SETUP_BANNER_ELEMENT_ID in existing:
        return existing

    if info is None:
        info = get_incomplete_setup_info(col=col)
    if not info:
        return existing

    step = int(info.get("step", 1))
    total = int(info.get("total", 3))
    label = str(info.get("label", ""))
    cta = str(info.get("cta", "Reprendre l'installation"))

    banner_html = (
        f'<div id="{SETUP_BANNER_ELEMENT_ID}" '
        'style="max-width: 640px; margin: 12px auto 8px auto; padding: 9px 14px; '
        'border-radius: 6px; border: 1px solid var(--border, #94a3b8); '
        'background: var(--canvas-elevated, rgba(148, 163, 184, 0.10)); '
        'color: var(--fg, inherit); font-size: 12.5px; line-height: 1.45; '
        'display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px;">'
        f'<span><b>Installation Anki EDN en cours (étape {step}/{total})</b> : {label}</span>'
        '<span style="display: inline-flex; align-items: center; gap: 8px;">'
        '<button type="button" onclick="pycmd(\'edn_resume_setup\'); return false;" '
        'style="cursor: pointer; padding: 4px 12px; border-radius: 5px; '
        'border: 1px solid var(--link, #2563eb); background: var(--link, #2563eb); '
        'color: #ffffff; font-size: 12px; font-weight: 600; font-family: inherit;">'
        f'{cta}</button>'
        '<button type="button" onclick="pycmd(\'edn_dismiss_setup_banner\'); return false;" '
        'style="cursor: pointer; padding: 4px 10px; border-radius: 5px; '
        'border: 1px solid var(--border, #94a3b8); background: transparent; '
        'color: var(--fg-subtle, inherit); font-size: 12px; font-family: inherit;">'
        'Masquer</button>'
        '</span>'
        '</div>'
    )
    return f"{banner_html}{existing}"


def on_deck_browser_will_render_setup_banner(deck_browser: Any, content: Any) -> None:
    """DeckBrowser hook: show resume banner if setup is incomplete."""
    try:
        if hasattr(content, "stats"):
            col = getattr(mw, "col", None) if mw else None
            content.stats = render_deck_browser_setup_banner(content.stats or "", col=col)
    except Exception as e:
        print(f"[setup_assistant] Erreur bandeau reprise: {e}")


def on_setup_banner_webview_message(
    handled: Tuple[bool, Any],
    message: str,
    context: Any,
) -> Tuple[bool, Any]:
    """Handle pycmd actions from the DeckBrowser setup resume banner."""
    if message == "edn_resume_setup":
        try:
            open_setup_assistant_dialog(parent=mw, is_startup=False)
        except Exception as e:
            print(f"[setup_assistant] Erreur reprise installation: {e}")
        return (True, None)
    if message == "edn_dismiss_setup_banner":
        try:
            set_state(banner_dismissed=True)
            if mw and getattr(mw, "deckBrowser", None):
                mw.deckBrowser.refresh()
        except Exception as e:
            print(f"[setup_assistant] Erreur masquage bandeau: {e}")
        return (True, None)
    return handled


def init_setup_assistant_hooks() -> None:
    """Hook startup verification into profile_did_open and DeckBrowser resume banner."""
    global _SETUP_BANNER_HOOKS_INSTALLED
    gui_hooks.profile_did_open.append(check_startup_assistant)
    if not _SETUP_BANNER_HOOKS_INSTALLED:
        if hasattr(gui_hooks, "deck_browser_will_render_content"):
            gui_hooks.deck_browser_will_render_content.append(
                on_deck_browser_will_render_setup_banner
            )
        if hasattr(gui_hooks, "webview_did_receive_js_message"):
            gui_hooks.webview_did_receive_js_message.append(
                on_setup_banner_webview_message
            )
        _SETUP_BANNER_HOOKS_INSTALLED = True
