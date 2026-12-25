"""Hogwarts Trainer 入口：支持 --self-check 无窗口烟测与 PyQt5 GUI 启动。"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from core import __version__
from core.env_check import inspect_environment
from core.fling_reference import FLING_HOTKEYS
from core.item_catalog import ITEM_CATALOG


def _resolve_resource(rel: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / rel


def run_self_check() -> int:
    """无窗口快速烟测：核验核心解析、压缩重封装、SQLite 校验及环境探测。"""
    import sqlite3
    import struct
    import tempfile

    from core.backup import BackupManager
    from core.gvas_sqlite import (
        build_array_byte_property,
        build_str_property_bytes,
        encode_fstring,
        parse_sav_bytes,
        verify_sqlite_integrity,
    )
    from core.save_editor import HogwartsSaveEditor, level_to_min_xp

    with tempfile.TemporaryDirectory(prefix="hl_smoke_") as td:
        tmp = Path(td)
        dbp = tmp / "smoke.sqlite"
        con = sqlite3.connect(str(dbp))
        con.execute(
            "CREATE TABLE MiscDataDynamic (DataOwner TEXT NOT NULL, DataName TEXT NOT NULL, DataValue TEXT NOT NULL, PRIMARY KEY (DataOwner, DataName))"
        )
        con.execute(
            "CREATE TABLE InventoryDynamic (CharacterID TEXT NOT NULL, HolderID TEXT NOT NULL, SlotNumber INTEGER NOT NULL, ItemID TEXT, Count INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (CharacterID, HolderID, SlotNumber))"
        )
        con.executemany(
            "INSERT INTO MiscDataDynamic VALUES (?, ?, ?)",
            [
                ("Player", "PlayerFirstName", "Harry"),
                ("Player", "PlayerLastName", "Potter"),
                ("Player", "HouseID", "Gryffindor"),
                ("Player0", "BaseInventoryCapacity", "20"),
                ("ExperienceManager", "ExperiencePoints", "0"),
                ("Player", "TalentPoints", "0"),
            ],
        )
        con.execute("INSERT INTO InventoryDynamic VALUES ('Player0', 'ResourceInventory', 0, 'Knuts', 100)")
        con.commit()
        con.close()

        sql_bytes = dbp.read_bytes()
        hdr = (
            b"GVAS"
            + struct.pack("<II", 2, 524)
            + struct.pack("<HHHI", 4, 27, 2, 0)
            + encode_fstring("++Phoenix+Main")
            + struct.pack("<II", 3, 0)
            + encode_fstring("/Script/Phoenix.PersistentGameData")
        )
        tail = build_str_property_bytes("CharacterName", "Harry Potter") + build_str_property_bytes("CharacterHouse", "Gryffindor") + encode_fstring("None")
        sav_bytes = hdr + build_array_byte_property("RawDatabaseImage", sql_bytes) + tail
        sav_path = tmp / "HL-SMOKE.sav"
        sav_path.write_bytes(sav_bytes)

        parsed = parse_sav_bytes(sav_bytes, path=sav_path)
        assert parsed.has_sqlite and parsed.db_span and parsed.db_span.mode == "raw"
        ed = HogwartsSaveEditor(parsed)
        prof = ed.read_profile()
        assert prof.house_id == "Gryffindor" and prof.knuts == 100
        prof.house_id = "Ravenclaw"
        prof.knuts = 77777
        prof.gear_capacity = 40
        prof.talent_points = 12
        prof.experience_points = level_to_min_xp(25)
        meta = ed.apply_profile(prof)
        bm = BackupManager(tmp / "backups")
        res = ed.save_to_file(sav_path, updated_meta=meta, backup_mgr=bm, check_running=False)
        ed.close()

        reloaded = parse_sav_bytes(sav_path.read_bytes(), path=sav_path)
        ok, _ = verify_sqlite_integrity(reloaded.db_span.raw_sqlite_bytes)
        assert ok and res["integrity"] == "ok"
        ed2 = HogwartsSaveEditor(reloaded)
        p2 = ed2.read_profile()
        ed2.close()
        assert p2.house_id == "Ravenclaw" and p2.knuts == 77777 and p2.gear_capacity == 40 and p2.talent_points == 12

    env = inspect_environment()
    print(f"SELF_CHECK=PASS")
    print(f"VERSION={__version__}")
    print(f"CATALOG_ITEMS={len(ITEM_CATALOG)}")
    print(f"FLING_HOTKEYS={len(FLING_HOTKEYS)}")
    print(f"GAME_ROOT={env.game_root}")
    print(f"SAVE_FILES={len(env.save_files)}")
    print(f"OODLE_DLL={env.oo2core_path}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Hogwarts Trainer")
    parser.add_argument("--self-check", action="store_true", help="运行无窗口离线自检烟测")
    args = parser.parse_args()
    if args.self_check:
        return run_self_check()

    from PyQt5.QtWidgets import QApplication
    from ui.main_window import MainWindow

    app = QApplication(sys.argv)
    app.setApplicationName("HogwartsTrainer")
    icon = _resolve_resource("assets/hogwarts_trainer.ico")
    win = MainWindow(icon_path=icon if icon.is_file() else None)
    win.show()
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
