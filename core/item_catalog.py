"""霍格沃茨之遗官方 ItemID 与学院字典（基于实机 PhoenixShipData 结构核对）。"""

from __future__ import annotations

HOUSES = [
    ("Gryffindor", "格兰芬多 (Gryffindor)", "#AE0001"),
    ("Slytherin", "斯莱特林 (Slytherin)", "#2A623D"),
    ("Ravenclaw", "拉文克劳 (Ravenclaw)", "#222F5B"),
    ("Hufflepuff", "赫奇帕奇 (Hufflepuff)", "#ECB939"),
]

HOUSE_DISPLAY_MAP = {k: label for k, label, _ in HOUSES}
HOUSE_COLOR_MAP = {k: color for k, _, color in HOUSES}

# 常见关键物品：(ItemID, 中文名, 分类, 默认HolderID, 推荐批量值)
ITEM_CATALOG: list[tuple[str, str, str, str, int]] = [
    # 货币
    ("Knuts", "加隆金币（底层 Knuts）", "货币", "ResourceInventory", 99999),
    # 魔药
    ("WoundCleaning", "白鲜香精（恢复药水）", "魔药", "HealthPotionStorage", 25),
    ("Edurus", "艾德鲁斯药水（防御）", "魔药", "ActorBackpack", 12),
    ("Maxima", "增效药水（法术增伤）", "魔药", "ActorBackpack", 12),
    ("AMFillPotion", "专注药水（缩减冷却）", "魔药", "ActorBackpack", 12),
    ("AutoDamagePotion", "雷电酿剂（范围雷击）", "魔药", "ActorBackpack", 12),
    ("InvisibilityPotion", "隐形药水（潜行）", "魔药", "ActorBackpack", 12),
    # 植物与草药
    ("Dittany_Byproduct", "白鲜叶", "植物", "ResourceInventory", 99),
    ("Mallowsweet_Byproduct", "锦葵叶（梅林试炼）", "植物", "ResourceInventory", 99),
    ("Fluxweed_Byproduct", "流液草", "植物", "ResourceInventory", 99),
    ("Knotgrass_Byproduct", "打结草", "植物", "ResourceInventory", 99),
    ("Shrivelfig_Byproduct", "缩皱无花果", "植物", "ResourceInventory", 99),
    ("LeapingToadstool_Byproduct", "跳跳毒蘑菇", "植物", "ResourceInventory", 99),
    ("Mandrake_Byproduct", "曼德拉草", "植物", "ActorBackpack", 12),
    ("ChompingCabbage_Byproduct", "中国咬人甘蓝", "植物", "ActorBackpack", 12),
    ("VenomousTentacula_Byproduct", "毒触手", "植物", "ActorBackpack", 12),
    # 酿造与建材材料
    ("Moonstone", "月长石（有求必应屋）", "材料", "ResourceInventory", 999),
    ("LacewingFlies", "草蛉虫", "材料", "ResourceInventory", 99),
    ("HorklumpJuice", "霍克鲁普汁", "材料", "ResourceInventory", 99),
    ("LeechJuice", "水蛭汁", "材料", "ResourceInventory", 99),
    ("AshwinderEggs", "灰蛇蛋", "材料", "ResourceInventory", 99),
    # 神奇动物与怪物材料
    ("TrollMucus", "巨怪鼻涕", "神奇动物/材料", "ResourceInventory", 99),
    ("Spider_Fang", "毒蛛毒牙", "神奇动物/材料", "ResourceInventory", 99),
    ("Dugbog_Pellet", "泥怪舌", "神奇动物/材料", "ResourceInventory", 99),
    ("Toad_Byproduct", "紫蛤蟆疣", "神奇动物/材料", "ResourceInventory", 99),
    ("Graphorn_Byproduct", "角驼兽毛", "神奇动物/材料", "ResourceInventory", 99),
]

ITEM_MAP = {item_id: (name, cat, holder, rec) for item_id, name, cat, holder, rec in ITEM_CATALOG}

POTION_IDS = [item_id for item_id, _, cat, _, _ in ITEM_CATALOG if cat == "魔药"]
PLANT_IDS = [item_id for item_id, _, cat, _, _ in ITEM_CATALOG if cat == "植物"]
MATERIAL_IDS = [item_id for item_id, _, cat, _, _ in ITEM_CATALOG if cat in ("材料", "神奇动物/材料")]
