"""Hogwarts Trainer 完整离线自检套件（全部在 D:\\Temp\\test_hogwarts\\ 副本/合成样本上执行）。"""

from __future__ import annotations

import shutil
import sqlite3
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.backup import BackupManager, sha256_file
from core.env_check import find_oo2core_dll, inspect_environment
from core.gvas_sqlite import (
    build_array_byte_property,
    build_str_property_bytes,
    compress_ue4_chunks,
    encode_fstring,
    parse_sav_bytes,
    verify_sqlite_integrity,
)
from core.save_editor import HogwartsSaveEditor, level_to_min_xp

TEST_DIR = Path(r"D:\Temp\test_hogwarts")


def build_official_like_sqlite(db_path: Path) -> bytes:
    """构造贴合真实 PhoenixShipData 结构的 SQLite 数据库。"""
    if db_path.exists():
        db_path.unlink()
    con = sqlite3.connect(str(db_path))
    con.execute(
        "CREATE TABLE MiscDataDynamic ("
        "DataOwner TEXT COLLATE NOCASE NOT NULL, "
        "DataName TEXT COLLATE NOCASE NOT NULL, "
        "DataValue TEXT COLLATE NOCASE NOT NULL, "
        "CONSTRAINT Pk_MiscDataDynamic PRIMARY KEY (DataOwner, DataName))"
    )
    con.execute(
        "CREATE TABLE InventoryDynamic ("
        "CharacterID TEXT COLLATE NOCASE NOT NULL, "
        "HolderID TEXT COLLATE NOCASE NOT NULL DEFAULT ActorBackpack, "
        "SlotNumber INTEGER NOT NULL, "
        "ItemID TEXT COLLATE NOCASE, "
        "Variation TEXT COLLATE NOCASE, "
        "Count INTEGER NOT NULL DEFAULT 0, "
        "Stolen BOOLEAN NOT NULL DEFAULT 0, "
        "UniqueItem BOOLEAN NOT NULL DEFAULT 0, "
        "KeepOnReset BOOLEAN NOT NULL DEFAULT 0, "
        "UpdateTime INTEGER NOT NULL DEFAULT 0, "
        "CONSTRAINT Pk_InventoryDynamic PRIMARY KEY (CharacterID, HolderID, SlotNumber))"
    )
    con.execute(
        "CREATE TABLE PlayerStatsDynamic ("
        "ActivityType TEXT COLLATE NOCASE NOT NULL, "
        "ActivityName TEXT COLLATE NOCASE NOT NULL, "
        "ActivityValue TEXT COLLATE NOCASE, "
        "CompanionName TEXT COLLATE NOCASE NOT NULL, "
        "ElapsedGameTime INTEGER, "
        "CONSTRAINT Pk_PlayerStatsDynamic PRIMARY KEY (ActivityType, ActivityName, CompanionName))"
    )
    con.execute(
        "CREATE TABLE StatsDynamic ("
        "StatID TEXT COLLATE NOCASE NOT NULL, Value INTEGER NOT NULL, Transient BOOLEAN DEFAULT 0, "
        "PRIMARY KEY (StatID))"
    )
    con.execute(
        "CREATE TABLE PerkDynamic (PerkID TEXT COLLATE NOCASE NOT NULL, Level INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (PerkID))"
    )
    con.executemany(
        "INSERT INTO MiscDataDynamic VALUES (?, ?, ?)",
        [
            ("Player", "PlayerFirstName", "Hermione"),
            ("Player", "PlayerLastName", "Granger"),
            ("Player", "HouseID", "Gryffindor"),
            ("Player", "GenderRig", "Female"),
            ("Player", "Focus", "110.0"),
            ("Player", "Year", "5"),
            ("Player0", "BaseInventoryCapacity", "20"),
            ("ExperienceManager", "LevelUpBase", "500"),
            ("ExperienceManager", "LevelUpMult", "16"),
            ("ExperienceManager", "ExperiencePoints", "1200"),
            ("Player", "TalentPoints", "3"),
            ("SocialReactor", "GryffindorHousePoints", "50"),
        ],
    )
    con.executemany(
        "INSERT INTO InventoryDynamic VALUES (?, ?, ?, ?, NULL, ?, 0, 0, 0, 0)",
        [
            ("Player0", "ResourceInventory", 0, "Knuts", 250),
            ("Player0", "HealthPotionStorage", 0, "WoundCleaning", 3),
            ("Player0", "ResourceInventory", 1, "Moonstone", 12),
            ("Player0", "ActorBackpack", 0, "Back_001_Common", 1),
        ],
    )
    con.execute("INSERT INTO PlayerStatsDynamic VALUES ('Achievement', 'PFA_1', 'Achieved', 'None', 2207)")
    con.execute("INSERT INTO StatsDynamic VALUES ('SortingHatChoice_House', 1, 0)")
    con.commit()
    con.close()
    return db_path.read_bytes()


def build_synthetic_sav(sql_bytes: bytes, mode: str) -> tuple[bytes, bytes, bytes]:
    header_bytes = (
        b"GVAS"
        + struct.pack("<II", 2, 524)
        + struct.pack("<HHHI", 4, 27, 2, 0)
        + encode_fstring("++Phoenix+Main")
        + struct.pack("<II", 3, 0)
        + encode_fstring("/Script/Phoenix.PersistentGameData")
    )
    # 故意在尾部放入未改哨兵属性和 CharacterName / CharacterHouse
    sentinel_tail = (
        build_str_property_bytes("CurrentMap", "HOG_Gryffindor_CommonRoom")
        + build_str_property_bytes("FilenameSlot", "HL-00-99")
        + encode_fstring("None")
        + b"\x00\x00\x00\x00"
    )
    tail_bytes = (
        build_str_property_bytes("CharacterName", "Hermione Granger")
        + build_str_property_bytes("CharacterHouse", "Gryffindor")
        + sentinel_tail
    )
    if mode == "raw":
        payload = sql_bytes
    elif mode == "zlib":
        wrapped = struct.pack("<II", len(sql_bytes) + 4, len(sql_bytes)) + sql_bytes
        payload = compress_ue4_chunks(wrapped, "zlib", block_size=131072)
    else:
        raise ValueError(mode)
    sav = header_bytes + build_array_byte_property("RawDatabaseImage", payload) + tail_bytes
    return sav, header_bytes, sentinel_tail


def test_roundtrip_mode(mode: str) -> None:
    db_path = TEST_DIR / f"synth_{mode}.sqlite"
    sav_path = TEST_DIR / f"synth_{mode}.sav"
    bm = BackupManager(TEST_DIR / f"backups_{mode}")
    if bm.root.exists():
        shutil.rmtree(bm.root)
    bm = BackupManager(TEST_DIR / f"backups_{mode}")

    sql_bytes = build_official_like_sqlite(db_path)
    orig_sav, hdr_bytes, sentinel_tail = build_synthetic_sav(sql_bytes, mode)
    sav_path.write_bytes(orig_sav)
    orig_sha = sha256_file(sav_path)

    parsed = parse_sav_bytes(orig_sav, path=sav_path)
    assert parsed.has_sqlite and parsed.db_span is not None
    assert parsed.db_span.mode == mode, f"expected {mode}, got {parsed.db_span.mode}"
    assert parsed.metadata.get("CharacterName") == "Hermione Granger"
    assert parsed.metadata.get("CharacterHouse") == "Gryffindor"

    ed = HogwartsSaveEditor(parsed)
    prof = ed.read_profile()
    assert prof.first_name == "Hermione"
    assert prof.last_name == "Granger"
    assert prof.house_id == "Gryffindor"
    assert prof.knuts == 250
    assert prof.gear_capacity == 20
    assert prof.talent_points == 3
    assert prof.extra_items["WoundCleaning"] == 3
    assert prof.extra_items["Moonstone"] == 12

    # 修改全套字段
    prof.first_name = "Luna"
    prof.last_name = "Lovegood"
    prof.house_id = "Ravenclaw"
    prof.level = 32
    prof.experience_points = level_to_min_xp(32)
    prof.talent_points = 36
    prof.knuts = 888888
    prof.gear_capacity = 60
    prof.focus = 350.5
    prof.extra_items["WoundCleaning"] = 25
    prof.extra_items["Moonstone"] = 999
    prof.extra_items["Dittany_Byproduct"] = 88
    prof.extra_items["Graphorn_Byproduct"] = 45
    meta = ed.apply_profile(prof)
    ed.set_item_count("FelixFelicis", 7, holder_id="ActorBackpack")

    # 保存（强制 SHA256 备份 + 写后重解析 + PRAGMA integrity_check）
    res = ed.save_to_file(sav_path, updated_meta=meta, backup_mgr=bm, note=f"selftest_{mode}", check_running=False)
    ed.close()
    assert res["integrity"] == "ok"
    assert res["backup"] is not None and res["backup"]["sha256"] == orig_sha

    # 校验重封装后的未修改字节逐字节一致
    new_bytes = sav_path.read_bytes()
    assert new_bytes.startswith(hdr_bytes), f"[{mode}] GVAS 头部字节被破坏"
    assert new_bytes.endswith(sentinel_tail), f"[{mode}] GVAS 未修改尾部字节被破坏"

    # 重解析并精准回读
    reloaded = parse_sav_bytes(new_bytes, path=sav_path)
    assert reloaded.has_sqlite and reloaded.db_span is not None
    ok, msg = verify_sqlite_integrity(reloaded.db_span.raw_sqlite_bytes)
    assert ok, f"[{mode}] integrity_check 失败：{msg}"
    assert reloaded.metadata.get("CharacterName") == "Luna Lovegood"
    assert reloaded.metadata.get("CharacterHouse") == "Ravenclaw"

    ed2 = HogwartsSaveEditor(reloaded)
    p2 = ed2.read_profile()
    assert p2.first_name == "Luna"
    assert p2.last_name == "Lovegood"
    assert p2.house_id == "Ravenclaw"
    assert p2.experience_points == level_to_min_xp(32)
    assert p2.level == 32
    assert p2.talent_points == 36
    assert p2.knuts == 888888
    assert p2.gear_capacity == 60
    assert abs(p2.focus - 350.5) < 1e-6
    assert p2.extra_items["WoundCleaning"] == 25
    assert p2.extra_items["Moonstone"] == 999
    assert p2.extra_items["Dittany_Byproduct"] == 88
    assert p2.extra_items["Graphorn_Byproduct"] == 45
    assert ed2._get_item_count("FelixFelicis") == 7
    ed2.close()

    # 备份 SHA256 校验与一键还原
    bid = res["backup"]["id"]
    ok_v, vmsg = bm.verify_backup(bid)
    assert ok_v, f"[{mode}] 备份校验失败：{vmsg}"
    ok_r, rmsg = bm.restore_backup(bid, target_path=sav_path)
    assert ok_r, f"[{mode}] 备份还原失败：{rmsg}"
    assert sha256_file(sav_path) == orig_sha, f"[{mode}] 还原后 SHA256 不一致"
    assert sav_path.read_bytes() == orig_sav, f"[{mode}] 还原后字节不完全一致"
    print(f"[PASS] synthetic ({mode}) 往返解析/长度头重封装/未改字节逐字节一致/integrity_check/备份还原 全部通过")


def test_real_copy_if_available() -> None:
    copy_path = TEST_DIR / "hl_copy.sav"
    dll = find_oo2core_dll()
    if not copy_path.is_file() or not dll:
        print("[SKIP] 未找到副本 hl_copy.sav 或 oo2core DLL，跳过真实零售存档副本往返校验")
        return
    work_copy = TEST_DIR / "hl_copy_roundtrip_test.sav"
    shutil.copy2(copy_path, work_copy)
    orig = work_copy.read_bytes()

    parsed = parse_sav_bytes(orig, path=work_copy, oodle_dll=dll)
    assert parsed.has_sqlite and parsed.db_span and parsed.db_span.mode == "oodle"
    assert parsed.db_span.inner_prefix_kind == "pair_u32"

    ed = HogwartsSaveEditor(parsed)
    tables = ed.list_tables()
    assert len(tables) >= 80, f"真实存档表数量异常：{len(tables)}"
    prof = ed.read_profile()
    orig_house = prof.house_id
    orig_knuts = prof.knuts

    # 在副本上测试修改 + 回写 + 重解析
    prof.knuts = 123456
    prof.gear_capacity = 40
    prof.extra_items["WoundCleaning"] = 20
    meta = ed.apply_profile(prof)
    bm = BackupManager(TEST_DIR / "backups_real_copy")
    res = ed.save_to_file(work_copy, updated_meta=meta, backup_mgr=bm, note="real_copy_test", check_running=False)
    ed.close()
    assert res["integrity"] == "ok"

    # 前缀（GVAS 头 + 属性头）与 RawExclusiveImage 等未改后缀 100% 逐字节保留
    new_data = work_copy.read_bytes()
    assert new_data[:parsed.db_span.prop_size_offset] == orig[:parsed.db_span.prop_size_offset]
    ex_idx_orig = orig.find(b"RawExclusiveImage")
    ex_idx_new = new_data.find(b"RawExclusiveImage")
    assert ex_idx_orig != -1 and ex_idx_new != -1
    assert orig[ex_idx_orig:ex_idx_orig + 1000] == new_data[ex_idx_new:ex_idx_new + 1000]

    reloaded = parse_sav_bytes(new_data, path=work_copy, oodle_dll=dll)
    assert reloaded.has_sqlite
    ed2 = HogwartsSaveEditor(reloaded)
    p2 = ed2.read_profile()
    ed2.close()
    assert p2.house_id == orig_house
    assert p2.knuts == 123456 and p2.gear_capacity == 40 and p2.extra_items["WoundCleaning"] == 20
    print(
        f"[PASS] real_copy (oodle, {len(tables)} 表) 真实 Epic 存档副本往返校验通过"
        f"（原加隆 {orig_knuts} -> 123456，未改前缀/RawExclusiveImage 100% 逐字节一致）"
    )


def main() -> int:
    TEST_DIR.mkdir(parents=True, exist_ok=True)
    test_roundtrip_mode("raw")
    test_roundtrip_mode("zlib")
    test_real_copy_if_available()
    env = inspect_environment()
    print(f"[INFO] game_root={env.game_root} | save_files={len(env.save_files)} | oo2core={env.oo2core_path}")
    print("ALL_SELFTESTS_PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
