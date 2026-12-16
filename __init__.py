"""
Anki EDN Installer - Main Entry Point
Modular addon system for Anki EDN deck tools and Installer.
"""
from aqt import mw
from aqt.qt import *

from .shared_menu import (
    register_module,
    should_initialize_module,
    register_action,
    register_action_shortcut_only,
    get_edn_menu,
    get_config,
    save_config,
    open_settings_dialog,
)
from .logger import log
from . import multi_window

def init_addon():
    get_edn_menu()
    
    register_module("fsrs_checker", "Vérificateur FSRS",
                    "Vérifie les paramètres FSRS périodiquement")
    if should_initialize_module("fsrs_checker"):
        from .fsrs import init_fsrs
        init_fsrs()
        log("FSRS Checker module loaded.")
    
    register_module("card_styles", "Réglages Cartes",
                    "Barre de rang A/B, pictogrammes de matière sur les cartes")
    if should_initialize_module("card_styles"):
        # Initialisation automatique gérée via profile_did_open dans shared_menu.py
        pass

    register_module("filtered_decks", "Paquets Filtrés",
                    "Génération hiérarchique de paquets filtrés par matière et par item")
    if should_initialize_module("filtered_decks"):
        try:
            from .filtered_decks import init_filtered_decks, rebuild_all_edn_filtered_decks, empty_all_edn_filtered_decks, get_edn_filtered_deck_ids
            from .filtered_decks_dialog import open_filtered_decks_dialog
            init_filtered_decks()
            register_action(
                "filtered_decks",
                "Générateur de paquets filtrés...",
                open_filtered_decks_dialog,
                shortcut="Ctrl+Alt+F",
                shortcut_key="filtered_decks_generate"
            )

            try:
                from .unlock_item import (
                    is_unlock_item_enabled,
                    set_unlock_item_menu_visibility,
                    show_unlock_item_dialog,
                )
                register_action(
                    "filtered_decks",
                    "Débloquer un item étudié...",
                    show_unlock_item_dialog,
                    shortcut="Ctrl+Alt+U",
                    shortcut_key="unlock_studied_item",
                    shortcut_context=Qt.ShortcutContext.WindowShortcut,
                    deck_browser_only=True,
                )
                set_unlock_item_menu_visibility(is_unlock_item_enabled())
            except Exception as e:
                log(f"Erreur chargement action unlock_item: {e}")

            def _quick_rebuild():
                dids = get_edn_filtered_deck_ids()
                if not dids:
                    from aqt.utils import showInfo
                    showInfo("Aucun paquet filtré actif n'a été détecté sous 'EDN - Paquets Filtrés'.")
                    return
                res = rebuild_all_edn_filtered_decks()
                if mw:
                    mw.reset()
                from aqt.utils import tooltip
                count = res.get("count", 0)
                cards = res.get("total_cards", 0)
                tooltip(f"{count} paquets filtrés régénérés ({cards} cartes allouées).")

            register_action(
                "filtered_decks",
                "Régénérer les paquets filtrés",
                _quick_rebuild,
                shortcut="Ctrl+Alt+R",
                shortcut_key="filtered_decks_rebuild"
            )

            def _quick_empty():
                dids = get_edn_filtered_deck_ids()
                if not dids:
                    from aqt.utils import showInfo
                    showInfo("Aucun paquet filtré actif n'a été détecté sous 'EDN - Paquets Filtrés'.")
                    return
                cnt = empty_all_edn_filtered_decks()
                if mw:
                    mw.reset()
                from aqt.utils import tooltip
                tooltip(f"{cnt} paquets filtrés vidés.")

            try:
                _cfg = get_config()
                if isinstance(_cfg, dict) and not _cfg.get("_migrated_empty_shortcut_azerty"):
                    _sc = _cfg.get("shortcuts")
                    if isinstance(_sc, dict) and _sc.get("filtered_decks_empty") == "Ctrl+Alt+E":
                        _sc["filtered_decks_empty"] = "Ctrl+Shift+E"
                    _cfg["_migrated_empty_shortcut_azerty"] = True
                    save_config(_cfg)
            except Exception as _mig_err:
                log(f"Erreur migration raccourci Ctrl+Alt+E: {_mig_err}")

            register_action(
                "filtered_decks",
                "Vider les paquets filtrés",
                _quick_empty,
                shortcut="Ctrl+Shift+E",
                shortcut_key="filtered_decks_empty",
                shortcut_context=Qt.ShortcutContext.WindowShortcut,
            )

            try:
                from .ordered_subject_session import (
                    session_manager as _ordered_session_mgr,
                    start_or_resume_ordered_session,
                    ORDERED_SKIP_ITEM_KEY,
                    ORDERED_SKIP_ITEM_DEFAULT,
                    ORDERED_SKIP_SUBJECT_KEY,
                    ORDERED_SKIP_SUBJECT_DEFAULT,
                    ORDERED_START_RESUME_KEY,
                    ORDERED_START_RESUME_DEFAULT,
                )
                register_action(
                    "filtered_decks",
                    "Révision guidée (commencer / reprendre)",
                    start_or_resume_ordered_session,
                    shortcut=ORDERED_START_RESUME_DEFAULT,
                    shortcut_key=ORDERED_START_RESUME_KEY,
                    shortcut_context=Qt.ShortcutContext.WindowShortcut,
                )
                register_action_shortcut_only(
                    "filtered_decks",
                    "Passer l'item (Révision ordonnée)",
                    lambda: _ordered_session_mgr.skip_current_item(mw),
                    shortcut=ORDERED_SKIP_ITEM_DEFAULT,
                    shortcut_key=ORDERED_SKIP_ITEM_KEY,
                )
                register_action_shortcut_only(
                    "filtered_decks",
                    "Passer la matière (Révision ordonnée)",
                    lambda: _ordered_session_mgr.skip_current_subject(mw),
                    shortcut=ORDERED_SKIP_SUBJECT_DEFAULT,
                    shortcut_key=ORDERED_SKIP_SUBJECT_KEY,
                )
            except Exception as e:
                log(f"Erreur enregistrement raccourcis révision ordonnée: {e}")

            log("Filtered Decks module loaded.")
        except Exception as e:
            log(f"Erreur chargement filtered_decks: {e}")
    
    try:
        from .unlock_item import init_unlock_item_hooks
        init_unlock_item_hooks()
        log("Unlock item DeckBrowser hooks loaded.")
    except Exception as e:
        log(f"Erreur chargement hooks unlock_item: {e}")

    try:
        from .guide import init_guide_hooks
        init_guide_hooks()
        log("Guide module loaded.")
    except Exception as e:
        log(f"Erreur chargement guide: {e}")

    try:
        from .field_protection import init_field_protection_hooks
        init_field_protection_hooks()
        log("Field protection module loaded.")
    except Exception as e:
        log(f"Erreur chargement field_protection: {e}")

    try:
        from .setup_assistant import init_setup_assistant_hooks
        init_setup_assistant_hooks()
        log("Setup assistant module loaded.")
    except Exception as e:
        log(f"Erreur chargement setup_assistant: {e}")

    try:
        from .symbols_importer import init_symbols_importer_hooks
        if register_module("symbols_importer", "Raccourcis et Symboles",
                           "Import automatique des abréviations et symboles médicaux EDN"):
            init_symbols_importer_hooks()
            log("Symbols importer module loaded.")
            try:
                from .editor_symbols_picker import init_editor_symbols_picker_hooks
                init_editor_symbols_picker_hooks()
                log("Editor symbols picker module loaded.")
            except Exception as e_picker:
                log(f"Erreur chargement editor_symbols_picker: {e_picker}")
    except Exception as e:
        log(f"Erreur chargement symbols_importer: {e}")

    try:
        from .editor_bullet_guide import init_editor_bullet_guide_hooks
        if register_module("editor_bullet_guide", "Aide Rédaction Puces",
                           "Insertion automatique d'une première puce dans les champs de réponse"):
            init_editor_bullet_guide_hooks()
            log("Editor bullet guide module loaded.")
    except Exception as e:
        log(f"Erreur chargement editor_bullet_guide: {e}")

    # Quick Tagger a été migré vers l'add-on Anki_EDN_Lier_les_cartes pour bénéficier
    # du moteur de suggestions contextuelles prédictives adaptées aux tags de l'utilisateur.
    log("Quick tagger : fonctionnalité transférée vers Anki_EDN_Lier_les_cartes.")

    try:
        from .nid_repair import init_nid_repair_hooks
        init_nid_repair_hooks()
        log("NID repair hooks loaded.")
    except Exception as e:
        log(f"Erreur chargement nid_repair: {e}")

    log("Anki EDN Installer loaded successfully.")

    try:
        if mw and hasattr(mw, "addonManager") and hasattr(mw.addonManager, "setConfigAction"):
            mw.addonManager.setConfigAction(__name__, open_settings_dialog)
    except Exception:
        pass

try:
    init_addon()
except Exception as e:
    print(f"Failed to load Installer: {e}")
