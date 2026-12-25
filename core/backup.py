"""SHA256 隔离备份与一键还原管理器。"""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import shutil
from pathlib import Path
from typing import Any


def default_backup_root() -> Path:
    la = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(la) / "HogwartsTrainer" / "backups"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


class BackupManager:
    """管理带 manifest.json 校验清单的 SHA256 隔离备份。"""

    def __init__(self, backup_root: Path | None = None) -> None:
        self.root = Path(backup_root) if backup_root else default_backup_root()
        self.root.mkdir(parents=True, exist_ok=True)
        self.manifest_path = self.root / "manifest.json"

    def load_manifest(self) -> list[dict[str, Any]]:
        if not self.manifest_path.exists():
            return []
        try:
            data = json.loads(self.manifest_path.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except Exception:
            return []

    def _save_manifest(self, items: list[dict[str, Any]]) -> None:
        tmp = self.manifest_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self.manifest_path)

    def create_backup(self, sav_path: Path, note: str = "写前自动备份") -> dict[str, Any]:
        sav_path = Path(sav_path).resolve()
        if not sav_path.is_file():
            raise FileNotFoundError(f"待备份存档不存在：{sav_path}")
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        entry_dir = self.root / f"{ts}_{sav_path.stem}"
        entry_dir.mkdir(parents=True, exist_ok=True)
        backup_file = entry_dir / sav_path.name
        shutil.copy2(sav_path, backup_file)
        digest = sha256_file(backup_file)
        entry = {
            "id": entry_dir.name,
            "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "source_path": str(sav_path),
            "backup_file": str(backup_file),
            "file_name": sav_path.name,
            "size_bytes": backup_file.stat().st_size,
            "sha256": digest,
            "note": note,
        }
        items = self.load_manifest()
        items.insert(0, entry)
        self._save_manifest(items)
        return entry

    def verify_backup(self, entry_id: str) -> tuple[bool, str]:
        for it in self.load_manifest():
            if it.get("id") == entry_id:
                bp = Path(it["backup_file"])
                if not bp.is_file():
                    return False, f"备份文件缺失：{bp}"
                actual = sha256_file(bp)
                if actual != it["sha256"]:
                    return False, f"SHA256 校验失败：期望 {it['sha256']}，实际 {actual}"
                return True, f"校验通过（SHA256: {actual[:16]}...）"
        return False, f"未找到备份记录：{entry_id}"

    def restore_backup(self, entry_id: str, target_path: Path | None = None) -> tuple[bool, str]:
        items = self.load_manifest()
        found = next((it for it in items if it.get("id") == entry_id), None)
        if not found:
            return False, f"未找到备份记录：{entry_id}"
        bp = Path(found["backup_file"])
        if not bp.is_file():
            return False, f"备份文件缺失：{bp}"
        actual = sha256_file(bp)
        if actual != found["sha256"]:
            return False, f"SHA256 校验失败，已中止还原：期望 {found['sha256']}，实际 {actual}"
        dst = Path(target_path) if target_path else Path(found["source_path"])
        dst.parent.mkdir(parents=True, exist_ok=True)
        tmp = dst.with_suffix(dst.suffix + ".restore_tmp")
        shutil.copy2(bp, tmp)
        os.replace(tmp, dst)
        restored_sha = sha256_file(dst)
        if restored_sha != found["sha256"]:
            return False, "还原后 SHA256 不一致，请手动检查。"
        return True, f"已成功还原至 {dst}（SHA256 一致：{restored_sha[:16]}...）"
