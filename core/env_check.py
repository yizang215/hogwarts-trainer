"""游戏运行状态、存档目录发现、FLiNG/WeMod 检测与 Oodle 运行库探测。"""

from __future__ import annotations

import ctypes
import datetime
import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


GAME_PROCESS_NAMES = ("HogwartsLegacy.exe",)
KNOWN_GAME_ROOTS = [
    r"D:\epic\game\HogwartsLegacy",
    r"C:\Program Files\Epic Games\HogwartsLegacy",
    r"D:\Steam\steamapps\common\Hogwarts Legacy",
    r"C:\Program Files (x86)\Steam\steamapps\common\Hogwarts Legacy",
]


@dataclass
class EnvReport:
    game_running: bool = False
    running_pids: list[str] = field(default_factory=list)
    save_dirs: list[Path] = field(default_factory=list)
    save_files: list[Path] = field(default_factory=list)
    game_root: Path | None = None
    game_exe_info: dict[str, str] = field(default_factory=dict)
    fling_info: dict[str, str] = field(default_factory=dict)
    oo2core_path: Path | None = None
    notes: list[str] = field(default_factory=list)


def check_game_running() -> tuple[bool, list[str]]:
    """无窗口检测 HogwartsLegacy.exe 是否运行。"""
    pids: list[str] = []
    try:
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        for name in GAME_PROCESS_NAMES:
            r = subprocess.run(
                ["tasklist", "/FI", f"IMAGENAME eq {name}", "/FO", "CSV", "/NH"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=5,
                creationflags=creationflags,
            )
            for line in r.stdout.splitlines():
                line = line.strip()
                if line.lower().startswith(f'"{name.lower()}"'):
                    parts = [p.strip('"') for p in line.split('","')]
                    if len(parts) >= 2:
                        pids.append(f"{parts[0]} (PID {parts[1]})")
    except Exception:
        pass
    return bool(pids), pids


def discover_save_dirs() -> list[Path]:
    """扫描所有可能的 Hogwarts Legacy / Phoenix 存档目录（含 Epic 无空格版与 Steam 有空格版）。"""
    la = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    candidates = [
        Path(la) / "HogwartsLegacy" / "Saved" / "SaveGames",
        Path(la) / "Hogwarts Legacy" / "Saved" / "SaveGames",
        Path(la) / "Phoenix" / "Saved" / "SaveGames",
    ]
    found: list[Path] = []
    for c in candidates:
        if c.exists():
            found.append(c)
    return found


def discover_save_files(extra_dirs: list[Path] | None = None) -> list[Path]:
    """收集存档目录内所有角色槽 .sav 文件（HL-*.sav 优先排前）。"""
    dirs = discover_save_dirs()
    if extra_dirs:
        for d in extra_dirs:
            if d.exists() and d not in dirs:
                dirs.append(d)
    files: list[Path] = []
    for d in dirs:
        for p in sorted(d.rglob("*.sav")):
            if p.is_file():
                files.append(p)
    # 角色存档 HL-*.sav 排在最前
    files.sort(key=lambda p: (0 if p.name.upper().startswith("HL-") else 1, p.name.lower()))
    return files


def _read_pe_version_info(exe_path: Path) -> dict[str, str]:
    """纯 Windows API 读取 PE FileVersion / Description / CompanyName，无子进程弹窗。"""
    info = {
        "path": str(exe_path),
        "size": str(exe_path.stat().st_size),
        "mtime": datetime.datetime.fromtimestamp(exe_path.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
        "file_version": "",
        "product_version": "",
        "description": "",
        "company": "",
    }
    if os.name != "nt":
        return info
    try:
        ver = ctypes.windll.version
        size = ver.GetFileVersionInfoSizeW(str(exe_path), None)
        if not size:
            return info
        buf = ctypes.create_string_buffer(size)
        if not ver.GetFileVersionInfoW(str(exe_path), 0, size, buf):
            return info
        lp = ctypes.c_void_p()
        lplen = ctypes.c_uint(0)
        if ver.VerQueryValueW(buf, r"\VarFileInfo\Translation", ctypes.byref(lp), ctypes.byref(lplen)) and lplen.value >= 4:
            lang, codepage = ctypes.cast(lp, ctypes.POINTER(ctypes.c_ushort * 2)).contents
            sub_prefix = rf"\StringFileInfo\{lang:04x}{codepage:04x}"
        else:
            sub_prefix = r"\StringFileInfo\040904b0"
        mapping = {
            "FileVersion": "file_version",
            "ProductVersion": "product_version",
            "FileDescription": "description",
            "CompanyName": "company",
        }
        for key, dst_key in mapping.items():
            vp = ctypes.c_void_p()
            vlen = ctypes.c_uint(0)
            if ver.VerQueryValueW(buf, f"{sub_prefix}\\{key}", ctypes.byref(vp), ctypes.byref(vlen)) and vlen.value:
                val = ctypes.wstring_at(vp, vlen.value).rstrip("\x00").strip()
                info[dst_key] = val
    except Exception:
        pass
    return info


def _parse_epic_build_version(game_root: Path) -> str:
    """只读读取 Epic .egstore/*.manifest 中的 BuildVersion 字符串。"""
    import struct
    import zlib

    eg = game_root / ".egstore"
    if not eg.exists():
        return ""
    for mf in eg.glob("*.manifest"):
        try:
            data = mf.read_bytes()
            if len(data) < 41:
                continue
            magic, hdr_size, _uncomp, _comp, _sha, stored_as, _ver = struct.unpack_from("<IIII20sBI", data, 0)
            if magic != 0x44BEC00C:
                continue
            body = zlib.decompress(data[hdr_size:]) if (stored_as & 1) else data[hdr_size:]
            idx = body.find(b"HogwartsLegacy.exe")
            if idx != -1:
                # Forward-scan printable digits token right before exe name
                chunk = body[max(0, idx - 32):idx]
                digits = []
                cur = bytearray()
                for b in chunk:
                    if 48 <= b <= 57:
                        cur.append(b)
                    else:
                        if len(cur) >= 5:
                            digits.append(cur.decode("ascii"))
                        cur.clear()
                if len(cur) >= 5:
                    digits.append(cur.decode("ascii"))
                if digits:
                    return digits[-1]
        except Exception:
            pass
    return ""


def find_oo2core_dll(extra_hint: Path | None = None) -> Path | None:
    """探测本机已存在的 oo2core_9/8_win64.dll（绝不捆绑闭源 DLL）。"""
    env_p = os.environ.get("OODLE_DLL_PATH")
    candidates: list[Path] = []
    if extra_hint:
        candidates.append(Path(extra_hint))
    if env_p:
        candidates.append(Path(env_p))

    here = Path(__file__).resolve().parent.parent
    for name in ("oo2core_9_win64.dll", "oo2core_8_win64.dll"):
        candidates.append(Path.cwd() / name)
        candidates.append(here / name)

    # 常见游戏目录（已知包含 oo2core）
    common_dirs = [
        Path(r"D:\epic\game\HogwartsLegacy\Phoenix\Binaries\Win64"),
        Path(r"D:\Steam\steamapps\common\Mass Effect Legendary Edition\Game\ME1\Binaries\Win64"),
        Path(r"D:\Steam\steamapps\common\Mass Effect Legendary Edition\Game\ME2\Binaries\Win64"),
        Path(r"D:\Steam\steamapps\common\Mass Effect Legendary Edition\Game\ME3\Binaries\Win64"),
        Path(r"C:\Program Files (x86)\Steam\steamapps\common\Mass Effect Legendary Edition\Game\ME1\Binaries\Win64"),
    ]
    for d in common_dirs:
        for name in ("oo2core_9_win64.dll", "oo2core_8_win64.dll"):
            candidates.append(d / name)

    for c in candidates:
        try:
            if c.is_file():
                return c.resolve()
        except Exception:
            pass
    return None


def inspect_environment(game_root_hint: Path | None = None) -> EnvReport:
    report = EnvReport()
    running, pids = check_game_running()
    report.game_running = running
    report.running_pids = pids
    report.save_dirs = discover_save_dirs()
    report.save_files = discover_save_files()
    report.oo2core_path = find_oo2core_dll()

    roots = ([game_root_hint] if game_root_hint else []) + [Path(r) for r in KNOWN_GAME_ROOTS]
    for r in roots:
        if r and r.exists():
            report.game_root = r
            break

    if report.game_root:
        main_exe = report.game_root / "Phoenix" / "Binaries" / "Win64" / "HogwartsLegacy.exe"
        launcher_exe = report.game_root / "HogwartsLegacy.exe"
        target_exe = main_exe if main_exe.is_file() else (launcher_exe if launcher_exe.is_file() else None)
        if target_exe:
            report.game_exe_info = _read_pe_version_info(target_exe)
            epic_build = _parse_epic_build_version(report.game_root)
            if epic_build:
                report.game_exe_info["epic_build"] = epic_build
            report.game_exe_info["platform"] = "Epic" if (report.game_root / ".egstore").exists() else "Steam/Other"

        # 检测目录内 FLiNG / WeMod 修改器文件
        for pat in ("*FLiNG*.exe", "*Trainer*.exe"):
            for f in report.game_root.glob(pat):
                vi = _read_pe_version_info(f)
                is_wemod = "wemod" in (vi.get("company", "") + vi.get("description", "")).lower()
                vi["kind"] = "WeMod 安装引导包（非独立 FLiNG 单文件）" if is_wemod else "独立修改器程序"
                report.fling_info = vi
                break
            if report.fling_info:
                break

    if not report.save_files:
        report.notes.append("未在默认 SaveGames 目录检测到 .sav 存档，可手动点击“打开 .sav”选择任意存档文件。")
    if report.oo2core_path:
        report.notes.append(f"已自动探测到本机 Oodle 运行库：{report.oo2core_path.name}，可直接读写零售版压缩存档。")
    else:
        report.notes.append("未探测到 oo2core_9/8_win64.dll：当前可完整读写未压缩/zlib 样本及零售版 GVAS 尾部角色元数据；如需解压零售版 Oodle 块，请在设置中指定本机 DLL 路径。")
    if report.fling_info.get("kind", "").startswith("WeMod"):
        report.notes.append("提示：游戏目录内名为 FLiNG 的文件实为 WeMod Setup v" + (report.fling_info.get("file_version") or "?") + " 在线安装引导包，并非 931 KB 独立版 FLiNG 修改器。")
    return report
