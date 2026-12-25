"""FLiNG Hogwarts Legacy +33 Trainer（v1.0-v1614419）官方热键中文速查与互补说明。"""

from __future__ import annotations

FLING_SOURCE_URL = "https://flingtrainer.com/trainer/hogwarts-legacy-trainers/"
FLING_LATEST_FILE = "Hogwarts.Legacy.v1.0-v1614419.Plus.33.Trainer-FLiNG"
FLING_UPDATED_AT = "2025-12-16"
FLING_FILE_SIZE = "931 KB"

# (热键, 英文原名, 中文说明, 类别, 与本离线工具互补关系)
FLING_HOTKEYS: list[tuple[str, str, str, str, str]] = [
    ("Num 1", "Infinite Health", "无限生命（生命变化时生效）", "战斗生存", "实时内存独占"),
    ("Num 2", "Edit Max Health", "编辑最大生命值", "战斗生存", "实时内存独占"),
    ("Num 3", "Infinite Ancient Magic Energy", "无限古代魔法能量", "战斗生存", "实时内存独占"),
    ("Num 4", "Max Combo", "最大连击数", "战斗生存", "实时内存独占"),
    ("Num 5", "Infinite Item Usage", "物品无限使用（魔药等不减）", "消耗品", "可配合本工具批量补货"),
    ("Num 6", "Spells Instant Cooldown", "咒语瞬间冷却", "战斗生存", "实时内存独占"),
    ("Num 7", "Set Player Speed", "设置玩家动作速度", "移动速度", "实时内存独占"),
    ("Num 8", "Set Movement Speed", "设置移动速度", "移动速度", "实时内存独占"),
    ("Num 9", "Set Game Speed", "设置全局游戏速度", "移动速度", "实时内存独占"),
    ("Num 0", "One Hit Kills", "一击必杀", "战斗输出", "实时内存独占"),
    ("Num .", "Damage Multiplier", "伤害倍率", "战斗输出", "实时内存独占"),
    ("Num +", "Defense Multiplier", "防御倍率", "战斗生存", "实时内存独占"),
    ("Num -", "Life Leech (%)", "生命偷取百分比", "战斗生存", "实时内存独占"),
    ("Ctrl+Num 1", "Stealth Mode", "潜行模式（不被发现）", "探索潜行", "实时内存独占"),
    ("Ctrl+Num 2", "Infinite Exp", "无限经验（获取经验时生效）", "成长进度", "本工具可离线直改经验"),
    ("Ctrl+Num 3", "Exp Multiplier", "经验倍率", "成长进度", "实时内存独占"),
    ("Ctrl+Num 4", "Shop Items Cost 0 Money", "商店物品免费购买", "经济交易", "本工具可离线直改加隆"),
    ("Ctrl+Num 5", "Gain Money When Buying Items", "购物反加金币", "经济交易", "本工具可离线直改加隆"),
    ("Ctrl+Num 6", "Money Multiplier", "金钱倍率", "经济交易", "实时内存独占"),
    ("Ctrl+Num 7", "Loots Multiplier", "掉落物倍率", "战利品", "实时内存独占"),
    ("Ctrl+Num 8", "Max Extraordinary Gear Drop Rate", "卓越装备最大掉率", "战利品", "实时内存独占"),
    ("Ctrl+Num 9", "Max Legendary Gear Drop Rate", "传说装备最大掉率", "战利品", "实时内存独占"),
    ("Alt+Num 1", "Infinite Broom Boost", "飞天扫帚无限加速", "探索潜行", "实时内存独占"),
    ("Alt+Num 2", "Infinite Potion Effect Duration", "药水效果无限持续", "消耗品", "实时内存独占"),
    ("Alt+Num 3", "Items Won't Decrease", "物品数量不减少", "消耗品", "可配合本工具批量补货"),
    ("Alt+Num 4", "Instant Grow Plants", "植物瞬间成熟", "有求必应屋", "本工具可直接增改植物"),
    ("Alt+Num 5", "Instant Brew Potions", "魔药瞬间酿造", "有求必应屋", "本工具可直接增改魔药"),
    ("Alt+Num 6", "No Brew Potion Requirements", "酿造魔药无材料需求", "有求必应屋", "本工具可批量补充材料"),
    ("Alt+Num 7", "Ignore Conjuration Requirements", "咒语变身/制造无材料需求", "有求必应屋", "本工具可直接补充月长石"),
    ("Alt+Num 8", "Unlock All Fast Travel Locations", "解锁全部飞路粉快速旅行点", "探索潜行", "本工具可浏览 MapLocationDataDynamic"),
    ("Alt+Num 9", "Edit Max Gear Slot Count", "编辑最大装备槽容量", "背包容量", "本工具支持离线永久修改"),
    ("Alt+Num 0", "Edit Talent Points", "编辑天赋点数", "成长进度", "本工具支持离线永久修改"),
    ("Alt+Num +", "Teleport To Waypoint", "传送至地图标记点", "探索潜行", "实时内存独占"),
]

COMPLEMENT_NOTES = [
    ("持久身份与学院修改", "FLiNG 仅作用于运行时内存，无法修改姓名、学院归属与存档结构；本工具离线直改 GVAS + SQLite，永久生效。"),
    ("精准安全备份与回滚", "本工具写入前强制 SHA256 隔离备份至 %LOCALAPPDATA%\\HogwartsTrainer\\backups\\ 并记录 manifest.json，写后重解析 + PRAGMA integrity_check 双重校验。"),
    ("84 张动态表高级检视", "可只读浏览并安全编辑 MiscDataDynamic、InventoryDynamic、StatsDynamic、PerkDynamic、GearItemsDynamic 等全部表。"),
    ("版本风险提示", "注意区分独立版 FLiNG（约 931 KB）与 WeMod 在线安装引导包（约 160 KB）。"),
]
