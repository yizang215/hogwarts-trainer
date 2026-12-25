"""霍格沃茨之遗业务层存档编辑器（基于实机 PhoenixShipData 84 表结构）。"""

from __future__ import annotations

import os
import sqlite3
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .backup import BackupManager
from .env_check import check_game_running
from .gvas_sqlite import (
    ParsedSave,
    SaveParseError,
    parse_sav_bytes,
    rebuild_sav_bytes,
    verify_sqlite_integrity,
)
from .item_catalog import ITEM_MAP, MATERIAL_IDS, PLANT_IDS, POTION_IDS


@dataclass
class CharacterProfile:
    first_name: str = ""
    last_name: str = ""
    house_id: str = "Gryffindor"
    gender_rig: str = "Female"
    level: int = 1
    experience_points: int = 0
    talent_points: int = 0
    knuts: int = 0
    gear_capacity: int = 20
    focus: float = 100.0
    year: str = "5"
    # 实机键位记录，方便写回时保持原 DataOwner/DataName 不新增冗余键
    _exp_owner: str = "ExperienceManager"
    _exp_name: str = "ExperiencePoints"
    _talent_owner: str = "Player"
    _talent_name: str = "TalentPoints"
    _cap_owner: str = "Player0"
    _cap_name: str = "BaseInventoryCapacity"
    extra_items: dict[str, int] = field(default_factory=dict)


def level_to_min_xp(level: int, base: int = 500, mult: int = 16) -> int:
    """按游戏 MiscDataDynamic (LevelUpBase=500, LevelUpMult=16) 近似换算等级经验下限。"""
    lv = max(1, min(40, int(level)))
    if lv <= 1:
        return 0
    # 累积经验估算公式（递增曲线）
    total = 0
    for i in range(1, lv):
        total += base + (i - 1) * mult * 8
    return total


def xp_to_level(xp: int, base: int = 500, mult: int = 16) -> int:
    total = 0
    for lv in range(1, 40):
        need = base + (lv - 1) * mult * 8
        if xp < total + need:
            return lv
        total += need
    return 40


class HogwartsSaveEditor:
    """封装临时 SQLite 读写会话、备份与原子安全落盘。"""

    def __init__(self, parsed: ParsedSave) -> None:
        self.parsed = parsed
        self._tmp_db: Path | None = None
        self._conn: sqlite3.Connection | None = None
        if parsed.has_sqlite and parsed.db_span:
            self._mount_sqlite(parsed.db_span.raw_sqlite_bytes)

    def _mount_sqlite(self, db_bytes: bytes) -> None:
        self.close()
        fd, tmp = tempfile.mkstemp(prefix="hl_edit_", suffix=".sqlite")
        os.close(fd)
        p = Path(tmp)
        p.write_bytes(db_bytes)
        self._tmp_db = p
        self._conn = sqlite3.connect(str(p))

    def close(self) -> None:
        if self._conn is not None:
            try:
                self._conn.close()
            except Exception:
                pass
            self._conn = None
        if self._tmp_db is not None:
            try:
                if self._tmp_db.exists():
                    self._tmp_db.unlink()
            except OSError:
                pass
            self._tmp_db = None

    def __del__(self) -> None:
        self.close()

    @property
    def has_db(self) -> bool:
        return self._conn is not None

    def _require_db(self) -> sqlite3.Connection:
        if self._conn is None:
            err = self.parsed.db_span.error if self.parsed.db_span else "未找到内嵌数据库"
            raise SaveParseError(f"当前存档未挂载内嵌 SQLite：{err}")
        return self._conn

    def list_tables(self) -> list[tuple[str, int]]:
        con = self._require_db()
        names = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        out: list[tuple[str, int]] = []
        for n in names:
            try:
                cnt = con.execute(f'SELECT COUNT(*) FROM "{n}"').fetchone()[0]
            except Exception:
                cnt = -1
            out.append((n, int(cnt)))
        return out

    def read_table(self, table_name: str, limit: int = 500) -> tuple[list[str], list[tuple[Any, ...]]]:
        con = self._require_db()
        safe = table_name.replace('"', '""')
        cur = con.execute(f'SELECT * FROM "{safe}" LIMIT ?', (int(limit),))
        cols = [d[0] for d in cur.description] if cur.description else []
        rows = cur.fetchall()
        return cols, rows

    def execute_sql_safe(self, sql: str) -> tuple[list[str], list[tuple[Any, ...]], int]:
        """执行单条 SQL（用于高级面板只读查询或受控更新）。"""
        con = self._require_db()
        cur = con.execute(sql)
        if cur.description:
            cols = [d[0] for d in cur.description]
            return cols, cur.fetchall(), 0
        con.commit()
        return [], [], cur.rowcount

    def update_table_cell(self, table_name: str, rowid_or_pk: dict[str, Any], col: str, new_val: Any) -> int:
        con = self._require_db()
        safe_t = table_name.replace('"', '""')
        safe_c = col.replace('"', '""')
        where_parts = []
        params: list[Any] = [new_val]
        for k, v in rowid_or_pk.items():
            sk = k.replace('"', '""')
            if v is None:
                where_parts.append(f'"{sk}" IS NULL')
            else:
                where_parts.append(f'"{sk}" = ?')
                params.append(v)
        sql = f'UPDATE "{safe_t}" SET "{safe_c}" = ? WHERE ' + " AND ".join(where_parts)
        cur = con.execute(sql, params)
        con.commit()
        return cur.rowcount

    def get_table_pk_columns(self, table_name: str) -> list[str]:
        con = self._require_db()
        safe_t = table_name.replace('"', '""')
        info = con.execute(f'PRAGMA table_info("{safe_t}")').fetchall()
        pks = sorted((r[5], r[1]) for r in info if r[5] > 0)
        return [name for _, name in pks]

    def _get_misc(self, owner: str, name: str) -> str | None:
        con = self._require_db()
        if not self._has_table("MiscDataDynamic"):
            return None
        row = con.execute(
            "SELECT DataValue FROM MiscDataDynamic WHERE DataOwner = ? AND DataName = ? COLLATE NOCASE",
            (owner, name),
        ).fetchone()
        return str(row[0]) if row else None

    def _set_misc(self, owner: str, name: str, value: str) -> None:
        con = self._require_db()
        if not self._has_table("MiscDataDynamic"):
            raise SaveParseError("数据库缺少 MiscDataDynamic 表。")
        con.execute(
            "INSERT OR REPLACE INTO MiscDataDynamic (DataOwner, DataName, DataValue) VALUES (?, ?, ?)",
            (owner, name, str(value)),
        )

    def _has_table(self, table_name: str) -> bool:
        con = self._require_db()
        r = con.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name = ? COLLATE NOCASE",
            (table_name,),
        ).fetchone()
        return bool(r)

    def _get_item_count(self, item_id: str, holder_id: str | None = None, character_id: str = "Player0") -> int:
        con = self._require_db()
        if not self._has_table("InventoryDynamic"):
            return 0
        hid = holder_id or (ITEM_MAP[item_id][2] if item_id in ITEM_MAP else None)
        if hid:
            row = con.execute(
                "SELECT SUM(Count) FROM InventoryDynamic "
                "WHERE CharacterID = ? AND HolderID = ? AND ItemID = ? COLLATE NOCASE",
                (character_id, hid, item_id),
            ).fetchone()
            return int(row[0]) if row and row[0] is not None else 0
        row = con.execute(
            "SELECT SUM(Count) FROM InventoryDynamic WHERE CharacterID = ? AND ItemID = ? COLLATE NOCASE",
            (character_id, item_id),
        ).fetchone()
        return int(row[0]) if row and row[0] is not None else 0

    def get_player_inventory_rows(self) -> list[dict[str, Any]]:
        con = self._require_db()
        if not self._has_table("InventoryDynamic"):
            return []
        cur = con.execute(
            "SELECT CharacterID, HolderID, SlotNumber, ItemID, Variation, Count "
            "FROM InventoryDynamic WHERE CharacterID = 'Player0' ORDER BY HolderID, SlotNumber"
        )
        rows = []
        for cid, hid, slot, iid, var, cnt in cur.fetchall():
            cn_name = ITEM_MAP[iid][0] if iid in ITEM_MAP else ""
            rows.append({
                "character_id": cid,
                "holder_id": hid,
                "slot": slot,
                "item_id": iid or "",
                "variation": var or "",
                "count": int(cnt or 0),
                "cn_name": cn_name,
            })
        return rows

    def set_item_count(self, item_id: str, count: int, holder_id: str | None = None, character_id: str = "Player0") -> None:
        con = self._require_db()
        if not self._has_table("InventoryDynamic"):
            raise SaveParseError("数据库缺少 InventoryDynamic 表。")
        target_count = max(0, int(count))
        hid = holder_id or (ITEM_MAP[item_id][2] if item_id in ITEM_MAP else "ResourceInventory")
        existing = con.execute(
            "SELECT HolderID, SlotNumber FROM InventoryDynamic "
            "WHERE CharacterID = ? AND HolderID = ? AND ItemID = ? COLLATE NOCASE ORDER BY SlotNumber LIMIT 1",
            (character_id, hid, item_id),
        ).fetchone()
        if existing:
            con.execute(
                "UPDATE InventoryDynamic SET Count = ? WHERE CharacterID = ? AND HolderID = ? AND SlotNumber = ?",
                (target_count, character_id, existing[0], existing[1]),
            )
            return
        # 若存档内没有对应物品且 count==0，则无需插入空行以免污染背包槽位
        if target_count == 0:
            return
        # 不存在则自动分配该 HolderID 下最小空闲 SlotNumber
        max_slot_row = con.execute(
            "SELECT MAX(SlotNumber) FROM InventoryDynamic WHERE CharacterID = ? AND HolderID = ?",
            (character_id, hid),
        ).fetchone()
        next_slot = (int(max_slot_row[0]) + 1) if max_slot_row and max_slot_row[0] is not None else 0
        # 兼容极简合成表与官方 10 列完整表
        cols = {r[1].lower() for r in con.execute('PRAGMA table_info("InventoryDynamic")').fetchall()}
        if "stolen" in cols and "updateTime".lower() in cols:
            con.execute(
                "INSERT INTO InventoryDynamic "
                "(CharacterID, HolderID, SlotNumber, ItemID, Variation, Count, Stolen, UniqueItem, KeepOnReset, UpdateTime) "
                "VALUES (?, ?, ?, ?, NULL, ?, 0, 0, 0, 0)",
                (character_id, hid, next_slot, item_id, target_count),
            )
        else:
            con.execute(
                "INSERT INTO InventoryDynamic (CharacterID, HolderID, SlotNumber, ItemID, Count) VALUES (?, ?, ?, ?, ?)",
                (character_id, hid, next_slot, item_id, target_count),
            )

    def _find_first_misc(self, candidates: list[tuple[str, str]]) -> tuple[str, str, str | None]:
        for owner, name in candidates:
            val = self._get_misc(owner, name)
            if val is not None:
                return owner, name, val
        return candidates[0][0], candidates[0][1], None

    def read_profile(self) -> CharacterProfile:
        prof = CharacterProfile()
        if not self.has_db:
            # 退化：仅从尾部 GVAS 元数据读取姓名与学院
            full = str(self.parsed.metadata.get("CharacterName", ""))
            parts = full.split(" ", 1)
            prof.first_name = parts[0] if parts else ""
            prof.last_name = parts[1] if len(parts) > 1 else ""
            prof.house_id = str(self.parsed.metadata.get("CharacterHouse", "Gryffindor"))
            return prof

        prof.first_name = self._get_misc("Player", "PlayerFirstName") or ""
        prof.last_name = self._get_misc("Player", "PlayerLastName") or ""
        if not prof.first_name and not prof.last_name:
            full = str(self.parsed.metadata.get("CharacterName", ""))
            parts = full.split(" ", 1)
            prof.first_name = parts[0] if parts else ""
            prof.last_name = parts[1] if len(parts) > 1 else ""

        prof.house_id = self._get_misc("Player", "HouseID") or str(self.parsed.metadata.get("CharacterHouse", "Gryffindor"))
        prof.gender_rig = self._get_misc("Player", "GenderRig") or "Female"
        prof.year = self._get_misc("Player", "Year") or "5"
        try:
            prof.focus = float(self._get_misc("Player", "Focus") or 100.0)
        except ValueError:
            prof.focus = 100.0

        base_str = self._get_misc("ExperienceManager", "LevelUpBase")
        mult_str = self._get_misc("ExperienceManager", "LevelUpMult")
        base = int(base_str) if base_str and base_str.lstrip("-").isdigit() else 500
        mult = int(mult_str) if mult_str and mult_str.lstrip("-").isdigit() else 16

        eo, en, ev = self._find_first_misc([
            ("ExperienceManager", "ExperiencePoints"),
            ("Player", "ExperiencePoints"),
            ("Player0", "ExperiencePoints"),
        ])
        prof._exp_owner, prof._exp_name = eo, en
        if ev is not None:
            try:
                prof.experience_points = int(float(ev))
            except ValueError:
                prof.experience_points = 0
        prof.level = xp_to_level(prof.experience_points, base=base, mult=mult)

        # 显式 Level 键优先（如合成样本或 PlayerStatsDynamic）
        lv_str = self._get_misc("Player", "Level")
        if lv_str and lv_str.isdigit():
            prof.level = int(lv_str)

        to, tn, tv = self._find_first_misc([
            ("Player", "TalentPoints"),
            ("Player", "PerkPoints"),
            ("Player0", "PerkPoints"),
            ("PerkManager", "PerkPoints"),
        ])
        prof._talent_owner, prof._talent_name = to, tn
        if tv is not None:
            try:
                prof.talent_points = int(float(tv))
            except ValueError:
                prof.talent_points = 0

        co, cn, cv = self._find_first_misc([
            ("Player0", "BaseInventoryCapacity"),
            ("Player", "GearInventoryCapacity"),
            ("Player0", "GearInventoryCapacity"),
        ])
        prof._cap_owner, prof._cap_name = co, cn
        if cv is not None:
            try:
                prof.gear_capacity = int(float(cv))
            except ValueError:
                prof.gear_capacity = 20

        prof.knuts = self._get_item_count("Knuts")
        for iid in POTION_IDS + PLANT_IDS + MATERIAL_IDS:
            prof.extra_items[iid] = self._get_item_count(iid)
        return prof

    def apply_profile(
        self,
        prof: CharacterProfile,
        sync_level_stat: bool = True,
    ) -> dict[str, str]:
        """将角色属性写回临时 SQLite，并返回需同步到 GVAS 尾部元数据的字段。"""
        con = self._require_db()
        self._set_misc("Player", "PlayerFirstName", prof.first_name)
        self._set_misc("Player", "PlayerLastName", prof.last_name)
        self._set_misc("Player", "HouseID", prof.house_id)
        self._set_misc("Player", "Focus", f"{prof.focus:.1f}")
        self._set_misc(prof._exp_owner, prof._exp_name, str(int(prof.experience_points)))
        if sync_level_stat and self._get_misc("Player", "Level") is not None:
            self._set_misc("Player", "Level", str(int(prof.level)))
        self._set_misc(prof._talent_owner, prof._talent_name, str(int(prof.talent_points)))
        self._set_misc(prof._cap_owner, prof._cap_name, str(int(prof.gear_capacity)))

        self.set_item_count("Knuts", int(prof.knuts), holder_id="ResourceInventory")
        for iid, cnt in prof.extra_items.items():
            self.set_item_count(iid, int(cnt))

        con.commit()
        full_name = f"{prof.first_name} {prof.last_name}".strip()
        return {
            "CharacterName": full_name,
            "CharacterHouse": prof.house_id,
        }

    def export_sqlite_bytes(self) -> bytes:
        con = self._require_db()
        con.commit()
        assert self._tmp_db is not None
        return self._tmp_db.read_bytes()

    def batch_fill_category(self, category: str, target_count: int) -> int:
        """批量设置魔药/植物/材料库存数量。"""
        mapping = {
            "potions": POTION_IDS,
            "plants": PLANT_IDS,
            "materials": MATERIAL_IDS,
        }
        ids = mapping.get(category, [])
        for iid in ids:
            self.set_item_count(iid, int(target_count))
        con = self._require_db()
        con.commit()
        return len(ids)

    def save_to_file(
        self,
        target_path: Path | None = None,
        updated_meta: dict[str, str] | None = None,
        backup_mgr: BackupManager | None = None,
        note: str = "保存修改前强制备份",
        check_running: bool = True,
    ) -> dict[str, Any]:
        """执行完整安全写入流水线：
        1. 游戏运行状态检查（运行中禁写防损坏）
        2. 写前强制 SHA256 隔离备份
        3. SQLite 导出 + PRAGMA integrity_check
        4. 无损重封装 GVAS + RawDatabaseImage（严格更新长度头）
        5. 内存重解析 + 写盘原子替换 + 写盘后再次重解析校验
        """
        dst = Path(target_path) if target_path else self.parsed.path
        if dst is None:
            raise SaveParseError("未指定输出存档路径。")

        if check_running:
            running, pids = check_game_running()
            if running:
                raise SaveParseError(
                    f"检测到游戏正在运行（{', '.join(pids)}），已禁止写入存档以防文件损坏！请先完全退出游戏。"
                )

        backup_entry = None
        if dst.is_file() and backup_mgr is not None:
            backup_entry = backup_mgr.create_backup(dst, note=note)

        db_bytes = self.export_sqlite_bytes()
        ok, chk_msg = verify_sqlite_integrity(db_bytes)
        if not ok:
            raise SaveParseError(f"导出 SQLite 未通过 integrity_check：{chk_msg}")

        rebuilt = rebuild_sav_bytes(self.parsed, db_bytes, updated_meta=updated_meta)

        dst.parent.mkdir(parents=True, exist_ok=True)
        tmp_dst = dst.with_suffix(dst.suffix + ".save_tmp")
        tmp_dst.write_bytes(rebuilt)
        os.replace(tmp_dst, dst)

        # 写盘后再次从磁盘读取并重解析校验
        disk_parsed = parse_sav_bytes(dst.read_bytes(), path=dst, oodle_dll=self.parsed.oodle_dll)
        if not disk_parsed.has_sqlite or not disk_parsed.db_span:
            raise SaveParseError("落盘后重解析失败，请立即使用备份还原！")
        ok_disk, msg_disk = verify_sqlite_integrity(disk_parsed.db_span.raw_sqlite_bytes)
        if not ok_disk:
            raise SaveParseError(f"落盘后 PRAGMA integrity_check 失败：{msg_disk}")

        self.parsed = disk_parsed
        return {
            "path": str(dst),
            "size_bytes": len(rebuilt),
            "integrity": "ok",
            "mode": disk_parsed.db_span.mode,
            "backup": backup_entry,
        }
