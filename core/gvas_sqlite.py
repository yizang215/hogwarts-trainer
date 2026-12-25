"""UE4 GVAS 解析器与 RawDatabaseImage 无损抽取/重封装引擎。

支持三种内嵌数据库载荷模式：
1. raw   : 直接内嵌 SQLite format 3（或 8 字节长度前缀 + SQLite）
2. zlib  : UE4 0x9E2A83C1 分块容器 + zlib 压缩（零外部依赖）
3. oodle : UE4 0x9E2A83C1 分块容器 + Oodle Kraken 压缩（自动调用本机 oo2core_9/8_win64.dll）

严守铁律：未修改区域（GVAS 头、非目标属性、尾部）100% 逐字节原样保留！
"""

from __future__ import annotations

import ctypes
import os
import sqlite3
import struct
import tempfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

GVAS_MAGIC = b"GVAS"
SQLITE_MAGIC = b"SQLite format 3\x00"
PACKAGE_FILE_TAG = 0x9E2A83C1
DEFAULT_BLOCK_SIZE = 131072  # 128 KiB, 与零售版 HL-00-00.sav 实测一致


class SaveParseError(RuntimeError):
    """GVAS 或内嵌 SQLite 解析/校验异常。"""


class OodleCodec:
    """动态加载本机已安装的 oo2core_9/8_win64.dll（绝不捆绑闭源 DLL）。"""

    def __init__(self, dll_path: Path) -> None:
        self.dll_path = Path(dll_path)
        if not self.dll_path.is_file():
            raise SaveParseError(f"Oodle DLL 不存在：{self.dll_path}")
        self._lib = ctypes.cdll.LoadLibrary(str(self.dll_path))
        self._lib.OodleLZ_Decompress.argtypes = [
            ctypes.c_void_p, ctypes.c_int64,
            ctypes.c_void_p, ctypes.c_int64,
            ctypes.c_int, ctypes.c_int, ctypes.c_int,
            ctypes.c_void_p, ctypes.c_int64,
            ctypes.c_void_p, ctypes.c_void_p,
            ctypes.c_void_p, ctypes.c_int64,
            ctypes.c_int,
        ]
        self._lib.OodleLZ_Decompress.restype = ctypes.c_int64

        self._lib.OodleLZ_Compress.argtypes = [
            ctypes.c_int,
            ctypes.c_void_p, ctypes.c_int64,
            ctypes.c_void_p, ctypes.c_int,
            ctypes.c_void_p, ctypes.c_void_p,
            ctypes.c_void_p, ctypes.c_void_p,
            ctypes.c_int64,
        ]
        self._lib.OodleLZ_Compress.restype = ctypes.c_int64

    def decompress(self, comp: bytes, uncomp_len: int) -> bytes:
        out = ctypes.create_string_buffer(uncomp_len)
        res = self._lib.OodleLZ_Decompress(
            comp, len(comp), out, uncomp_len, 1, 0, 0, None, 0, None, None, None, 0, 3
        )
        if res != uncomp_len:
            raise SaveParseError(f"Oodle 解压失败：返回 {res}，期望 {uncomp_len}")
        return out.raw

    def compress(self, raw: bytes, compressor: int = 8, level: int = 4) -> bytes:
        # Kraken = 8, Normal = 4 (实测与零售版 0x8C 0x06 块头一致)
        buf = ctypes.create_string_buffer(len(raw) + 65536)
        res = self._lib.OodleLZ_Compress(
            compressor, raw, len(raw), buf, level, None, None, None, None, 0
        )
        if res <= 0:
            raise SaveParseError(f"Oodle 压缩失败：返回 {res}")
        return buf.raw[:res]


def read_fstring(buf: bytes, pos: int) -> tuple[str, int]:
    """读取 UE4 FString（int32 长度 + 字符串 + 结尾 \\0）。"""
    if pos + 4 > len(buf):
        raise SaveParseError(f"读取 FString 长度越界 @{pos}")
    n = struct.unpack_from("<i", buf, pos)[0]
    pos += 4
    if n == 0:
        return "", pos
    if n > 0:
        if pos + n > len(buf):
            raise SaveParseError(f"读取 FString 内容越界 @{pos} len={n}")
        s = buf[pos:pos + n - 1].decode("utf-8", errors="replace")
        return s, pos + n
    # UTF-16LE
    char_cnt = -n
    byte_len = char_cnt * 2
    if pos + byte_len > len(buf):
        raise SaveParseError(f"读取 UTF-16 FString 越界 @{pos} len={byte_len}")
    s = buf[pos:pos + byte_len - 2].decode("utf-16-le", errors="replace")
    return s, pos + byte_len


def encode_fstring(s: str) -> bytes:
    """将字符串编码为 UE4 FString（纯 ASCII 用 UTF-8，含非 ASCII 用 UTF-16LE）。"""
    if not s:
        return struct.pack("<i", 0)
    try:
        raw = s.encode("ascii") + b"\x00"
        return struct.pack("<i", len(raw)) + raw
    except UnicodeEncodeError:
        raw = s.encode("utf-16-le") + b"\x00\x00"
        return struct.pack("<i", -(len(raw) // 2)) + raw


def build_str_property_bytes(prop_name: str, value: str) -> bytes:
    """构造 UE4 StrProperty 二进制块（用于写入 GVAS 尾部元数据或合成测试）。"""
    fval = encode_fstring(value)
    return (
        encode_fstring(prop_name)
        + encode_fstring("StrProperty")
        + struct.pack("<Q", len(fval))
        + b"\x00"
        + fval
    )


def build_array_byte_property(prop_name: str, payload: bytes) -> bytes:
    """构造 UE4 ArrayProperty<ByteProperty> 二进制块。"""
    prop_size = len(payload) + 4  # int32 array length + payload bytes
    return (
        encode_fstring(prop_name)
        + encode_fstring("ArrayProperty")
        + struct.pack("<Q", prop_size)
        + encode_fstring("ByteProperty")
        + b"\x00"
        + struct.pack("<i", len(payload))
        + payload
    )


@dataclass
class GvasHeader:
    save_game_version: int
    package_version: int
    engine_major: int
    engine_minor: int
    engine_patch: int
    engine_build: int
    engine_branch: str
    save_class_name: str
    raw_header_end: int


@dataclass
class RawDbSpan:
    name: str
    prop_size_offset: int
    prop_size: int
    arr_len_offset: int
    arr_len: int
    payload_start: int
    payload_end: int
    mode: str  # "raw" | "zlib" | "oodle" | "unknown"
    block_size: int = DEFAULT_BLOCK_SIZE
    inner_prefix_kind: str = "none"  # "none" | "pair_u32" (len+4, len) | "single_u32"
    raw_sqlite_bytes: bytes = b""
    error: str = ""


@dataclass
class ParsedSave:
    path: Path | None
    raw_bytes: bytes
    header: GvasHeader
    db_span: RawDbSpan | None
    metadata: dict[str, Any] = field(default_factory=dict)
    oodle_dll: Path | None = None

    @property
    def has_sqlite(self) -> bool:
        return bool(self.db_span and self.db_span.raw_sqlite_bytes.startswith(SQLITE_MAGIC))


def parse_gvas_header(data: bytes) -> GvasHeader:
    if len(data) < 28 or not data.startswith(GVAS_MAGIC):
        raise SaveParseError("文件不是有效的 UE4 GVAS 存档（缺少 GVAS 魔数头）。")
    pos = 4
    sg_ver, pkg_ver = struct.unpack_from("<II", data, pos)
    pos += 8
    eng_maj, eng_min, eng_patch, eng_build = struct.unpack_from("<HHHI", data, pos)
    pos += 10
    eng_branch, pos = read_fstring(data, pos)
    # CustomVersionFormat + CustomVersions array
    save_class = ""
    try:
        if pos + 8 <= len(data):
            _cv_fmt, cv_count = struct.unpack_from("<II", data, pos)
            pos += 8
            if 0 <= cv_count <= 2000 and pos + cv_count * 20 <= len(data):
                pos += cv_count * 20
                save_class, pos = read_fstring(data, pos)
    except SaveParseError:
        pass
    return GvasHeader(
        save_game_version=sg_ver,
        package_version=pkg_ver,
        engine_major=eng_maj,
        engine_minor=eng_min,
        engine_patch=eng_patch,
        engine_build=eng_build,
        engine_branch=eng_branch,
        save_class_name=save_class,
        raw_header_end=pos,
    )


def locate_raw_db_span(data: bytes, prop_name: str = "RawDatabaseImage") -> RawDbSpan | None:
    """精确定位 RawDatabaseImage（ArrayProperty<ByteProperty>）字节偏移。"""
    needle = encode_fstring(prop_name)
    idx = data.find(needle)
    if idx == -1:
        return None
    pos = idx
    name, pos = read_fstring(data, pos)
    ptype, pos = read_fstring(data, pos)
    if ptype != "ArrayProperty":
        raise SaveParseError(f"{prop_name} 类型异常：{ptype}（期望 ArrayProperty）")
    prop_size_offset = pos
    prop_size = struct.unpack_from("<Q", data, pos)[0]
    pos += 8
    inner_type, pos = read_fstring(data, pos)
    if inner_type != "ByteProperty":
        raise SaveParseError(f"{prop_name} 元素类型异常：{inner_type}（期望 ByteProperty）")
    has_guid = data[pos]
    pos += 1
    if has_guid:
        pos += 16
    arr_len_offset = pos
    arr_len = struct.unpack_from("<i", data, pos)[0]
    pos += 4
    if arr_len < 0 or pos + arr_len > len(data):
        raise SaveParseError(f"{prop_name} 长度越界：arr_len={arr_len}, pos={pos}, file={len(data)}")
    return RawDbSpan(
        name=name,
        prop_size_offset=prop_size_offset,
        prop_size=prop_size,
        arr_len_offset=arr_len_offset,
        arr_len=arr_len,
        payload_start=pos,
        payload_end=pos + arr_len,
        mode="unknown",
    )


def _strip_inner_sqlite_prefix(buf: bytes) -> tuple[bytes, str]:
    """识别并剥离 SQLite 前的封装长度头（零售版为 uint32(len+4), uint32(len)）。"""
    if buf.startswith(SQLITE_MAGIC):
        return buf, "none"
    if len(buf) >= 24 and buf[8:24] == SQLITE_MAGIC:
        v1, v2 = struct.unpack_from("<II", buf, 0)
        if v2 == len(buf) - 8 or (v2 > 0 and 8 + v2 <= len(buf)):
            if v1 == v2 + 4 or v1 == v2:
                return buf[8:8 + v2], "pair_u32"
    if len(buf) >= 20 and buf[4:20] == SQLITE_MAGIC:
        v = struct.unpack_from("<I", buf, 0)[0]
        if v == len(buf) - 4 or (v > 0 and 4 + v <= len(buf)):
            return buf[4:4 + v], "single_u32"
    idx = buf.find(SQLITE_MAGIC)
    if idx != -1:
        return buf[idx:], "none"
    raise SaveParseError("解压后未找到 SQLite format 3 魔数头。")


def _wrap_inner_sqlite_prefix(sqlite_bytes: bytes, kind: str) -> bytes:
    n = len(sqlite_bytes)
    if kind == "pair_u32":
        return struct.pack("<II", n + 4, n) + sqlite_bytes
    if kind == "single_u32":
        return struct.pack("<I", n) + sqlite_bytes
    return sqlite_bytes


def decompress_ue4_chunks(payload: bytes, oodle_dll: Path | None = None) -> tuple[bytes, str, int]:
    """解压连续的 UE4 0x9E2A83C1 压缩块（自动识别 zlib 或 Oodle）。"""
    if not payload or len(payload) < 48:
        raise SaveParseError("压缩块长度不足。")
    pos = 0
    end = len(payload)
    out = bytearray()
    mode = ""
    block_size = DEFAULT_BLOCK_SIZE
    codec: OodleCodec | None = None

    while pos < end:
        if pos + 32 > end:
            raise SaveParseError(f"压缩块头越界 @{pos}")
        magic, _pad, bsz, comp_total, uncomp_total = struct.unpack_from("<IIQQQ", payload, pos)
        if magic != PACKAGE_FILE_TAG:
            raise SaveParseError(f"未知压缩块魔数 0x{magic:08X} @{pos}")
        block_size = int(bsz) if bsz else DEFAULT_BLOCK_SIZE
        cp = pos + 32
        chunks: list[tuple[int, int]] = []
        acc = 0
        while acc < uncomp_total:
            if cp + 16 > end:
                raise SaveParseError(f"分块索引表越界 @{cp}")
            cs, us = struct.unpack_from("<QQ", payload, cp)
            cp += 16
            chunks.append((int(cs), int(us)))
            acc += int(us)
        for cs, us in chunks:
            if cp + cs > end:
                raise SaveParseError(f"压缩数据越界 @{cp} len={cs}")
            comp_data = payload[cp:cp + cs]
            cp += cs
            if not mode:
                if len(comp_data) >= 2 and comp_data[0] == 0x78 and comp_data[1] in (0x01, 0x5E, 0x9C, 0xDA):
                    mode = "zlib"
                else:
                    mode = "oodle"
            if mode == "zlib":
                dec = zlib.decompress(comp_data)
            else:
                if codec is None:
                    if not oodle_dll:
                        raise SaveParseError(
                            "检测到零售版 Oodle 压缩块（0x9E2A83C1），但未找到本机 oo2core_9/8_win64.dll。"
                            "请在“环境与设置”中指定本机 DLL 路径后重试。"
                        )
                    codec = OodleCodec(oodle_dll)
                dec = codec.decompress(comp_data, us)
            if len(dec) != us:
                raise SaveParseError(f"分块解压长度异常：{len(dec)} != {us}")
            out.extend(dec)
        pos = cp
    return bytes(out), mode, block_size


def compress_ue4_chunks(
    data: bytes,
    mode: str,
    block_size: int = DEFAULT_BLOCK_SIZE,
    oodle_dll: Path | None = None,
) -> bytes:
    """将字节流封装为 UE4 0x9E2A83C1 分块压缩容器（支持 zlib / oodle）。"""
    codec: OodleCodec | None = None
    if mode == "oodle":
        if not oodle_dll:
            raise SaveParseError("回写 Oodle 压缩存档需要本机 oo2core_9/8_win64.dll。")
        codec = OodleCodec(oodle_dll)
    elif mode != "zlib":
        raise SaveParseError(f"不支持的分块压缩模式：{mode}")

    bsz = block_size or DEFAULT_BLOCK_SIZE
    out = bytearray()
    for off in range(0, len(data), bsz):
        chunk = data[off:off + bsz]
        if mode == "zlib":
            comp = zlib.compress(chunk, level=6)
        else:
            assert codec is not None
            comp = codec.compress(chunk)
        # 48 字节标准头（与实机 HL-00-00.sav 逐字段一致）
        out.extend(struct.pack("<IIQQQ", PACKAGE_FILE_TAG, 0, bsz, len(comp), len(chunk)))
        out.extend(struct.pack("<QQ", len(comp), len(chunk)))
        out.extend(comp)
    return bytes(out)


def _extract_str_prop(data: bytes, name: str, start_search: int = 0) -> str | None:
    needle = encode_fstring(name) + encode_fstring("StrProperty")
    idx = data.find(needle, start_search)
    if idx == -1:
        return None
    try:
        pos = idx + len(needle) + 8 + 1  # prop_size(8) + has_guid(1)
        val, _ = read_fstring(data, pos)
        return val
    except Exception:
        return None


def _extract_int_prop(data: bytes, name: str, start_search: int = 0) -> int | None:
    needle = encode_fstring(name) + encode_fstring("IntProperty")
    idx = data.find(needle, start_search)
    if idx == -1:
        return None
    try:
        pos = idx + len(needle) + 8 + 1
        return struct.unpack_from("<i", data, pos)[0]
    except Exception:
        return None


def replace_str_prop(data: bytes, name: str, new_value: str, start_search: int = 0) -> bytes:
    """无损替换 GVAS 中的指定 StrProperty 值，其余所有字节 100% 原样保留。"""
    needle = encode_fstring(name) + encode_fstring("StrProperty")
    idx = data.find(needle, start_search)
    if idx == -1:
        return data
    prop_size_off = idx + len(needle)
    old_prop_size = struct.unpack_from("<Q", data, prop_size_off)[0]
    val_off = prop_size_off + 8 + 1
    new_fval = encode_fstring(new_value)
    return (
        data[:prop_size_off]
        + struct.pack("<Q", len(new_fval))
        + data[prop_size_off + 8:val_off]
        + new_fval
        + data[val_off + old_prop_size:]
    )


def parse_tail_metadata(data: bytes, search_from: int = 0) -> dict[str, Any]:
    """提取尾部明文 GVAS 角色元数据（零依赖，即使无 Oodle DLL 也可展示）。"""
    meta: dict[str, Any] = {}
    for k in ("CharacterName", "CharacterHouse", "CharacterGender", "CharacterPronoun",
              "CharacterVoice", "CurrentMap", "CurrentAction", "FilenameSlot", "CharacterUID"):
        v = _extract_str_prop(data, k, search_from)
        if v is not None:
            meta[k] = v
    for k in ("MajorVersion", "MinorVersion", "CharacterID"):
        v = _extract_int_prop(data, k, search_from)
        if v is not None:
            meta[k] = v
    return meta


def verify_sqlite_integrity(sqlite_bytes: bytes) -> tuple[bool, str]:
    """将 SQLite 字节写入临时文件并执行 PRAGMA integrity_check。"""
    if not sqlite_bytes.startswith(SQLITE_MAGIC):
        return False, "SQLite 魔数头缺失"
    fd, tmp_path = tempfile.mkstemp(prefix="hl_chk_", suffix=".sqlite")
    try:
        os.close(fd)
        Path(tmp_path).write_bytes(sqlite_bytes)
        con = sqlite3.connect(tmp_path)
        try:
            res = con.execute("PRAGMA integrity_check").fetchall()
            ok = len(res) == 1 and str(res[0][0]).lower() == "ok"
            return ok, str(res)
        finally:
            con.close()
    except Exception as exc:
        return False, str(exc)
    finally:
        try:
            os.remove(tmp_path)
        except OSError:
            pass


def parse_sav_bytes(data: bytes, path: Path | None = None, oodle_dll: Path | None = None) -> ParsedSave:
    header = parse_gvas_header(data)
    span = locate_raw_db_span(data, "RawDatabaseImage")
    tail_from = span.payload_end if span else header.raw_header_end
    meta = parse_tail_metadata(data, tail_from)

    if span:
        payload = data[span.payload_start:span.payload_end]
        if payload.startswith(SQLITE_MAGIC) or payload[4:20] == SQLITE_MAGIC or payload[8:24] == SQLITE_MAGIC:
            sql_bytes, kind = _strip_inner_sqlite_prefix(payload)
            span.mode = "raw"
            span.inner_prefix_kind = kind
            span.raw_sqlite_bytes = sql_bytes
        elif len(payload) >= 4 and struct.unpack_from("<I", payload, 0)[0] == PACKAGE_FILE_TAG:
            try:
                uncomp, mode, bsz = decompress_ue4_chunks(payload, oodle_dll=oodle_dll)
                sql_bytes, kind = _strip_inner_sqlite_prefix(uncomp)
                span.mode = mode
                span.block_size = bsz
                span.inner_prefix_kind = kind
                span.raw_sqlite_bytes = sql_bytes
            except SaveParseError as exc:
                # 辨识是 zlib 还是 oodle 以便 UI 给出准确提示
                if len(payload) >= 50 and payload[48] == 0x78:
                    span.mode = "zlib"
                else:
                    span.mode = "oodle"
                span.error = str(exc)
        else:
            span.mode = "unknown"
            span.error = "RawDatabaseImage 载荷既非 SQLite 亦非 UE4 压缩块。"

    return ParsedSave(
        path=path,
        raw_bytes=data,
        header=header,
        db_span=span,
        metadata=meta,
        oodle_dll=oodle_dll,
    )


def load_sav_file(path: Path, oodle_dll: Path | None = None) -> ParsedSave:
    p = Path(path)
    return parse_sav_bytes(p.read_bytes(), path=p, oodle_dll=oodle_dll)


def rebuild_sav_bytes(
    parsed: ParsedSave,
    new_sqlite_bytes: bytes,
    updated_meta: dict[str, str] | None = None,
) -> bytes:
    """精确重封装 GVAS + RawDatabaseImage，更新长度头且其余字节 100% 逐字节原样保留。"""
    span = parsed.db_span
    if not span:
        raise SaveParseError("当前存档不包含 RawDatabaseImage 字段。")
    if not new_sqlite_bytes.startswith(SQLITE_MAGIC):
        raise SaveParseError("待回写数据不是合法的 SQLite 数据库。")

    ok, msg = verify_sqlite_integrity(new_sqlite_bytes)
    if not ok:
        raise SaveParseError(f"待回写 SQLite 完整性校验未通过：{msg}")

    wrapped = _wrap_inner_sqlite_prefix(new_sqlite_bytes, span.inner_prefix_kind)
    if span.mode == "raw":
        new_payload = wrapped
    elif span.mode == "zlib":
        new_payload = compress_ue4_chunks(wrapped, "zlib", block_size=span.block_size)
    elif span.mode == "oodle":
        new_payload = compress_ue4_chunks(wrapped, "oodle", block_size=span.block_size, oodle_dll=parsed.oodle_dll)
    else:
        raise SaveParseError(f"不支持回写当前载荷模式：{span.mode}")

    raw = parsed.raw_bytes
    prefix = raw[:span.prop_size_offset]
    between = raw[span.prop_size_offset + 8:span.arr_len_offset]
    suffix = raw[span.payload_end:]

    new_prop_size = len(new_payload) + 4  # ArrayProperty size = count(4B) + payload
    if updated_meta:
        for k, v in updated_meta.items():
            if k in ("CharacterName", "CharacterHouse") and v is not None:
                suffix = replace_str_prop(suffix, k, str(v), 0)

    rebuilt = (
        prefix
        + struct.pack("<Q", new_prop_size)
        + between
        + struct.pack("<i", len(new_payload))
        + new_payload
        + suffix
    )

    # 写后内存重解析校验
    reparsed = parse_sav_bytes(rebuilt, path=parsed.path, oodle_dll=parsed.oodle_dll)
    if not reparsed.has_sqlite or not reparsed.db_span:
        raise SaveParseError("重封装后内存重解析失败：无法重新抽取 SQLite。")
    ok2, msg2 = verify_sqlite_integrity(reparsed.db_span.raw_sqlite_bytes)
    if not ok2:
        raise SaveParseError(f"重封装后 SQLite PRAGMA integrity_check 失败：{msg2}")
    return rebuilt
