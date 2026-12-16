import os
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import update_nid_mapping as unm


def _create_mock_collection(db_path: Path, notes: list[tuple[str, int]], notetype_name: str = "Basique-EDN-Picat-8b691") -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(db_path))
    con.execute("CREATE TABLE notetypes (id INTEGER PRIMARY KEY, name TEXT)")
    con.execute("CREATE TABLE notes (id INTEGER PRIMARY KEY, guid TEXT, mid INTEGER)")
    con.execute("INSERT INTO notetypes (id, name) VALUES (?, ?)", (100, notetype_name))
    for guid, nid in notes:
        con.execute("INSERT INTO notes (id, guid, mid) VALUES (?, ?, ?)", (nid, guid, 100))
    con.commit()
    con.close()


def _setup_sandbox_targets(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path, Path]:
    addons_dir = tmp_path / "addons21"
    installer_dir = addons_dir / "Anki_EDN_Installer"
    nid_dir = addons_dir / "Anki_EDN_nid"
    installer_dir.mkdir(parents=True)
    (installer_dir / "user_files").mkdir(parents=True)
    nid_dir.mkdir(parents=True)

    monkeypatch.setattr(unm, "__file__", str(installer_dir / "update_nid_mapping.py"))
    return (
        installer_dir / "nid_mapping.txt",
        installer_dir / "user_files" / "nid_mapping.txt",
        nid_dir / "nid_mapping.txt",
    )


def test_adds_new_guids_and_preserves_existing_by_default(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    t1, t2, t3 = _setup_sandbox_targets(tmp_path, monkeypatch)
    initial_content = "guid_newer,1605792109118\nguid_older,1700000000000\n"
    t1.write_text(initial_content, encoding="utf-8")

    col_path = tmp_path / "collection.anki2"
    _create_mock_collection(
        col_path,
        [
            ("guid_newer", 1792505072292),  # newer NID > old_nid
            ("guid_older", 1500000000000),  # older NID < old_nid
            ("guid_brand_new", 1795000000001),
        ],
    )

    total_col, added, upd, total_map = unm.update_nid_mapping(col_path=str(col_path))

    assert total_col == 3
    assert added == 1
    assert upd == 0
    assert total_map == 3

    for target in (t1, t2, t3):
        mapping = unm.load_existing_mapping(str(target))
        assert mapping["guid_newer"] == 1605792109118
        assert mapping["guid_older"] == 1700000000000
        assert mapping["guid_brand_new"] == 1795000000001

    out = capsys.readouterr().out
    assert "[Protection NID] 2 ecrasement(s) de NID existant(s) bloque(s)" in out
    assert "dont 1 par un NID plus recent" in out


def test_allow_overwrite_updates_existing_nids_only_when_explicit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    t1, _, _ = _setup_sandbox_targets(tmp_path, monkeypatch)
    t1.write_text("guid_newer,1605792109118\n", encoding="utf-8")

    col_path = tmp_path / "collection.anki2"
    _create_mock_collection(col_path, [("guid_newer", 1792505072292)])

    total_col, added, upd, total_map = unm.update_nid_mapping(
        col_path=str(col_path),
        allow_overwrite=True,
    )

    assert total_col == 1
    assert added == 0
    assert upd == 1
    assert total_map == 1
    assert unm.load_existing_mapping(str(t1))["guid_newer"] == 1792505072292


def test_find_reference_collection_ignores_small_profiles(tmp_path: Path) -> None:
    anki2_dir = tmp_path / "Anki2"
    small_profile = anki2_dir / "2" / "collection.anki2"
    small_notes = [(f"g{i}", 1792505072000 + i) for i in range(27)]
    _create_mock_collection(small_profile, small_notes)

    assert unm.find_reference_collection(str(anki2_dir), min_edn_notes=5000) is None

    large_profile = anki2_dir / "Utilisateur 1" / "collection.anki2"
    large_notes = [(f"u{i}", 1600000000000 + i) for i in range(50)]
    _create_mock_collection(large_profile, large_notes)

    assert unm.find_reference_collection(str(anki2_dir), min_edn_notes=50) == str(large_profile)
