"""

Anki EDN Shared Menu Manager

Provides a centralized menu system for all EDN modules.

"""

from aqt import mw

from aqt.qt import *

from typing import Callable, Optional, Dict, List

import json
import os
import re
import sys



# Singleton menu instance

_edn_menu = None

_config_path = None  # Will be initialized lazily when needed



_local_registry = {}



def _get_registry() -> dict:

    """Get the global module registry shared across all EDN addons via mw."""

    if mw is None:

        return _local_registry

    if not hasattr(mw, '_edn_registered_modules'):

        mw._edn_registered_modules = {}

    if _local_registry:

        mw._edn_registered_modules.update(_local_registry)

        _local_registry.clear()

    mw._edn_registered_modules.pop('anki_edn_nid', None)

    return mw._edn_registered_modules



def _get_config_path():

    """Get config path dynamically based on currently active profile or fallback."""

    try:

        if mw and hasattr(mw, "pm") and mw.pm:

            # 1. Active profile folder if open

            try:

                if getattr(mw.pm, "name", None):

                    folder = mw.pm.profileFolder()

                    path = os.path.join(folder, "edn_shared_config.json")

                    if os.path.exists(path):

                        return path

                    # Auto-seed from other profiles if not yet created in active profile

                    base_dir = getattr(mw.pm, "base", None)

                    if base_dir and os.path.exists(base_dir):

                        for sub in os.listdir(base_dir):

                            candidate = os.path.join(base_dir, sub, "edn_shared_config.json")

                            if os.path.isfile(candidate):

                                try:

                                    import shutil

                                    shutil.copyfile(candidate, path)

                                    return path

                                except Exception:

                                    pass

                    return path

            except Exception:

                pass

            # 2. Base directory fallback before profile is fully opened

            base_dir = getattr(mw.pm, "base", None)

            if base_dir and os.path.exists(base_dir):

                for sub in os.listdir(base_dir):

                    candidate = os.path.join(base_dir, sub, "edn_shared_config.json")

                    if os.path.isfile(candidate):

                        return candidate

    except Exception:

        pass

    # 3. Environment APPDATA fallback

    try:

        appdata = os.environ.get("APPDATA")

        if appdata:

            anki2_dir = os.path.join(appdata, "Anki2")

            if os.path.exists(anki2_dir):

                for sub in os.listdir(anki2_dir):

                    candidate = os.path.join(anki2_dir, sub, "edn_shared_config.json")

                    if os.path.isfile(candidate):

                        return candidate

    except Exception:

        pass

    return None





def is_protect_user_edits_enabled() -> bool:

    """Check if automatic protection of user-modified fields is enabled."""

    cfg = get_config()

    return bool(cfg.get("protect_user_edits", False))



def set_protect_user_edits_enabled(enabled: bool) -> None:

    """Enable or disable protection of user-modified fields."""

    cfg = get_config()

    cfg["protect_user_edits"] = bool(enabled)

    save_config(cfg)



def protect_user_edits_now(parent=None) -> int:

    """Manually protect user-modified fields across EDN decks."""

    try:

        try:

            if __package__:

                from .field_protection import protect_all_user_edits_now

            else:

                from field_protection import protect_all_user_edits_now

        except (ImportError, ModuleNotFoundError):

            from Anki_EDN_Installer.field_protection import protect_all_user_edits_now

        return protect_all_user_edits_now(parent=parent)

    except Exception as e:

        if parent:

            from aqt.utils import showInfo

            showInfo(f"Erreur lors de la protection des champs: {e}", parent=parent)

        return 0



def show_onboarding_guide(parent=None, updated: bool = False) -> None:

    """Open the official Anki EDN tutorial in the web browser (no popup)."""

    url = "https://c2su.github.io/Anki_EDN/Anki_EDN.html"

    try:

        from aqt.qt import QDesktopServices, QUrl

        QDesktopServices.openUrl(QUrl(url))

    except Exception:

        import webbrowser

        webbrowser.open(url)



def open_setup_assistant_dialog(parent=None, is_startup: bool = False) -> None:

    """Open the setup assistant modal dialog."""

    try:

        try:

            if __package__:

                from .setup_assistant import open_setup_assistant_dialog as _open

            else:

                from setup_assistant import open_setup_assistant_dialog as _open

        except (ImportError, ModuleNotFoundError):

            from Anki_EDN_Installer.setup_assistant import open_setup_assistant_dialog as _open

        _open(parent=parent, is_startup=is_startup)

    except Exception as e:

        print(f"[shared_menu] Erreur assistant: {e}")



def _ensure_standard_menu_actions(menu) -> None:
    """Ensure standard EDN management actions (Setup Assistant, Settings) exist idempotently."""
    if not menu:
        return

    # Clean up obsolete guide, symbols importer, quick tagger and direct protection actions
    for act in list(menu.actions()):
        txt = act.text() or ""
        obj = act.objectName() or ""
        if (
            obj in ("EDN_Guide_Action", "EDN_Protect_Action", "EDN_Manual_Protect_Action", "EDN_Check_Updates_Action")
            or "Guide" in txt or "Vérifier les nouveautés" in txt
            or ("Prot" in txt and "champ" in txt.lower())
            or "Importer les symboles" in txt
            or "étiquette à la volée" in txt.lower()
            or "etiquette a la volee" in txt.lower()
            or "réparer les nid" in txt.lower()
            or "reparer les nid" in txt.lower()
            or "anki_edn_nid" in obj.lower()
        ):
            menu.removeAction(act)
            try:
                act.deleteLater()
            except Exception:
                pass

    if mw:
        for act in list(mw.actions()):
            obj = act.objectName() or ""
            txt = act.text() or ""
            if (
                obj.startswith("EDN_ShortcutOnly_quick_tagger")
                or "étiquette à la volée" in txt.lower()
                or "etiquette a la volee" in txt.lower()
            or "réparer les nid" in txt.lower()
            or "reparer les nid" in txt.lower()
            or "anki_edn_nid" in obj.lower()
            ):
                mw.removeAction(act)
                try:
                    act.deleteLater()
                except Exception:
                    pass

    action_map = {act.objectName(): act for act in menu.actions() if act.objectName()}

    # 1. Assistant d'installation & réglages du tuto...
    if "EDN_Tuto_Settings_Action" not in action_map:
        tuto_action = QAction("Assistant d'installation & réglages du tuto...", mw)
        tuto_action.setObjectName("EDN_Tuto_Settings_Action")
        tuto_action.setMenuRole(QAction.MenuRole.NoRole)
        tuto_action.triggered.connect(lambda: open_setup_assistant_dialog(mw))
        menu.addAction(tuto_action)

    # 2. Paramètres EDN...
    if "EDN_Settings_Action" not in action_map:
        menu.addSeparator()
        settings_action = QAction("Paramètres EDN...", mw)
        settings_action.setObjectName("EDN_Settings_Action")
        settings_action.setMenuRole(QAction.MenuRole.NoRole)
        settings_action.triggered.connect(open_settings_dialog)
        menu.addAction(settings_action)


def get_edn_tools_menu():
    """Obsolète : Le menu EDN apparaît directement dans la barre de menus et n'est plus dupliqué dans Outils."""
    try:
        if mw and hasattr(mw, "form") and hasattr(mw.form, "menuTools"):
            tools_menu = mw.form.menuTools
            for action in list(tools_menu.actions()):
                menu = action.menu()
                if menu and (menu.objectName() == "AnkiEDNToolsMenu" or menu.title() == "Anki EDN"):
                    tools_menu.removeAction(action)
                    try:
                        action.deleteLater()
                    except Exception:
                        pass
    except Exception:
        pass
    return None



def get_edn_menu():

    """Get or create the shared Anki EDN menu."""

    global _edn_menu

    

    if not hasattr(mw, "form") or not mw.form:

        return None

    menubar = getattr(mw.form, "menubar", None)

    if not menubar:

        return None



    existing_menu = None

    for action in menubar.actions():

        menu = action.menu()

        if menu and (menu.objectName() == "AnkiEDNMenu" or menu.title() == "Anki EDN"):

            existing_menu = menu

            break



    if existing_menu is not None:

        _edn_menu = existing_menu

        _edn_menu.setObjectName("AnkiEDNMenu")

    elif _edn_menu is None:

        _edn_menu = QMenu("Anki EDN", mw)

        _edn_menu.setObjectName("AnkiEDNMenu")

        menubar.addMenu(_edn_menu)



    _ensure_standard_menu_actions(_edn_menu)

    # Nettoyer l'ancien menu en doublon dans Outils s'il existe
    get_edn_tools_menu()



    if _edn_menu is not None:

        standard_labels = {
            "Paramètres EDN...",
            "Assistant d'installation & réglages du tuto...",
            "Rétablir les réglages du tuto...",
            "Vérifier les nouveautés du paquet"
        }

        seen_texts = set()
        for act in list(_edn_menu.actions()):
            txt = act.text()
            if not txt or act.isSeparator() or txt in standard_labels:
                continue
            if txt in seen_texts or any(k in txt for k in ["Guide d'installation", "Importer les symboles", "étiquette à la volée", "etiquette a la volee"]):
                _edn_menu.removeAction(act)
                try:
                    act.deleteLater()
                except Exception:
                    pass
                continue
            seen_texts.add(txt)

    

    return _edn_menu



def register_module(module_id: str, name: str, description: str = "", 

                   default_enabled: bool = True):

    if module_id == "anki_edn_nid":

        return False

    """

    Register a module with the EDN system.

    This function ONLY declares the module, it does NOT control initialization.

    Always returns True to allow modules to complete their initialization.

    Use should_initialize_module() if you need to check if module is enabled.

    """

    registry = _get_registry()

    registry[module_id] = {

        "name": name,

        "description": description,

        "default_enabled": default_enabled,

        "actions": []

    }

    # Always return True - module declaration should never fail

    # The module can decide whether to initialize based on should_initialize_module()

    return True



def should_initialize_module(module_id: str) -> bool:

    """

    Check if a module should initialize based on user settings.

    Use this instead of the return value of register_module().

    """

    return is_module_enabled(module_id)



def register_action(module_id: str, label: str, callback: Callable, 

                   shortcut: Optional[str] = None, icon: Optional[str] = None,

                   shortcut_key: Optional[str] = None,

                   shortcut_context=None,

                   deck_browser_only: bool = False):

    """Register a menu action for a module idempotently."""

    if not is_module_enabled(module_id):

        return None

    

    action_key = shortcut_key or f"{module_id}_{label}"

    effective_ctx = shortcut_context if shortcut_context is not None else (
        Qt.ShortcutContext.WindowShortcut if deck_browser_only else Qt.ShortcutContext.ApplicationShortcut
    )

    registry = _get_registry()

    if module_id in registry:

        found_act = False

        for act_info in registry[module_id]["actions"]:

            if act_info.get("label") == label:

                act_info["shortcut"] = shortcut

                act_info["shortcut_key"] = action_key

                act_info["deck_browser_only"] = bool(deck_browser_only)

                found_act = True

                break

        if not found_act:

            registry[module_id]["actions"].append({

                "label": label,

                "shortcut": shortcut,

                "shortcut_key": action_key,

                "deck_browser_only": bool(deck_browser_only),

                "action": None

            })



    menu = get_edn_menu()

    if not menu:

        return None

    action_obj_name = f"EDN_Action_{module_id}_{label}"

    for existing_action in menu.actions():

        if existing_action.objectName() == action_obj_name or existing_action.text() == label:

            existing_action.setObjectName(action_obj_name)

            try:

                existing_action.triggered.disconnect()

            except Exception:

                pass

            existing_action.triggered.connect(callback)

            if shortcut:

                try:

                    custom_shortcut = get_shortcut(action_key, shortcut)

                    is_deck_browser = (mw is None or getattr(mw, "state", "deckBrowser") == "deckBrowser")

                    seq_str = custom_shortcut if (not deck_browser_only or is_deck_browser) else ""

                    existing_action.setShortcut(QKeySequence(seq_str))

                    ctx = effective_ctx

                    existing_action.setShortcutContext(ctx)

                    if ctx == Qt.ShortcutContext.WindowShortcut and isinstance(mw, QWidget):

                        try:

                            if existing_action not in mw.actions():

                                mw.addAction(existing_action)

                        except Exception:

                            pass

                except Exception:

                    pass

            if module_id in registry:

                for act_info in registry[module_id]["actions"]:

                    if act_info.get("label") == label or act_info.get("shortcut_key") == action_key:

                        act_info["action"] = existing_action

                        break

            return existing_action



    # Create action

    parent_w = mw if isinstance(mw, QObject) else None

    action = QAction(label, parent_w)

    action.setObjectName(action_obj_name)

    action.triggered.connect(callback)

    

    if shortcut:

        try:

            custom_shortcut = get_shortcut(action_key, shortcut)

            is_deck_browser = (mw is None or getattr(mw, "state", "deckBrowser") == "deckBrowser")

            seq_str = custom_shortcut if (not deck_browser_only or is_deck_browser) else ""

            action.setShortcut(QKeySequence(seq_str))

            ctx = effective_ctx

            action.setShortcutContext(ctx)

            if ctx == Qt.ShortcutContext.WindowShortcut and isinstance(mw, QWidget):

                try:

                    if action not in mw.actions():

                        mw.addAction(action)

                except Exception:

                    pass

            print(f"[shared_menu] Set shortcut '{custom_shortcut}' for {label}")

        except Exception as e:

            print(f"[shared_menu] Error setting shortcut: {e}")

    

    actions = menu.actions()

    standard_ids = {"EDN_Tuto_Settings_Action", "EDN_Settings_Action"}

    insert_before = None

    for a in actions:

        if a.isSeparator() or a.objectName() in standard_ids:

            insert_before = a

            break

    if insert_before:

        menu.insertAction(insert_before, action)

    elif len(actions) >= 2:

        menu.insertAction(actions[-2], action)

    else:

        menu.addAction(action)



    registry = _get_registry()

    if module_id in registry:

        for act_info in registry[module_id]["actions"]:

            if act_info.get("label") == label:

                act_info["action"] = action

                act_info["shortcut"] = shortcut

                return action

        registry[module_id]["actions"].append({

            "label": label,

            "shortcut": shortcut,

            "shortcut_key": action_key,

            "deck_browser_only": bool(deck_browser_only),

            "action": action

        })

    

    return action



def register_action_shortcut_only(module_id: str, label: str, callback: Optional[Callable] = None, 

                                  shortcut: Optional[str] = None, shortcut_key: Optional[str] = None,

                                  shortcut_context=None):

    """

    Register a shortcut for a module without adding an item to the EDN menu bar dropdown.

    Installs the shortcut globally on mw with ApplicationShortcut context,

    and registers it in the EDN registry for configuration in the Shortcuts dialog.

    """

    action_key = shortcut_key or f"{module_id}_{label}"

    effective_shortcut = get_shortcut(action_key, shortcut) if shortcut else ""

    

    action = None

    is_noop_lambda = getattr(callback, "__name__", "") == "<lambda>"

    if mw and callback and effective_shortcut and not is_noop_lambda:

        obj_name = f"EDN_ShortcutOnly_{action_key}"

        for act in mw.actions():

            if act.objectName() == obj_name:

                action = act

                break

        

        if action is None:

            action = QAction(label, mw)

            action.setObjectName(obj_name)

            mw.addAction(action)

        

        try:

            action.triggered.disconnect()

        except Exception:

            pass

        action.triggered.connect(callback)

        action.setShortcut(QKeySequence(effective_shortcut))

        ctx = shortcut_context if shortcut_context is not None else Qt.ShortcutContext.ApplicationShortcut

        action.setShortcutContext(ctx)



    registry = _get_registry()

    if module_id in registry:

        for item in registry[module_id]["actions"]:

            if item.get("shortcut_key") == action_key:

                item["shortcut"] = shortcut

                item["action"] = action

                item["callback"] = callback

                return action

        registry[module_id]["actions"].append({

            "label": label,

            "shortcut": shortcut,

            "shortcut_key": action_key,

            "action": action,

            "callback": callback

        })

    return action



def register_interface(module_id: str, widget_class):

    """Register custom configuration widget for a module in settings dialog."""



    registry = _get_registry()

    if module_id in registry:

        registry[module_id]["config_widget"] = widget_class



_CACHED_CONFIG = None



DEFAULT_MULTI_WINDOW_CONFIG = {

    "browser": True,

    "add_cards": True,

    "edit_current": False,

}



_CACHED_CONFIG_MTIME = 0.0

def get_config() -> dict:
    """Load EDN configuration with automatic reload on disk update."""
    global _CACHED_CONFIG, _CACHED_CONFIG_MTIME
    config_path = _get_config_path()
    if config_path and os.path.exists(config_path):
        try:
            mtime = os.path.getmtime(config_path)
            if _CACHED_CONFIG is not None and mtime == _CACHED_CONFIG_MTIME:
                return _CACHED_CONFIG
            with open(config_path, "r", encoding="utf-8") as f:
                _CACHED_CONFIG = json.load(f)
                _CACHED_CONFIG_MTIME = mtime
                if mw:
                    mw._edn_cached_shared_config = _CACHED_CONFIG
                return _CACHED_CONFIG
        except Exception:
            pass
    if mw and getattr(mw, "_edn_cached_shared_config", None) is not None:
        return mw._edn_cached_shared_config
    if _CACHED_CONFIG is not None:
        return _CACHED_CONFIG
    _CACHED_CONFIG = {"modules": {}, "shortcuts": {}, "protect_user_edits": False}
    if mw:
        mw._edn_cached_shared_config = _CACHED_CONFIG
    return _CACHED_CONFIG


def save_config(config: dict):
    """Save EDN configuration."""
    global _CACHED_CONFIG, _CACHED_CONFIG_MTIME
    _CACHED_CONFIG = dict(config)
    if mw:
        mw._edn_cached_shared_config = _CACHED_CONFIG
    config_path = _get_config_path()
    if not config_path:
        return
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)
    try:
        _CACHED_CONFIG_MTIME = os.path.getmtime(config_path)
    except Exception:
        pass



def get_multi_window_config() -> dict:

    """Get multi-window configuration with targeted native defaults."""

    cfg = get_config()

    mw_cfg = dict(DEFAULT_MULTI_WINDOW_CONFIG)

    if "multi_window" in cfg and isinstance(cfg["multi_window"], dict):

        mw_cfg.update(cfg["multi_window"])

    return mw_cfg



def set_multi_window_config(multi_window_cfg: dict):

    """Save multi-window configuration."""

    cfg = get_config()

    if "multi_window" not in cfg or not isinstance(cfg["multi_window"], dict):

        cfg["multi_window"] = {}

    cfg["multi_window"].update(multi_window_cfg)

    save_config(cfg)



def is_module_enabled(module_id: str) -> bool:

    """Check if a module is enabled."""

    config = get_config()

    modules = config.get("modules", {})

    if module_id in modules:

        return modules[module_id]

    # Default to enabled if not configured

    registry = _get_registry()

    if module_id in registry:

        return registry[module_id].get("default_enabled", True)

    return True



def set_module_enabled(module_id: str, enabled: bool):

    """Enable or disable a module."""

    config = get_config()

    if "modules" not in config:

        config["modules"] = {}

    config["modules"][module_id] = enabled

    save_config(config)



def _apply_shortcut_to_registered_action(shortcut_key: str, new_shortcut: str) -> None:
    """Apply a resolved or hot-reloaded shortcut to any registered QAction matching `shortcut_key`."""
    registry = _get_registry()
    is_deck_browser = (mw is None or getattr(mw, "state", "deckBrowser") == "deckBrowser")
    base_seq_str = "" if new_shortcut == "<nop>" else (new_shortcut or "")
    for mod_info in registry.values():
        for act_info in mod_info.get("actions", []):
            if act_info.get("shortcut_key") != shortcut_key:
                continue
            qact = act_info.get("action")
            if qact is not None and hasattr(qact, "setShortcut"):
                try:
                    seq_str = base_seq_str if (not act_info.get("deck_browser_only") or is_deck_browser) else ""
                    qact.setShortcut(QKeySequence(seq_str))
                except Exception:
                    pass


def sync_registered_shortcuts() -> None:
    """Resynchronize all registered EDN QAction shortcuts after profile/broker initialization."""
    registry = _get_registry()
    is_deck_browser = (mw is None or getattr(mw, "state", "deckBrowser") == "deckBrowser")
    for mod_info in registry.values():
        for act_info in mod_info.get("actions", []):
            default_sc = act_info.get("shortcut")
            action_key = act_info.get("shortcut_key")
            qact = act_info.get("action")
            if not default_sc or not action_key or qact is None or not hasattr(qact, "setShortcut"):
                continue
            try:
                effective = get_shortcut(action_key, default_sc)
                base_seq_str = "" if effective == "<nop>" else (effective or "")
                seq_str = base_seq_str if (not act_info.get("deck_browser_only") or is_deck_browser) else ""
                qact.setShortcut(QKeySequence(seq_str))
            except Exception:
                pass


def _sync_deck_browser_only_shortcuts(new_state: str, old_state: Optional[str] = None) -> None:
    """Enable deck_browser_only shortcuts only when Anki is on the main deckBrowser screen."""
    registry = _get_registry()
    is_deck_browser = (new_state == "deckBrowser")
    for mod_info in registry.values():
        for act_info in mod_info.get("actions", []):
            if not act_info.get("deck_browser_only"):
                continue
            default_sc = act_info.get("shortcut")
            action_key = act_info.get("shortcut_key")
            qact = act_info.get("action")
            if not default_sc or not action_key or qact is None or not hasattr(qact, "setShortcut"):
                continue
            try:
                if is_deck_browser:
                    effective = get_shortcut(action_key, default_sc)
                    seq_str = "" if effective == "<nop>" else (effective or "")
                else:
                    seq_str = ""
                qact.setShortcut(QKeySequence(seq_str))
            except Exception:
                pass


def _schedule_sync_registered_shortcuts(*_args, **_kwargs) -> None:
    """Sync registered shortcuts immediately on profile open and after ShortcutBroker conflict resolution."""
    sync_registered_shortcuts()
    try:
        QTimer.singleShot(400, sync_registered_shortcuts)
    except Exception:
        pass


def get_shortcut(module_id: str, default: str) -> str:
    """Get custom shortcut or default, with ShortcutBroker arbitration if available."""
    config = get_config()
    shortcuts = config.get("shortcuts", {})
    if module_id in shortcuts:
        return shortcuts[module_id]

    broker = getattr(mw, "shortcut_broker", None)
    if broker and hasattr(broker, "claim"):
        try:
            m_lower = module_id.lower()
            if "reviewer" in m_lower or "kbd" in m_lower or "liens" in m_lower or "tagger" in m_lower:
                scope = "reviewer"
            elif "browser" in m_lower or "copy" in m_lower:
                scope = "browser"
            elif "editor" in m_lower:
                scope = "editor"
            else:
                scope = "main"

            on_change_cb = lambda new_key, _k=module_id: _apply_shortcut_to_registered_action(_k, new_key)
            try:
                return broker.claim(
                    action_id=f"edn_{module_id}",
                    label=module_id,
                    scope=scope,
                    preferred=[default],
                    addon_id="anki_edn",
                    addon_name="Anki EDN",
                    on_change=on_change_cb,
                )
            except TypeError:
                return broker.claim(
                    action_id=f"edn_{module_id}",
                    label=module_id,
                    scope=scope,
                    preferred=[default],
                    addon_id="anki_edn",
                    addon_name="Anki EDN",
                )
        except Exception:
            pass

    return default

def set_shortcut(module_id: str, shortcut: str):

    """Set custom shortcut for a module."""

    config = get_config()

    if "shortcuts" not in config:

        config["shortcuts"] = {}

    config["shortcuts"][module_id] = shortcut

    save_config(config)



def get_registered_modules() -> Dict:

    """Get all registered modules."""

    return _get_registry().copy()



def open_settings_dialog():

    """Open the EDN settings dialog (requires settings_dialog.py)."""

    try:

        from .settings_dialog import EDNSettingsDialog

        dialog = EDNSettingsDialog(mw)

        dialog.exec()

    except ImportError:

        from aqt.utils import showInfo

        showInfo(

            "Configuration EDN non disponible.\n\n"

            "Pour activer la gestion des modules et raccourcis, "

            "copiez aussi les fichiers suivants depuis edn_menu_shared/ :\n"

            "• settings_dialog.py\n"

            "• shortcuts_dialog.py\n"

            "• key_sequence_widget.py",

            title="Composants optionnels manquants"

        )





def _initialize_card_styles_on_start():

    if not mw:

        return

    if not hasattr(mw, "_edn_card_styles_initialized"):

        mw._edn_card_styles_initialized = True

        try:

            if __package__:

                from . import card_styles

            else:

                import card_styles

            

            card_styles.init_card_styles()

            

            # Forcer l'écriture immédiate et la synchronisation initiale

            card_styles._on_profile_opened()

            

            # Enregistrer la construction du menu après l'initialisation de la fenêtre principale

            from aqt import gui_hooks

        except ImportError:

            pass

        except Exception as e:

            print(f"[shared_menu] Erreur initialisation card_styles: {e}")



_RE_NID_CANDIDATE = re.compile(
    r'(?<!\d)\d{10,}(?!\d)|(?<![A-Za-z0-9_-])g_[A-Za-z0-9_-]{4,64}'
)
_RE_KBD_CLICKABLE = re.compile(
    r'<kbd\b[^>]*\bclass=["\'][^"\']*\bclickable_cards\b[^"\']*["\'][^>]*>(.*?)</kbd>',
    re.IGNORECASE | re.DOTALL,
)
_RE_EDN_NID_SPAN = re.compile(
    r'<span\b([^>]*\bclass=["\'][^"\']*\bedn-nid\b[^"\']*["\'][^>]*)>\s*(\d{10,}|g_[A-Za-z0-9_-]{4,64})\s*</span>',
    re.IGNORECASE | re.DOTALL,
)
_RE_DISPLAY_NONE = re.compile(r'display\s*:\s*none', re.IGNORECASE)
_RE_HTML_TAGS = re.compile(r'<[^>]+>')
_BROWSER_NID_MASK_BUILTIN_COLS = frozenset({"noteFld", "question", "answer"})
_BROWSER_NID_MASK_EXCLUDED_FIELDS = frozenset(
    {"cartes liées", "cartes liees", "nid", "id", "note id", "card id"}
)


def _is_text_column_for_nid_masking(col_key: str) -> bool:
    """Return True if the Browser column displays note text where inline NIDs should be hidden."""
    if col_key in _BROWSER_NID_MASK_BUILTIN_COLS:
        return True
    if isinstance(col_key, str) and col_key.startswith("_field_"):
        field_name = col_key[7:].strip().lower()
        return field_name not in _BROWSER_NID_MASK_EXCLUDED_FIELDS
    return False


def _extract_hidden_hyperlink_nids(fields) -> set:
    """Extract NIDs belonging to hidden inline hyperlinks across a note's HTML fields."""
    hidden_nids = set()
    for field_html in fields:
        if not field_html or "edn-nid" not in field_html.lower():
            continue
        for m_kbd in _RE_KBD_CLICKABLE.finditer(field_html):
            inner = m_kbd.group(1)
            spans = list(_RE_EDN_NID_SPAN.finditer(inner))
            if not spans:
                continue
            remainder = _RE_EDN_NID_SPAN.sub("", inner)
            has_visible_text = bool(_RE_HTML_TAGS.sub("", remainder).replace("&nbsp;", " ").strip())
            for m_span in spans:
                attrs, nid = m_span.group(1), m_span.group(2)
                if _RE_DISPLAY_NONE.search(attrs) or has_visible_text:
                    hidden_nids.add(nid)
        for m_span in _RE_EDN_NID_SPAN.finditer(field_html):
            if _RE_DISPLAY_NONE.search(m_span.group(1)):
                hidden_nids.add(m_span.group(2))
    return hidden_nids


def _mask_hyperlink_nids_in_browser_row(item_id, is_notes_mode, row, active_columns) -> None:
    """Strip hidden inline hyperlink NIDs from Browser text cells."""
    candidate_indices = []
    cells = getattr(row, "cells", None)
    if not cells:
        return
    num_cells = len(cells)
    for idx, col_key in enumerate(active_columns):
        if idx >= num_cells:
            break
        if _is_text_column_for_nid_masking(col_key):
            cell_text = getattr(cells[idx], "text", None)
            if cell_text and _RE_NID_CANDIDATE.search(cell_text):
                candidate_indices.append(idx)
    if not candidate_indices:
        return

    col = getattr(mw, "col", None) if mw else None
    if col is None:
        return
    try:
        if is_notes_mode:
            note = col.get_note(item_id)
        else:
            card = col.get_card(item_id)
            note = card.note() if card is not None else None
    except Exception:
        return
    if note is None or not getattr(note, "fields", None):
        return

    hidden_nids = _extract_hidden_hyperlink_nids(note.fields)
    if not hidden_nids:
        return

    num_items = [n for n in hidden_nids if not n.startswith("g_")]
    tok_items = [n for n in hidden_nids if n.startswith("g_")]
    pat_parts = []
    if num_items:
        pat_parts.append(
            rf'(?<!\d)(?:{"|".join(re.escape(n) for n in sorted(num_items, key=len, reverse=True))})(?!\d)'
        )
    if tok_items:
        pat_parts.append(
            rf'(?<![A-Za-z0-9_-])(?:{"|".join(re.escape(n) for n in sorted(tok_items, key=len, reverse=True))})'
        )
    pat = re.compile("|".join(pat_parts))
    for idx in candidate_indices:
        cells[idx].text = pat.sub("", cells[idx].text)


def _install_browser_nid_hider() -> None:
    """Register the Browser NID masking hook once, after other addons' import-time hooks."""
    if getattr(sys, "_edn_browser_nid_hider_installed", False):
        return
    try:
        from aqt import gui_hooks as _hooks
    except ImportError:
        return
    if hasattr(_hooks, "browser_did_fetch_row"):
        _hooks.browser_did_fetch_row.append(_mask_hyperlink_nids_in_browser_row)
        sys._edn_browser_nid_hider_installed = True


from aqt import gui_hooks

if hasattr(gui_hooks, "profile_did_open"):
    gui_hooks.profile_did_open.append(_initialize_card_styles_on_start)
    gui_hooks.profile_did_open.append(_install_browser_nid_hider)
    gui_hooks.profile_did_open.append(_schedule_sync_registered_shortcuts)

if hasattr(gui_hooks, "state_did_change"):
    gui_hooks.state_did_change.append(_sync_deck_browser_only_shortcuts)



try:

    if __package__:

        from .stability_guards import install_stability_guards

    else:

        from stability_guards import install_stability_guards

    install_stability_guards()

except Exception as e:

    print(f"[shared_menu] Erreur installation stability_guards: {e}")


SHARED_MENU_API_VERSION = 3


def publish_shared_menu_api() -> None:
    """Expose la version la plus récente de l'API shared_menu sur mw sans imposer de dépendance de dossier."""
    if mw is None:
        return
    try:
        current = getattr(mw, "_edn_shared_menu_api", None)
        current_ver = int(current.get("version", 0)) if isinstance(current, dict) else 0
        if SHARED_MENU_API_VERSION >= current_ver:
            mw._edn_shared_menu_api = {
                "version": SHARED_MENU_API_VERSION,
                "register_module": register_module,
                "register_action": register_action,
                "register_action_shortcut_only": register_action_shortcut_only,
                "should_initialize_module": should_initialize_module,
                "get_edn_menu": get_edn_menu,
                "get_config": get_config,
                "save_config": save_config,
                "get_shortcut": get_shortcut,
                "open_settings_dialog": open_settings_dialog,
            }
    except Exception:
        pass


publish_shared_menu_api()


