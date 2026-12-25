# hogwarts-trainer — 霍格沃茨之遗 离线存档编辑器与辅助工具箱

面向 **《霍格沃茨之遗》（Hogwarts Legacy）** 的差异化开源中文工具箱：专注 **UE4 GVAS + 内嵌 SQLite (`RawDatabaseImage`) 无损离线存档编辑**、**FLiNG +33 热键互补速查与环境体检**、以及 **SHA256 强制隔离备份与安全还原**。

> 本工具不捆绑任何闭源 DLL（如 `oo2core_*.dll`），不注入或修改游戏内存；与 FLiNG 独立版实时内存修改器形成完美互补。

## 核心特性

- **GVAS + 内嵌 SQLite 无损读写**
  - 自动扫描 Epic（`%LOCALAPPDATA%\HogwartsLegacy\Saved\SaveGames`）、Steam（`%LOCALAPPDATA%\Hogwarts Legacy\Saved\SaveGames`）与 `%LOCALAPPDATA%\Phoenix\Saved\SaveGames`。
  - 同时支持三种内嵌载荷模式：
    - `raw`：未压缩直存 SQLite（零依赖）。
    - `zlib`：UE4 `0x9E2A83C1` 分块容器 + zlib 压缩（零依赖）。
    - `oodle`：UE4 `0x9E2A83C1` 分块容器 + Oodle Kraken 压缩（自动探测或手动指定本机已有的 `oo2core_9_win64.dll` / `oo2core_8_win64.dll`）。
  - 重封装严格同步更新 `ArrayProperty.prop_size` (`uint64`) 与 `arr_len` (`int32`)，**未修改的 GVAS 头部、非目标属性与尾部字节 100% 逐字节原样保留**。
  - 无 `oo2core` DLL 时仍可只读解析并展示零售存档尾部明文 GVAS 元数据（`CharacterName` / `CharacterHouse` / `CurrentMap` / `CurrentAction` / `FilenameSlot` / 版本号）。
- **角色与经济编辑（对齐实机 `PhoenixShipData` 84 表结构）**
  - 姓名（`PlayerFirstName` / `PlayerLastName`）、学院归属（格兰芬多 / 斯莱特林 / 拉文克劳 / 赫奇帕奇，同步 GVAS 尾部元数据）、等级与经验（`ExperienceManager.ExperiencePoints`）、天赋点（`TalentPoints` / `PerkPoints`）、加隆金币（`ResourceInventory / Knuts`）、装备槽容量（`Player0.BaseInventoryCapacity`）、专注值（`Focus`）。
- **背包与物品管理**
  - 内置 26 项实机核验官方 `ItemID`（魔药 / 植物 / 酿造材料 / 神奇动物材料），支持按正确 `HolderID` 精准增改（避免误改教学或副本挑战仓库）、一键批量拉满分类、以及自定义 `ItemID` 新增。
- **高级 SQLite 数据表浏览器**
  - 列出内嵌 SQLite 全部动态表（如 `MiscDataDynamic`、`InventoryDynamic`、`StatsDynamic`、`PerkDynamic`、`GearItemsDynamic`、`MapLocationDataDynamic` 等）与行数，支持双击非主键单元格安全编辑、执行自定义 SQL、导出 `.sqlite`。
- **FLiNG +33 热键互补速查与环境体检**
  - 自动检测 `HogwartsLegacy.exe` 运行态（运行中自动禁写防损坏）。
  - 读取本机安装目录、Epic Manifest BuildVersion，以及目录内修改器文件真实 PE 签名/描述（可区分独立版 931 KB FLiNG 修改器与 160 KB WeMod Setup 在线安装引导包）。
  - 内置 FLiNG `v1.0-v1614419` 全部 33 项热键中文对照表与互补关系说明。
- **三重安全保障**
  1. 游戏运行中自动禁写；
  2. 写前强制 SHA256 隔离备份至 `%LOCALAPPDATA%\HogwartsTrainer\backups\` 并维护 `manifest.json` 校验清单，支持一键校验与还原；
  3. 写前、重封装后、落盘后三重执行重解析与 SQLite `PRAGMA integrity_check == ok` 校验（临时文件 + 原子替换）。

## 快捷使用

1. **直接运行单文件 EXE**：前往 [Releases](https://github.com/yizang215/hogwarts-trainer/releases) 下载 `Hogwarts-Trainer-v1.0.0.exe`，双击启动即可（或使用源码目录内的 `启动修改器.bat`）。
2. **源码运行与自检**：
   ```bash
   pip install PyQt5 Pillow pyinstaller
   python main.py
   python main.py --self-check
   python tests/selftest.py
   ```
3. **打包单文件 EXE**：
   ```bash
   pyinstaller --workpath D:\Temp\pyi_hogwarts --distpath dist --noconfirm Hogwarts-Trainer.spec
   ```

## 目录结构

```
hogwarts-trainer/
├── main.py                  # GUI 与 --self-check 入口
├── core/
│   ├── gvas_sqlite.py       # UE4 GVAS + RawDatabaseImage 解析与无损重封装（raw/zlib/oodle）
│   ├── save_editor.py       # PhoenixShipData 业务层读写与三重校验落盘
│   ├── backup.py            # SHA256 隔离备份与 manifest.json 还原
│   ├── env_check.py         # 游戏进程、存档目录、PE 信息与 oo2core DLL 探测
│   ├── item_catalog.py      # 官方真实 ItemID 与学院字典
│   └── fling_reference.py   # FLiNG v1.0-v1614419 (+33) 热键中文对照表
├── ui/
│   ├── main_window.py       # PyQt5 单窗口五标签主界面
│   └── theme.py             # 霍格沃茨暗金 / 墨绿深色主题
├── assets/
│   ├── make_icon.py         # 魔法纹章 .ico 生成脚本
│   └── hogwarts_trainer.ico
├── tests/
│   └── selftest.py          # raw / zlib 合成样本 + 可选真实副本往返自检
└── Hogwarts-Trainer.spec
```

## 免责声明

本工具仅用于单机个人存档研究、备份与离线管理。使用前请保留原始备份，本仓库不包含任何游戏文件、私有存档或闭源第三方 DLL。

## License

[MIT License](LICENSE) © 2026 yizang215
