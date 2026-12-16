"""Script d'actualisation automatique du fichier nid_mapping.txt.

Ce script synchronise le mapping des identifiants administratifs (guid -> admin_nid)
a partir de la collection Anki locale de reference (profils Anki2 contenant des
types de notes EDN-Picat).
Il met a jour les copies de nid_mapping.txt dans :
  - Anki_EDN_Installer/nid_mapping.txt
  - Anki_EDN_Installer/user_files/nid_mapping.txt
  - Anki_EDN_nid/nid_mapping.txt (si present)
"""

import argparse
import os
import shutil
import sqlite3
import sys
import tempfile
from typing import Dict, List, Optional, Tuple


def find_anki2_dir() -> str:
    """Trouve le repertoire de base d'Anki2."""
    appdata = os.environ.get("APPDATA")
    if appdata:
        anki2 = os.path.join(appdata, "Anki2")
        if os.path.isdir(anki2):
            return anki2
    # Fallback chemin courant relatif
    cur = os.path.dirname(os.path.abspath(__file__))
    parent = os.path.dirname(cur)
    if os.path.basename(parent) == "addons21":
        return os.path.dirname(parent)
    return r"C:\Users\Pipou\AppData\Roaming\Anki2"


def _run_ro_query(col_path: str, sql: str) -> List[Tuple]:
    """Execute une requete SQL en lecture seule, avec copie temporaire si la base est verrouillee."""
    norm_path = col_path.replace("\\", "/")
    uri = f"file:///{norm_path}?mode=ro"
    try:
        con = sqlite3.connect(uri, uri=True, timeout=5)
        try:
            return con.execute(sql).fetchall()
        finally:
            con.close()
    except sqlite3.OperationalError:
        # Fallback si Anki verrouille la base : copier dans un dossier temporaire
        tmp_dir = tempfile.mkdtemp(prefix="edn_nid_ro_")
        try:
            tmp_col = os.path.join(tmp_dir, os.path.basename(col_path))
            shutil.copy2(col_path, tmp_col)
            for ext in ("-wal", "-shm"):
                sidecar = col_path + ext
                if os.path.isfile(sidecar):
                    shutil.copy2(sidecar, tmp_col + ext)
            tmp_norm = tmp_col.replace("\\", "/")
            con = sqlite3.connect(f"file:///{tmp_norm}?mode=ro", uri=True, timeout=5)
            try:
                return con.execute(sql).fetchall()
            finally:
                con.close()
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)


def _count_edn_notes_ro(col_path: str) -> int:
    """Compte les notes EDN-Picat dans une collection SQLite."""
    rows = _run_ro_query(
        col_path,
        """
        SELECT count(*) FROM notes
        WHERE mid IN (SELECT id FROM notetypes WHERE name LIKE '%EDN-Picat%')
        """,
    )
    return int(rows[0][0]) if rows else 0


def _query_edn_notes_ro(col_path: str) -> List[Tuple[str, int]]:
    """Retourne la liste (guid, id) des notes EDN-Picat d'une collection SQLite."""
    return _run_ro_query(
        col_path,
        """
        SELECT guid, id
        FROM notes
        WHERE mid IN (SELECT id FROM notetypes WHERE name LIKE '%EDN-Picat%')
        """,
    )


def find_reference_collection(anki2_dir: str, min_edn_notes: int = 5000) -> Optional[str]:
    """Trouve la collection SQLite de reference contenant le plus de notes EDN."""
    best_col: Optional[str] = None
    max_edn_notes = -1

    candidates: List[str] = []
    # Verifier 'Utilisateur 1' en priorite
    u1 = os.path.join(anki2_dir, "Utilisateur 1", "collection.anki2")
    if os.path.isfile(u1):
        candidates.append(u1)

    # Verifier tous les sous-dossiers de profils
    try:
        for entry in os.listdir(anki2_dir):
            sub = os.path.join(anki2_dir, entry)
            if os.path.isdir(sub) and entry not in ("addons21", "debug_scripts", "logs", "edn_profiler_logs"):
                col = os.path.join(sub, "collection.anki2")
                if os.path.isfile(col) and col not in candidates:
                    candidates.append(col)
    except Exception:
        pass

    for col_path in candidates:
        try:
            count = _count_edn_notes_ro(col_path)
            if count < min_edn_notes:
                continue
            if count > max_edn_notes:
                max_edn_notes = count
                best_col = col_path
        except Exception:
            continue

    if best_col is None:
        print(
            f"[Avertissement] Aucun profil Anki contenant au moins {min_edn_notes} notes EDN-Picat n'a ete trouve."
        )

    return best_col


def load_existing_mapping(mapping_path: str) -> Dict[str, int]:
    """Charge un fichier nid_mapping.txt existant."""
    mapping: Dict[str, int] = {}
    if not os.path.isfile(mapping_path):
        return mapping

    try:
        with open(mapping_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or "," not in line:
                    continue
                guid, nid_str = line.rsplit(",", 1)
                try:
                    mapping[guid] = int(nid_str)
                except ValueError:
                    continue
    except Exception as e:
        print(f"[Avertissement] Erreur lecture {mapping_path}: {e}")

    return mapping


def update_nid_mapping(
    col_path: Optional[str] = None,
    allow_overwrite: bool = False,
    min_edn_notes: int = 5000,
) -> Tuple[int, int, int, int]:
    """Met a jour nid_mapping.txt pour Installer et Anki_EDN_nid.

    Par defaut (allow_overwrite=False), interdit l'ecrasement d'un NID deja present
    dans nid_mapping.txt afin d'eviter qu'un profil secondaire ou une reimportation
    ne corrompe les identifiants canoniques.

    Returns:
        (total_collection, new_added, updated, total_mapping)
    """
    anki2_dir = find_anki2_dir()
    if not col_path:
        col_path = find_reference_collection(anki2_dir, min_edn_notes=min_edn_notes)

    cur_dir = os.path.dirname(os.path.abspath(__file__))
    addons_dir = os.path.dirname(cur_dir)

    # Cibles a synchroniser
    installer_dir = cur_dir if os.path.basename(cur_dir) == "Anki_EDN_Installer" else os.path.join(addons_dir, "Anki_EDN_Installer")
    nid_addon_dir = os.path.join(addons_dir, "Anki_EDN_nid")

    targets = [
        os.path.join(installer_dir, "nid_mapping.txt"),
        os.path.join(installer_dir, "user_files", "nid_mapping.txt"),
    ]
    if os.path.isdir(nid_addon_dir):
        targets.append(os.path.join(nid_addon_dir, "nid_mapping.txt"))

    # Charger le mapping existant le plus complet
    mapping: Dict[str, int] = {}
    for t in targets:
        curr = load_existing_mapping(t)
        if len(curr) > len(mapping):
            mapping = curr

    initial_count = len(mapping)

    if not col_path or not os.path.isfile(col_path):
        print(f"[Avertissement] Aucune collection de reference accessible pour actualiser le mapping.")
        return 0, 0, 0, initial_count

    edn_notes = _query_edn_notes_ro(col_path)

    new_added = 0
    updated = 0
    blocked_overwrites: List[Tuple[str, int, int]] = []
    for guid, nid in edn_notes:
        if guid not in mapping:
            mapping[guid] = nid
            new_added += 1
        elif mapping[guid] != nid:
            old_nid = mapping[guid]
            if not allow_overwrite:
                blocked_overwrites.append((guid, old_nid, nid))
            else:
                if nid > old_nid:
                    print(f"[Avertissement NID] Ecrasement force par un NID plus recent : {guid} ({old_nid} -> {nid})")
                mapping[guid] = nid
                updated += 1

    if blocked_overwrites:
        newer_count = sum(1 for _, old_nid, new_nid in blocked_overwrites if new_nid > old_nid)
        print(
            f"[Protection NID] {len(blocked_overwrites)} ecrasement(s) de NID existant(s) bloque(s) "
            f"(dont {newer_count} par un NID plus recent). Utilisez --allow-overwrite uniquement pour forcer une migration."
        )
        for guid, old_nid, new_nid in blocked_overwrites[:10]:
            print(f"  - {guid}: conserve={old_nid}, ignore={new_nid}")
        if len(blocked_overwrites) > 10:
            print(f"  ... et {len(blocked_overwrites) - 10} autre(s)")

    sorted_mapping = sorted(mapping.items(), key=lambda item: item[1])
    lines = [f"{guid},{nid}\n" for guid, nid in sorted_mapping]

    for t in targets:
        try:
            os.makedirs(os.path.dirname(t), exist_ok=True)
            with open(t, "w", encoding="utf-8", newline="\n") as f:
                f.writelines(lines)
            print(f"Mapping actualise ({len(lines)} notes) -> {t}")
        except Exception as e:
            print(f"[Erreur] Ecriture echouee pour {t}: {e}")

    return len(edn_notes), new_added, updated, len(mapping)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Actualisation securisee de nid_mapping.txt")
    parser.add_argument(
        "--allow-overwrite",
        action="store_true",
        help="Autoriser l'ecrasement de NIDs deja presents dans nid_mapping.txt",
    )
    parser.add_argument(
        "--min-notes",
        type=int,
        default=5000,
        help="Nombre minimal de notes EDN-Picat requis pour reconnaitre un profil de reference (defaut: 5000)",
    )
    args = parser.parse_args()

    total_col, added, upd, total_map = update_nid_mapping(
        allow_overwrite=args.allow_overwrite,
        min_edn_notes=args.min_notes,
    )
    print("\n--- Bilan Actualisation Mapping ---")
    print(f"Notes EDN dans la collection : {total_col}")
    print(f"Nouvelles notes integrees    : {added}")
    print(f"Notes modifiees              : {upd}")
    print(f"Total notes dans le mapping  : {total_map}")
