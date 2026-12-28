"""

Tests unitaires pour le module de paquets filtrés EDN.

"""



import os

import tempfile

import shutil

import pytest



from anki.storage import Collection

from Anki_EDN_Installer.filtered_decks import (

    ROOT_DECK_NAME,

    clean_item_label,

    parse_sdd_tag,

    clean_sdd_base_label,

    clean_specialty_name,

    is_specialty_tag,

    build_filtered_query,

    analyze_edn_curriculum,

    generate_filtered_hierarchy,

    generate_ecos_deck,

    empty_all_edn_filtered_decks,

    rebuild_all_edn_filtered_decks,

    delete_all_edn_filtered_decks,

    get_edn_filtered_deck_ids,

    get_active_edn_filtered_deck_ids,

    get_edn_deck_and_config,

    map_edn_review_order_to_filtered_order,

    sync_hierarchy_deck_options,

    load_filtered_decks_settings,

    save_filtered_decks_settings,

    DEFAULT_FILTERED_DECKS_SETTINGS,

    on_sync_will_start,

    on_sync_did_finish

)





def test_clean_item_label():

    num, label = clean_item_label("EDN::item-224-HTA")

    assert num == 224

    assert label == "224 - HTA"



    num, label = clean_item_label("EDN::item-236-Troubles-conduction::BAV")

    assert num == 236

    assert label == "236 - Troubles Conduction - BAV"



    num, label = clean_item_label("item-001-Relation-medecin-malade")

    assert num == 1

    assert label.startswith("001 - ")





def test_specialty_filtering():

    assert is_specialty_tag("Cardiologie") is True

    assert is_specialty_tag("Pneumologie::Pathologies") is True

    assert is_specialty_tag("années::2024") is False

    assert is_specialty_tag("dfasm1") is False

    assert is_specialty_tag("EDN::item-203") is False

    assert is_specialty_tag("iconographie") is False

    assert is_specialty_tag("source::college") is False



    assert clean_specialty_name("cardiologie") == "Cardiologie"

    assert clean_specialty_name("pneumologie") == "Pneumologie"

    assert clean_specialty_name("gastro-enterologie") == "Gastro-entérologie"

    assert is_specialty_tag("annales") is False
    assert is_specialty_tag("hors-programme") is False
    assert is_specialty_tag("Neurochirurgie") is True
    assert is_specialty_tag("Orthopédie") is True
    assert is_specialty_tag("Rhumatologie") is True
    assert is_specialty_tag("Réanimation") is True
    assert is_specialty_tag("Anesthésie") is True
    assert is_specialty_tag("Antibiothérapie") is True
    assert is_specialty_tag("CMF") is True
    assert clean_specialty_name("neurochirurgie") == "Neurochirurgie"
    assert clean_specialty_name("reanimation") == "Réanimation"





def test_build_filtered_query_default_is_due_and_new():

    query = build_filtered_query(

        edn_deck="Anki EDN",

        item_tag="EDN::item-224-HTA",

        specialty="Cardiologie",

        scope="volet_matiere",

        card_filter="due_and_new",

        rank_filter="all"

    )

    assert 'deck:"Anki EDN"' in query

    assert '"tag:EDN::item-224-HTA*"' in query

    assert "tag:Cardiologie*" in query

    assert "(is:due or is:new)" in query





def test_build_filtered_query_item_complet_and_ranks():

    query = build_filtered_query(

        edn_deck="Anki EDN",

        item_tag="EDN::item-203-Dyspnee",

        specialty="Cardiologie",

        scope="item_complet",

        card_filter="all",

        rank_filter="A"

    )

    assert 'deck:"Anki EDN"' in query

    assert '"tag:EDN::item-203-Dyspnee*"' in query

    # Scope item_complet ne doit pas restreindre à la spécialité

    assert "tag:Cardiologie" not in query

    assert "(tag:Rang_A* or tag:rang::a*)" in query

    assert "is:due" not in query





@pytest.fixture

def temp_anki_collection():

    tmpdir = tempfile.mkdtemp()

    col_path = os.path.join(tmpdir, "test_edn.anki2")

    col = Collection(col_path)



    res = col.decks.add_normal_deck_with_name("Anki EDN")

    edn_did = res.id

    notetype = col.models.by_name("Basic")



    # Création Item 203 : 10 cartes (6 Pneumo = 60%, 4 Cardio = 40%)

    for i in range(6):

        n = col.new_note(notetype)

        n.fields[0] = f"Pneumo Q{i}"

        n.fields[1] = f"Pneumo A{i}"

        n.tags = ["EDN::item-203-Dyspnee", "Pneumologie", "Rang_A"]

        col.add_note(n, edn_did)



    for i in range(4):

        n = col.new_note(notetype)

        n.fields[0] = f"Cardio Q{i}"

        n.fields[1] = f"Cardio A{i}"

        n.tags = ["EDN::item-203-Dyspnee", "Cardiologie", "Rang_B"]

        col.add_note(n, edn_did)



    # Création Item 224 : 5 cartes 100% Cardio

    for i in range(5):

        n = col.new_note(notetype)

        n.fields[0] = f"HTA Q{i}"

        n.fields[1] = f"HTA A{i}"

        n.tags = ["EDN::item-224-HTA", "Cardiologie", "Rang_A"]

        col.add_note(n, edn_did)



    yield col



    col.close()

    shutil.rmtree(tmpdir, ignore_errors=True)





def test_analyze_edn_curriculum(temp_anki_collection):

    col = temp_anki_collection

    data = analyze_edn_curriculum(col=col, threshold_pct=40.0)



    specs = data["specialties"]

    assert "Cardiologie" in specs

    assert "Pneumologie" in specs



    # Vérification que l'Item 203 apparaît sous Pneumo ET sous Cardio

    cardio_items = [it["tag"] for it in specs["Cardiologie"]["items"]]

    pneumo_items = [it["tag"] for it in specs["Pneumologie"]["items"]]



    assert "EDN::item-203-Dyspnee" in cardio_items

    assert "EDN::item-203-Dyspnee" in pneumo_items

    assert "EDN::item-224-HTA" in cardio_items

    assert "EDN::item-224-HTA" not in pneumo_items





def test_generate_and_lifecycle(temp_anki_collection):

    col = temp_anki_collection

    curriculum = analyze_edn_curriculum(col=col, threshold_pct=40.0)



    # 1. Génération pour Cardiologie

    opts = {

        "root_name": ROOT_DECK_NAME,

        "scope": "volet_matiere",

        "card_filter": "due_and_new",

        "resched": True,

        "rebuild": True

    }

    res = generate_filtered_hierarchy(

        selected_specialties=["Cardiologie"],

        curriculum_data=curriculum,

        options=opts,

        col=col

    )



    assert res["success"] is True

    assert res["created_decks"] == 2  # Item 203 + Item 224

    assert res["rebuilt_cards"] == 9  # 4 cardio dyspnee + 5 cardio HTA



    # Vérification structure decks

    dids = get_edn_filtered_deck_ids(ROOT_DECK_NAME, col=col)

    assert len(dids) == 2



    # 2. Vidage

    emptied = empty_all_edn_filtered_decks(ROOT_DECK_NAME, col=col)

    assert emptied == 2



    edn_cards = col.find_cards('deck:"Anki EDN"')

    assert len(edn_cards) == 15  # Toutes les cartes sont réintégrées dans Anki EDN



    # 3. Reconstruction

    rebuilt = rebuild_all_edn_filtered_decks(ROOT_DECK_NAME, col=col)

    assert rebuilt["count"] == 2

    assert rebuilt["total_cards"] == 9



    # 4. Suppression

    deleted = delete_all_edn_filtered_decks(ROOT_DECK_NAME, col=col)

    assert deleted is True



    # Vérifier qu'aucune carte n'a été supprimée

    assert len(col.find_cards("")) == 15

    assert len(get_edn_filtered_deck_ids(ROOT_DECK_NAME, col=col)) == 0





def test_generate_with_selected_items_filter(temp_anki_collection):

    col = temp_anki_collection

    curriculum = analyze_edn_curriculum(col=col, threshold_pct=40.0)



    # Ne générer que l'Item 224 pour Cardiologie (ignorer l'Item 203)

    opts = {

        "root_name": ROOT_DECK_NAME,

        "scope": "volet_matiere",

        "card_filter": "due_and_new",

        "resched": True,

        "rebuild": True

    }

    res = generate_filtered_hierarchy(

        selected_specialties=["Cardiologie"],

        curriculum_data=curriculum,

        options=opts,

        col=col,

        selected_items={"Cardiologie": ["EDN::item-224-HTA"]}

    )



    assert res["success"] is True

    assert res["created_decks"] == 1  # Uniquement l'Item 224

    assert res["rebuilt_cards"] == 5  # 5 cartes HTA (au lieu de 9 avec Item 203)



    dids = get_edn_filtered_deck_ids(ROOT_DECK_NAME, col=col)

    assert len(dids) == 1



    delete_all_edn_filtered_decks(ROOT_DECK_NAME, col=col)





def test_sync_hooks_behavior(temp_anki_collection):

    col = temp_anki_collection

    curriculum = analyze_edn_curriculum(col=col, threshold_pct=40.0)



    # Créer les paquets

    generate_filtered_hierarchy(

        selected_specialties=["Cardiologie"],

        curriculum_data=curriculum,

        options={"rebuild": True, "card_filter": "due_and_new"},

        col=col

    )



    # Avant synchro : vidage

    emptied = empty_all_edn_filtered_decks(ROOT_DECK_NAME, col=col)

    assert emptied == 2

    for cid in col.find_cards(""):

        card = col.get_card(cid)

        # Aucune carte ne doit avoir un odid résiduel

        assert card.odid == 0



    # Après synchro : reconstruction automatique

    rebuilt = rebuild_all_edn_filtered_decks(ROOT_DECK_NAME, col=col)

    assert rebuilt["count"] == 2

    assert rebuilt["total_cards"] == 9



    # Nettoyage final

    delete_all_edn_filtered_decks(ROOT_DECK_NAME, col=col)





def test_dialog_structure_and_no_stage(qapp):

    from aqt.qt import Qt

    from Anki_EDN_Installer.filtered_decks_dialog import FilteredDecksDialog



    dialog = FilteredDecksDialog()

    

    # 1. Vérifier que la partie stage a été complètement supprimée

    assert not hasattr(dialog, "stage_combo")

    assert not hasattr(dialog, "on_select_stage_clicked")



    # 2. Vérifier la présence des éléments de navigation améliorée

    assert hasattr(dialog, "search_input")

    assert hasattr(dialog, "filter_only_selected_cb")

    assert hasattr(dialog, "summary_label")

    assert hasattr(dialog, "order_combo")

    # Options de révision héritées retirées du haut pour alléger l'interface
    assert not hasattr(dialog, "preset_info_label")

    assert dialog.tree_widget.isSortingEnabled() is True

    assert dialog.tree_widget.rootIsDecorated() is True



    # 3. Test de synchronisation parent / enfant

    # Simuler des items dans l'arbre

    from Anki_EDN_Installer.filtered_decks_dialog import CurriculumTreeWidgetItem

    parent = CurriculumTreeWidgetItem(dialog.tree_widget)

    parent.setText(0, "Cardiologie")

    parent.setCheckState(0, Qt.CheckState.Unchecked)



    child1 = CurriculumTreeWidgetItem(parent)

    child1.setText(0, "Item 224 - HTA")

    child1.item_tag = "EDN::item-224-HTA"

    child1.spec_cards = 10

    child1.setCheckState(0, Qt.CheckState.Unchecked)



    child2 = CurriculumTreeWidgetItem(parent)

    child2.setText(0, "Item 203 - Dyspnée")

    child2.item_tag = "EDN::item-203-Dyspnee"

    child2.spec_cards = 15

    child2.setCheckState(0, Qt.CheckState.Unchecked)



    dialog.specialty_items["Cardiologie"] = parent



    # Cocher parent -> coche tous les enfants

    parent.setCheckState(0, Qt.CheckState.Checked)

    dialog.on_item_changed(parent, 0)

    assert child1.checkState(0) == Qt.CheckState.Checked

    assert child2.checkState(0) == Qt.CheckState.Checked



    # Décocher child1 -> parent passe en PartiallyChecked

    child1.setCheckState(0, Qt.CheckState.Unchecked)

    dialog.on_item_changed(child1, 0)

    assert parent.checkState(0) == Qt.CheckState.PartiallyChecked



    # Décocher child2 -> parent passe en Unchecked

    child2.setCheckState(0, Qt.CheckState.Unchecked)

    dialog.on_item_changed(child2, 0)

    assert parent.checkState(0) == Qt.CheckState.Unchecked



    # 4. Test du filtrage par recherche textuelle

    dialog.filter_only_selected_cb.setChecked(False)

    dialog.search_input.setText("HTA")

    dialog.apply_filter()

    assert parent.isHidden() is False

    assert child1.isHidden() is False

    assert child2.isHidden() is True



    # Effacer la recherche

    dialog.search_input.setText("")

    dialog.apply_filter()

    assert child1.isHidden() is False

    assert child2.isHidden() is False



    # 5. Test Tout cocher et Tout décocher

    dialog.on_check_all_clicked()

    assert parent.checkState(0) == Qt.CheckState.Checked

    assert child1.checkState(0) == Qt.CheckState.Checked

    assert child2.checkState(0) == Qt.CheckState.Checked

    specs, items_map = dialog.get_selected_data()

    assert "Cardiologie" in specs

    assert len(items_map["Cardiologie"]) == 2



    dialog.on_uncheck_all_clicked()

    assert parent.checkState(0) == Qt.CheckState.Unchecked

    assert child1.checkState(0) == Qt.CheckState.Unchecked

    assert child2.checkState(0) == Qt.CheckState.Unchecked

    specs, items_map = dialog.get_selected_data()

    assert len(specs) == 0



    # 6. Test filtre "Sélection uniquement"

    child1.setCheckState(0, Qt.CheckState.Checked)

    dialog.on_item_changed(child1, 0)

    dialog.filter_only_selected_cb.setChecked(True)

    dialog.apply_filter()

    assert parent.isHidden() is False

    assert child1.isHidden() is False

    assert child2.isHidden() is True



    dialog.deleteLater()





def test_map_edn_review_order_to_filtered_order():

    # Défaut / Aucun conf

    assert map_edn_review_order_to_filtered_order(None) == 6

    assert map_edn_review_order_to_filtered_order({}) == 6



    # Ordre par jour / échéance (0, 1, 2) -> 6

    assert map_edn_review_order_to_filtered_order({"reviewOrder": 0}) == 6

    assert map_edn_review_order_to_filtered_order({"reviewOrder": 1}) == 6

    assert map_edn_review_order_to_filtered_order({"reviewOrder": 2}) == 6



    # Intervalles croissants / décroissants (3, 4) -> (2, 3)

    assert map_edn_review_order_to_filtered_order({"reviewOrder": 3}) == 2

    assert map_edn_review_order_to_filtered_order({"reviewOrder": 4}) == 3



    # Retard relatif (9) -> 10

    assert map_edn_review_order_to_filtered_order({"reviewOrder": 9}) == 10



    # Aléatoire (10) -> 1

    assert map_edn_review_order_to_filtered_order({"reviewOrder": 10}) == 1



    # Ordre d'ajout (11) -> 5

    assert map_edn_review_order_to_filtered_order({"reviewOrder": 11}) == 5



    # Dernier ajouté en premier (12) -> 7

    assert map_edn_review_order_to_filtered_order({"reviewOrder": 12}) == 7





def test_get_edn_deck_and_config(temp_anki_collection):

    col = temp_anki_collection

    deck_dict, conf_id, conf_dict = get_edn_deck_and_config(col)

    assert deck_dict is not None

    assert deck_dict["name"] == "Anki EDN"

    assert conf_id is not None

    assert conf_dict is not None





def test_hierarchy_inherits_edn_deck_options(temp_anki_collection):

    col = temp_anki_collection

    curriculum = analyze_edn_curriculum(col=col, threshold_pct=40.0)



    # 1. Configurer un preset personnalisé avec des options de révision distinctives

    edn_did = col.decks.id_for_name("Anki EDN")

    edn_deck = col.decks.get(edn_did)



    custom_conf = col.decks.add_config("EDN FSRS Preset")

    custom_conf_id = custom_conf["id"]

    custom_conf["reviewOrder"] = 11  # Ordre d'ajout

    custom_conf["rev"]["perDay"] = 9999

    custom_conf["desiredRetention"] = 0.82

    col.decks.update_config(custom_conf)



    col.decks.set_config_id_for_deck_dict(edn_deck, custom_conf_id)



    # 2. Générer l'arborescence des paquets filtrés

    opts = {

        "root_name": ROOT_DECK_NAME,

        "scope": "volet_matiere",

        "card_filter": "due_and_new",

        "order": "inherit",

        "resched": True,

        "rebuild": True

    }

    res = generate_filtered_hierarchy(

        selected_specialties=["Cardiologie"],

        curriculum_data=curriculum,

        options=opts,

        col=col

    )



    assert res["success"] is True

    assert res["inherited_conf_id"] == custom_conf_id

    assert res["inherited_preset_name"] == "EDN FSRS Preset"

    assert res["order_used"] == 5  # Mappé automatiquement depuis reviewOrder=11



    # 3. Vérifier que le paquet racine normal a hérité du preset

    root_did = col.decks.id_for_name(ROOT_DECK_NAME)

    root_deck = col.decks.get(root_did)

    assert root_deck.get("conf") == custom_conf_id



    # 4. Vérifier que le dossier de spécialité normal a hérité du preset

    sp_did = col.decks.id_for_name(f"{ROOT_DECK_NAME}::Cardiologie")

    sp_deck = col.decks.get(sp_did)

    assert sp_deck.get("conf") == custom_conf_id



    # 5. Vérifier que les paquets filtrés feuilles ont l'ordre hérité et pas de surcharge de délais

    f_dids = get_edn_filtered_deck_ids(ROOT_DECK_NAME, col=col)

    assert len(f_dids) > 0

    for fdid in f_dids:

        fdeck = col.decks.get(fdid)

        assert fdeck.get("dyn") == 1

        assert fdeck.get("resched") is True

        assert fdeck.get("delays") is None

        # Ordre de révision hérité : 5 (Order added)

        assert fdeck["terms"][0][2] == 5



    # 6. Vérifier le fonctionnement de sync_hierarchy_deck_options

    updated = sync_hierarchy_deck_options(ROOT_DECK_NAME, col=col)

    assert updated == 0  # Déjà tous synchronisés



    # Si on réinitialise manuellement un dossier à conf=1

    root_deck["conf"] = 1

    col.decks.save(root_deck)

    assert col.decks.get(root_did).get("conf") == 1



    # sync_hierarchy_deck_options doit réparer immédiatement l'héritage

    updated = sync_hierarchy_deck_options(ROOT_DECK_NAME, col=col)

    assert updated >= 1

    assert col.decks.get(root_did).get("conf") == custom_conf_id



    # Nettoyage

    delete_all_edn_filtered_decks(ROOT_DECK_NAME, col=col)





def test_explicit_order_override(temp_anki_collection):

    col = temp_anki_collection

    curriculum = analyze_edn_curriculum(col=col, threshold_pct=40.0)



    # Forcer l'ordre aléatoire (1)

    opts = {

        "root_name": ROOT_DECK_NAME,

        "scope": "volet_matiere",

        "card_filter": "due_and_new",

        "order": 1,

        "resched": True,

        "rebuild": True

    }

    res = generate_filtered_hierarchy(

        selected_specialties=["Cardiologie"],

        curriculum_data=curriculum,

        options=opts,

        col=col

    )



    assert res["success"] is True

    assert res["order_used"] == 1



    f_dids = get_edn_filtered_deck_ids(ROOT_DECK_NAME, col=col)

    for fdid in f_dids:

        fdeck = col.decks.get(fdid)

        assert fdeck["terms"][0][2] == 1



    delete_all_edn_filtered_decks(ROOT_DECK_NAME, col=col)





def test_settings_persistence():

    """Vérifie la sauvegarde et le rechargement fidèle des réglages utilisateur."""

    custom_settings = {

        "threshold": 55,

        "scope": "item_complet",

        "card_filter": "due_only",

        "rank_filter": "B",

        "order": 1,
        "resched": False,
        "filter_only_selected": True,
        "selected_specs": ["Neurologie"],
        "selected_items": {"Neurologie": ["EDN::item-090-AVC"]},
        "fully_checked_specs": ["Neurologie"]
    }

    saved = save_filtered_decks_settings(custom_settings)
    assert saved is True

    loaded = load_filtered_decks_settings()
    assert loaded["threshold"] == 55
    assert loaded["scope"] == "item_complet"
    assert loaded["card_filter"] == "due_only"
    assert loaded["rank_filter"] == "B"
    assert loaded["order"] == 1
    assert loaded["resched"] is False
    assert loaded["filter_only_selected"] is True

    assert loaded["selected_specs"] == ["Neurologie"]

    assert loaded["selected_items"] == {"Neurologie": ["EDN::item-090-AVC"]}

    assert loaded["fully_checked_specs"] == ["Neurologie"]



    # Remise à l'état par défaut

    save_filtered_decks_settings(DEFAULT_FILTERED_DECKS_SETTINGS)











def test_dialog_rebuild_button_and_remember_settings(qapp):

    """Vérifie que le dialogue restaure les derniers réglages et comporte le bouton 'Régénérer les paquets'."""

    from aqt.qt import Qt

    from Anki_EDN_Installer.filtered_decks_dialog import FilteredDecksDialog, CurriculumTreeWidgetItem



    # 1. Sauvegarder des réglages préalables

    pre_settings = {

        "threshold": 35,

        "scope": "item_complet",

        "card_filter": "new_only",

        "rank_filter": "A",

        "order": 10,
        "resched": False,
        "filter_only_selected": True,

        "selected_specs": ["Cardiologie"],

        "selected_items": {"Cardiologie": ["EDN::item-224-HTA"]},

        "fully_checked_specs": []

    }

    save_filtered_decks_settings(pre_settings)



    # 2. Ouvrir le dialogue

    dialog = FilteredDecksDialog()



    # Vérification des widgets pré-remplis

    assert dialog.threshold_spin.value() == 35

    assert dialog.radio_scope_item.isChecked() is True

    assert dialog.radio_scope_matiere.isChecked() is False

    assert dialog.status_combo.currentData() == "new_only"

    assert dialog.rank_combo.currentData() == "A"

    assert dialog.order_combo.currentData() == 10

    assert dialog.resched_checkbox.isChecked() is False
    assert dialog.filter_only_selected_cb.isChecked() is True



    # Vérification de la présence des boutons d'action

    assert hasattr(dialog, "rebuild_btn")

    assert dialog.rebuild_btn.text() == "Régénérer les paquets"

    assert "Reconstruit" in dialog.rebuild_btn.toolTip()



    assert hasattr(dialog, "empty_btn")

    assert dialog.empty_btn.text() == "Vider les paquets"



    # Vérification de la pré-sélection dans l'arbre (simulation d'items)

    parent = CurriculumTreeWidgetItem(dialog.tree_widget)

    parent.setText(0, "Cardiologie")

    parent.setCheckState(0, Qt.CheckState.Unchecked)



    child1 = CurriculumTreeWidgetItem(parent)

    child1.setText(0, "Item 224 - HTA")

    child1.item_tag = "EDN::item-224-HTA"

    child1.setCheckState(0, Qt.CheckState.Unchecked)



    child2 = CurriculumTreeWidgetItem(parent)

    child2.setText(0, "Item 203 - Dyspnée")

    child2.item_tag = "EDN::item-203-Dyspnee"

    child2.setCheckState(0, Qt.CheckState.Unchecked)



    dialog.specialty_items["Cardiologie"] = parent



    # Restauration simulée

    target_tags = set(pre_settings["selected_items"]["Cardiologie"])

    checked_count = 0

    for i in range(parent.childCount()):

        c = parent.child(i)

        if c.item_tag in target_tags:

            c.setCheckState(0, Qt.CheckState.Checked)

            checked_count += 1

    if checked_count > 0:

        parent.setCheckState(0, Qt.CheckState.PartiallyChecked)



    assert child1.checkState(0) == Qt.CheckState.Checked

    assert child2.checkState(0) == Qt.CheckState.Unchecked

    assert parent.checkState(0) == Qt.CheckState.PartiallyChecked



    # Test collecte des réglages

    collected = dialog.collect_current_settings()

    assert collected["threshold"] == 35

    assert collected["scope"] == "item_complet"

    assert collected["card_filter"] == "new_only"

    assert collected["rank_filter"] == "A"

    assert "Cardiologie" in collected["selected_specs"]

    assert "EDN::item-224-HTA" in collected["selected_items"]["Cardiologie"]



    # Test déclenchement on_rebuild_clicked sans paquets filtrés

    from unittest.mock import patch

    with patch("Anki_EDN_Installer.filtered_decks_dialog.showInfo") as mock_info:

        with patch("Anki_EDN_Installer.filtered_decks_dialog.get_edn_filtered_deck_ids", return_value=[]):

            dialog.on_rebuild_clicked()

            mock_info.assert_called_once()



    # Test déclenchement on_rebuild_clicked avec paquets filtrés existants

    with patch("Anki_EDN_Installer.filtered_decks_dialog.get_edn_filtered_deck_ids", return_value=[12345]):

        with patch("Anki_EDN_Installer.filtered_decks_dialog.rebuild_all_edn_filtered_decks", return_value={"count": 1, "total_cards": 5}) as mock_rebuild:

            with patch("Anki_EDN_Installer.filtered_decks_dialog.tooltip") as mock_tooltip:

                dialog.on_rebuild_clicked()

                mock_rebuild.assert_called_once()

                mock_tooltip.assert_called_once()



    dialog.deleteLater()

    save_filtered_decks_settings(DEFAULT_FILTERED_DECKS_SETTINGS)











def test_rebuild_filtered_decks_with_progress_callback(temp_anki_collection):

    """Vérifie la régénération avec remontée de progression."""

    col = temp_anki_collection

    curriculum = analyze_edn_curriculum(col=col, threshold_pct=40.0)



    # 1. Génération

    generate_filtered_hierarchy(

        selected_specialties=["Cardiologie"],

        curriculum_data=curriculum,

        options={"rebuild": True, "card_filter": "all"},

        col=col

    )



    # 2. Vidage

    empty_all_edn_filtered_decks(ROOT_DECK_NAME, col=col)

    assert len(col.find_cards('deck:"Anki EDN"')) == 15



    # 3. Régénération avec callback

    progress_records = []



    def on_progress(current, total, did):

        progress_records.append((current, total, did))



    res = rebuild_all_edn_filtered_decks(ROOT_DECK_NAME, col=col, progress_callback=on_progress)

    assert res["count"] == 2

    assert res["total_cards"] == 9

    assert len(progress_records) == 2

    assert progress_records[0][0] == 1

    assert progress_records[1][0] == 2



    delete_all_edn_filtered_decks(ROOT_DECK_NAME, col=col)





def test_auto_sync_setting_disables_hooks(temp_anki_collection):

    """Vérifie que désactiver 'auto_sync' dans les réglages désactive le vidage automatique."""

    col = temp_anki_collection

    curriculum = analyze_edn_curriculum(col=col, threshold_pct=40.0)



    generate_filtered_hierarchy(

        selected_specialties=["Cardiologie"],

        curriculum_data=curriculum,

        options={"rebuild": True, "card_filter": "all"},

        col=col

    )



    # Vérifier que les 9 cartes ont un odid actif (résident dans des paquets filtrés)

    filtered_cards_count = len([cid for cid in col.find_cards("") if col.get_card(cid).odid != 0])

    assert filtered_cards_count == 9



    # 1. Si auto_sync est False, on_sync_will_start ne vide PAS

    save_filtered_decks_settings({"auto_sync": False})

    on_sync_will_start(col=col)

    filtered_cards_after_sync = len([cid for cid in col.find_cards("") if col.get_card(cid).odid != 0])

    assert filtered_cards_after_sync == 9



    # 2. Si auto_sync est True, on_sync_will_start vide les paquets

    save_filtered_decks_settings({"auto_sync": True})

    on_sync_will_start(col=col)

    filtered_cards_after_sync_true = len([cid for cid in col.find_cards("") if col.get_card(cid).odid != 0])

    assert filtered_cards_after_sync_true == 0



    delete_all_edn_filtered_decks(ROOT_DECK_NAME, col=col)

    save_filtered_decks_settings(DEFAULT_FILTERED_DECKS_SETTINGS)





def test_sync_does_not_rebuild_when_subdecks_were_emptied(temp_anki_collection):

    """

    Regle le bug : si l'utilisateur vide ses sous-paquets puis se synchronise,

    les sous-paquets NE doivent PAS etre reconstruits.

    """

    col = temp_anki_collection

    curriculum = analyze_edn_curriculum(col=col, threshold_pct=40.0)



    # 1. Generation des sous-paquets (Cardiologie : Item 203 + Item 224)

    generate_filtered_hierarchy(

        selected_specialties=["Cardiologie"],

        curriculum_data=curriculum,

        options={"rebuild": True, "card_filter": "all"},

        col=col

    )



    # Verifier que les sous-paquets contiennent bien des cartes

    initial_filtered = [cid for cid in col.find_cards("") if col.get_card(cid).odid != 0]

    assert len(initial_filtered) == 9



    # 2. L'utilisateur vide les sous-paquets

    empty_all_edn_filtered_decks(ROOT_DECK_NAME, col=col)

    assert len([cid for cid in col.find_cards("") if col.get_card(cid).odid != 0]) == 0

    assert len(get_active_edn_filtered_deck_ids(ROOT_DECK_NAME, col=col)) == 0



    # 3. L'utilisateur lance une synchronisation (sync_will_start puis sync_did_finish)

    on_sync_will_start(col=col)

    on_sync_did_finish(col=col)



    # 4. Verification formelle : AUCUN sous-paquet n'a ete reconstruit

    cards_after_sync = [cid for cid in col.find_cards("") if col.get_card(cid).odid != 0]

    assert len(cards_after_sync) == 0



    # Les sous-paquets existent toujours mais restent entierement vides (0 carte)

    for did in get_edn_filtered_deck_ids(ROOT_DECK_NAME, col=col):

        assert col.decks.card_count(did, False) == 0



    delete_all_edn_filtered_decks(ROOT_DECK_NAME, col=col)





def test_sync_rebuilds_only_active_subdecks_and_preserves_emptied_ones(temp_anki_collection):
    save_filtered_decks_settings({"auto_sync": True})


    """

    Verifie que la synchronisation ne reconstruit que les sous-paquets qui contenaient

    effectivement des cartes, et laisse intacts (vides) ceux que l'utilisateur a vides.

    """

    col = temp_anki_collection

    curriculum = analyze_edn_curriculum(col=col, threshold_pct=40.0)



    # Generation des paquets (Cardiologie : Item 224 et Item 203)

    generate_filtered_hierarchy(

        selected_specialties=["Cardiologie"],

        curriculum_data=curriculum,

        options={"rebuild": True, "card_filter": "all"},

        col=col

    )



    dids = get_edn_filtered_deck_ids(ROOT_DECK_NAME, col=col)

    assert len(dids) == 2



    # L'utilisateur vide specifiquement le premier sous-paquet

    did_to_empty = dids[0]

    did_to_keep = dids[1]



    col.sched.empty_filtered_deck(did_to_empty)

    assert col.decks.card_count(did_to_empty, False) == 0

    assert col.decks.card_count(did_to_keep, False) > 0



    active_before_sync = get_active_edn_filtered_deck_ids(ROOT_DECK_NAME, col=col)

    assert active_before_sync == [did_to_keep]



    # Synchronisation

    on_sync_will_start(col=col)

    # Pendant la synchro, meme did_to_keep est temporairement vide pour securite

    assert col.decks.card_count(did_to_keep, False) == 0



    on_sync_did_finish(col=col)



    # Apres synchro : seul did_to_keep a ete restaure ! did_to_empty reste vide !
    assert col.decks.card_count(did_to_keep, False) > 0
    assert col.decks.card_count(did_to_empty, False) == 0

    delete_all_edn_filtered_decks(ROOT_DECK_NAME, col=col)


def test_wheel_scroll_ignored_on_controls(qapp):
    """Vérifie que la molette/trackpad n'altère pas les ComboBox et SpinBox."""
    from aqt.qt import QWheelEvent, QPointF, QPoint, Qt
    from Anki_EDN_Installer.filtered_decks_dialog import NoWheelComboBox, NoWheelSpinBox

    cb = NoWheelComboBox()
    cb.addItem("Item 0", 0)
    cb.addItem("Item 1", 1)
    cb.setCurrentIndex(0)

    # Simuler un événement de molette / scroll trackpad
    wheel_ev = QWheelEvent(
        QPointF(10, 10), QPointF(10, 10),
        QPoint(0, 0), QPoint(0, 120),
        Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase, False
    )
    qapp.sendEvent(cb, wheel_ev)
    assert cb.currentIndex() == 0

    sb = NoWheelSpinBox()
    sb.setValue(40)
    qapp.sendEvent(sb, wheel_ev)
    assert sb.value() == 40


def test_subtag_decks_and_generalites_no_card_lost(temp_anki_collection):
    """Vérifie la création d'un sous-deck dépliable pour les items avec sous-tags sans perte de cartes."""
    col = temp_anki_collection
    m = col.models.by_name("Basic")
    main_did = col.decks.add_normal_deck_with_name("Anki EDN").id

    # 1. Note avec seulement le tag d'item (sans sous-tag)
    n1 = col.new_note(m)
    n1["Front"] = "Item sans sous-tag"
    n1["Back"] = "R"
    n1.tags.extend(["EDN::item-777-Test-subtags", "Cardiologie"])
    col.add_note(n1, main_did)

    # 2. Note avec sous-tag OAP
    n2 = col.new_note(m)
    n2["Front"] = "OAP"
    n2["Back"] = "R"
    n2.tags.extend(["EDN::item-777-Test-subtags::OAP", "Cardiologie"])
    col.add_note(n2, main_did)

    # 3. Note avec sous-tag Traitement
    n3 = col.new_note(m)
    n3["Front"] = "Traitement"
    n3["Back"] = "R"
    n3.tags.extend(["EDN::item-777-Test-subtags::Traitement", "Cardiologie"])
    col.add_note(n3, main_did)

    # Analyse
    data = analyze_edn_curriculum(col=col, threshold_pct=10.0)
    cardio_items = data["specialties"]["Cardiologie"]["items"]
    matching = [i for i in cardio_items if i["tag"] == "EDN::item-777-Test-subtags"]
    assert len(matching) == 1
    it = matching[0]
    assert it["has_subtags"] is True
    sub_names = [s["name"] for s in it["subtags"]]
    assert "Généralités" in sub_names
    assert "OAP" in sub_names
    assert "Traitement" in sub_names

    # Génération
    res = generate_filtered_hierarchy(
        selected_specialties=["Cardiologie"],
        curriculum_data=data,
        options={"root_name": ROOT_DECK_NAME, "card_filter": "all"},
        col=col,
        selected_items={"Cardiologie": ["EDN::item-777-Test-subtags"]}
    )
    assert res["success"] is True

    # Vérifier que le conteneur d'item est un paquet normal (non filtré)
    item_container_did = col.decks.id_for_name(f"{ROOT_DECK_NAME}::Cardiologie::777 - Test Subtags")
    assert item_container_did is not None
    assert col.decks.is_filtered(item_container_did) is False

    # Vérifier les sous-paquets filtrés feuilles
    gen_did = col.decks.id_for_name(f"{ROOT_DECK_NAME}::Cardiologie::777 - Test Subtags::Généralités")
    oap_did = col.decks.id_for_name(f"{ROOT_DECK_NAME}::Cardiologie::777 - Test Subtags::OAP")
    ttt_did = col.decks.id_for_name(f"{ROOT_DECK_NAME}::Cardiologie::777 - Test Subtags::Traitement")

    assert gen_did is not None and col.decks.is_filtered(gen_did) is True
    assert oap_did is not None and col.decks.is_filtered(oap_did) is True
    assert ttt_did is not None and col.decks.is_filtered(ttt_did) is True

    # Vérifier que les cartes sont exactement réparties sans perte
    assert col.decks.card_count(gen_did, False) == 1
    assert col.decks.card_count(oap_did, False) == 1
    assert col.decks.card_count(ttt_did, False) == 1

    delete_all_edn_filtered_decks(ROOT_DECK_NAME, col=col)


def test_browser_catches_suspended_cards_on_filtered_deck(temp_anki_collection):
    """Vérifie que l'extension de recherche inclut les cartes suspendues lors de l'ouverture du navigateur."""
    import re
    col = temp_anki_collection
    m = col.models.by_name("Basic")
    main_did = col.decks.add_normal_deck_with_name("Anki EDN").id

    # Carte 1 active
    n1 = col.new_note(m)
    n1["Front"] = "Active"
    n1["Back"] = "R"
    n1.tags.extend(["EDN::item-888-Unique", "Cardiologie"])
    col.add_note(n1, main_did)

    # Carte 2 suspendue
    n2 = col.new_note(m)
    n2["Front"] = "Suspendue"
    n2["Back"] = "R"
    n2.tags.extend(["EDN::item-888-Unique", "Cardiologie"])
    col.add_note(n2, main_did)
    col.sched.suspend_cards([n2.cards()[0].id])

    # Création paquet filtré
    fd_name = f"{ROOT_DECK_NAME}::Cardiologie::Item 888 - Unique"
    fd_did = col.decks.new_filtered(fd_name)
    fdeck = col.decks.get(fd_did)
    terms_q = 'deck:"Anki EDN" "tag:EDN::item-888-Unique*" tag:Cardiologie* (is:due or is:new)'
    fdeck["terms"] = [[terms_q, 100, 0]]
    col.decks.save(fdeck)
    col.sched.rebuild_filtered_deck(fd_did)

    # Recherche normale par deck: ne trouve que la carte active
    normal_cards = col.find_cards(f'deck:"{fd_name}"')
    assert len(normal_cards) == 1
    assert n1.cards()[0].id in normal_cards
    assert n2.cards()[0].id not in normal_cards

    # Recherche étendue avec les cartes suspendues
    base_q = re.sub(r'\(is:due\s+or\s+is:new\)|is:due|is:new', '', terms_q).strip()
    extended_q = f'deck:"{fd_name}" or ({base_q} is:suspended)'
    extended_cards = col.find_cards(extended_q)
    assert len(extended_cards) == 2
    assert n1.cards()[0].id in extended_cards
    assert n2.cards()[0].id in extended_cards

    delete_all_edn_filtered_decks(ROOT_DECK_NAME, col=col)


def test_option_labels_and_choices(qapp):
    """Vérifie le texte exact des options de filtrage et d'objectifs."""
    from Anki_EDN_Installer.filtered_decks_dialog import FilteredDecksDialog

    dialog = FilteredDecksDialog()

    # Statut
    status_texts = [dialog.status_combo.itemText(i) for i in range(dialog.status_combo.count())]
    all_cards_text = [t for t in status_texts if "Toutes les cartes" in t][0]
    assert "même celles dues dans longtemps" in all_cards_text

    # Rang
    rank_texts = [dialog.rank_combo.itemText(i) for i in range(dialog.rank_combo.count())]
    assert "Toutes les cartes" in rank_texts
    assert not any("Rang C" in t for t in rank_texts)
    assert not any("A & B" in t for t in rank_texts)


def test_filtered_deck_actions_queries_and_detection():
    from Anki_EDN_Installer.filtered_deck_actions import (
        is_edn_filtered_deck,
        extract_action_queries
    )

    # 1. Détection de paquet filtré EDN
    assert is_edn_filtered_deck(None) is False
    assert is_edn_filtered_deck({"name": "Anki EDN", "dyn": False}) is False
    assert is_edn_filtered_deck({"name": "EDN - Paquets Filtrés", "dyn": False}) is False
    assert is_edn_filtered_deck({"name": "EDN - Paquets Filtrés::Cardiologie::Item 224 - HTA", "dyn": True}) is True
    assert is_edn_filtered_deck({"name": "EDN - Paquets Filtrés::ECOS", "dyn": True}) is True

    # 2. Extraction des requêtes de recherche
    deck = {
        "name": "EDN - Paquets Filtrés::Cardiologie::Item 224 - HTA",
        "dyn": True,
        "terms": [['deck:"Anki EDN" "tag:EDN::item-224-HTA*" tag:Cardiologie* (is:due or is:new)', 9999, 6]]
    }
    res = extract_action_queries(deck)
    assert res is not None
    q_browser, q_rank_a, q_all = res
    assert 'deck:"Anki EDN" "tag:EDN::item-224-HTA*" tag:Cardiologie*' == q_browser
    assert "(tag:Rang_A* or tag:rang::a*) is:suspended" in q_rank_a
    assert "is:suspended" in q_all


def test_filtered_deck_actions_unsuspend_and_rebuild(temp_anki_collection):
    from Anki_EDN_Installer.filtered_deck_actions import (
        extract_action_queries,
        get_suspended_counts,
        execute_unsuspend_and_rebuild_sync
    )

    col = temp_anki_collection
    edn_did = col.decks.id_for_name("Anki EDN")
    notetype = col.models.by_name("Basic")

    # 3 cartes : 1 active (due), 1 suspendue rang A, 1 suspendue rang B
    n1 = col.new_note(notetype)
    n1.fields[0] = "Cardio Q1"
    n1.fields[1] = "Cardio A1"
    n1.tags = ["EDN::item-999-TestActions", "Cardiologie", "Rang_A"]
    col.add_note(n1, edn_did)

    n2 = col.new_note(notetype)
    n2.fields[0] = "Cardio Q2"
    n2.fields[1] = "Cardio A2"
    n2.tags = ["EDN::item-999-TestActions", "Cardiologie", "Rang_A"]
    col.add_note(n2, edn_did)
    cid2 = n2.cards()[0].id
    col.sched.suspend_cards([cid2])

    n3 = col.new_note(notetype)
    n3.fields[0] = "Cardio Q3"
    n3.fields[1] = "Cardio A3"
    n3.tags = ["EDN::item-999-TestActions", "Cardiologie", "Rang_B"]
    col.add_note(n3, edn_did)
    cid3 = n3.cards()[0].id
    col.sched.suspend_cards([cid3])

    fd_name = f"{ROOT_DECK_NAME}::Cardiologie::Item 999 - TestActions"
    fd_did = col.decks.new_filtered(fd_name)
    raw_query = build_filtered_query(
        edn_deck="Anki EDN",
        item_tag="EDN::item-999-TestActions",
        specialty="Cardiologie",
        card_filter="due_and_new"
    )
    deck = col.decks.get(fd_did)
    deck["terms"] = [[raw_query, 9999, 6]]
    col.decks.save(deck)
    col.sched.rebuild_filtered_deck(fd_did)

    q_browser, q_a, q_all = extract_action_queries(deck)
    count_a, count_all = get_suspended_counts(col, q_a, q_all)
    assert count_a == 1
    assert count_all == 2

    # 1. Dé-suspendre rangs A
    cids_a = col.find_cards(q_a)
    assert cids_a == [cid2]
    rebuilt_count = execute_unsuspend_and_rebuild_sync(col, fd_did, cids_a)
    assert rebuilt_count == 2

    count_a_after, count_all_after = get_suspended_counts(col, q_a, q_all)
    assert count_a_after == 0
    assert count_all_after == 1

    # 2. Dé-suspendre tout
    cids_all = col.find_cards(q_all)
    assert cids_all == [cid3]
    rebuilt_count_all = execute_unsuspend_and_rebuild_sync(col, fd_did, cids_all)
    assert rebuilt_count_all == 3

    count_a_final, count_all_final = get_suspended_counts(col, q_a, q_all)
    assert count_a_final == 0
    assert count_all_final == 0

    delete_all_edn_filtered_decks(ROOT_DECK_NAME, col=col)


def test_parse_and_clean_sdd_tags():
    # 1. SDD numérotée simple
    b, s = parse_sdd_tag("EDN::SDD::001-Constipation")
    assert b == "EDN::SDD::001-Constipation"
    assert s is None
    num, lbl = clean_sdd_base_label(b)
    assert num == 1
    assert lbl == "SDD 001 - Constipation"

    # 2. SDD avec acronyme médical
    b, s = parse_sdd_tag("EDN::SDD::185-ECG")
    assert b == "EDN::SDD::185-ECG"
    num, lbl = clean_sdd_base_label(b)
    assert num == 185
    assert lbl == "SDD 185 - ECG"

    # 3. SDD avec sous-tag
    b, s = parse_sdd_tag("EDN::SDD::Procédures::Ponction-lombaire")
    assert b == "EDN::SDD::Procédures"
    assert s == "Ponction-lombaire"
    num, lbl = clean_sdd_base_label(b)
    assert num == 9000
    assert lbl == "SDD Procédures"

    # 4. Format historique en minuscules et tirets
    b, s = parse_sdd_tag("EDN::sdd-002-Diarrhee::arbre")
    assert b == "EDN::SDD::002-Diarrhee"
    assert s == "arbre"
    num, lbl = clean_sdd_base_label(b)
    assert num == 2
    assert lbl == "SDD 002 - Diarrhee"

    # 5. SDD non numérique
    b, s = parse_sdd_tag("EDN::SDD::Tombable")
    assert b == "EDN::SDD::Tombable"
    assert s is None
    num, lbl = clean_sdd_base_label(b)
    assert num == 9000
    assert lbl == "SDD Tombable"

    # 6. clean_item_label accepte aussi les SDD
    n, l = clean_item_label("EDN::SDD::001-Constipation")
    assert n == 1
    assert l == "SDD 001 - Constipation"


def test_analyze_edn_curriculum_detects_ecos_and_sdd(temp_anki_collection):
    col = temp_anki_collection
    edn_did = col.decks.id_for_name("Anki EDN")
    notetype = col.models.by_name("Basic")

    # Ajouter des notes portant des tags SDD
    n1 = col.new_note(notetype)
    n1.fields[0] = "SDD Q1"
    n1.fields[1] = "SDD A1"
    n1.tags = ["EDN::SDD::001-Constipation", "Gastro-entérologie", "Rang_A"]
    col.add_note(n1, edn_did)

    n2 = col.new_note(notetype)
    n2.fields[0] = "SDD Q2"
    n2.fields[1] = "SDD A2"
    n2.tags = ["EDN::SDD::002-Diarrhée", "Gastro-entérologie", "Rang_B"]
    col.add_note(n2, edn_did)

    n3 = col.new_note(notetype)
    n3.fields[0] = "SDD Q3"
    n3.fields[1] = "SDD A3"
    n3.tags = ["EDN::SDD::Procédures::Ponction-lombaire", "Neurologie"]
    col.add_note(n3, edn_did)

    data = analyze_edn_curriculum(col=col, threshold_pct=40.0)
    specs = data["specialties"]

    assert "ECOS" in specs
    ecos_data = specs["ECOS"]
    assert ecos_data["total_cards"] == 3

    items = ecos_data["items"]
    # Premier élément : Deck global ECOS
    assert items[0]["tag"] == "EDN::SDD*"
    assert items[0]["label"] == "Deck ECOS (Toutes les SDD)"
    assert items[0]["is_ecos_global"] is True
    assert items[0]["spec_cards"] == 3

    # Items individuels
    item_tags = [it["tag"] for it in items]
    assert "EDN::SDD::001-Constipation" in item_tags
    assert "EDN::SDD::002-Diarrhée" in item_tags
    assert "EDN::SDD::Procédures" in item_tags


def test_build_filtered_query_ecos():
    query = build_filtered_query(
        edn_deck="Anki EDN",
        item_tag="EDN::SDD*",
        specialty="ECOS",
        scope="volet_matiere",
        card_filter="due_and_new",
        rank_filter="all"
    )

    assert 'deck:"Anki EDN"' in query
    assert "(tag:EDN::SDD* or tag:EDN::sdd* or tag:EDN::SSDD* or tag:EDN::ssdd*)" in query
    assert "(is:due or is:new)" in query
    # ECOS ne doit PAS injecter tag:ECOS*
    assert "tag:ECOS" not in query


def test_generate_ecos_deck_direct(temp_anki_collection):
    col = temp_anki_collection
    edn_did = col.decks.id_for_name("Anki EDN")
    notetype = col.models.by_name("Basic")

    # Ajouter 2 notes avec tags SDD
    for i in range(2):
        n = col.new_note(notetype)
        n.fields[0] = f"ECOS Q{i}"
        n.fields[1] = f"ECOS A{i}"
        n.tags = [f"EDN::SDD::00{i+1}-Symptome", "Rang_A"]
        col.add_note(n, edn_did)

    res = generate_ecos_deck(col=col, options={"card_filter": "all", "rebuild": True})
    assert res["success"] is True
    assert res["deck_name"] == f"{ROOT_DECK_NAME}::ECOS"
    assert res["cards_count"] == 2

    # Vérifier que le paquet est bien un paquet filtré dans Anki
    did = res["did"]
    assert col.decks.is_filtered(did) is True

    # Vérifier les termes de recherche
    deck = col.decks.get(did)
    terms = deck.get("terms", [])
    assert len(terms) > 0
    assert "(tag:EDN::SDD* or tag:EDN::sdd*" in terms[0][0]

    # Test d'idempotence : ré-exécuter met à jour sans doublon
    res2 = generate_ecos_deck(col=col, options={"card_filter": "all", "rebuild": True})
    assert res2["success"] is True
    assert res2["did"] == did
    assert res2["cards_count"] == 2

    delete_all_edn_filtered_decks(ROOT_DECK_NAME, col=col)


def test_generate_filtered_hierarchy_with_ecos(temp_anki_collection):
    col = temp_anki_collection
    edn_did = col.decks.id_for_name("Anki EDN")
    notetype = col.models.by_name("Basic")

    # Ajouter notes SDD
    n = col.new_note(notetype)
    n.fields[0] = "SDD Q"
    n.fields[1] = "SDD A"
    n.tags = ["EDN::SDD::001-Constipation", "Rang_A"]
    col.add_note(n, edn_did)

    curriculum = analyze_edn_curriculum(col=col)
    assert "ECOS" in curriculum["specialties"]

    # Génération hiérarchique avec ECOS sélectionné
    res = generate_filtered_hierarchy(
        selected_specialties=["ECOS"],
        curriculum_data=curriculum,
        options={"card_filter": "all", "rebuild": True},
        col=col
    )
    assert res["success"] is True
    assert res["created_decks"] >= 1
    assert res["rebuilt_cards"] >= 1

    ecos_did = col.decks.id_for_name(f"{ROOT_DECK_NAME}::ECOS")
    assert ecos_did is not None
    assert col.decks.is_filtered(ecos_did) is True

    # Cycle de vie complet : vidage, reconstruction, suppression
    emptied = empty_all_edn_filtered_decks(ROOT_DECK_NAME, col=col)
    assert emptied >= 1

    rebuilt = rebuild_all_edn_filtered_decks(ROOT_DECK_NAME, col=col)
    assert rebuilt["count"] >= 1

    deleted = delete_all_edn_filtered_decks(ROOT_DECK_NAME, col=col)
    assert deleted is True
    assert col.decks.id_for_name(f"{ROOT_DECK_NAME}::ECOS") is None


def test_dialog_ecos_button_and_search(qapp):
    from Anki_EDN_Installer.filtered_decks_dialog import FilteredDecksDialog

    mock_curriculum = {
        "specialties": {
            "Cardiologie": {
                "item_count": 1,
                "total_cards": 5,
                "items": [{"tag": "EDN::item-224-HTA", "label": "Item 224 - HTA", "item_num": 224, "total_cards": 5, "spec_cards": 5, "pct": 100.0, "has_subtags": False, "subtags": []}]
            },
            "ECOS": {
                "item_count": 2,
                "total_cards": 3,
                "items": [
                    {"tag": "EDN::SDD*", "label": "Deck ECOS (Toutes les SDD)", "item_num": 0, "total_cards": 3, "spec_cards": 3, "pct": 100.0, "has_subtags": False, "subtags": [], "is_ecos_global": True},
                    {"tag": "EDN::SDD::001-Constipation", "label": "SDD 001 - Constipation", "item_num": 1, "total_cards": 1, "spec_cards": 1, "pct": 100.0, "has_subtags": False, "subtags": []}
                ]
            }
        }
    }

    dialog = FilteredDecksDialog()
    dialog.load_data(mock_curriculum)

    # 1. Verifier la suppression du bouton dedie ECOS dans tree_group
    assert not hasattr(dialog, "ecos_btn")

    # 2. Verifier que ECOS est epingle au tout debut de l'arborescence des matieres
    assert dialog.tree_widget.topLevelItemCount() == 2
    top_item = dialog.tree_widget.topLevelItem(0)
    assert "ECOS" in top_item.text(0)
    assert top_item.data(0, 256) == "ECOS"

    # 3. Verifier que la recherche sur 'ecos' et 'sdd' maintient ECOS visible
    assert "ECOS" in dialog.specialty_items
    ecos_item = dialog.specialty_items["ECOS"]
    dialog.search_input.setText("ecos")
    assert not ecos_item.isHidden()

    dialog.search_input.setText("sdd")
    assert not ecos_item.isHidden()

    dialog.search_input.clear()

    # 4. Verifier la presence du bouton "Debloquer un item etudie" dans le generateur
    assert hasattr(dialog, "unlock_item_btn")
    assert dialog.unlock_item_btn.text() == "Débloquer un item étudié"
    dialog.close()


@pytest.fixture
def temp_unlock_collection():
    """Collection temporaire avec items suspendus pour tester déblocage et tri Scaffolding."""
    tmpdir = tempfile.mkdtemp()
    col_path = os.path.join(tmpdir, "test_unlock.anki2")
    col = Collection(col_path)

    res = col.decks.add_normal_deck_with_name("Anki EDN")
    edn_did = res.id
    basic_nt = col.models.by_name("Basic")

    # Créer aussi un type de note Syndrome et Sémiologie pour vérifier leur détection native
    syndrome_nt = col.models.new("Syndrome-EDN-Picat")
    col.models.add_field(syndrome_nt, col.models.new_field("Nom"))
    col.models.add_field(syndrome_nt, col.models.new_field("Description"))
    tmpl_syn = col.models.new_template("Carte 1")
    tmpl_syn["qfmt"] = "{{Nom}}"
    tmpl_syn["afmt"] = "{{Description}}"
    col.models.add_template(syndrome_nt, tmpl_syn)
    col.models.add(syndrome_nt)

    semio_nt = col.models.new("Sémiologie-EDN-Picat")
    col.models.add_field(semio_nt, col.models.new_field("Illustration"))
    col.models.add_field(semio_nt, col.models.new_field("Nom"))
    col.models.add_field(semio_nt, col.models.new_field("Description"))
    tmpl_sem = col.models.new_template("Carte 1")
    tmpl_sem["qfmt"] = "{{Nom}}"
    tmpl_sem["afmt"] = "{{Description}}"
    col.models.add_template(semio_nt, tmpl_sem)
    col.models.add(semio_nt)

    # Item 145
    n145 = col.new_note(basic_nt)
    n145.fields[0] = "Définition surveillance des maladies infectieuses transmissibles"
    n145.fields[1] = "DO, CNR, signalement"
    n145.tags = ["EDN::item-145-Surveillance-maladies-infectieuses", "Infectiologie", "Rang::A"]
    col.add_note(n145, edn_did)

    # Item 152 (Endocardite) ajouté volontairement dans le DESORDRE pédagogique (Thérapeutique -> Examens -> Sémiologie -> Sommaire)
    # 1. Thérapeutique + Score (Rang A puis Rang B) -> doit arriver EN DERNIER (Palier 4)
    n_rx_b = col.new_note(basic_nt)
    n_rx_b.fields[0] = "Score pronostique et critères majeurs de Duke dans l'endocardite infectieuse"
    n_rx_b.fields[1] = "Hémocultures + imagerie valvulaire"
    n_rx_b.tags = ["EDN::item-152-Endocardite-infectieuse", "Cardiologie", "Rang::B", "Score"]
    col.add_note(n_rx_b, edn_did)

    n_rx_a = col.new_note(basic_nt)
    n_rx_a.fields[0] = "Traitement par antibiothérapie probabiliste de l'endocardite infectieuse"
    n_rx_a.fields[1] = "Amoxicilline + oxacilline + gentamicine"
    n_rx_a.tags = ["EDN::item-152-Endocardite-infectieuse", "Cardiologie", "Infectiologie", "Antibiothérapie", "Rang::A"]
    col.add_note(n_rx_a, edn_did)

    # 2. Détail avancé Rang A (liste) pour tester que Essentiel n'inonde pas avec toutes les listes de détail
    n_list_a = col.new_note(basic_nt)
    n_list_a.fields[0] = "Posologies complètes des aminosides selon la clairance"
    n_list_a.fields[1] = "<ul><li>Ligne 1</li><li>Ligne 2</li><li>Ligne 3</li><li>Ligne 4</li></ul>"
    n_list_a.tags = ["EDN::item-152-Endocardite-infectieuse", "Cardiologie", "Rang::A"]
    col.add_note(n_list_a, edn_did)

    # 3. Examens complémentaires (Palier 3)
    n_exam_a = col.new_note(basic_nt)
    n_exam_a.fields[0] = "Examens complémentaires d'imagerie (ETT / ETO) et hémocultures dans l'endocardite"
    n_exam_a.fields[1] = "3 paires d'hémocultures + ETT en urgence puis ETO"
    n_exam_a.tags = ["EDN::item-152-Endocardite-infectieuse", "Cardiologie", "Imagerie", "Rang::A"]
    col.add_note(n_exam_a, edn_did)

    n_exam_b = col.new_note(basic_nt)
    n_exam_b.fields[0] = "Indication de TEP-scanner cardiaque (18F-FDG)"
    n_exam_b.fields[1] = "Suspicion d'endocardite sur prothèse"
    n_exam_b.tags = ["EDN::item-152-Endocardite-infectieuse", "Cardiologie", "Imagerie", "Rang::B"]
    col.add_note(n_exam_b, edn_did)

    # 4. Définitions & Sémiologie (Palier 2)
    n_semio_a = col.new_note(semio_nt)
    n_semio_a.fields[0] = ""
    n_semio_a.fields[1] = "Faux panaris d'Osler"
    n_semio_a.fields[2] = "Nodosités douloureuses de la pulpe des doigts"
    n_semio_a.tags = ["EDN::item-152-Endocardite-infectieuse", "Cardiologie", "Sémiologie", "Rang::A"]
    col.add_note(n_semio_a, edn_did)

    n_def_a = col.new_note(basic_nt)
    n_def_a.fields[0] = "Définition de l'endocardite infectieuse"
    n_def_a.fields[1] = "Infection de l'endocarde le plus souvent valvulaire"
    n_def_a.tags = ["EDN::item-152-Endocardite-infectieuse", "Cardiologie", "Rang::A"]
    col.add_note(n_def_a, edn_did)

    # 5. Carte Sommaire (Palier 1 : type Syndrome + cible Main)
    n_sommaire = col.new_note(syndrome_nt)
    n_sommaire.fields[0] = "Endocardite infectieuse (Vue d'ensemble)"
    n_sommaire.fields[1] = "Fièvre + souffle cardiaque + hémocultures positives"
    n_sommaire.tags = ["EDN::item-152-Endocardite-infectieuse", "Cardiologie", "Rang::A"]
    col.add_note(n_sommaire, edn_did)

    # Ajouter un lien Main vers n_sommaire depuis une sous-carte
    n_def_a.fields[1] += f"<br>Main — <kbd class='clickable_cards' onclick=\"cards_ct_click('{n_sommaire.id}')\">{n_sommaire.id}</kbd>"
    col.update_note(n_def_a)

    # Suspendre toutes les cartes initialement (profil débutant)
    all_cids = list(col.find_cards(""))
    col.sched.suspend_cards(all_cids)

    ids_map = {
        "n_sommaire": n_sommaire.cards()[0].id,
        "n_def_a": n_def_a.cards()[0].id,
        "n_semio_a": n_semio_a.cards()[0].id,
        "n_exam_a": n_exam_a.cards()[0].id,
        "n_list_a": n_list_a.cards()[0].id,
        "n_rx_a": n_rx_a.cards()[0].id,
        "n_exam_b": n_exam_b.cards()[0].id,
        "n_rx_b": n_rx_b.cards()[0].id,
    }
    yield col, ids_map

    col.close()
    shutil.rmtree(tmpdir, ignore_errors=True)


def test_unlock_search_by_number_and_title(temp_unlock_collection):
    from Anki_EDN_Installer.unlock_item import get_all_edn_items, search_edn_items

    col, _ = temp_unlock_collection
    items = get_all_edn_items(col)
    assert len(items) == 2

    res_num = search_edn_items(items, "145")
    assert len(res_num) == 1
    assert res_num[0].number == "145"
    assert "145" in res_num[0].title

    res_title = search_edn_items(items, "endocardite")
    assert len(res_title) == 1
    assert res_title[0].number == "152"
    assert "Endocardite" in res_title[0].title


def test_unlock_three_progressive_modes_and_scaffolding_sort(temp_unlock_collection):
    from Anki_EDN_Installer.unlock_item import (
        MODE_COMPLET,
        MODE_ESSENTIEL,
        MODE_RANG_A,
        TIER_DEFINITIONS_SEMIO,
        TIER_EXAMENS,
        TIER_SOMMAIRE,
        TIER_THERAPEUTIQUE_SCORES,
        get_all_edn_items,
        search_edn_items,
        unlock_studied_item,
    )

    col, ids_map = temp_unlock_collection
    items = get_all_edn_items(col)
    endo = search_edn_items(items, "152")[0]

    to_ess, tot_ess, _ = endo.get_mode_counts(MODE_ESSENTIEL)
    to_ra, tot_ra, _ = endo.get_mode_counts(MODE_RANG_A)
    to_comp, tot_comp, _ = endo.get_mode_counts(MODE_COMPLET)

    # Essentiel inclut Sommaires + Tombé + tous les Rangs A (donc tot_ess == tot_ra < tot_comp)
    assert 0 < tot_ess == tot_ra < tot_comp
    assert to_ess == tot_ess
    assert to_comp == 8

    # 1. Déblocage en mode Essentiel (sans Learn Now) -> débloque tous les Rang A, garde les Rang B suspendus
    res_ess = unlock_studied_item(
        col, endo, mode=MODE_ESSENTIEL, apply_scaffolding=True, learn_now=False, rebuild_filtered=False
    )
    assert res_ess["success"] is True
    assert res_ess["unsuspended_count"] == tot_ess
    assert col.get_card(ids_map["n_sommaire"]).queue == 0
    assert col.get_card(ids_map["n_def_a"]).queue == 0
    assert col.get_card(ids_map["n_semio_a"]).queue == 0
    assert col.get_card(ids_map["n_exam_a"]).queue == 0
    assert col.get_card(ids_map["n_list_a"]).queue == 0
    assert col.get_card(ids_map["n_rx_a"]).queue == 0
    assert col.get_card(ids_map["n_exam_b"]).queue == -1
    assert col.get_card(ids_map["n_rx_b"]).queue == -1

    # 2. Passage en mode Rang A complet -> déjà débloqué par Essentiel, garde les Rang B suspendus
    endo_step2 = search_edn_items(get_all_edn_items(col), "152")[0]
    res_ra = unlock_studied_item(
        col, endo_step2, mode=MODE_RANG_A, apply_scaffolding=True, learn_now=False, rebuild_filtered=False
    )
    assert res_ra["unsuspended_count"] == 0
    assert col.get_card(ids_map["n_rx_a"]).queue == 0
    assert col.get_card(ids_map["n_list_a"]).queue == 0
    assert col.get_card(ids_map["n_exam_b"]).queue == -1
    assert col.get_card(ids_map["n_rx_b"]).queue == -1

    # 3. Passage en mode Item complet (Rang A + Rang B) -> débloque le reste et applique l'ordre Scaffolding complet
    endo_step3 = search_edn_items(get_all_edn_items(col), "Endocardite")[0]
    res_comp = unlock_studied_item(
        col, endo_step3, mode=MODE_COMPLET, apply_scaffolding=True, learn_now=False, rebuild_filtered=False
    )
    assert res_comp["unsuspended_count"] == (tot_comp - tot_ra)
    assert res_comp["sorted_new_count"] == 8

    breakdown = res_comp["tier_breakdown"]
    assert breakdown[TIER_SOMMAIRE] >= 1
    assert breakdown[TIER_DEFINITIONS_SEMIO] >= 2
    assert breakdown[TIER_EXAMENS] >= 1
    assert breakdown[TIER_THERAPEUTIQUE_SCORES] >= 2

    # Vérifier les positions réelles (`card.due`) dans la collection Anki :
    # Sommaire -> Définitions & Sémiologie -> Examens complémentaires -> Thérapeutique & Scores
    due_sommaire = col.get_card(ids_map["n_sommaire"]).due
    due_def = col.get_card(ids_map["n_def_a"]).due
    due_semio = col.get_card(ids_map["n_semio_a"]).due
    due_exam = col.get_card(ids_map["n_exam_a"]).due
    due_rx = col.get_card(ids_map["n_rx_a"]).due
    due_score_b = col.get_card(ids_map["n_rx_b"]).due

    assert due_sommaire < due_def
    assert due_sommaire < due_semio
    assert max(due_def, due_semio) < due_exam
    assert due_exam < due_rx
    assert due_rx < due_score_b


def test_unlock_item_dialog_and_deck_browser_hook(qapp, temp_unlock_collection):
    from Anki_EDN_Installer.unlock_item import (
        HOME_BUTTON_ELEMENT_ID,
        MODE_COMPLET,
        UnlockItemDialog,
        render_deck_browser_unlock_button,
    )

    col, _ = temp_unlock_collection

    # 1. Rendu du bouton sur l'écran d'accueil (DeckBrowser) et idempotence
    rendered = render_deck_browser_unlock_button("<div>Stats</div>")
    assert HOME_BUTTON_ELEMENT_ID in rendered
    assert "Débloquer un item étudié" in rendered
    assert "pycmd('edn_unlock_item')" in rendered
    rendered_twice = render_deck_browser_unlock_button(rendered)
    assert rendered_twice.count(HOME_BUTTON_ELEMENT_ID) == 1

    # 2. Dialogue Qt de déblocage
    dlg = UnlockItemDialog(col=col, initial_query="Endocardite")
    assert dlg.items_tree.topLevelItemCount() == 1
    assert dlg.selected_item is not None
    assert dlg.selected_item.number == "152"
    assert dlg.scaffolding_cb.isChecked() is True
    assert "natif, sans add-on requis" not in dlg.scaffolding_cb.text()
    assert dlg.learn_now_cb.isChecked() is False

    # Sélectionner le mode complet et débloquer (sans Learn Now par défaut)
    assert dlg.feedback_banner.isHidden() is True
    dlg.mode_cards[MODE_COMPLET].radio.setChecked(True)
    dlg.on_unlock_clicked()
    assert dlg.did_unlock is True
    assert dlg.selected_item.suspended_count == 0
    assert dlg.feedback_banner.isHidden() is False
    assert "152" in dlg.feedback_label.text()
    assert "Learn Now" not in dlg.feedback_label.text()
    dlg.close()


def test_unlock_hub_threshold_three_links():
    from Anki_EDN_Installer.unlock_item import TIER_SOMMAIRE, classify_edn_note

    res_two = classify_edn_note(
        flds_str="Prise en charge d'une situation clinique\x1fDétails",
        tags_str="EDN::item-152-Endocardite Rang_A",
        notetype_name="Basique-EDN",
        outgoing_links_count=2,
    )
    assert res_two["is_sommaire"] is False

    res_three = classify_edn_note(
        flds_str="Prise en charge d'une situation clinique\x1fDétails",
        tags_str="EDN::item-152-Endocardite Rang_A",
        notetype_name="Basique-EDN",
        outgoing_links_count=3,
    )
    assert res_three["is_sommaire"] is True
    assert res_three["scaffolding_tier"] == TIER_SOMMAIRE


def test_unlock_learn_now_preserves_forward_scaffolding_order(temp_unlock_collection):
    from Anki_EDN_Installer.unlock_item import (
        MODE_COMPLET,
        get_all_edn_items,
        search_edn_items,
        unlock_studied_item,
    )

    col, ids_map = temp_unlock_collection
    endo = search_edn_items(get_all_edn_items(col), "152")[0]

    res = unlock_studied_item(
        col,
        endo,
        mode=MODE_COMPLET,
        apply_scaffolding=True,
        learn_now=True,
        rebuild_filtered=False,
    )
    assert res["success"] is True
    assert res["learn_now_count"] == 8

    for cid in ids_map.values():
        card = col.get_card(cid)
        assert card.type == 1
        assert card.queue == 1

    col.decks.select(col.get_card(ids_map["n_sommaire"]).did)
    queued = col.sched.get_queued_cards(fetch_limit=20)
    queued_cids = [qc.card.id for qc in queued.cards]
    assert len(queued_cids) >= 8

    pos = {cid: queued_cids.index(cid) for cid in ids_map.values()}
    assert pos[ids_map["n_sommaire"]] < pos[ids_map["n_def_a"]]
    assert pos[ids_map["n_sommaire"]] < pos[ids_map["n_semio_a"]]
    assert max(pos[ids_map["n_def_a"]], pos[ids_map["n_semio_a"]]) < pos[ids_map["n_exam_a"]]
    assert pos[ids_map["n_exam_a"]] < pos[ids_map["n_rx_a"]]
    assert pos[ids_map["n_rx_a"]] < pos[ids_map["n_rx_b"]]


def test_unlock_learn_now_default_false_and_buries_siblings(qapp, temp_anki_collection):
    """Vérifie que Learn Now est désactivé par défaut et qu'activé il enfouit les cartes sœurs."""
    from Anki_EDN_Installer.unlock_item import (
        MODE_COMPLET,
        UnlockItemDialog,
        get_all_edn_items,
        put_cards_in_learn_now_detailed,
        search_edn_items,
        unlock_studied_item,
    )

    col = temp_anki_collection
    edn_did = col.decks.id_for_name("Anki EDN")
    cloze_nt = col.models.by_name("Cloze")

    # Créer une note Cloze à 3 cartes sur l'item 300 : c1, c2 (actives/à débloquer) et c3 (reste suspendue)
    note = col.new_note(cloze_nt)
    note.fields[0] = "Endocardite {{c1::fièvre}} et {{c2::souffle}} et {{c3::hémocultures}}"
    note.tags = ["EDN::item-300-Valvulopathie", "Cardiologie", "Rang_A"]
    col.add_note(note, edn_did)
    c1, c2, c3 = [c.id for c in note.cards()]
    col.sched.suspend_cards([c1, c2, c3])

    # 1. Par défaut dans UnlockItemDialog, learn_now_cb est décoché
    dlg = UnlockItemDialog(col=col, initial_query="300")
    assert dlg.learn_now_cb.isChecked() is False
    dlg.close()

    # 2. Par défaut dans unlock_studied_item, learn_now=False : aucune carte en Learn Now
    col.sched.unsuspend_cards([c1, c2])
    item_300 = search_edn_items(get_all_edn_items(col), "300")[0]
    res_default = unlock_studied_item(
        col, item_300, mode=MODE_COMPLET, apply_scaffolding=True, rebuild_filtered=False, unsuspend=False
    )
    assert res_default["learn_now_count"] == 0
    assert col.get_card(c1).queue == 0
    assert col.get_card(c2).queue == 0
    assert col.get_card(c3).queue == -1

    # 3. Quand learn_now=True : une seule carte par note passe en Learn Now (queue=1),
    # la carte sœur active (c2) est enfouie (queue=-2), et la carte suspendue (c3) reste suspendue (queue=-1)
    res_ln = unlock_studied_item(
        col,
        item_300,
        mode=MODE_COMPLET,
        apply_scaffolding=True,
        learn_now=True,
        rebuild_filtered=False,
        unsuspend=False,
    )
    assert res_ln["learn_now_count"] == 1
    assert res_ln["buried_siblings_count"] == 1
    assert col.get_card(c1).type == 1 and col.get_card(c1).queue == 1
    assert col.get_card(c2).queue == -2
    assert col.get_card(c3).queue == -1

    # 4. Vérification directe avec put_cards_in_learn_now_detailed sur un autre cas (c2 déjà actif, pas dans ordered_cids)
    note2 = col.new_note(cloze_nt)
    note2.fields[0] = "Traitement {{c1::amoxicilline}} et {{c2::gentamicine}}"
    note2.tags = ["EDN::item-300-Valvulopathie", "Cardiologie", "Rang_A"]
    col.add_note(note2, edn_did)
    n2_c1, n2_c2 = [c.id for c in note2.cards()]

    ln_cnt, buried_cnt = put_cards_in_learn_now_detailed(col, [n2_c1], bury_siblings=True)
    assert ln_cnt == 1
    assert buried_cnt == 1
    assert col.get_card(n2_c1).type == 1 and col.get_card(n2_c1).queue == 1
    assert col.get_card(n2_c2).queue == -2


def test_unlock_tombe_in_essentiel_and_labels():
    from Anki_EDN_Installer.unlock_item import MODE_COMPLET, MODE_LABELS, classify_edn_note

    assert MODE_LABELS[MODE_COMPLET] == "Item complet"

    res_tombe = classify_edn_note(
        flds_str="Traitement probabiliste d'une endocardite\x1fDétails",
        tags_str="EDN::item-152-Endocardite Rang_B tombé::2024",
        notetype_name="Basique-EDN",
    )
    assert res_tombe["has_tombe_tag"] is True
    assert res_tombe["is_essential_core"] is True

    res_tombe_fois = classify_edn_note(
        flds_str="Traitement probabiliste d'une endocardite\x1fDétails",
        tags_str="EDN::item-152-Endocardite Rang_B tombé::3-fois",
        notetype_name="Basique-EDN",
    )
    assert res_tombe_fois["has_tombe_tag"] is True
    assert res_tombe_fois["is_essential_core"] is True

    res_tombable = classify_edn_note(
        flds_str="Score complexe de l'item\x1fDétails",
        tags_str="EDN::item-152-Endocardite Rang_B EDN::SDD::Tombable score",
        notetype_name="Basique-EDN",
    )
    assert res_tombable["has_tombe_tag"] is False
    assert res_tombable["is_essential_core"] is False


def test_unlock_scaffold_only_without_unsuspending(qapp, temp_unlock_collection):
    from Anki_EDN_Installer.unlock_item import (
        MODE_COMPLET,
        MODE_ESSENTIEL,
        MODE_RANG_A,
        UnlockItemDialog,
        get_all_edn_items,
        search_edn_items,
        unlock_studied_item,
    )

    col, ids_map = temp_unlock_collection
    # L'utilisateur débloque manuellement 2 cartes dans Parcourir (dont 1 Rang B)
    manual_cids = [ids_map["n_rx_b"], ids_map["n_sommaire"]]
    col.sched.unsuspend_cards(manual_cids)

    endo = search_edn_items(get_all_edn_items(col), "152")[0]
    assert endo.active_count == 2
    assert endo.active_new_count == 2
    assert endo.get_mode_active_new_count(MODE_ESSENTIEL) == 1
    assert endo.get_mode_active_new_count(MODE_RANG_A) == 1
    assert endo.get_mode_active_new_count(MODE_COMPLET) == 2
    assert endo.suspended_count == 6

    # 1. En mode Essentiel (sans débloquer) : seule la carte Essentielle (n_sommaire) est traitée,
    # la carte Rang B (n_rx_b) n'est pas mise en Learn Now ni triée.
    res_ess = unlock_studied_item(
        col,
        endo,
        mode=MODE_ESSENTIEL,
        apply_scaffolding=True,
        learn_now=True,
        rebuild_filtered=False,
        unsuspend=False,
    )
    assert res_ess["success"] is True
    assert res_ess["unsuspended_count"] == 0
    assert res_ess["sorted_new_count"] == 1
    assert res_ess["learn_now_count"] == 1
    assert col.get_card(ids_map["n_sommaire"]).type == 1
    assert col.get_card(ids_map["n_sommaire"]).queue == 1
    assert col.get_card(ids_map["n_rx_b"]).type == 0
    assert col.get_card(ids_map["n_rx_b"]).queue == 0

    # Les 6 autres cartes restent suspendues
    for cid in ids_map.values():
        if cid not in manual_cids:
            assert col.get_card(cid).queue == -1

    # 2. Vérifier le comportement dans le dialogue Qt selon le mode choisi
    dlg = UnlockItemDialog(col=col, initial_query="Endocardite")
    # n_sommaire est déjà en Learn Now (type=1), seule n_rx_b reste nouvelle active
    dlg.mode_cards[MODE_ESSENTIEL].radio.setChecked(True)
    assert dlg.scaffold_only_btn.isEnabled() is False
    assert dlg.scaffold_only_btn.text() == "Trier sans débloquer"

    dlg.mode_cards[MODE_RANG_A].radio.setChecked(True)
    assert dlg.scaffold_only_btn.isEnabled() is False  # aucune Rang A nouvelle restante
    assert dlg.scaffold_only_btn.text() == "Trier sans débloquer"

    dlg.mode_cards[MODE_COMPLET].radio.setChecked(True)
    assert dlg.scaffold_only_btn.isEnabled() is True
    assert "(1)" in dlg.scaffold_only_btn.text()

    dlg.learn_now_cb.setChecked(False)
    dlg.on_scaffold_only_clicked()
    assert dlg.selected_item.active_count == 2
    assert dlg.selected_item.suspended_count == 6
    assert "aucune carte débloquée" in dlg.feedback_label.text()
    assert "Item complet, sans déblocage" in dlg.feedback_label.text()
    dlg.close()


def test_unlock_item_toggle_and_filtered_decks_multitag_note(qapp, temp_unlock_collection, monkeypatch):
    from types import SimpleNamespace
    from Anki_EDN_Installer import card_styles
    from Anki_EDN_Installer.filtered_decks_dialog import FilteredDecksDialog
    from Anki_EDN_Installer.unlock_item import (
        HOME_BUTTON_ELEMENT_ID,
        UnlockItemDialog,
        on_deck_browser_will_render_content,
    )

    col, _ = temp_unlock_collection

    # 1. Quand enableUnlockItemTool=False, le bouton d'accueil n'est pas injecté et le bouton dans Paquets Filtrés est masqué
    monkeypatch.setattr(card_styles, "load_prefs", lambda: {**card_styles.DEFAULT_PREFS, "enableUnlockItemTool": False})
    content_disabled = SimpleNamespace(stats="<div>Stats</div>")
    on_deck_browser_will_render_content(None, content_disabled)
    assert HOME_BUTTON_ELEMENT_ID not in content_disabled.stats

    fd_dlg = FilteredDecksDialog(initial_query="152")
    assert fd_dlg.unlock_item_btn.isVisibleTo(fd_dlg) is False
    assert "un seul paquet filtré" in fd_dlg.multi_tag_info_label.text()
    assert "multi-taggées" in fd_dlg.multi_tag_info_label.text()
    assert fd_dlg.search_input.text() == "152"
    fd_dlg.close()

    # 2. Quand enableUnlockItemTool=True, le bouton d'accueil est injecté et UnlockItemDialog expose le raccourci Paquets Filtrés
    monkeypatch.setattr(card_styles, "load_prefs", lambda: {**card_styles.DEFAULT_PREFS, "enableUnlockItemTool": True})
    content_enabled = SimpleNamespace(stats="<div>Stats</div>")
    on_deck_browser_will_render_content(None, content_enabled)
    assert HOME_BUTTON_ELEMENT_ID in content_enabled.stats

    u_dlg = UnlockItemDialog(col=col, initial_query="Endocardite")
    assert hasattr(u_dlg, "filtered_decks_btn")
    u_dlg.close()


def test_scaffolding_does_not_dirty_suspended_or_other_deck_cards(temp_unlock_collection):
    from Anki_EDN_Installer.unlock_item import (
        MODE_COMPLET,
        get_all_edn_items,
        search_edn_items,
        unlock_studied_item,
    )

    col, ids_map = temp_unlock_collection

    # Créer un second paquet indépendant avec 5 cartes nouvelles actives en position 0..4
    other_did = col.decks.add_normal_deck_with_name("Autre Paquet").id
    basic_nt = col.models.by_name("Basic")
    other_cids = []
    for i in range(5):
        note = col.new_note(basic_nt)
        note.fields[0] = f"Autre Q{i}"
        note.fields[1] = f"Autre A{i}"
        col.add_note(note, other_did)
        other_cids.append(note.cards()[0].id)
    col.sched.reposition_new_cards(other_cids, 0, 1, False, False)

    # Débloquer manuellement 2 cartes de l'item 152 (en laissant 6 cartes de 152 et item 145 suspendues)
    manual_cids = [ids_map["n_rx_b"], ids_map["n_sommaire"]]
    col.sched.unsuspend_cards(manual_cids)
    col.sched.reposition_new_cards(manual_cids, 10, 1, False, False)

    items = get_all_edn_items(col)
    item_145 = search_edn_items(items, "145")[0]
    cid_145 = item_145.all_cids[0]
    suspended_cids = [cid for cid in ids_map.values() if cid not in manual_cids] + [cid_145]

    # 1. learn_now=False sans collision active : aucune carte suspendue ni d'un autre paquet ne passe à usn = -1
    col.db.execute("UPDATE cards SET usn = 42")
    baseline_due = {cid: col.get_card(cid).due for cid in suspended_cids + other_cids}

    endo = search_edn_items(get_all_edn_items(col), "152")[0]
    res = unlock_studied_item(
        col,
        endo,
        mode=MODE_COMPLET,
        apply_scaffolding=True,
        learn_now=False,
        rebuild_filtered=False,
        unsuspend=False,
    )
    assert res["success"] is True
    assert col.get_card(ids_map["n_sommaire"]).due == 0
    assert col.get_card(ids_map["n_rx_b"]).due == 1
    assert set(col.db.list("SELECT id FROM cards WHERE usn = -1")) == set(manual_cids)
    for cid in suspended_cids + other_cids:
        card = col.get_card(cid)
        assert card.usn == 42
        assert card.due == baseline_due[cid]

    # 2. Collision active dans le même paquet : seule la carte active en collision est décalée après le bloc
    col.sched.unsuspend_cards([cid_145])
    col.sched.reposition_new_cards([cid_145], 0, 1, False, False)
    col.sched.reposition_new_cards(manual_cids, 10, 1, False, False)
    col.db.execute("UPDATE cards SET usn = 42")
    still_suspended = [cid for cid in ids_map.values() if cid not in manual_cids]

    res2 = unlock_studied_item(
        col,
        search_edn_items(get_all_edn_items(col), "152")[0],
        mode=MODE_COMPLET,
        apply_scaffolding=True,
        learn_now=False,
        rebuild_filtered=False,
        unsuspend=False,
    )
    assert res2["success"] is True
    assert col.get_card(ids_map["n_sommaire"]).due == 0
    assert col.get_card(ids_map["n_rx_b"]).due == 1
    assert col.get_card(cid_145).due == 2
    assert col.get_card(cid_145).usn == -1
    assert set(col.db.list("SELECT id FROM cards WHERE usn = -1")) == set(manual_cids) | {cid_145}
    for cid in still_suspended + other_cids:
        card = col.get_card(cid)
        assert card.usn == 42
        assert card.due == baseline_due[cid]


    # 3. learn_now=True : aucun appel à reposition_new_cards, même la carte active à due=0 reste intacte
    col.sched.reposition_new_cards([cid_145], 0, 1, False, False)
    col.sched.reposition_new_cards(manual_cids, 10, 1, False, False)
    col.db.execute("UPDATE cards SET usn = 42")

    res3 = unlock_studied_item(
        col,
        search_edn_items(get_all_edn_items(col), "152")[0],
        mode=MODE_COMPLET,
        apply_scaffolding=True,
        learn_now=True,
        rebuild_filtered=False,
        unsuspend=False,
    )
    assert res3["success"] is True
    assert res3["learn_now_count"] == 2
    c_som = col.get_card(ids_map["n_sommaire"])
    c_rxb = col.get_card(ids_map["n_rx_b"])
    assert c_som.type == 1 and c_som.queue == 1
    assert c_rxb.type == 1 and c_rxb.queue == 1
    assert c_som.due < c_rxb.due
    assert set(col.db.list("SELECT id FROM cards WHERE usn = -1")) == set(manual_cids)
    assert col.get_card(cid_145).usn == 42
    assert col.get_card(cid_145).due == 0
    for cid in still_suspended + other_cids:
        card = col.get_card(cid)
        assert card.usn == 42
        assert card.due == baseline_due[cid]


# ─────────────────────────────────────────────────────────────────────────────
# NOUVEAUX TESTS : DEFAUT DUE_ONLY, LIBELLES SANS 'ITEM', SCAFFOLD+LEARN NOW,
# TRI PAR CARTES ET SESSION ORDONNEE D'UNE MATIERE
# ─────────────────────────────────────────────────────────────────────────────

def test_default_card_filter_is_due_only(temp_anki_collection):
    """Vérifie que 'due_only' est le défaut recommandé dans query, settings, génération et UI."""
    assert DEFAULT_FILTERED_DECKS_SETTINGS["card_filter"] == "due_only"

    q = build_filtered_query(edn_deck="Anki EDN", item_tag="EDN::item-224-HTA", specialty="Cardiologie")
    assert "is:due" in q
    assert "is:new" not in q

    col = temp_anki_collection
    data = analyze_edn_curriculum(col=col, threshold_pct=40.0)
    res = generate_filtered_hierarchy(
        selected_specialties=["Cardiologie"],
        curriculum_data=data,
        col=col,
        selected_items={"Cardiologie": ["EDN::item-224-HTA"]},
    )
    assert res["success"] is True
    did = col.decks.id_for_name(f"{ROOT_DECK_NAME}::Cardiologie::224 - HTA")
    assert did is not None
    deck = col.decks.get(did)
    assert "is:due" in deck["terms"][0][0]
    assert "is:new" not in deck["terms"][0][0]

    ecos_res = generate_ecos_deck(col=col)
    assert ecos_res["success"] is True
    assert "is:due" in ecos_res["query"]
    assert "is:new" not in ecos_res["query"]


def test_dialog_defaults_due_only_and_new_options(qapp, temp_anki_collection, monkeypatch):
    """Vérifie l'UI du générateur : due_only par défaut en index 0, ease_desc, et cases de tri/notif."""
    from types import SimpleNamespace
    from aqt.qt import QWidget
    import Anki_EDN_Installer.filtered_decks_dialog as fdd
    import Anki_EDN_Installer.filtered_decks as fd

    fake_mw = SimpleNamespace(col=temp_anki_collection, reset=lambda: None)
    monkeypatch.setattr(fdd, "mw", fake_mw)
    monkeypatch.setattr(fd, "mw", fake_mw)

    parent_w = QWidget()
    dlg = fdd.FilteredDecksDialog(parent=parent_w)
    assert dlg.status_combo.itemData(0) == "due_only"
    assert "Recommandé" in dlg.status_combo.itemText(0)
    assert "Recommandé" not in dlg.status_combo.itemText(1)
    assert dlg.order_combo.findData("ease_desc") >= 0
    assert hasattr(dlg, "item_sort_combo")
    assert dlg.item_sort_combo.findData("number") >= 0
    assert dlg.item_sort_combo.findData("cards_desc") >= 0
    assert dlg.item_sort_combo.findData("ratio_unsuspended") >= 0
    assert dlg.item_sort_combo.findData("ratio_total") >= 0
    assert hasattr(dlg, "ordered_notify_cb")
    assert hasattr(dlg, "ordered_ignore_subdecks_cb")
    assert dlg.ordered_ignore_subdecks_cb.isChecked() is True
    assert hasattr(dlg, "sort_tree_btn")
    dlg.close()


def test_scaffold_and_learn_now_action_panel_and_sync(temp_anki_collection):
    """Vérifie le bouton 'Scaffolder + Learn Now' et son exécution complète sur un paquet filtré."""
    from Anki_EDN_Installer.filtered_deck_actions import (
        get_new_active_cids,
        execute_scaffold_and_learn_now_sync,
        render_action_panel,
    )

    col = temp_anki_collection
    m = col.models.by_name("Basic")
    edn_did = col.decks.id_for_name("Anki EDN")

    # Ajouter 2 nouvelles cartes sur item 911 (1 Sommaire, 1 Traitement)
    n_ttt = col.new_note(m)
    n_ttt.fields[0] = "TTT 911"
    n_ttt.fields[1] = "R"
    n_ttt.tags = ["EDN::item-911-Urgence", "Cardiologie", "Traitement", "Rang_A"]
    col.add_note(n_ttt, edn_did)

    n_som = col.new_note(m)
    n_som.fields[0] = "Sommaire 911"
    n_som.fields[1] = "R"
    n_som.tags = ["EDN::item-911-Urgence", "Cardiologie", "Syndrome", "Rang_A"]
    col.add_note(n_som, edn_did)

    fdid = col.decks.new_filtered(f"{ROOT_DECK_NAME}::Cardiologie::911 - Urgence")
    d = col.decks.get(fdid)
    d["terms"] = [['deck:"Anki EDN" "tag:EDN::item-911-Urgence*" tag:Cardiologie* is:due', 9999, 6]]
    d["resched"] = True
    col.decks.save(d)

    html_panel = render_action_panel(count_a=0, count_all=0, count_new=2)
    assert "Tri intelligent + Learn Now" in html_panel
    assert "edn_action:scaffold_learn_now" in html_panel

    new_cids = get_new_active_cids(col, 'deck:"Anki EDN" "tag:EDN::item-911-Urgence*" tag:Cardiologie*', fdid)
    assert len(new_cids) == 2

    res = execute_scaffold_and_learn_now_sync(col, fdid, new_cids)
    assert res["sorted_count"] == 2
    assert res["learn_now_count"] == 2
    assert res["rebuilt_count"] == 2

    c_som = n_som.cards()[0]
    c_ttt = n_ttt.cards()[0]
    assert c_som.type == 1 and c_som.queue == 1
    assert c_ttt.type == 1 and c_ttt.queue == 1
    assert c_som.did == fdid and c_ttt.did == fdid


def test_deck_browser_sort_items_by_cards():
    """Vérifie le tri des enfants sous EDN - Paquets Filtrés du plus rempli en haut au plus vide en bas."""
    from types import SimpleNamespace
    from Anki_EDN_Installer.filtered_deck_actions import get_sorted_deck_node_children

    c_empty = SimpleNamespace(name="100 - Vide", new_count=0, learn_count=0, review_count=0, children=[], level=3)
    c_small = SimpleNamespace(name="200 - Petit", new_count=0, learn_count=1, review_count=2, children=[], level=3)
    c_big = SimpleNamespace(name="300 - Grand", new_count=0, learn_count=0, review_count=15, children=[], level=3)

    subject_node = SimpleNamespace(name="Cardiologie", level=2, children=[c_empty, c_small, c_big])

    sorted_desc = get_sorted_deck_node_children(subject_node, is_under_edn_root=True, sort_by_cards=True)
    assert [n.name for n in sorted_desc] == ["300 - Grand", "200 - Petit", "100 - Vide"]

    unchanged = get_sorted_deck_node_children(subject_node, is_under_edn_root=True, sort_by_cards=False)
    assert [n.name for n in unchanged] == ["100 - Vide", "200 - Petit", "300 - Grand"]


def test_resolve_filtered_order_ease_desc(temp_anki_collection):
    """Vérifie resolve_filtered_order('ease_desc') avec et sans FSRS."""
    from Anki_EDN_Installer.filtered_decks import resolve_filtered_order

    col = temp_anki_collection
    col.set_config("fsrs", False)
    assert resolve_filtered_order("ease_desc", col=col) == 3

    col.set_config("fsrs", True)
    assert resolve_filtered_order("ease_desc", col=col) == 9


def test_ordered_subject_session_flow_and_notification(qapp, temp_anki_collection, monkeypatch):
    """
    Vérifie la révision ordonnée d'une matière :
    - préparation facilité décroissante
    - enchaînement automatique d'un item à l'autre sans retour au menu
    - affichage de la notification non native si activée
    - arrêt propre si l'utilisateur quitte manuellement
    """
    import json
    from Anki_EDN_Installer.filtered_decks import (
        get_subject_ordered_leaf_decks,
        prepare_ordered_subject_decks,
    )
    from Anki_EDN_Installer.ordered_subject_session import OrderedSubjectSessionManager
    from aqt import mw as _mw

    col = temp_anki_collection
    col.set_config("fsrs", True)
    edn_did = col.decks.id_for_name("Anki EDN")
    m = col.models.by_name("Basic")

    # Rendre les cartes dues sur item 203 (4 cartes Cardio) et item 224 (5 cartes Cardio)
    for idx, cid in enumerate(col.find_cards('deck:"Anki EDN" tag:Cardiologie*')):
        c = col.get_card(cid)
        c.type = 2
        c.queue = 2
        c.due = col.sched.today
        c.ivl = 10 + idx
        c.data = json.dumps({"d": float(idx + 1), "s": float(10 + idx * 5)})
        col.update_card(c)

    col.decks.add_normal_deck_with_name(ROOT_DECK_NAME)
    sp_name = f"{ROOT_DECK_NAME}::Cardiologie"
    sp_did = col.decks.add_normal_deck_with_name(sp_name).id

    for tag, lbl in [("EDN::item-203-Dyspnee", "203 - Dyspnee"), ("EDN::item-224-HTA", "224 - HTA")]:
        fdid = col.decks.new_filtered(f"{sp_name}::{lbl}")
        d = col.decks.get(fdid)
        d["terms"] = [[f'deck:"Anki EDN" "tag:{tag}*" tag:Cardiologie* is:due', 9999, 6]]
        d["resched"] = True
        col.decks.save(d)
        col.sched.rebuild_filtered_deck(fdid)

    leaves_num = get_subject_ordered_leaf_decks(col, sp_name, sort_by_cards=False)
    assert [l["short_label"] for l in leaves_num] == ["203 - Dyspnee", "224 - HTA"]

    leaves_cards = get_subject_ordered_leaf_decks(col, sp_name, sort_by_cards=True)
    assert [l["short_label"] for l in leaves_cards] == ["224 - HTA", "203 - Dyspnee"]

    prepare_ordered_subject_decks(col, [l["did"] for l in leaves_num])
    for l in leaves_num:
        assert col.decks.get(l["did"])["terms"][0][2] == 9

    # Simuler la session ordonnée
    from types import SimpleNamespace
    import Anki_EDN_Installer.ordered_subject_session as oss

    states = []
    banners = []
    fake_mw = SimpleNamespace(col=col, moveToState=lambda st: states.append(st))
    monkeypatch.setattr(oss, "mw", fake_mw)

    mgr = OrderedSubjectSessionManager()
    monkeypatch.setattr(mgr, "_show_banner", lambda pmw, t, s: banners.append((t, s)))

    started = mgr.start_session(fake_mw, sp_did, notify_on_change=True)
    assert started is True
    assert mgr.active is True
    assert states == ["review"]
    assert len(banners) == 1
    assert "1 / 2" in banners[0][1]

    # Finir toutes les cartes du 1er item dans Anki
    first_did = mgr.leaf_decks[0]["did"]
    col.decks.select(first_did)
    while True:
        card = col.sched.getCard()
        if not card:
            break
        col.sched.answerCard(card, 3)

    # Déclencher la transition review -> overview (item 1 terminé)
    mgr.on_state_did_change("overview", "review")
    assert mgr.active is True
    assert mgr.current_index == 1
    assert col.decks.selected() == mgr.leaf_decks[1]["did"]
    assert len(banners) == 2
    assert "2 / 2" in banners[1][1]

    # Si l'utilisateur quitte manuellement alors qu'il reste des cartes dans l'item 2
    mgr.on_state_did_change("overview", "review")
    assert mgr.active is False
    assert mgr.paused is True


def test_deck_browser_sort_root_subjects_by_cards():
    """Vérifie que le tri par cartes décroissant trie aussi les matières sous la racine EDN (level=1)."""
    from types import SimpleNamespace
    from Anki_EDN_Installer.filtered_deck_actions import get_sorted_deck_node_children

    s_pneumo = SimpleNamespace(name="Pneumologie", new_count=0, learn_count=0, review_count=12, children=[], level=2)
    s_cardio = SimpleNamespace(name="Cardiologie", new_count=0, learn_count=0, review_count=5, children=[], level=2)
    root_node = SimpleNamespace(name=ROOT_DECK_NAME, level=1, children=[s_cardio, s_pneumo])

    sorted_desc = get_sorted_deck_node_children(root_node, is_under_edn_root=True, sort_by_cards=True)
    assert [n.name for n in sorted_desc] == ["Pneumologie", "Cardiologie"]


def test_ordered_root_session_and_pause_resume(qapp, temp_anki_collection, monkeypatch):
    """
    Vérifie :
    - le démarrage de la révision ordonnée depuis 'EDN - Paquets Filtrés' (matières > items)
    - la mise en pause sur appui S (review -> overview non terminé)
    - l'affichage du bouton de reprise dans render_action_panel
    - la reprise fluide via resume_session (y compris si le paquet courant a été terminé entre-temps)
    """
    import json
    from types import SimpleNamespace
    import Anki_EDN_Installer.ordered_subject_session as oss
    from Anki_EDN_Installer.filtered_decks import get_root_ordered_leaf_decks
    from Anki_EDN_Installer.filtered_deck_actions import (
        is_edn_root_filtered_deck,
        render_action_panel,
        render_root_action_panel,
    )

    col = temp_anki_collection
    col.set_config("fsrs", True)

    # Rendre dues les cartes Pneumo (6 cartes item 203) et Cardio (4 cartes item 203 + 5 cartes item 224 = 9 cartes)
    for idx, cid in enumerate(col.find_cards('deck:"Anki EDN"')):
        c = col.get_card(cid)
        c.type = 2
        c.queue = 2
        c.due = col.sched.today
        c.ivl = 10 + idx
        c.data = json.dumps({"d": float((idx % 5) + 1), "s": float(10 + idx * 3)})
        col.update_card(c)

    root_did = col.decks.add_normal_deck_with_name(ROOT_DECK_NAME).id
    assert is_edn_root_filtered_deck(col.decks.get(root_did)) is True

    for sp, items in [
        ("Cardiologie", [("EDN::item-203-Dyspnee", "203 - Dyspnee"), ("EDN::item-224-HTA", "224 - HTA")]),
        ("Pneumologie", [("EDN::item-203-Dyspnee", "203 - Dyspnee")]),
    ]:
        sp_name = f"{ROOT_DECK_NAME}::{sp}"
        col.decks.add_normal_deck_with_name(sp_name)
        for tag, lbl in items:
            fdid = col.decks.new_filtered(f"{sp_name}::{lbl}")
            d = col.decks.get(fdid)
            d["terms"] = [[f'deck:"Anki EDN" "tag:{tag}*" tag:{sp}* is:due', 9999, 6]]
            d["resched"] = True
            col.decks.save(d)
            col.sched.rebuild_filtered_deck(fdid)

    # Mode par défaut (ignore_subdecks=True) : enchaînement direct item par item sans regrouper par sous-deck
    leaves_flat_cards = get_root_ordered_leaf_decks(col, ROOT_DECK_NAME, sort_by_cards=True)
    assert [(l["subject_short"], l["short_label"], l["count"]) for l in leaves_flat_cards] == [
        ("Pneumologie", "203 - Dyspnee", 6),
        ("Cardiologie", "224 - HTA", 5),
        ("Cardiologie", "203 - Dyspnee", 4),
    ]

    leaves_flat_num = get_root_ordered_leaf_decks(col, ROOT_DECK_NAME, sort_by_cards=False)
    assert [(l["subject_short"], l["short_label"]) for l in leaves_flat_num] == [
        ("Cardiologie", "203 - Dyspnee"),
        ("Pneumologie", "203 - Dyspnee"),
        ("Cardiologie", "224 - HTA"),
    ]

    # Mode regroupé par sous-deck (ignore_subdecks=False) : Cardiologie (9 cartes) > Pneumologie (6 cartes)
    leaves_cards = get_root_ordered_leaf_decks(col, ROOT_DECK_NAME, sort_by_cards=True, ignore_subdecks=False)
    assert [(l["subject_short"], l["short_label"], l["count"]) for l in leaves_cards] == [
        ("Cardiologie", "224 - HTA", 5),
        ("Cardiologie", "203 - Dyspnee", 4),
        ("Pneumologie", "203 - Dyspnee", 6),
    ]

    leaves_num = get_root_ordered_leaf_decks(col, ROOT_DECK_NAME, sort_by_cards=False, ignore_subdecks=False)
    assert [(l["subject_short"], l["short_label"]) for l in leaves_num] == [
        ("Cardiologie", "203 - Dyspnee"),
        ("Cardiologie", "224 - HTA"),
        ("Pneumologie", "203 - Dyspnee"),
    ]

    root_html = render_root_action_panel(2, 3, 15, True, True, ignore_subdecks=True)
    assert "edn_action:start_ordered_root" in root_html
    assert "edn_action:toggle_ordered_ignore_subdecks" in root_html

    states = []
    banners = []
    fake_mw = SimpleNamespace(col=col, moveToState=lambda st: states.append(st))
    monkeypatch.setattr(oss, "mw", fake_mw)

    mgr = oss.OrderedSubjectSessionManager()
    monkeypatch.setattr(mgr, "_show_banner", lambda pmw, t, s: banners.append((t, s)))

    # Activer le tri par cartes via config (ignore_subdecks=True par défaut)
    from Anki_EDN_Installer.filtered_decks import load_filtered_decks_settings, save_filtered_decks_settings
    orig_cfg = load_filtered_decks_settings()
    try:
        cfg = dict(orig_cfg)
        cfg["sort_items_by_cards"] = True
        cfg["ordered_ignore_subdecks"] = True
        save_filtered_decks_settings(cfg)

        assert mgr.start_session(fake_mw, root_did, notify_on_change=True) is True
        assert mgr.active is True
        assert mgr.is_root_session is True
        assert mgr.leaf_decks[0]["subject_short"] == "Pneumologie"
        assert mgr.leaf_decks[0]["short_label"] == "203 - Dyspnee"
        assert states == ["review"]

        # Appui sur S (review -> overview alors qu'il reste des cartes)
        col.decks.select(mgr.leaf_decks[0]["did"])
        mgr.on_state_did_change("overview", "review")
        assert mgr.active is False
        assert mgr.paused is True

        resume_info = mgr.get_resume_info(mgr.leaf_decks[0]["did"])
        assert resume_info is not None
        assert resume_info["index"] == 1
        assert resume_info["total"] == 3

        panel_html = render_action_panel(0, 0, 0, resume_info=resume_info)
        assert "edn_action:resume_ordered_session" in panel_html
        assert "Reprendre l'enchaînement" in panel_html

        # Reprise directe sur le même item
        assert mgr.resume_session(fake_mw) is True
        assert mgr.active is True
        assert mgr.paused is False
        assert mgr.current_index == 0
        assert states[-1] == "review"

        # Nouvelle pause, puis on vide l'item 1 pendant la pause -> la reprise doit avancer à l'item 2
        mgr.on_state_did_change("overview", "review")
        assert mgr.paused is True
        while True:
            c = col.sched.getCard()
            if not c:
                break
            col.sched.answerCard(c, 3)

        assert mgr.resume_session(fake_mw) is True
        assert mgr.active is True
        assert mgr.current_index == 1
        assert col.decks.selected() == mgr.leaf_decks[1]["did"]

        # Retour au deckBrowser réinitialise tout
        mgr.on_state_did_change("deckBrowser", "review")
        assert mgr.active is False
        assert mgr.paused is False
    finally:
        save_filtered_decks_settings(orig_cfg)


def test_sort_specialties_by_priority():
    from Anki_EDN_Installer.filtered_decks import sort_specialties_by_priority

    specs = ["Pneumologie", "Cardiologie", "ECOS", "Neurologie"]

    # 1. Ordre par défaut : ECOS en premier, puis ordre alphabétique
    assert sort_specialties_by_priority(specs, None) == ["ECOS", "Cardiologie", "Neurologie", "Pneumologie"]
    assert sort_specialties_by_priority(specs, []) == ["ECOS", "Cardiologie", "Neurologie", "Pneumologie"]

    # 2. Ordre personnalisé plaçant Pneumologie et Cardiologie avant ECOS
    assert sort_specialties_by_priority(specs, ["Pneumologie", "Cardiologie"]) == [
        "Pneumologie", "Cardiologie", "ECOS", "Neurologie"
    ]

    # 3. Nouvelles disciplines non listées dans priority_order et déduplication
    assert sort_specialties_by_priority(
        ["Urgences", "Cardiologie", "Cardiologie", "ECOS"],
        ["Urgences", "Inconnue"]
    ) == ["Urgences", "ECOS", "Cardiologie"]


def test_priority_order_governs_multitag_card_attribution_on_generate_and_rebuild(temp_anki_collection):
    col = temp_anki_collection
    orig_cfg = load_filtered_decks_settings()
    try:
        # Ajouter des notes multi-taggées Cardiologie + Pneumologie sur l'item 203
        model = col.models.by_name("Basic")
        edn_did = col.decks.id_for_name("Anki EDN")
        multi_cids = []
        for idx in range(3):
            n = col.new_note(model)
            n.fields[0] = f"Q multi {idx}"
            n.fields[1] = f"R multi {idx}"
            n.tags = ["EDN::item-203-Dyspnee", "Cardiologie", "Pneumologie"]
            col.add_note(n, edn_did)
            multi_cids.extend(c.id for c in n.cards())

        curriculum = analyze_edn_curriculum(col=col, threshold_pct=40.0)
        assert "Cardiologie" in curriculum["specialties"]
        assert "Pneumologie" in curriculum["specialties"]

        opts_base = {
            "root_name": ROOT_DECK_NAME,
            "scope": "volet_matiere",
            "card_filter": "all",
            "order": "inherit",
            "resched": True,
            "rebuild": True,
        }

        # 1. Génération avec Cardiologie prioritaire sur Pneumologie
        res1 = generate_filtered_hierarchy(
            selected_specialties=["Cardiologie", "Pneumologie"],
            curriculum_data=curriculum,
            options={**opts_base, "specialty_priority_order": ["Cardiologie", "Pneumologie"]},
            col=col,
            selected_items={"Cardiologie": ["EDN::item-203-Dyspnee"], "Pneumologie": ["EDN::item-203-Dyspnee"]},
        )
        assert res1["success"] is True

        cardio_did = col.decks.id_for_name(f"{ROOT_DECK_NAME}::Cardiologie::203 - Dyspnee")
        pneumo_did = col.decks.id_for_name(f"{ROOT_DECK_NAME}::Pneumologie::203 - Dyspnee")
        assert cardio_did is not None and pneumo_did is not None
        assert all(col.get_card(cid).did == cardio_did for cid in multi_cids)

        # 2. Re-génération directe (sans vidage manuel) avec Pneumologie prioritaire
        res2 = generate_filtered_hierarchy(
            selected_specialties=["Pneumologie", "Cardiologie"],
            curriculum_data=curriculum,
            options={**opts_base, "specialty_priority_order": ["Pneumologie", "Cardiologie"]},
            col=col,
            selected_items={"Pneumologie": ["EDN::item-203-Dyspnee"], "Cardiologie": ["EDN::item-203-Dyspnee"]},
        )
        assert res2["success"] is True
        assert all(col.get_card(cid).did == pneumo_did for cid in multi_cids)

        # 3. Sauvegarde de specialty_priority_order=["Cardiologie", "Pneumologie"] puis rebuild_all_edn_filtered_decks
        cfg = dict(orig_cfg)
        cfg["specialty_priority_order"] = ["Cardiologie", "Pneumologie"]
        save_filtered_decks_settings(cfg)

        reb = rebuild_all_edn_filtered_decks(ROOT_DECK_NAME, col=col)
        assert reb["count"] == 2
        assert all(col.get_card(cid).did == cardio_did for cid in multi_cids)
    finally:
        delete_all_edn_filtered_decks(ROOT_DECK_NAME, col=col)
        save_filtered_decks_settings(orig_cfg)


def test_dialog_selection_only_priority_reordering_and_persistence(qapp, monkeypatch):
    from unittest.mock import patch
    from aqt.qt import Qt
    from Anki_EDN_Installer.filtered_decks_dialog import FilteredDecksDialog

    fake_curriculum = {
        "specialties": {
            "ECOS": {
                "item_count": 2,
                "total_cards": 10,
                "items": [
                    {"tag": "EDN::SDD*", "label": "Deck ECOS (Toutes les SDD)", "item_num": 0, "total_cards": 10, "spec_cards": 10, "pct": 100.0, "is_ecos_global": True},
                ],
            },
            "Cardiologie": {
                "item_count": 1,
                "total_cards": 20,
                "items": [
                    {"tag": "EDN::item-224-HTA", "label": "224 - HTA", "item_num": 224, "total_cards": 20, "spec_cards": 20, "pct": 80.0},
                ],
            },
            "Pneumologie": {
                "item_count": 1,
                "total_cards": 15,
                "items": [
                    {"tag": "EDN::item-203-Dyspnee", "label": "203 - Dyspnée", "item_num": 203, "total_cards": 15, "spec_cards": 15, "pct": 60.0},
                ],
            },
        },
        "total_items": 3,
        "total_notes": 45,
    }

    stored_settings = {
        "threshold": 40,
        "scope": "volet_matiere",
        "card_filter": "due_only",
        "rank_filter": "all",
        "order": "inherit",
        "resched": True,
        "filter_only_selected": False,
        "selected_specs": [],
        "selected_items": {},
        "fully_checked_specs": [],
        "specialty_priority_order": [],
    }

    def fake_load():
        return dict(stored_settings)

    def fake_save(s):
        stored_settings.clear()
        stored_settings.update(s)
        return True

    with patch("Anki_EDN_Installer.filtered_decks_dialog.analyze_edn_curriculum", return_value=fake_curriculum), \
         patch("Anki_EDN_Installer.filtered_decks_dialog.load_filtered_decks_settings", side_effect=fake_load), \
         patch("Anki_EDN_Installer.filtered_decks_dialog.save_filtered_decks_settings", side_effect=fake_save):

        dlg = FilteredDecksDialog()
        # Barre de priorité masquée par défaut
        assert dlg.priority_bar_widget.isHidden() is True

        # Cocher Pneumologie et Cardiologie
        pneumo = dlg.specialty_items["Pneumologie"]
        cardio = dlg.specialty_items["Cardiologie"]
        pneumo.setCheckState(0, Qt.CheckState.Checked)
        dlg.on_item_changed(pneumo, 0)
        cardio.setCheckState(0, Qt.CheckState.Checked)
        dlg.on_item_changed(cardio, 0)

        # Activer "Sélection uniquement"
        dlg.filter_only_selected_cb.setChecked(True)
        assert dlg.priority_bar_widget.isHidden() is False

        # Préfixes de rang 1. et 2. sur les matières visibles (Cardiologie avant Pneumologie par défaut)
        visible_top = [
            dlg.tree_widget.topLevelItem(i)
            for i in range(dlg.tree_widget.topLevelItemCount())
            if not dlg.tree_widget.topLevelItem(i).isHidden()
        ]
        assert [it.text(0) for it in visible_top] == ["1. Cardiologie", "2. Pneumologie"]

        # Sélectionner l'item enfant de Pneumologie et cliquer sur Monter
        pneumo_child = pneumo.child(0)
        dlg.tree_widget.setCurrentItem(pneumo_child)
        assert dlg.move_up_btn.isEnabled() is True
        dlg.move_up_btn.click()

        visible_top = [
            dlg.tree_widget.topLevelItem(i)
            for i in range(dlg.tree_widget.topLevelItemCount())
            if not dlg.tree_widget.topLevelItem(i).isHidden()
        ]
        assert [it.text(0) for it in visible_top] == ["1. Pneumologie", "2. Cardiologie"]
        assert dlg.get_selected_data()[0] == ["Pneumologie", "Cardiologie"]
        assert dlg.collect_current_settings()["specialty_priority_order"][:2] == ["Pneumologie", "Cardiologie"]

        # Le bouton Tri : Cartes ne doit pas perturber l'ordre des matières en mode Sélection uniquement
        dlg.sort_tree_btn.click()
        assert dlg.get_selected_data()[0] == ["Pneumologie", "Cardiologie"]

        # Désactiver "Sélection uniquement" -> préfixes retirés mais ordre de priorité conservé
        dlg.filter_only_selected_cb.setChecked(False)
        assert dlg.priority_bar_widget.isHidden() is True
        assert cardio.text(0) == "Cardiologie"
        assert pneumo.text(0) == "Pneumologie"
        assert dlg.get_selected_data()[0] == ["Pneumologie", "Cardiologie"]

        # Sauvegarder et rouvrir dans une nouvelle instance -> ordre restauré
        dlg.save_current_settings()
        dlg.close()

        dlg2 = FilteredDecksDialog()
        assert dlg2.specialty_priority_order[:2] == ["Pneumologie", "Cardiologie"]
        assert dlg2.get_selected_data()[0] == ["Pneumologie", "Cardiologie"]

        # Réinitialiser l'ordre via "Ordre par défaut"
        dlg2.filter_only_selected_cb.setChecked(True)
        dlg2.reset_priority_btn.click()
        assert dlg2.specialty_priority_order == []
        assert dlg2.get_selected_data()[0] == ["Cardiologie", "Pneumologie"]
        dlg2.close()


def test_gear_options_menu_filtered_decks(temp_anki_collection, monkeypatch):
    from types import SimpleNamespace
    import Anki_EDN_Installer.filtered_deck_actions as fda

    col = temp_anki_collection

    class _FakeSignal:
        def __init__(self):
            self._callbacks = []

        def connect(self, cb):
            self._callbacks.append(cb)

        def emit(self):
            for cb in list(self._callbacks):
                cb()

    class _FakeAction:
        def __init__(self, text):
            self.text = text
            self.enabled = True
            self.triggered = _FakeSignal()

        def setEnabled(self, val):
            self.enabled = bool(val)

    class _FakeMenu:
        def __init__(self, title=""):
            self.title = title
            self.submenus = {}
            self.actions = []

        def addMenu(self, title):
            sub = _FakeMenu(title)
            self.submenus[title] = sub
            return sub

        def addAction(self, label):
            act = _FakeAction(label)
            self.actions.append(act)
            return act

        def addSeparator(self):
            self.actions.append("---SEP---")

    resets = []
    tooltips = []
    fake_mw = SimpleNamespace(col=col, reset=lambda: resets.append(True))
    monkeypatch.setattr(fda, "mw", fake_mw)
    monkeypatch.setattr(fda, "tooltip", lambda msg, **kw: tooltips.append(msg))

    edn_did = col.decks.id_for_name("Anki EDN")

    # 1. Avant création des paquets filtrés : seul le générateur est proposé sur Anki EDN
    menu_before = _FakeMenu()
    fda.on_deck_browser_will_show_options_menu(menu_before, edn_did)
    assert "Anki EDN" in menu_before.submenus
    labels_before = [a.text for a in menu_before.submenus["Anki EDN"].actions if a != "---SEP---"]
    assert labels_before == ["Générateur de paquets filtrés..."]

    # 2. Générer la hiérarchie (Cardiologie + Pneumologie)
    curriculum = analyze_edn_curriculum(col=col, threshold_pct=40.0)
    generate_filtered_hierarchy(
        selected_specialties=["Cardiologie", "Pneumologie"],
        curriculum_data=curriculum,
        options={
            "root_name": ROOT_DECK_NAME,
            "scope": "volet_matiere",
            "card_filter": "all",
            "order": "inherit",
            "resched": True,
            "rebuild": True,
        },
        col=col,
    )

    root_did = col.decks.id_for_name(ROOT_DECK_NAME)
    cardio_did = col.decks.id_for_name(f"{ROOT_DECK_NAME}::Cardiologie")
    pneumo_did = col.decks.id_for_name(f"{ROOT_DECK_NAME}::Pneumologie")
    cardio_leaves = fda.get_subject_filtered_deck_ids(col, f"{ROOT_DECK_NAME}::Cardiologie")
    pneumo_leaves = fda.get_subject_filtered_deck_ids(col, f"{ROOT_DECK_NAME}::Pneumologie")
    assert cardio_leaves and pneumo_leaves

    # 3. Racine : toutes les actions racine + vidage/régénération effectifs
    menu_root = _FakeMenu()
    fda.on_deck_browser_will_show_options_menu(menu_root, root_did)
    root_acts = {a.text: a for a in menu_root.submenus["Anki EDN"].actions if a != "---SEP---"}
    assert set(root_acts.keys()) == {
        "Générateur de paquets filtrés...",
        "Régénérer tous les paquets filtrés",
        "Vider tous les paquets filtrés",
        "Révision ordonnée (toutes matières)",
        "Supprimer l'arborescence filtrée...",
    }

    root_acts["Vider tous les paquets filtrés"].triggered.emit()
    assert sum(col.decks.card_count([d], include_subdecks=False) for d in cardio_leaves + pneumo_leaves) == 0
    root_acts["Régénérer tous les paquets filtrés"].triggered.emit()
    assert sum(col.decks.card_count([d], include_subdecks=False) for d in cardio_leaves + pneumo_leaves) > 0

    # 4. Matière : actions ciblées sur la matière uniquement
    menu_cardio = _FakeMenu()
    fda.on_deck_browser_will_show_options_menu(menu_cardio, cardio_did)
    cardio_acts = {a.text: a for a in menu_cardio.submenus["Anki EDN"].actions if a != "---SEP---"}
    assert set(cardio_acts.keys()) == {
        "Régénérer les paquets de cette matière",
        "Vider les paquets de cette matière",
        "Révision ordonnée (cette matière)",
        "Générateur de paquets filtrés...",
    }
    cardio_acts["Vider les paquets de cette matière"].triggered.emit()
    assert sum(col.decks.card_count([d], include_subdecks=False) for d in cardio_leaves) == 0
    assert sum(col.decks.card_count([d], include_subdecks=False) for d in pneumo_leaves) > 0

    # 5. Feuille : actions rapides item
    menu_leaf = _FakeMenu()
    fda.on_deck_browser_will_show_options_menu(menu_leaf, cardio_leaves[0])
    leaf_labels = [a.text for a in menu_leaf.submenus["Anki EDN"].actions if a != "---SEP---"]
    assert any(lbl == "Voir dans l'explorateur" for lbl in leaf_labels)
    assert any(lbl.startswith("Dé-suspendre rangs A (") for lbl in leaf_labels)
    assert any(lbl.startswith("Dé-suspendre tout (") for lbl in leaf_labels)
    assert any(lbl.startswith("Tri intelligent + Learn Now (") for lbl in leaf_labels)
    assert "Générateur de paquets filtrés..." in leaf_labels

    # 6. Paquet standard quand la hiérarchie existe : propose aussi Régénérer / Vider
    menu_after = _FakeMenu()
    fda.on_deck_browser_will_show_options_menu(menu_after, edn_did)
    labels_after = [a.text for a in menu_after.submenus["Anki EDN"].actions if a != "---SEP---"]
    assert labels_after == [
        "Générateur de paquets filtrés...",
        "Régénérer les paquets filtrés",
        "Vider les paquets filtrés",
    ]
    assert len(resets) >= 3


def _add_due_note(col, edn_did, front, back, tags):
    """Ajoute une note Basic et marque sa carte comme due."""
    notetype = col.models.by_name("Basic")
    n = col.new_note(notetype)
    n.fields[0] = front
    n.fields[1] = back
    n.tags = list(tags)
    col.add_note(n, edn_did)
    for c in n.cards():
        c.type = 2
        c.queue = 2
        c.due = col.sched.today
        c.ivl = 10
        col.update_card(c)


def test_ordered_session_undo_guard_prevents_skip(temp_anki_collection, monkeypatch):
    """Vérifie que Ctrl+Z (state_did_undo / _undo_in_progress) ne saute jamais à l'item suivant."""
    from types import SimpleNamespace
    from Anki_EDN_Installer import ordered_subject_session as oss

    col = temp_anki_collection
    edn_did = col.decks.id("Anki EDN")
    initial_edn_count = col.db.scalar("SELECT COUNT(*) FROM cards WHERE did = ?", edn_did)
    for idx, cid in enumerate(col.find_cards('deck:"Anki EDN"')):
        c = col.get_card(cid)
        c.type = 2
        c.queue = 2
        c.due = col.sched.today
        c.ivl = 10 + idx
        col.update_card(c)

    root_did = col.decks.add_normal_deck_with_name(ROOT_DECK_NAME).id
    sp_name = f"{ROOT_DECK_NAME}::Cardiologie"
    col.decks.add_normal_deck_with_name(sp_name)
    for tag, lbl in [("EDN::item-203-Dyspnee", "203 - Dyspnee"), ("EDN::item-224-HTA", "224 - HTA")]:
        fdid = col.decks.new_filtered(f"{sp_name}::{lbl}")
        d = col.decks.get(fdid)
        d["terms"] = [[f'deck:"Anki EDN" "tag:{tag}*" is:due', 9999, 6]]
        d["resched"] = True
        col.decks.save(d)
        col.sched.rebuild_filtered_deck(fdid)

    states = []
    fake_mw = SimpleNamespace(col=col, state="review", moveToState=lambda st: states.append(st), reset=lambda: None)
    monkeypatch.setattr(oss, "mw", fake_mw)

    mgr = oss.OrderedSubjectSessionManager()
    monkeypatch.setattr(mgr, "_show_banner", lambda *a, **k: None)

    assert mgr.start_session(fake_mw, root_did, notify_on_change=False) is True
    first_did = mgr.leaf_decks[0]["did"]

    # Simuler un paquet vidé + Ctrl+Z actif (state_did_undo vient d'être déclenché)
    monkeypatch.setattr(col.sched, "_is_finished", lambda: True)
    mgr.on_state_did_undo()
    col.decks.select(first_did)
    mgr.on_state_did_change("overview", "review")

    assert mgr.active is False
    assert mgr.paused is True
    assert mgr.current_index == 0
    assert mgr.paused_did == first_did

    # Même cas avec _undo_in_progress=True (avant même que state_did_undo ne soit émis)
    mgr.active = True
    mgr.paused = False
    mgr._last_undo_monotonic = 0.0
    mgr._undo_in_progress = True
    mgr.on_state_did_change("overview", "review")
    mgr._undo_in_progress = False
    assert mgr.paused is True
    assert mgr.current_index == 0


def test_ordered_item_quantification_and_generalites_first(temp_anki_collection):
    """
    Vérifie que les items sont quantifiés sans fragmentation par sous-item,
    que 'Généralités' est toujours trié en premier au sein de l'item (révision ordonnée + DeckBrowser),
    et que le compteur d'items actifs compte les items parents distincts.
    """
    from types import SimpleNamespace

    col = temp_anki_collection
    edn_did = col.decks.id("Anki EDN")
    initial_edn_count = col.db.scalar("SELECT COUNT(*) FROM cards WHERE did = ?", edn_did)

    # Item 100 : Généralités (1 carte) + Diagnostic (4 cartes) + Traitement (2 cartes) => Total item = 7 cartes
    _add_due_note(col, edn_did, "G1", "B", ["Cardiologie", "EDN::item-100-Test"])
    for i in range(4):
        _add_due_note(col, edn_did, f"D{i}", "B", ["Cardiologie", "EDN::item-100-Test::Diagnostic"])
    for i in range(2):
        _add_due_note(col, edn_did, f"T{i}", "B", ["Cardiologie", "EDN::item-100-Test::Traitement"])

    # Item 200 : sans sous-item => Total item = 5 cartes
    for i in range(5):
        _add_due_note(col, edn_did, f"I2_{i}", "B", ["Cardiologie", "EDN::item-200-Autre"])

    col.decks.add_normal_deck_with_name(ROOT_DECK_NAME)
    sp_name = f"{ROOT_DECK_NAME}::Cardiologie"
    col.decks.add_normal_deck_with_name(sp_name)

    specs = [
        (f"{sp_name}::100 - Test::Généralités", 'deck:"Anki EDN" "tag:EDN::item-100-Test*" -"tag:EDN::item-100-Test::*" is:due'),
        (f"{sp_name}::100 - Test::Diagnostic", 'deck:"Anki EDN" "tag:EDN::item-100-Test::Diagnostic*" is:due'),
        (f"{sp_name}::100 - Test::Traitement", 'deck:"Anki EDN" "tag:EDN::item-100-Test::Traitement*" is:due'),
        (f"{sp_name}::200 - Autre", 'deck:"Anki EDN" "tag:EDN::item-200-Autre*" is:due'),
    ]
    for full_name, q in specs:
        fdid = col.decks.new_filtered(full_name)
        d = col.decks.get(fdid)
        d["terms"] = [[q, 9999, 6]]
        d["resched"] = True
        col.decks.save(d)
        col.sched.rebuild_filtered_deck(fdid)

    from Anki_EDN_Installer.filtered_decks import get_subject_ordered_leaf_decks, get_root_ordered_leaf_decks
    from Anki_EDN_Installer.filtered_deck_actions import get_sorted_deck_node_children

    subj_cards = get_subject_ordered_leaf_decks(col, sp_name, sort_by_cards=True)
    # Item 100 (7 cartes total) avant Item 200 (5 cartes), et au sein d'Item 100 : Généralités (1) > Diagnostic (4) > Traitement (2)
    assert [(e["item_label"], e["sub_label"], e["count"], e["item_total_cards"]) for e in subj_cards] == [
        ("100 - Test", "Généralités", 1, 7),
        ("100 - Test", "Diagnostic", 4, 7),
        ("100 - Test", "Traitement", 2, 7),
        ("200 - Autre", "", 5, 5),
    ]
    assert subj_cards[0]["item_total_count"] == 2

    root_cards = get_root_ordered_leaf_decks(col, ROOT_DECK_NAME, sort_by_cards=True, ignore_subdecks=True)
    assert [(e["item_label"], e["sub_label"]) for e in root_cards] == [
        ("100 - Test", "Généralités"),
        ("100 - Test", "Diagnostic"),
        ("100 - Test", "Traitement"),
        ("200 - Autre", ""),
    ]

    # Vérifier le tri DeckBrowser au niveau 3 (sous-items d'un item) : Généralités toujours en premier
    sub_nodes = [
        SimpleNamespace(name="Diagnostic", new_count=0, learn_count=0, review_count=4),
        SimpleNamespace(name="Généralités", new_count=0, learn_count=0, review_count=1),
        SimpleNamespace(name="Traitement", new_count=0, learn_count=0, review_count=2),
    ]
    parent_item_node = SimpleNamespace(level=3, children=sub_nodes)
    sorted_children = get_sorted_deck_node_children(parent_item_node, is_under_edn_root=True, sort_by_cards=True)
    assert [c.name for c in sorted_children] == ["Généralités", "Diagnostic", "Traitement"]


def test_ordered_skip_item_and_skip_subject_and_shortcuts(temp_anki_collection, monkeypatch):
    """Vérifie Passer l'item, Passer la matière, les boutons Overview en pause et les raccourcis Reviewer."""
    from types import SimpleNamespace
    from Anki_EDN_Installer import ordered_subject_session as oss
    from Anki_EDN_Installer.filtered_decks import load_filtered_decks_settings, save_filtered_decks_settings
    from Anki_EDN_Installer.filtered_deck_actions import render_action_panel

    col = temp_anki_collection
    edn_did = col.decks.id("Anki EDN")
    initial_edn_count = col.db.scalar("SELECT COUNT(*) FROM cards WHERE did = ?", edn_did)

    # Cardiologie : Item 100 (Généralités + Diagnostic), Item 110
    _add_due_note(col, edn_did, "CG1", "B", ["Cardiologie", "EDN::item-100-Insuffisance"])
    _add_due_note(col, edn_did, "CD1", "B", ["Cardiologie", "EDN::item-100-Insuffisance::Diagnostic"])
    _add_due_note(col, edn_did, "C110", "B", ["Cardiologie", "EDN::item-110-HTA"])
    # Pneumologie : Item 200
    _add_due_note(col, edn_did, "P200", "B", ["Pneumologie", "EDN::item-200-Asthme"])

    root_did = col.decks.add_normal_deck_with_name(ROOT_DECK_NAME).id
    for sp, items in [
        (
            "Cardiologie",
            [
                ("100 - Insuffisance::Généralités", 'deck:"Anki EDN" "tag:EDN::item-100-Insuffisance*" -"tag:EDN::item-100-Insuffisance::*" tag:Cardiologie* is:due'),
                ("100 - Insuffisance::Diagnostic", 'deck:"Anki EDN" "tag:EDN::item-100-Insuffisance::Diagnostic*" tag:Cardiologie* is:due'),
                ("110 - HTA", 'deck:"Anki EDN" "tag:EDN::item-110-HTA*" tag:Cardiologie* is:due'),
            ],
        ),
        (
            "Pneumologie",
            [
                ("200 - Asthme", 'deck:"Anki EDN" "tag:EDN::item-200-Asthme*" tag:Pneumologie* is:due'),
            ],
        ),
    ]:
        sp_name = f"{ROOT_DECK_NAME}::{sp}"
        col.decks.add_normal_deck_with_name(sp_name)
        for lbl, q in items:
            fdid = col.decks.new_filtered(f"{sp_name}::{lbl}")
            d = col.decks.get(fdid)
            d["terms"] = [[q, 9999, 6]]
            d["resched"] = True
            col.decks.save(d)
            col.sched.rebuild_filtered_deck(fdid)

    states = []
    resets = []
    fake_mw = SimpleNamespace(
        col=col,
        state="review",
        moveToState=lambda st: states.append(st),
        reset=lambda: resets.append(True),
        overview=SimpleNamespace(refresh=lambda: None),
    )
    monkeypatch.setattr(oss, "mw", fake_mw)

    mgr = oss.OrderedSubjectSessionManager()
    monkeypatch.setattr(mgr, "_show_banner", lambda *a, **k: None)

    orig_cfg = load_filtered_decks_settings()
    try:
        cfg = dict(orig_cfg)
        cfg["sort_items_by_cards"] = False
        cfg["ordered_ignore_subdecks"] = False
        save_filtered_decks_settings(cfg)

        assert mgr.start_session(fake_mw, root_did, notify_on_change=False) is True
        # Démarre sur 100 - Insuffisance — Généralités (index 0)
        assert mgr.leaf_decks[mgr.current_index]["sub_label"] == "Généralités"

        # Passer l'item -> doit sauter Diagnostic (index 1) et aller directement à 110 - HTA (index 2)
        assert mgr.skip_current_item(fake_mw) is True
        assert mgr.leaf_decks[mgr.current_index]["item_label"] == "110 - HTA"
        assert len(resets) == 1

        # En pause, l'encart Overview doit proposer Reprendre l'enchaînement mais pas Passer l'item / Passer la matière
        mgr.pause_session(mgr.leaf_decks[mgr.current_index]["did"])
        r_info = mgr.get_resume_info(mgr.leaf_decks[mgr.current_index]["did"])
        assert r_info is not None and r_info["has_other_subjects"] is True
        panel = render_action_panel(0, 0, 0, resume_info=r_info)
        assert "edn_action:resume_ordered_session" in panel
        assert "edn_action:ordered_skip_item" not in panel
        assert "edn_action:ordered_skip_subject" not in panel

        # Passer la matière -> doit aller directement sur Pneumologie (200 - Asthme)
        assert mgr.skip_current_subject(fake_mw) is True
        assert mgr.leaf_decks[mgr.current_index]["subject_short"] == "Pneumologie"
        assert mgr.has_other_subjects() is False

        # Passer le dernier item -> termine proprement la session
        assert mgr.skip_current_item(fake_mw) is False
        assert mgr.active is False
        assert mgr.paused is False

        # Vérifier l'enregistrement des raccourcis Reviewer et Overview
        for st in ("review", "overview"):
            sc_list = []
            oss._on_state_shortcuts_will_change(st, sc_list)
            keys = [k for k, _ in sc_list]
            assert oss.ORDERED_SKIP_ITEM_DEFAULT in keys
            assert oss.ORDERED_SKIP_SUBJECT_DEFAULT in keys

        # Vérifier le menu contextuel du Reviewer : rien si session inactive
        class _DummySignal:
            def connect(self, fn):
                pass

        class _DummyAction:
            def __init__(self, text):
                self.text = text
                self.triggered = _DummySignal()

        class _DummyMenu:
            def __init__(self):
                self.items = []

            def addSeparator(self):
                self.items.append("---")

            def addAction(self, text):
                act = _DummyAction(text)
                self.items.append(act)
                return act

        monkeypatch.setattr(oss, "session_manager", mgr)
        menu_inactive = _DummyMenu()
        oss._on_reviewer_will_show_context_menu(None, menu_inactive)
        assert menu_inactive.items == []

        # Vérifier le menu contextuel du Reviewer : actions avec raccourcis actifs quand session active
        assert mgr.start_session(fake_mw, root_did, notify_on_change=False) is True
        menu_active = _DummyMenu()
        oss._on_reviewer_will_show_context_menu(None, menu_active)
        action_texts = [x.text for x in menu_active.items if isinstance(x, _DummyAction)]
        assert any("Passer l'item" in t and oss.ORDERED_SKIP_ITEM_DEFAULT in t for t in action_texts)
        assert any("Passer la matière" in t and oss.ORDERED_SKIP_SUBJECT_DEFAULT in t for t in action_texts)
    finally:
        save_filtered_decks_settings(orig_cfg)


def test_start_or_resume_ordered_session(temp_anki_collection, monkeypatch):
    """Vérifie start_or_resume_session (racine/matière, reprise en pause, déjà active, racine absente)."""
    from types import SimpleNamespace
    from Anki_EDN_Installer import ordered_subject_session as oss
    from Anki_EDN_Installer.filtered_decks import load_filtered_decks_settings, save_filtered_decks_settings

    col = temp_anki_collection
    edn_did = col.decks.id("Anki EDN")
    initial_edn_count = col.db.scalar("SELECT COUNT(*) FROM cards WHERE did = ?", edn_did)
    _add_due_note(col, edn_did, "C100", "B", ["Cardiologie", "EDN::item-100-Insuffisance"])

    states = []

    def _move_to_state(st):
        states.append(st)
        fake_mw.state = st

    fake_mw = SimpleNamespace(
        col=col,
        state="deckBrowser",
        moveToState=_move_to_state,
        reset=lambda: None,
        overview=SimpleNamespace(refresh=lambda: None),
    )
    monkeypatch.setattr(oss, "mw", fake_mw)

    mgr = oss.OrderedSubjectSessionManager()
    monkeypatch.setattr(mgr, "_show_banner", lambda *a, **k: None)

    # Sans paquet racine EDN -> False proprement
    assert mgr.start_or_resume_session(fake_mw) is False

    # Création de l'arborescence
    col.decks.add_normal_deck_with_name(ROOT_DECK_NAME)
    sp_did = col.decks.add_normal_deck_with_name(f"{ROOT_DECK_NAME}::Cardiologie").id
    fdid = col.decks.new_filtered(f"{ROOT_DECK_NAME}::Cardiologie::100 - Insuffisance")
    d = col.decks.get(fdid)
    d["terms"] = [['deck:"Anki EDN" "tag:EDN::item-100-Insuffisance*" is:due', 9999, 6]]
    d["resched"] = True
    col.decks.save(d)
    col.sched.rebuild_filtered_deck(fdid)

    orig_cfg = load_filtered_decks_settings()
    try:
        cfg = dict(orig_cfg)
        cfg["sort_items_by_cards"] = False
        cfg["ordered_mindmap_mode"] = "off"
        save_filtered_decks_settings(cfg)

        # En Overview sur une matière -> démarre cette matière et passe en review
        fake_mw.state = "overview"
        col.decks.select(sp_did)
        assert mgr.start_or_resume_session(fake_mw) is True
        assert mgr.active is True
        assert mgr.paused is False
        assert mgr.subject_short_name == "Cardiologie"
        assert fake_mw.state == "review"

        # Déjà active en review -> met en pause et revient en overview (comme 's')
        assert mgr.start_or_resume_session(fake_mw) is True
        assert mgr.active is False
        assert mgr.paused is True
        assert mgr.paused_did == fdid
        assert fake_mw.state == "overview"

        # En pause sur overview -> reprend la session et retourne en review
        assert mgr.start_or_resume_session(fake_mw) is True
        assert mgr.active is True
        assert mgr.paused is False
        assert fake_mw.state == "review"

        # Déjà active hors review (ex: mindmap pré-item ouverte) -> reste active sans repasser en overview
        fake_mw.state = "deckBrowser"
        assert mgr.start_or_resume_session(fake_mw) is True
        assert mgr.active is True
        assert fake_mw.state == "deckBrowser"
    finally:
        save_filtered_decks_settings(orig_cfg)


def test_quick_actions_visibility_toggles():
    """Vérifie que les sous-éléments de l'encadré Actions rapides EDN respectent les réglages de visibilité."""
    from Anki_EDN_Installer.filtered_deck_actions import (
        render_action_panel,
        render_subject_action_panel,
        render_root_action_panel,
    )

    all_off = {
        "quick_actions_show_browse": False,
        "quick_actions_show_unsuspend_a": False,
        "quick_actions_show_unsuspend_all": False,
        "quick_actions_show_scaffold_learn_now": False,
        "quick_actions_show_ordered_start": False,
        "quick_actions_show_sort_toggle": False,
        "quick_actions_show_ordered_options": False,
    }
    resume_info = {"label": "Cardiologie", "index": 1, "total": 3, "has_other_subjects": True}

    assert render_action_panel(2, 5, 1, resume_info=resume_info, visibility=all_off) == ""
    assert render_subject_action_panel(3, 10, True, False, visibility=all_off) == ""
    assert render_root_action_panel(2, 3, 10, True, False, True, visibility=all_off) == ""

    only_browse = {**all_off, "quick_actions_show_browse": True}
    panel_browse = render_action_panel(2, 5, 1, resume_info=resume_info, visibility=only_browse)
    assert "edn_action:browse" in panel_browse
    assert "edn_action:unsuspend_a" not in panel_browse
    assert "edn_action:smart_sort_deck" not in panel_browse
    assert "edn_action:resume_ordered_session" not in panel_browse

    only_smart = {**all_off, "quick_actions_show_smart_sort": True}
    panel_smart = render_action_panel(2, 5, 1, resume_info=resume_info, visibility=only_smart, count_deck_cards=4)
    assert "edn_action:smart_sort_deck" in panel_smart
    assert "edn_action:scaffold_learn_now" not in panel_smart
    assert "(4)" in panel_smart

    only_sort = {**all_off, "quick_actions_show_sort_toggle": True}
    panel_root = render_root_action_panel(2, 3, 10, True, False, True, visibility=only_sort)
    assert "edn_action:set_sort_items:" in panel_root
    assert "edn_action:start_ordered_root" not in panel_root
    assert "edn_action:toggle_ordered_notify" not in panel_root


def test_sync_registered_shortcuts_updates_qaction_from_broker(monkeypatch):
    """Vérifie que sync_registered_shortcuts resynchronise un QAction avec le raccourci arbitré (ex: Alt+G)."""
    from types import SimpleNamespace
    from aqt.qt import QAction, QKeySequence, QMenu, Qt
    import Anki_EDN_Installer.shared_menu as sm

    fake_menu = QMenu()
    fake_registry = {
        "filtered_decks": {
            "name": "Paquets Filtrés",
            "description": "",
            "default_enabled": True,
            "actions": [],
        }
    }

    class _FakeBroker:
        def __init__(self):
            self.on_change_cb = None

        def claim(self, action_id, label, scope, preferred, addon_id, addon_name, on_change=None):
            self.on_change_cb = on_change
            return "Alt+G"

    fake_mw = SimpleNamespace(shortcut_broker=None)
    monkeypatch.setattr(sm, "mw", fake_mw)
    monkeypatch.setattr(sm, "_get_registry", lambda: fake_registry)
    monkeypatch.setattr(sm, "get_edn_menu", lambda: fake_menu)
    monkeypatch.setattr(sm, "is_module_enabled", lambda _m: True)
    monkeypatch.setattr(sm, "get_config", lambda: {"modules": {}, "shortcuts": {}})

    action = sm.register_action(
        "filtered_decks",
        "Révision guidée (commencer / reprendre)",
        lambda: None,
        shortcut="Ctrl+Alt+G",
        shortcut_key="ordered_session_start_or_resume",
        shortcut_context=Qt.ShortcutContext.WindowShortcut,
    )
    assert action is not None
    assert action.shortcut().toString() == "Ctrl+Alt+G"

    # Le broker est initialisé plus tard lors de profile_did_open
    broker = _FakeBroker()
    fake_mw.shortcut_broker = broker
    sm.sync_registered_shortcuts()
    assert action.shortcut().toString() == "Alt+G"

    # Un hot-reload via on_change met à jour immédiatement le QAction
    assert broker.on_change_cb is not None
    broker.on_change_cb("Ctrl+Shift+G")
    assert action.shortcut().toString() == "Ctrl+Shift+G"


def test_start_or_resume_ordered_session_ignores_qaction_bool(monkeypatch):
    """Vérifie que start_or_resume_ordered_session(False/True) issu de QAction.triggered(bool) utilise mw."""
    from types import SimpleNamespace
    import Anki_EDN_Installer.ordered_subject_session as oss

    fake_mw = SimpleNamespace(sentinel="main_window")
    monkeypatch.setattr(oss, "mw", fake_mw)
    captured = []
    monkeypatch.setattr(
        oss.session_manager,
        "start_or_resume_session",
        lambda parent_mw=None: captured.append(parent_mw) or True,
    )

    assert oss.start_or_resume_ordered_session(False) is True
    assert oss.start_or_resume_ordered_session(True) is True
    assert captured == [fake_mw, fake_mw]


def test_start_session_banner_hides_shortcut_hint(temp_anki_collection, monkeypatch):
    """Vérifie que la notification de début de session ordonnée n'affiche aucun raccourci."""
    from types import SimpleNamespace
    import Anki_EDN_Installer.ordered_subject_session as oss

    col = temp_anki_collection
    edn_did = col.decks.id("Anki EDN")
    initial_edn_count = col.db.scalar("SELECT COUNT(*) FROM cards WHERE did = ?", edn_did)
    _add_due_note(col, edn_did, "Q1", "R1", ["Cardiologie", "EDN::item-100-Insuffisance"])

    col.decks.add_normal_deck_with_name(ROOT_DECK_NAME)
    sp_did = col.decks.add_normal_deck_with_name(f"{ROOT_DECK_NAME}::Cardiologie").id
    fdid = col.decks.new_filtered(f"{ROOT_DECK_NAME}::Cardiologie::100 - Insuffisance")
    d = col.decks.get(fdid)
    d["terms"] = [['deck:"Anki EDN" "tag:EDN::item-100-Insuffisance*" is:due', 9999, 6]]
    d["resched"] = True
    col.decks.save(d)
    col.sched.rebuild_filtered_deck(fdid)

    fake_mw = SimpleNamespace(
        col=col,
        state="overview",
        moveToState=lambda st: None,
        reset=lambda: None,
    )
    monkeypatch.setattr(oss, "mw", fake_mw)

    mgr = oss.OrderedSubjectSessionManager()
    banners = []
    monkeypatch.setattr(mgr, "_show_banner", lambda pmw, title, sub: banners.append((title, sub)))

    assert mgr.start_session(fake_mw, sp_did, notify_on_change=True) is True
    assert len(banners) == 1
    _, subtitle = banners[0]
    assert "Passer l'item" not in subtitle
    assert oss.ORDERED_SKIP_ITEM_DEFAULT not in subtitle


def test_ordered_session_notification_uses_native_tooltip(monkeypatch):
    """Vérifie que _show_banner utilise l'infobulle native Anki avec uniquement matière et item."""
    from types import SimpleNamespace
    import Anki_EDN_Installer.ordered_subject_session as oss

    calls = []
    fake_mw = SimpleNamespace(app=object())
    monkeypatch.setattr(oss, "mw", fake_mw)
    monkeypatch.setattr(oss, "tooltip", lambda msg, **kw: calls.append((msg, kw)))

    mgr = oss.OrderedSubjectSessionManager()
    mgr._show_banner(fake_mw, "Cardiologie — 203 - Dyspnee", "4 carte(s) • Item 1 / 2")

    assert len(calls) == 1
    assert calls[0][0] == "Cardiologie — 203 - Dyspnee"
    assert "carte(s)" not in calls[0][0]
    assert "1 / 2" not in calls[0][0]


def test_build_filtered_query_accent_variants_for_specialty():
    """Vérifie que les spécialités accentuées incluent aussi la variante sans accent."""
    q_nephro = build_filtered_query(
        edn_deck="Anki EDN",
        item_tag="EDN::item-264-Insuffisance-rénale-chronique",
        specialty="Néphrologie",
        scope="volet_matiere",
        card_filter="due_only",
    )
    assert "(tag:Néphrologie* or tag:Nephrologie*)" in q_nephro

    q_cardio = build_filtered_query(
        edn_deck="Anki EDN",
        item_tag="EDN::item-224-HTA",
        specialty="Cardiologie",
        scope="volet_matiere",
        card_filter="due_only",
    )
    assert "tag:Cardiologie*" in q_cardio
    assert " or tag:Cardiologie*" not in q_cardio


def test_personal_cards_with_tag_variants_included_in_filtered_deck(temp_anki_collection):
    """
    Vérifie qu'une carte personnelle taggée Néphrologie/Nephrologie et un item de néphrologie
    (avec variante de tag EDN::item-264, sans accent, ou sans préfixe EDN::) est fusionnée
    dans l'item canonique et incluse dans le paquet filtré généré.
    """
    col = temp_anki_collection
    edn_did = col.decks.id("Anki EDN")
    initial_edn_count = col.db.scalar("SELECT COUNT(*) FROM cards WHERE did = ?", edn_did)

    # 2 cartes officielles
    for i in range(2):
        _add_due_note(col, edn_did, f"Qoff{i}", f"Roff{i}", ["Néphrologie", "EDN::item-264-Insuffisance-rénale-chronique"])

    # 3 cartes personnelles avec variantes réalistes de tags
    personal_tag_sets = [
        ["Nephrologie", "EDN::item-264-Insuffisance-rénale-chronique"],
        ["Néphrologie", "EDN::item-264"],
        ["Nephrologie", "item-264-Insuffisance-renale-chronique"],
    ]
    for idx, tset in enumerate(personal_tag_sets):
        _add_due_note(col, edn_did, f"Qperso{idx}", f"Rperso{idx}", tset)

    curriculum = analyze_edn_curriculum(col=col, threshold_pct=40.0)
    nephro_items = curriculum["specialties"]["Néphrologie"]["items"]
    items_264 = [it for it in nephro_items if it["item_num"] == 264]
    assert len(items_264) == 1
    it264 = items_264[0]
    assert it264["spec_cards"] == 5
    assert "EDN::item-264-Insuffisance-rénale-chronique" in it264["tag_variants"]
    assert "EDN::item-264" in it264["tag_variants"]
    assert "item-264-Insuffisance-renale-chronique" in it264["tag_variants"]

    res = generate_filtered_hierarchy(
        selected_specialties=["Néphrologie"],
        curriculum_data=curriculum,
        options={"scope": "volet_matiere", "card_filter": "due_only", "rebuild": True},
        col=col,
        selected_items={"Néphrologie": [it264["tag"]]},
    )
    assert res["success"] is True
    assert res["rebuilt_cards"] == 5

    # Toutes les cartes ajoutées (officielles + personnelles) doivent être déplacées hors de 'Anki EDN'
    remaining_in_edn = col.db.scalar("SELECT COUNT(*) FROM cards WHERE did = ?", edn_did)
    assert remaining_in_edn == initial_edn_count


def test_subtag_has_children_scoped_per_specialty(temp_anki_collection):
    """
    Vérifie qu'un sous-tag enfant présent uniquement dans une autre spécialité n'exclut pas
    les cartes du sous-tag parent dans la spécialité courante.
    """
    col = temp_anki_collection
    edn_did = col.decks.id("Anki EDN")
    initial_edn_count = col.db.scalar("SELECT COUNT(*) FROM cards WHERE did = ?", edn_did)

    _add_due_note(col, edn_did, "Q1", "R1", ["Néphrologie", "EDN::item-261-Néphropathies-glomérulaires::GNRP"])
    _add_due_note(col, edn_did, "Q2", "R2", ["Immunologie", "EDN::item-261-Néphropathies-glomérulaires::GNRP::Goodpasture"])

    curriculum = analyze_edn_curriculum(col=col, threshold_pct=40.0)
    nephro_items = curriculum["specialties"]["Néphrologie"]["items"]
    it261 = [it for it in nephro_items if it["item_num"] == 261][0]
    gnrp_sub = [s for s in it261["subtags"] if s["subtag"] == "GNRP"][0]
    assert '-"tag:' not in gnrp_sub["tag_query"]


def test_home_filtered_decks_button_and_unlock_visibility(monkeypatch):
    """Vérifie le bouton Générateur de paquets filtrés sur l'accueil et son routage pycmd."""
    from types import SimpleNamespace
    from Anki_EDN_Installer import card_styles, unlock_item, filtered_decks_dialog

    monkeypatch.setattr(unlock_item, "is_filtered_decks_home_button_enabled", lambda: True)
    monkeypatch.setattr(card_styles, "load_prefs", lambda: {**card_styles.DEFAULT_PREFS, "enableUnlockItemTool": True})

    content = SimpleNamespace(stats="<div>Stats</div>")
    unlock_item.on_deck_browser_will_render_content(None, content)
    assert unlock_item.HOME_BUTTON_ELEMENT_ID in content.stats
    assert unlock_item.HOME_FILTERED_DECKS_BUTTON_ID in content.stats
    assert "pycmd('edn_unlock_item')" in content.stats
    assert "pycmd('edn_open_filtered_decks')" in content.stats
    assert "Générateur de paquets filtrés" in content.stats

    # Idempotence
    before = content.stats
    unlock_item.on_deck_browser_will_render_content(None, content)
    assert content.stats == before

    # Quand enableUnlockItemTool=False, le bouton Paquets Filtrés reste présent sans HOME_BUTTON_ELEMENT_ID
    monkeypatch.setattr(card_styles, "load_prefs", lambda: {**card_styles.DEFAULT_PREFS, "enableUnlockItemTool": False})
    content_no_unlock = SimpleNamespace(stats="<div>Stats</div>")
    unlock_item.on_deck_browser_will_render_content(None, content_no_unlock)
    assert unlock_item.HOME_BUTTON_ELEMENT_ID not in content_no_unlock.stats
    assert unlock_item.HOME_FILTERED_DECKS_BUTTON_ID in content_no_unlock.stats
    assert "pycmd('edn_open_filtered_decks')" in content_no_unlock.stats

    # Routage pycmd('edn_open_filtered_decks')
    opened = []
    monkeypatch.setattr(filtered_decks_dialog, "open_filtered_decks_dialog", lambda parent=None: opened.append(parent))
    handled = unlock_item.on_unlock_webview_js_message((False, None), "edn_open_filtered_decks", None)
    assert handled == (True, None)
    assert len(opened) == 1


def test_deck_browser_only_shortcut_lifecycle(qapp, monkeypatch):
    """Vérifie que deck_browser_only=True n'active le raccourci que sur deckBrowser."""
    from types import SimpleNamespace
    from aqt.qt import QAction, QMenu, Qt
    from Anki_EDN_Installer import shared_menu

    fake_menu = QMenu()
    fake_mw = SimpleNamespace(state="deckBrowser", _edn_registered_modules={})

    monkeypatch.setattr(shared_menu, "mw", fake_mw)
    monkeypatch.setattr(shared_menu, "get_edn_menu", lambda: fake_menu)
    monkeypatch.setattr(shared_menu, "is_module_enabled", lambda mod: True)
    monkeypatch.setattr(shared_menu, "get_shortcut", lambda key, default: default)

    shared_menu.register_module("test_mod", "Test Mod", "Test")
    act = shared_menu.register_action(
        "test_mod",
        "Débloquer un item étudié...",
        lambda: None,
        shortcut="Ctrl+Alt+U",
        shortcut_key="unlock_studied_item_test",
        deck_browser_only=True,
    )
    assert isinstance(act, QAction)
    assert act.shortcutContext() == Qt.ShortcutContext.WindowShortcut
    assert act.shortcut().toString() == "Ctrl+Alt+U"

    # Passage en révision -> raccourci vidé
    shared_menu._sync_deck_browser_only_shortcuts("review", "deckBrowser")
    assert act.shortcut().toString() == ""

    # Passage en aperçu -> reste vidé
    shared_menu._sync_deck_browser_only_shortcuts("overview", "review")
    assert act.shortcut().toString() == ""

    # Retour au menu principal -> raccourci restauré
    shared_menu._sync_deck_browser_only_shortcuts("deckBrowser", "overview")
    assert act.shortcut().toString() == "Ctrl+Alt+U"


def _create_four_tier_item_notes(col, edn_did, item_tag="EDN::item-145-Endocardite", specialty="Cardiologie"):
    """Crée 4 notes couvrant les 4 paliers Scaffolding dans l'ordre inverse."""
    notetype = col.models.by_name("Basic")
    specs = [
        ("Therap", "Traitement antibiotique de l'endocardite", [item_tag, specialty, "Traitement", "Rang_A"]),
        ("Exam", "Echographie cardiaque ETT et hemocultures", [item_tag, specialty, "Imagerie", "Rang_A"]),
        ("Def", "Signes cliniques d'endocardite infectieuse", [item_tag, specialty, "Signe", "Rang_A"]),
        ("Sommaire", "Endocardite (sommaire)", [item_tag, specialty, "Syndrome", "Rang_A"]),
    ]
    cids = {}
    for key, front, tags in specs:
        n = col.new_note(notetype)
        n.fields[0] = front
        n.fields[1] = "Reponse"
        n.tags = list(tags)
        col.add_note(n, edn_did)
        cids[key] = n.cards()[0].id
    return cids


def _get_queued_fronts(col, did):
    col.decks.select(did)
    qc = col.sched.get_queued_cards(fetch_limit=20)
    return [col.get_card(e.card.id).note().fields[0] for e in qc.cards]


def test_filtered_deck_smart_sort_order_and_fsrs_preservation(tmp_path):
    """Vérifie le tri Scaffolding sur cartes dues et nouvelles (dont due=0) sans altérer odue/FSRS."""
    import time
    from Anki_EDN_Installer.filtered_decks import ORDER_SMART_SORT, resolve_filtered_order

    col = Collection(str(tmp_path / "smart_sort.anki2"))
    try:
        col.set_config("fsrs", True)
        col.crt = int(time.time()) - 100 * 86400
        col.db.execute("UPDATE col SET crt = ?", col.crt)
        edn_did = col.decks.add_normal_deck_with_name("Anki EDN").id

        # 1. Cartes de révision dues (ordre d'échéance inverse du Scaffolding)
        rev_cids = _create_four_tier_item_notes(col, edn_did, "EDN::item-145-Endocardite", "Cardiologie")
        orig_dues = {"Therap": 95, "Exam": 96, "Def": 97, "Sommaire": 100}
        for key, d_val in orig_dues.items():
            c = col.get_card(rev_cids[key])
            c.type = 2
            c.queue = 2
            c.due = d_val
            c.ivl = 12
            col.update_card(c)

        assert resolve_filtered_order(ORDER_SMART_SORT, col=col) == 6
        curriculum = analyze_edn_curriculum(col=col, threshold_pct=40.0)
        res = generate_filtered_hierarchy(
            selected_specialties=["Cardiologie"],
            curriculum_data=curriculum,
            options={
                "root_name": ROOT_DECK_NAME,
                "scope": "volet_matiere",
                "card_filter": "due_only",
                "order": ORDER_SMART_SORT,
                "resched": True,
                "rebuild": True,
            },
            col=col,
        )
        assert res["success"] is True
        assert res["order_mode"] == ORDER_SMART_SORT
        assert res["smart_sorted_cards"] == 4

        fdid = get_edn_filtered_deck_ids(ROOT_DECK_NAME, col=col)[0]
        assert _get_queued_fronts(col, fdid) == [
            "Endocardite (sommaire)",
            "Signes cliniques d'endocardite infectieuse",
            "Echographie cardiaque ETT et hemocultures",
            "Traitement antibiotique de l'endocardite",
        ]

        # Le vidage doit restaurer exactement les échéances FSRS d'origine
        empty_all_edn_filtered_decks(ROOT_DECK_NAME, col=col)
        for key, expected_due in orig_dues.items():
            assert col.get_card(rev_cids[key]).due == expected_due

        # 2. Nouvelles cartes dont la carte Sommaire est positionnée à due=0
        new_cids = _create_four_tier_item_notes(col, edn_did, "EDN::item-152-Endocardite-new", "Cardiologie")
        col.sched.reposition_new_cards(
            [new_cids["Sommaire"], new_cids["Def"], new_cids["Exam"], new_cids["Therap"]],
            0, 1, False, False,
        )
        assert col.get_card(new_cids["Sommaire"]).due == 0

        curriculum_new = analyze_edn_curriculum(col=col, threshold_pct=40.0)
        res_new = generate_filtered_hierarchy(
            selected_specialties=["Cardiologie"],
            curriculum_data=curriculum_new,
            options={
                "root_name": ROOT_DECK_NAME,
                "scope": "volet_matiere",
                "card_filter": "new_only",
                "order": ORDER_SMART_SORT,
                "resched": True,
                "rebuild": True,
            },
            col=col,
            selected_items={"Cardiologie": ["EDN::item-152-Endocardite-new"]},
        )
        assert res_new["success"] is True
        new_fdid = col.decks.id_for_name(f"{ROOT_DECK_NAME}::Cardiologie::152 - Endocardite New")
        assert _get_queued_fronts(col, new_fdid) == [
            "Endocardite (sommaire)",
            "Signes cliniques d'endocardite infectieuse",
            "Echographie cardiaque ETT et hemocultures",
            "Traitement antibiotique de l'endocardite",
        ]

        # La carte ex-due=0 doit être restaurée à due=1 (et jamais à -100000)
        col.sched.empty_filtered_deck(new_fdid)
        som_after = col.get_card(new_cids["Sommaire"])
        assert som_after.due == 1
        assert som_after.type == 0 and som_after.queue == 0
    finally:
        col.close()


def test_filtered_deck_smart_sort_day0_review_safety(temp_anki_collection):
    """Vérifie qu'au jour 0 (odue=0 sur cartes de révision), le tri intelligent ne corrompt pas due."""
    from Anki_EDN_Installer.filtered_decks import apply_smart_sort_to_filtered_deck

    col = temp_anki_collection
    edn_did = col.decks.id("Anki EDN")
    cids = _create_four_tier_item_notes(col, edn_did, "EDN::item-300-TestDay0", "Cardiologie")
    for cid in cids.values():
        c = col.get_card(cid)
        c.type = 2
        c.queue = 2
        c.due = 0
        c.ivl = 5
        col.update_card(c)

    fdid = col.decks.new_filtered(f"{ROOT_DECK_NAME}::Cardiologie::300 - TestDay0")
    d = col.decks.get(fdid)
    d["terms"] = [['deck:"Anki EDN" "tag:EDN::item-300-TestDay0*" is:due', 9999, 6]]
    d["resched"] = True
    col.decks.save(d)
    col.sched.rebuild_filtered_deck(fdid)

    sr = apply_smart_sort_to_filtered_deck(col, fdid)
    assert sr["sorted_count"] == 0

    col.sched.empty_filtered_deck(fdid)
    for cid in cids.values():
        assert col.get_card(cid).due == 0


def test_rebuild_and_ordered_session_honor_smart_sort(tmp_path):
    """Vérifie rebuild_all, prepare_ordered_subject_decks et unsuspend+rebuild avec ORDER_SMART_SORT."""
    import json
    import time
    from Anki_EDN_Installer.filtered_decks import ORDER_SMART_SORT, prepare_ordered_subject_decks
    from Anki_EDN_Installer.filtered_deck_actions import execute_unsuspend_and_rebuild_sync

    col = Collection(str(tmp_path / "rebuild_smart.anki2"))
    orig_cfg = load_filtered_decks_settings()
    try:
        col.set_config("fsrs", True)
        col.crt = int(time.time()) - 100 * 86400
        col.db.execute("UPDATE col SET crt = ?", col.crt)
        edn_did = col.decks.add_normal_deck_with_name("Anki EDN").id

        cids = _create_four_tier_item_notes(col, edn_did, "EDN::item-145-Endocardite", "Cardiologie")
        for idx, key in enumerate(("Therap", "Exam", "Def", "Sommaire")):
            c = col.get_card(cids[key])
            c.type = 2
            c.queue = 2
            c.due = 95 + idx
            c.ivl = 10 + idx
            c.data = json.dumps({"d": float(idx + 1), "s": float(10 + idx * 5)})
            col.update_card(c)

        col.decks.add_normal_deck_with_name(ROOT_DECK_NAME)
        col.decks.add_normal_deck_with_name(f"{ROOT_DECK_NAME}::Cardiologie")
        fdid = col.decks.new_filtered(f"{ROOT_DECK_NAME}::Cardiologie::145 - Endocardite")
        d = col.decks.get(fdid)
        d["terms"] = [['deck:"Anki EDN" "tag:EDN::item-145-Endocardite*" is:due', 9999, 6]]
        d["resched"] = True
        col.decks.save(d)

        # 1. rebuild_all_edn_filtered_decks avec order="smart_sort"
        reb = rebuild_all_edn_filtered_decks(ROOT_DECK_NAME, col=col, order=ORDER_SMART_SORT)
        assert reb["smart_sorted_cards"] == 4
        expected_order = [
            "Endocardite (sommaire)",
            "Signes cliniques d'endocardite infectieuse",
            "Echographie cardiaque ETT et hemocultures",
            "Traitement antibiotique de l'endocardite",
        ]
        assert _get_queued_fronts(col, fdid) == expected_order

        # 2. prepare_ordered_subject_decks avec order_mode="smart_sort" conserve 6 et l'ordre Scaffolding
        updated_smart = prepare_ordered_subject_decks(col, [fdid], order_mode=ORDER_SMART_SORT)
        assert updated_smart == 1
        assert col.decks.get(fdid)["terms"][0][2] == 6
        assert _get_queued_fronts(col, fdid) == expected_order

        # 3. execute_unsuspend_and_rebuild_sync réapplique le tri quand settings["order"] == "smart_sort"
        col.sched.suspend_cards([cids["Sommaire"]])
        cfg = dict(orig_cfg)
        cfg["order"] = ORDER_SMART_SORT
        save_filtered_decks_settings(cfg)
        execute_unsuspend_and_rebuild_sync(col, fdid, [cids["Sommaire"]])
        assert _get_queued_fronts(col, fdid) == expected_order

        # 4. prepare_ordered_subject_decks avec order_mode="inherit" bascule toujours vers ease_desc (9)
        prepare_ordered_subject_decks(col, [fdid], order_mode="inherit")
        assert col.decks.get(fdid)["terms"][0][2] == 9
    finally:
        save_filtered_decks_settings(orig_cfg)
        col.close()


def test_smart_sort_dialog_overview_toggle_and_gear_menu(qapp, tmp_path, monkeypatch):
    """Vérifie l'UI du dialogue, les boutons Overview, la bascule rapide et le menu roue de réglage."""
    import time
    from types import SimpleNamespace
    from Anki_EDN_Installer.filtered_decks import ORDER_SMART_SORT
    from Anki_EDN_Installer.filtered_decks_dialog import FilteredDecksDialog
    from Anki_EDN_Installer import filtered_deck_actions as fda

    col = Collection(str(tmp_path / "ui_smart.anki2"))
    orig_cfg = load_filtered_decks_settings()
    try:
        # 1. Dialogue Générateur : présence de l'option, légende et préservation des clés
        seeded = dict(orig_cfg)
        seeded["order"] = ORDER_SMART_SORT
        seeded["quick_actions_show_smart_sort"] = False
        seeded["auto_sync"] = True
        save_filtered_decks_settings(seeded)

        dlg = FilteredDecksDialog()
        assert dlg.order_combo.findData(ORDER_SMART_SORT) >= 0
        assert dlg.order_combo.currentData() == ORDER_SMART_SORT
        assert not dlg.smart_sort_hint_label.isHidden()

        collected_smart = dlg.collect_current_settings()
        assert collected_smart["order"] == ORDER_SMART_SORT
        assert collected_smart["quick_actions_show_smart_sort"] is False
        assert collected_smart["auto_sync"] is True

        inherit_idx = dlg.order_combo.findData("inherit")
        dlg.order_combo.setCurrentIndex(inherit_idx)
        assert dlg.smart_sort_hint_label.isHidden()
        dlg.close()

        # 2. Panneaux HTML Overview
        # Juste après dlg.close(), quick_actions_show_smart_sort=False doit rester préservé
        hidden_leaf_html = fda.render_action_panel(0, 0, 0, count_deck_cards=4)
        assert "edn_action:smart_sort_deck" not in hidden_leaf_html

        leaf_html = fda.render_action_panel(
            0, 0, 0, count_deck_cards=4, visibility={"quick_actions_show_smart_sort": True}
        )
        assert "edn_action:smart_sort_deck" in leaf_html
        assert 'Tri intelligent <span class="edn-badge">(4)</span>' in leaf_html
        empty_leaf_html = fda.render_action_panel(
            0, 0, 0, count_deck_cards=0, visibility={"quick_actions_show_smart_sort": True}
        )
        assert 'onclick="pycmd(\'edn_action:smart_sort_deck\')" disabled="disabled"' in empty_leaf_html

        subj_html = fda.render_subject_action_panel(2, 8, True, False, use_smart_sort=True)
        assert "tri intelligent" in subj_html
        assert "edn_action:toggle_smart_sort_order" in subj_html
        assert 'checked="checked"' in subj_html

        root_html = fda.render_root_action_panel(2, 3, 12, True, False, True, use_smart_sort=True)
        assert "tri intelligent" in root_html
        assert "edn_action:toggle_smart_sort_order" in root_html

        # 3. Bascule rapide toggle_smart_sort_order (y compris restauration de 0)
        fake_mw = SimpleNamespace(
            col=col,
            state="overview",
            overview=SimpleNamespace(refresh=lambda: None),
            reset=lambda: None,
        )
        monkeypatch.setattr(fda, "mw", fake_mw)
        monkeypatch.setattr(fda, "tooltip", lambda *a, **k: None)

        cfg_zero = dict(orig_cfg)
        cfg_zero["order"] = 0
        save_filtered_decks_settings(cfg_zero)
        fda.handle_overview_action(None, "toggle_smart_sort_order")
        assert load_filtered_decks_settings()["order"] == ORDER_SMART_SORT
        assert load_filtered_decks_settings()["previous_non_smart_order"] == 0
        fda.handle_overview_action(None, "toggle_smart_sort_order")
        assert load_filtered_decks_settings()["order"] == 0

        # 4. Exécution sur place sans Learn Now + menu roue de réglage feuille
        col.set_config("fsrs", True)
        col.crt = int(time.time()) - 100 * 86400
        col.db.execute("UPDATE col SET crt = ?", col.crt)
        edn_did = col.decks.add_normal_deck_with_name("Anki EDN").id
        cids = _create_four_tier_item_notes(col, edn_did, "EDN::item-145-Endocardite", "Cardiologie")
        for idx, key in enumerate(("Therap", "Exam", "Def", "Sommaire")):
            c = col.get_card(cids[key])
            c.type = 2
            c.queue = 2
            c.due = 95 + idx
            c.ivl = 10 + idx
            col.update_card(c)

        col.decks.add_normal_deck_with_name(ROOT_DECK_NAME)
        col.decks.add_normal_deck_with_name(f"{ROOT_DECK_NAME}::Cardiologie")
        fdid = col.decks.new_filtered(f"{ROOT_DECK_NAME}::Cardiologie::145 - Endocardite")
        d = col.decks.get(fdid)
        d["terms"] = [['deck:"Anki EDN" "tag:EDN::item-145-Endocardite*" is:due', 9999, 6]]
        d["resched"] = True
        col.decks.save(d)
        col.sched.rebuild_filtered_deck(fdid)

        sr = fda.execute_smart_sort_deck_sync(col, fdid)
        assert sr["sorted_count"] == 4
        for cid in cids.values():
            c = col.get_card(cid)
            assert c.type == 2 and c.queue == 2
        assert _get_queued_fronts(col, fdid) == [
            "Endocardite (sommaire)",
            "Signes cliniques d'endocardite infectieuse",
            "Echographie cardiaque ETT et hemocultures",
            "Traitement antibiotique de l'endocardite",
        ]

        class _Sig:
            def connect(self, fn):
                pass

        class _Act:
            def __init__(self, text):
                self.text = text
                self.triggered = _Sig()

            def setEnabled(self, _val):
                pass

        class _Menu:
            def __init__(self):
                self.actions = []
                self.submenus = {}

            def addMenu(self, title):
                sub = _Menu()
                self.submenus[title] = sub
                return sub

            def addSeparator(self):
                self.actions.append("---SEP---")

            def addAction(self, text):
                act = _Act(text)
                self.actions.append(act)
                return act

        menu = _Menu()
        fda.on_deck_browser_will_show_options_menu(menu, fdid)
        labels = [a.text for a in menu.submenus["Anki EDN"].actions if a != "---SEP---"]
        assert "Tri intelligent (4)" in labels
    finally:
        save_filtered_decks_settings(orig_cfg)
        col.close()


def test_filtered_deck_actions_collection_op_returns_changes(tmp_path, monkeypatch):
    """Vérifie que les CollectionOp de filtered_deck_actions retournent un objet avec .changes (OpChanges)."""
    from types import SimpleNamespace
    import aqt.operations
    from anki.collection import OpChanges
    from Anki_EDN_Installer.filtered_decks import ORDER_SMART_SORT
    from Anki_EDN_Installer import filtered_deck_actions as fda

    col = Collection(str(tmp_path / "op_changes.anki2"))
    orig_cfg = load_filtered_decks_settings()
    try:
        seeded = dict(orig_cfg)
        seeded["order"] = ORDER_SMART_SORT
        save_filtered_decks_settings(seeded)

        edn_did = col.decks.add_normal_deck_with_name("Anki EDN").id
        cids = _create_four_tier_item_notes(col, edn_did, "EDN::item-145-Endocardite", "Cardiologie")
        col.decks.add_normal_deck_with_name(ROOT_DECK_NAME)
        col.decks.add_normal_deck_with_name(f"{ROOT_DECK_NAME}::Cardiologie")
        fdid = col.decks.new_filtered(f"{ROOT_DECK_NAME}::Cardiologie::145 - Endocardite")
        d = col.decks.get(fdid)
        d["terms"] = [['deck:"Anki EDN" "tag:EDN::item-145-Endocardite*"', 9999, 6]]
        d["resched"] = True
        col.decks.save(d)
        col.decks.set_current(fdid)
        col.sched.rebuild_filtered_deck(fdid)

        tooltips = []
        refreshes = []
        fake_mw = SimpleNamespace(
            col=col,
            state="overview",
            overview=SimpleNamespace(refresh=lambda: refreshes.append(True)),
            reset=lambda: refreshes.append("reset"),
            update_undo_actions=lambda: None,
        )
        monkeypatch.setattr(fda, "mw", fake_mw)
        monkeypatch.setattr(fda, "tooltip", lambda msg, *a, **k: tooltips.append(msg))

        executed_ops = []

        class _SyncCollectionOp:
            def __init__(self, parent=None, op=None):
                self._parent = parent
                self._op = op
                self._success = None

            def success(self, fn):
                self._success = fn
                return self

            def run_in_background(self, initiator=None):
                result = self._op(col)
                executed_ops.append(result)
                # Simule le contrat exact d'Anki on_op_finished: result.changes doit être un OpChanges
                assert hasattr(result, "changes")
                assert isinstance(result.changes, OpChanges)
                col.op_made_changes(result.changes)
                if self._success:
                    self._success(result)

        monkeypatch.setattr(aqt.operations, "CollectionOp", _SyncCollectionOp)

        # 1. smart_sort_deck_gui
        fda.smart_sort_deck_gui(fake_mw, fdid)
        # 2. scaffold_and_learn_now_gui
        fda.scaffold_and_learn_now_gui(fake_mw, fdid, list(cids.values()))
        # 3. wrapped_rebuild via setup_overview_rebuild_wrapper
        monkeypatch.setattr(fda, "_REBUILD_WRAPPED", False)
        orig_rebuild = fda.Overview.rebuild_current_filtered_deck
        try:
            fda.setup_overview_rebuild_wrapper()
            dummy_overview = SimpleNamespace(mw=fake_mw)
            fda.Overview.rebuild_current_filtered_deck(dummy_overview)
        finally:
            fda.Overview.rebuild_current_filtered_deck = orig_rebuild
            fda._REBUILD_WRAPPED = False

        assert len(executed_ops) == 3
        assert len(refreshes) == 3
        assert any("carte(s) triée(s)" in t for t in tooltips)
        assert any("Learn Now" in t for t in tooltips)
    finally:
        save_filtered_decks_settings(orig_cfg)
        col.close()


def test_resolve_item_sort_mode_compatibility():
    """Vérifie la résolution du mode de tri des items et la rétrocompatibilité avec sort_items_by_cards."""
    from Anki_EDN_Installer.filtered_decks import (
        ITEM_SORT_NUMBER,
        ITEM_SORT_CARDS_DESC,
        ITEM_SORT_RATIO_UNSUSPENDED,
        ITEM_SORT_RATIO_TOTAL,
        resolve_item_sort_mode,
    )

    assert resolve_item_sort_mode(sort_mode=ITEM_SORT_RATIO_UNSUSPENDED) == ITEM_SORT_RATIO_UNSUSPENDED
    assert resolve_item_sort_mode(sort_by_cards=True) == ITEM_SORT_CARDS_DESC
    assert resolve_item_sort_mode(sort_by_cards=False) == ITEM_SORT_NUMBER
    assert resolve_item_sort_mode({"sort_items_by_cards": True}) == ITEM_SORT_CARDS_DESC
    assert resolve_item_sort_mode({"sort_items_by_cards": False}) == ITEM_SORT_NUMBER
    assert resolve_item_sort_mode({
        "item_sort_mode": ITEM_SORT_RATIO_TOTAL,
        "sort_items_by_cards": True,
    }) == ITEM_SORT_RATIO_TOTAL
    assert resolve_item_sort_mode({
        "item_sort_mode": ITEM_SORT_NUMBER,
        "sort_items_by_cards": True,
    }) == ITEM_SORT_CARDS_DESC
    assert resolve_item_sort_mode({
        "item_sort_mode": ITEM_SORT_RATIO_UNSUSPENDED,
        "sort_items_by_cards": False,
    }) == ITEM_SORT_NUMBER


def _build_ratio_test_collection(tmp_path):
    """
    Construit une collection avec 3 items aux profils de retard contrastés :
    - Item 101 (gros item, peu en retard) : 20 cartes totales, 20 désuspendues, 8 dues (40% désusp, 40% total)
    - Item 102 (petit item, très en retard) : 6 cartes totales, 6 désuspendues, 5 dues (83.3% désusp, 83.3% total)
    - Item 103 (item partiellement débloqué) : 20 cartes totales, 4 désuspendues, 4 dues (100% désusp, 20% total)
    """
    from anki.collection import Collection

    col_path = tmp_path / "ratio_test.anki2"
    col = Collection(str(col_path))
    edn_did = col.decks.add_normal_deck_with_name("Anki EDN").id
    m = col.models.by_name("Basic")

    def _add_item_cards(item_tag, spec, total, unsuspended, due_cnt, subtag=None):
        cids = []
        for i in range(total):
            n = col.new_note(m)
            n.fields[0] = f"{item_tag} {subtag or ''} Q{i}"
            n.fields[1] = f"R{i}"
            tags = [f"{item_tag}::{subtag}" if subtag else item_tag, spec, "Rang_A"]
            n.tags = tags
            col.add_note(n, edn_did)
            c = n.cards()[0]
            if i >= unsuspended:
                c.queue = -1
            elif i < due_cnt:
                c.type = 2
                c.queue = 2
                c.due = col.sched.today
                c.ivl = 5
            else:
                c.type = 2
                c.queue = 2
                c.due = col.sched.today + 30
                c.ivl = 30
            col.update_card(c)
            cids.append(c.id)
        return cids

    _add_item_cards("EDN::item-101-Gros", "Cardiologie", total=20, unsuspended=20, due_cnt=8)
    _add_item_cards("EDN::item-102-Petit", "Cardiologie", total=6, unsuspended=6, due_cnt=5)
    _add_item_cards("EDN::item-103-Partiel", "Pneumologie", total=20, unsuspended=4, due_cnt=4)
    # Item 104 avec sous-parties : Généralités (6 cartes, 0 due) + Clinique (4 cartes, 4 dues)
    # Ratio total item 104 = 4 / (6 + 4) = 40%, ratio désusp = 4 / 10 = 40%
    _add_item_cards("EDN::item-104-Sous", "Cardiologie", total=6, unsuspended=6, due_cnt=0)
    _add_item_cards("EDN::item-104-Sous", "Cardiologie", total=4, unsuspended=4, due_cnt=4, subtag="Clinique")

    col.decks.add_normal_deck_with_name(ROOT_DECK_NAME)
    col.decks.add_normal_deck_with_name(f"{ROOT_DECK_NAME}::Cardiologie")
    col.decks.add_normal_deck_with_name(f"{ROOT_DECK_NAME}::Pneumologie")

    created_dids = {}
    specs = [
        ("Cardiologie", "101 - Gros", 'deck:"Anki EDN" "tag:EDN::item-101-Gros*" tag:Cardiologie* is:due'),
        ("Cardiologie", "102 - Petit", 'deck:"Anki EDN" "tag:EDN::item-102-Petit*" tag:Cardiologie* is:due'),
        ("Pneumologie", "103 - Partiel", 'deck:"Anki EDN" "tag:EDN::item-103-Partiel*" tag:Pneumologie* is:due'),
        ("Cardiologie", "104 - Sous::Généralités", 'deck:"Anki EDN" "tag:EDN::item-104-Sous" -tag:EDN::item-104-Sous::* tag:Cardiologie* is:due'),
        ("Cardiologie", "104 - Sous::Clinique", 'deck:"Anki EDN" "tag:EDN::item-104-Sous::Clinique*" tag:Cardiologie* is:due'),
    ]
    for sp, lbl, q in specs:
        fdid = col.decks.new_filtered(f"{ROOT_DECK_NAME}::{sp}::{lbl}")
        d = col.decks.get(fdid)
        d["terms"] = [[q, 9999, 6]]
        d["resched"] = True
        col.decks.save(d)
        col.sched.rebuild_filtered_deck(fdid)
        created_dids[lbl] = fdid

    return col, created_dids


def test_ordered_item_sort_ratios_and_subitems(tmp_path):
    """
    Vérifie le classement des items selon les 4 modes (numéro, cartes dues,
    part due / désuspendues, part due / total), y compris le dénominateur complet
    lorsqu'un item a des sous-parties dont Généralités à 0 carte due.
    """
    from Anki_EDN_Installer.filtered_decks import (
        ITEM_SORT_NUMBER,
        ITEM_SORT_CARDS_DESC,
        ITEM_SORT_RATIO_UNSUSPENDED,
        ITEM_SORT_RATIO_TOTAL,
        get_subject_ordered_leaf_decks,
        get_root_ordered_leaf_decks,
    )

    col, _ = _build_ratio_test_collection(tmp_path)
    try:
        # 1. Racine (toutes matières confondues)
        by_num = get_root_ordered_leaf_decks(col, ROOT_DECK_NAME, sort_mode=ITEM_SORT_NUMBER)
        assert [e["item_label"] for e in by_num] == [
            "101 - Gros", "102 - Petit", "103 - Partiel", "104 - Sous"
        ]

        by_cards = get_root_ordered_leaf_decks(col, ROOT_DECK_NAME, sort_mode=ITEM_SORT_CARDS_DESC)
        assert [e["item_label"] for e in by_cards] == [
            "101 - Gros", "102 - Petit", "103 - Partiel", "104 - Sous"
        ]

        by_unsusp = get_root_ordered_leaf_decks(col, ROOT_DECK_NAME, sort_mode=ITEM_SORT_RATIO_UNSUSPENDED)
        # Scores lissés (k=5) : 102: 5/11=0.455, 103: 4/9=0.444, 101: 8/25=0.320, 104: 4/15=0.267
        assert [e["item_label"] for e in by_unsusp] == [
            "102 - Petit", "103 - Partiel", "101 - Gros", "104 - Sous"
        ]
        assert by_unsusp[-1]["item_pool_total"] == 10

        by_total = get_root_ordered_leaf_decks(col, ROOT_DECK_NAME, sort_mode=ITEM_SORT_RATIO_TOTAL)
        # Scores lissés (k=5) : 102: 5/11=0.455, 101: 8/25=0.320, 104: 4/15=0.267, 103: 4/25=0.160
        assert [e["item_label"] for e in by_total] == [
            "102 - Petit", "101 - Gros", "104 - Sous", "103 - Partiel"
        ]

        # 2. Matière Cardiologie
        cardio_total = get_subject_ordered_leaf_decks(
            col, f"{ROOT_DECK_NAME}::Cardiologie", sort_mode=ITEM_SORT_RATIO_TOTAL
        )
        assert [e["item_label"] for e in cardio_total] == ["102 - Petit", "101 - Gros", "104 - Sous"]

        # 3. Racine regroupée par matière (ignore_subdecks=False)
        # En ratio_unsuspended : Pneumologie (4/(4+5)=0.444) passe devant Cardiologie (17/(36+5)=0.415)
        grouped_unsusp = get_root_ordered_leaf_decks(
            col, ROOT_DECK_NAME, ignore_subdecks=False, sort_mode=ITEM_SORT_RATIO_UNSUSPENDED
        )
        assert grouped_unsusp[0]["subject_short"] == "Pneumologie"
    finally:
        col.close()


def test_deck_browser_ratio_sorting_and_actions(tmp_path, monkeypatch):
    """Vérifie compute_deck_tree_ratio_map, get_sorted_deck_node_children et set_sort_items."""
    from types import SimpleNamespace
    import Anki_EDN_Installer.filtered_deck_actions as fda
    from Anki_EDN_Installer.filtered_decks import (
        ITEM_SORT_RATIO_UNSUSPENDED,
        ITEM_SORT_RATIO_TOTAL,
        load_filtered_decks_settings,
        save_filtered_decks_settings,
    )

    col, dids = _build_ratio_test_collection(tmp_path)
    orig_cfg = load_filtered_decks_settings()
    try:
        n101 = SimpleNamespace(deck_id=dids["101 - Gros"], name="101 - Gros", new_count=0, learn_count=0, review_count=8, children=[], level=3)
        n102 = SimpleNamespace(deck_id=dids["102 - Petit"], name="102 - Petit", new_count=0, learn_count=0, review_count=5, children=[], level=3)
        n103 = SimpleNamespace(deck_id=dids["103 - Partiel"], name="103 - Partiel", new_count=0, learn_count=0, review_count=4, children=[], level=3)
        n104_gen = SimpleNamespace(deck_id=dids["104 - Sous::Généralités"], name="Généralités", new_count=0, learn_count=0, review_count=0, children=[], level=4)
        n104_cli = SimpleNamespace(deck_id=dids["104 - Sous::Clinique"], name="Clinique", new_count=0, learn_count=0, review_count=4, children=[], level=4)
        n104 = SimpleNamespace(deck_id=999001, name="104 - Sous", new_count=0, learn_count=0, review_count=4, children=[n104_gen, n104_cli], level=3)

        cardio_node = SimpleNamespace(deck_id=999002, name="Cardiologie", new_count=0, learn_count=0, review_count=17, children=[n101, n102, n104], level=2)
        pneumo_node = SimpleNamespace(deck_id=999003, name="Pneumologie", new_count=0, learn_count=0, review_count=4, children=[n103], level=2)
        root_node = SimpleNamespace(deck_id=999004, name=ROOT_DECK_NAME, new_count=0, learn_count=0, review_count=21, children=[cardio_node, pneumo_node], level=1)

        rmap_unsusp = fda.compute_deck_tree_ratio_map(col, root_node, ITEM_SORT_RATIO_UNSUSPENDED)
        sorted_subj = fda.get_sorted_deck_node_children(
            root_node, is_under_edn_root=True, sort_mode=ITEM_SORT_RATIO_UNSUSPENDED, ratio_map=rmap_unsusp
        )
        assert [s.name for s in sorted_subj] == ["Pneumologie", "Cardiologie"]

        sorted_cardio = fda.get_sorted_deck_node_children(
            cardio_node, is_under_edn_root=True, sort_mode=ITEM_SORT_RATIO_UNSUSPENDED, ratio_map=rmap_unsusp
        )
        assert [c.name for c in sorted_cardio] == ["102 - Petit", "101 - Gros", "104 - Sous"]

        rmap_total = fda.compute_deck_tree_ratio_map(col, root_node, ITEM_SORT_RATIO_TOTAL)
        assert round(rmap_total[n104.deck_id], 2) == 0.27

        # Test handle_overview_action('set_sort_items:...') et ('toggle_sort_items')
        tooltips = []
        refreshes = []
        fake_mw = SimpleNamespace(
            col=col,
            state="overview",
            overview=SimpleNamespace(refresh=lambda: refreshes.append("overview")),
            reset=lambda: refreshes.append("reset"),
        )
        monkeypatch.setattr(fda, "mw", fake_mw)
        monkeypatch.setattr(fda, "tooltip", lambda msg, *a, **k: tooltips.append(msg))

        fda.handle_overview_action(None, f"set_sort_items:{ITEM_SORT_RATIO_UNSUSPENDED}")
        cfg_after = load_filtered_decks_settings()
        assert cfg_after["item_sort_mode"] == ITEM_SORT_RATIO_UNSUSPENDED
        assert cfg_after["sort_items_by_cards"] is True

        fda.handle_overview_action(None, "toggle_sort_items")
        cfg_cycled = load_filtered_decks_settings()
        assert cfg_cycled["item_sort_mode"] == ITEM_SORT_RATIO_TOTAL
        assert len(refreshes) == 2
        assert len(tooltips) == 2
    finally:
        save_filtered_decks_settings(orig_cfg)
        col.close()


def test_ordered_session_uses_ratio_sort_mode(tmp_path, monkeypatch):
    """Vérifie qu'OrderedSubjectSessionManager.start_session utilise item_sort_mode."""
    from types import SimpleNamespace
    import Anki_EDN_Installer.ordered_subject_session as oss
    from Anki_EDN_Installer.filtered_decks import (
        ITEM_SORT_RATIO_UNSUSPENDED,
        load_filtered_decks_settings,
        save_filtered_decks_settings,
    )

    col, _ = _build_ratio_test_collection(tmp_path)
    orig_cfg = load_filtered_decks_settings()
    try:
        cfg = dict(orig_cfg)
        cfg["item_sort_mode"] = ITEM_SORT_RATIO_UNSUSPENDED
        cfg["sort_items_by_cards"] = True
        cfg["ordered_ignore_subdecks"] = True
        save_filtered_decks_settings(cfg)

        states = []
        fake_mw = SimpleNamespace(col=col, moveToState=lambda st: states.append(st))
        monkeypatch.setattr(oss, "mw", fake_mw)

        mgr = oss.OrderedSubjectSessionManager()
        monkeypatch.setattr(mgr, "_show_banner", lambda *a, **k: None)

        root_did = col.decks.id_for_name(ROOT_DECK_NAME)
        assert mgr.start_session(fake_mw, root_did, notify_on_change=False) is True
        assert mgr.leaf_decks[0]["item_label"] == "102 - Petit"
    finally:
        save_filtered_decks_settings(orig_cfg)
        col.close()


def test_ratio_sort_does_not_prioritize_tiny_one_card_items(tmp_path):
    """
    Vérifie qu'un micro-item à 1/1 carte due (100% brut) ou 2/3 (66.7% brut)
    ne passe pas devant un gros item fortement en retard (20/24 = 83.3%) grâce au lissage.
    """
    from types import SimpleNamespace
    from anki.collection import Collection
    import Anki_EDN_Installer.filtered_deck_actions as fda
    from Anki_EDN_Installer.filtered_decks import (
        ITEM_SORT_RATIO_UNSUSPENDED,
        compute_weighted_due_ratio,
        get_root_ordered_leaf_decks,
    )

    col_path = tmp_path / "tiny_ratio_test.anki2"
    col = Collection(str(col_path))
    try:
        edn_did = col.decks.add_normal_deck_with_name("Anki EDN").id
        m = col.models.by_name("Basic")

        def _add_item(item_tag, spec, total, unsuspended, due_cnt):
            for i in range(total):
                n = col.new_note(m)
                n.fields[0] = f"{item_tag} Q{i}"
                n.fields[1] = f"R{i}"
                n.tags = [item_tag, spec, "Rang_A"]
                col.add_note(n, edn_did)
                c = n.cards()[0]
                if i >= unsuspended:
                    c.queue = -1
                elif i < due_cnt:
                    c.type = 2
                    c.queue = 2
                    c.due = col.sched.today
                    c.ivl = 5
                else:
                    c.type = 2
                    c.queue = 2
                    c.due = col.sched.today + 30
                    c.ivl = 30
                col.update_card(c)

        _add_item("EDN::item-029-Micro", "Gynécologie", total=20, unsuspended=1, due_cnt=1)
        _add_item("EDN::item-124-Petit", "Urologie", total=30, unsuspended=3, due_cnt=2)
        _add_item("EDN::item-268-Charge", "Néphrologie", total=28, unsuspended=24, due_cnt=20)

        col.decks.add_normal_deck_with_name(ROOT_DECK_NAME)
        col.decks.add_normal_deck_with_name(f"{ROOT_DECK_NAME}::Gynécologie")
        col.decks.add_normal_deck_with_name(f"{ROOT_DECK_NAME}::Urologie")
        col.decks.add_normal_deck_with_name(f"{ROOT_DECK_NAME}::Néphrologie")

        dids = {}
        for sp, lbl, tag in [
            ("Gynécologie", "029 - Micro", "EDN::item-029-Micro*"),
            ("Urologie", "124 - Petit", "EDN::item-124-Petit*"),
            ("Néphrologie", "268 - Charge", "EDN::item-268-Charge*"),
        ]:
            fdid = col.decks.new_filtered(f"{ROOT_DECK_NAME}::{sp}::{lbl}")
            d = col.decks.get(fdid)
            d["terms"] = [[f'deck:"Anki EDN" "tag:{tag}" is:due', 9999, 6]]
            d["resched"] = True
            col.decks.save(d)
            col.sched.rebuild_filtered_deck(fdid)
            dids[lbl] = fdid

        leaves = get_root_ordered_leaf_decks(col, ROOT_DECK_NAME, sort_mode=ITEM_SORT_RATIO_UNSUSPENDED)
        assert [e["item_label"] for e in leaves] == [
            "268 - Charge",
            "124 - Petit",
            "029 - Micro",
        ]

        # item_due_ratio reste le ratio brut pour l'information exacte, item_sort_score porte le score lissé
        by_lbl = {e["item_label"]: e for e in leaves}
        assert round(by_lbl["029 - Micro"]["item_due_ratio"], 3) == 1.000
        assert round(by_lbl["029 - Micro"]["item_sort_score"], 4) == round(compute_weighted_due_ratio(1, 1), 4)
        assert round(by_lbl["268 - Charge"]["item_due_ratio"], 4) == round(20 / 24, 4)
        assert round(by_lbl["268 - Charge"]["item_sort_score"], 4) == round(compute_weighted_due_ratio(20, 24), 4)

        # Vérifier la cohérence avec compute_deck_tree_ratio_map pour le DeckBrowser
        n029 = SimpleNamespace(deck_id=dids["029 - Micro"], name="029 - Micro", new_count=0, learn_count=0, review_count=1, children=[], level=3)
        n124 = SimpleNamespace(deck_id=dids["124 - Petit"], name="124 - Petit", new_count=0, learn_count=0, review_count=2, children=[], level=3)
        n268 = SimpleNamespace(deck_id=dids["268 - Charge"], name="268 - Charge", new_count=0, learn_count=0, review_count=20, children=[], level=3)
        root_node = SimpleNamespace(
            deck_id=999000,
            name=ROOT_DECK_NAME,
            new_count=0,
            learn_count=0,
            review_count=23,
            children=[
                SimpleNamespace(deck_id=999001, name="Gynécologie", new_count=0, learn_count=0, review_count=1, children=[n029], level=2),
                SimpleNamespace(deck_id=999002, name="Urologie", new_count=0, learn_count=0, review_count=2, children=[n124], level=2),
                SimpleNamespace(deck_id=999003, name="Néphrologie", new_count=0, learn_count=0, review_count=20, children=[n268], level=2),
            ],
            level=1,
        )
        rmap = fda.compute_deck_tree_ratio_map(col, root_node, ITEM_SORT_RATIO_UNSUSPENDED)
        sorted_subj = fda.get_sorted_deck_node_children(
            root_node, is_under_edn_root=True, sort_mode=ITEM_SORT_RATIO_UNSUSPENDED, ratio_map=rmap
        )
        assert [s.name for s in sorted_subj] == ["Néphrologie", "Urologie", "Gynécologie"]
    finally:
        col.close()
