"""
解析 GTA 6 Xbox 存档（借助 save-garage 引擎），输出完整档案报告（角色金钱/属性、
武器、载具、服装、奖杯、官方 100% 清单、以及子分类保底总计数 categoryFloors），
并将可精准定位的已完成点位同步到本地地图进度文件 data/progress.json。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("GTA6_DATA_DIR") or (BASE_DIR / "data"))
SAVES_DIR = Path(os.environ.get("GTA6_SAVES_DIR") or (BASE_DIR / "saves"))
_BUNDLED_SG = BASE_DIR / "vendor" / "save-garage"
SG_ROOT = _BUNDLED_SG if _BUNDLED_SG.exists() else Path(os.environ.get("SAVE_GARAGE_ROOT") or (BASE_DIR.parent / "save-garage"))
SAVE_GARAGE_ENGINE = SG_ROOT / "engine"

for _p in (str(BASE_DIR), str(SAVE_GARAGE_ENGINE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import compendium_i18n

import xboxsave
import featurelib as fl
import checklist
import collectibles2
import carddata
import gangs
import robberies
import hoops
import tasks
import missions
import activities2
import fencing
import money
import savedit
import trophydata
import compendium
import garage
import vehicles_compendium
import wardrobecheck
import itemcatalog

# 帮派作业点英文名 -> 游民地图点位 ID 精准映射
GANG_TO_GAMERSKY: dict[str, int] = {
    "Kingpin Bowling": 915515,
    "Brooks Boatworks": 915519,
    "Farm Fix Meth Lab": 915522,
    "Irons Building Supply": 917893,
    "Sound4Sound Studio": 917886,
    "La Perle Trap House": 917885,
    "Kamar Devon Community Center": 915524,
    "Saber Shipping Yard": 915526,
    "Exotic Animals Front": 915529,
    "Leonida Carrier Warehouse": 917876,
    "Chatfield Storage & Logistics": 915531,
    "Gas Station Meth Front": 915533,
    "Walker Farm": 917894,
    "Backroom Weed Front": 915532,
    "Fishing Shacks": 915513,
    "Palmer Fishing Warehouse": 915520,
    # 以下 23 项来自 save-garage/engine/gangs.py 的 MAP_NAMES（39 个计入 100% 清单的帮派作业点英文地图名），
    # 与 data/landmarks.json 的 10285「帮派作业点」点位中文名逐一核对确认（均为直译/音译对应关系）。
    # 例如 MAP_NAMES 的 "Sunrise RV Park" 对应点位 915514「翠鸟帮-日出房车营地」；
    # "M7 Compound"（engine 提示语 "Nova Auto junkyard"）对应 917857「M7-诺瓦废品场」。
    "Sunrise RV Park": 915514,
    "Manatee Motel": 915681,
    "June Warehouse": 915516,
    "La Cascara Motel": 915517,
    "Stash House": 915518,
    "M7 Compound": 917857,
    "Weed Grow": 917895,
    "Watson Bay Safehouse": 917860,
    "Biker Hideout": 915521,
    "Hog Stars Garage": 917892,
    "Illegal Sneaker Trade": 917884,
    "JanJak's Garage": 915523,
    "Parlor Apartments": 917871,
    "Southside Trap House": 917863,
    "Casa Guardia": 915527,
    "Saber Shipping Facility": 915528,
    "Mill Station Radar Base": 917862,
    "Industrial Weed Grow": 917897,
    "Slator Towing Inc": 915530,
    "Ocean Beach Lab": 917891,
    "Vespucci Mansion": 917888,
    "Cigar Import Front": 917882,
    "Carter Mining Boathouse": 917896,
    # 终极版特典帮派作业点（engine/gangs.py NOT_COUNTED: compoundpttyillegalgoodsstore）
    "Illegal Goods Store": 915525,
}

# 银行 / 发薪日贷款 / 珠宝店 / 典当行 / 便利店 / 酒行 / 快餐店 -> 游民地图点位 ID
ROBBERY_TO_GAMERSKY: dict[tuple[str, str | None], int] = {
    ("Fleeca - Ocean Beach", "small"): 915546,
    ("Fleeca - Washington Beach", "small"): 915547,
    ("ShoreFront - Rockridge", "small"): 915539,
    ("Fleeca - Ocean Beach", "large"): 915553,
    ("Fleeca - Tequesta", "large"): 915549,
    ("Cash Flow", None): 915561,
    ("Payday Loans Store - Rockridge", None): 915662,
    ("Payday Loans Store - Southside", None): 915562,
    ("Ayoka Jewelers", None): 915591,
    ("Blanc & Giroux", None): 915586,
    ("Brilliant Cuts", None): 915588,
    ("Covgari", None): 915587,
    ("Donovan Banks & Co.", None): 915569,
    ("ICEGEM Diamonds & Watches", None): 915575,
    ("Legendary Custom Jewelry", None): 915596,
    ("Plush", None): 915571,
    ("Richardson Jewelry & Diamonds", None): 915576,
    ("Rococo Rich", None): 915589,
    ("Roval Jewelry", None): 915585,
    ("The Siren's Chest", None): 915564,
    ("Victoria Lee Jeweler", None): 915568,
    ("Avery Pawn", None): 915595,
    ("Buck's Jewelry & Pawn", None): 915582,
    ("Casa de Empeño", None): 915590,
    ("Dorado Pawn Shop", None): 915577,
    ("Down Town Pawn", None): 915723,
    ("Pawn Stash", None): 915584,
    ("Vice City Pawn", None): 915583,
    ("White Sand Jewelry Pawn", None): 915580,
    ("Dale's Shopwell", None): 914757,
    ("Globe Oil Food Center - Hamlet", None): 914722,
    ("Jim's Mini Mart", None): 914717,
    ("Leonida Truck Stop", None): 914721,
    ("Three Sheets Liquor", None): 914894,
    ("Uncle Jack's Liquor - Port Gellhorn", None): 914902,
    ("Peewees - Rockridge", None): 914794,
}

SAFEHOUSE_BY_CHAPTER: list[tuple[int, int, str]] = [
    (1, 915670, "杰森的房子"),
    (2, 918050, "汽车旅馆"),
    (3, 918125, "第三章藏身处"),
    (4, 918378, "第四章藏身点"),
    (5, 918720, "第五章藏身处"),
]

# save-garage v1.69.1 engine/safehouse.py HOMES 的逐项 open 状态 -> 游民「藏身处」点位 ID
# (motel=Port Gellhorn/Starlet Motel, bayside=Bayside Apartment, yhotel=Y Hotel)
SAFEHOUSE_HOME_TO_GAMERSKY: dict[str, tuple[int, str, str]] = {
    "motel": (918050, "汽车旅馆", "Port Gellhorn Motel / Starlet Motel"),
    "bayside": (918125, "第三章藏身处", "Bayside Apartment"),
    "yhotel": (918378, "第四章藏身点", "Y Hotel"),
}

# save-garage PROPERTIES (小写 8 位 hex，不含 0x) -> (游民点位 ID, 分类 ID, 中文车库名, 获取方式简标)
# 经逐一核对 data/landmarks.json（10291 车库 21 处 + 10280 藏身处 5 处）
GARAGE_PROP_TO_LANDMARK: dict[str, tuple[int, int, str, str]] = {
    # 15 处车库（10291）
    "3ce76600": (915393, 10291, "米切尔汽车中心", "购买"),
    "d11302f8": (915391, 10291, "7号大街车库", "购买"),
    "4035403b": (915390, 10291, "维拉罗塔车道车库", "购买"),
    "846ae545": (915396, 10291, "坚毅路车库", "购买"),
    "7223969a": (915398, 10291, "怀亚特车行", "购买"),
    "1d2920c4": (915402, 10291, "博尼塔小巷车库", "购买"),
    "25797657": (915400, 10291, "大西洋小巷车库", "购买"),
    "72254fb4": (915397, 10291, "汤普森小巷车库", "剧情"),
    "82398b06": (915399, 10291, "滨海小巷车库", "预购/剧情"),
    "03a8c82a": (918127, 10291, "德尔里奥大道车库", "解谜"),
    "6a1e2fa5": (919072, 10291, "南区仓储", "收集"),
    "242f09fb": (920245, 10291, "迪亚布罗屋面工程公司车库", "收集"),
    "a5e222d4": (919569, 10291, "卡利多尼亚大道车库", "GTA+"),
    "3a65e599": (918664, 10291, "天堂车库", "终极版"),
    "6b73f22b": (915394, 10291, "盖尔霍恩港站车库", "剧情/版本"),
    # 5 处藏身处车位（10280）
    "85e736e9": (915670, 10280, "杰森的房子", "藏身处"),
    "2bfc1c7d": (918050, 10280, "汽车旅馆", "藏身处"),
    "3bbf01dd": (918125, 10280, "第三章藏身处", "藏身处"),
    "5c9c70e7": (918378, 10280, "第四章藏身点", "藏身处"),
    "01c675fb": (918720, 10280, "第五章藏身处", "藏身处"),
}

# 11 处扣押场中文地区名（地图无独立扣押场分类，仅做中文化显示）
IMPOUND_NAME_CN: dict[str, str] = {
    "d6b5e984": "安布罗西亚扣押场",
    "a59cc17f": "卡普里扣押场",
    "e1c83441": "盖尔霍恩港扣押场",
    "5cb1c6eb": "哈姆雷特扣押场",
    "5c495342": "伦托礁扣押场",
    "baaae931": "伦纳德县警局扣押场",
    "0190d798": "罪恶海滩扣押场",
    "eb56e815": "扣押场",
    "93e591d7": "罪恶城扣押场",
    "007845b8": "罪恶戴尔警局扣押场",
    "df585731": "卢莫克斯扣押场",
}

DRONE_TO_GAMERSKY: dict[str, int] = {
    "hamlet": 917936,
}

CARD_TO_GAMERSKY: dict[tuple[str, str], int] = {
    ("narcos", "Carl Kasey"): 915742,
    ("n1n", "Serena (Gold)"): 917220,
    ("delights", "Vicki"): 917186,
    ("n1n", "Meghan (Bronze)"): 917216,
    ("penetrators", "Demario Richardson (Gold)"): 917847,
    ("joh", "Zaria “RI RI” Luckett (Silver)"): 917168,
    ("narcos", "Bryson Powers"): 919277,
    ("manatees", "Ali Zeidan"): 919794,
    ("flamingos", "Charlie Spears"): 919101,
    ("narcos", "Kyle Lewicki (Teal)"): 918136,
    ("wrath", "Robbie Stine (Gold)"): 918784,
    ("hooker", "Chastity"): 919704,
    ("eduni", "General Surgeon (Pink)"): 917825,
}

CHECKLIST_CN: dict[str, str] = {
    "story": "主线剧情完成度",
    "optionaltasks": "可选任务/支线完成",
    "gangs": "帮派作业点清除",
    "bankjobs": "银行差事全清",
    "paydayloans": "发薪日贷款差事",
    "smashngrabs": "珠宝/典当行差事",
    "stickups": "便利店/小店打劫",
    "narcotics": "违禁品销赃金额",
    "jewelry": "珠宝销赃金额",
    "markedbills": "标记钞票销赃",
    "vaults": "银行金库攻破",
    "vehiclesfenced": "载具黑市销赃",
    "magazines": "杂志/书籍/漫画",
    "cards": "收藏卡套装",
    "cardsets": "收藏卡套装集齐",
    "styles": "造型/手表发现",
    "meditation": "冥想点完成",
    "flamingos": "火烈鸟摧毁",
    "flamingos_or_playlists_1": "火烈鸟摧毁 / 独特歌单 (1)",
    "flamingos_or_playlists_2": "火烈鸟摧毁 / 独特歌单 (2)",
    "underwater": "水下发现",
    "waink": "AI 爽窥扫描",
    "playlists": "歌单海报",
    "kenton": "肯顿宝藏套装",
    "races": "独特竞速赛获胜",
    "racechallenges": "竞速挑战金牌",
    "shootingranges": "靶场挑战金牌",
    "videogames": "街机电子游戏体验",
    "pool": "台球对手击败",
    "minigolf": "迷你高尔夫场地体验",
    "hoops": "篮球框投篮",
    "drones": "无人机计时赛",
    "stunts": "特技跳跃",
    "challenges": "挑战完成",
    "bret": "布雷特目标牌组",
    "vehicles": "基础载具图鉴",
    "weapons": "标准武器图鉴",
    "animals": "动物图鉴",
}

EARNING_CN: dict[str, str] = {
    "earned_buckme": "BuckMe 收入",
    "earned_tasks": "任务报酬",
    "earned_robberies": "抢劫所得",
    "earned_safe": "保险箱搜刮",
    "earned_till": "收银机搜刮",
    "earned_pickups": "拾取现金",
}

SKILL_CN: dict[str, str] = {
    "overpowers_health": "生命爆发",
    "overpowers_stamina": "耐力爆发",
    "overpowers_focus": "专注爆发",
    "buffs_health": "生命强化",
    "buffs_stamina": "耐力强化",
    "buffs_focus": "专注强化",
    "workouts": "健身训练次数",
    "meditations": "冥想次数",
}

WEAPON_KIND_CN: dict[str, str] = {
    "Assault rifle": "突击步枪",
    "Carbine rifle": "卡宾步枪",
    "Civilian revolver": "民用左轮手枪",
    "Combat PDW SMG": "战斗自卫冲锋枪",
    "Double shotgun": "双管霰弹枪",
    "Heavy SMG": "重型冲锋枪",
    "Hunting sniper rifle": "狩猎狙击步枪",
    "Hunting tactical rifle": "狩猎战术步枪",
    "Micro SMG": "微型冲锋枪",
    "Military pistol": "军用手枪",
    "Polymer pistol": "聚合物手枪",
    "Pump-action shotgun": "泵动式霰弹枪",
    "Pump-action shotgun (short)": "短管泵动霰弹枪",
    "Semiauto shotgun (short)": "短管半自动霰弹枪",
    "Short-barrel shotgun": "短管霰弹枪",
    "Special rifle": "特种步枪",
    "Sporting tactical rifle": "运动战术步枪",
}

WEAPON_TYPE_CN: dict[str, str] = {
    "assault_rifle": "突击步枪",
    "launcher": "重型发射器",
    "melee": "近战武器",
    "pistol": "手枪",
    "revolver": "左轮手枪",
    "shotgun": "霰弹枪",
    "small_game_rifle": "小型猎物步枪",
    "smg": "冲锋枪",
    "sniper_rifle": "狙击步枪",
    "tactical_rifle": "战术步枪",
    "thrown": "投掷物",
}

WHERE_CN: dict[str, str] = {
    "garage": "车库",
    "storage": "载具仓库",
    "personal": "个人载具",
    "pool": "共享池",
}

WARDROBE_CAT_CN: dict[str, str] = {
    "shoes": "鞋履",
    "tops": "上衣",
    "bottoms": "下装",
    "glasses": "眼镜",
    "underwear": "内衣",
    "hats": "帽子",
    "jewellery": "珠宝配饰",
    "other": "其他服饰",
}

WATCH_BRAND_CN: dict[str, str] = {
    "crowex": "克劳艾斯 (Crowex)",
    "novak": "诺瓦克 (Novak)",
    "blancgiroux": "保龙吉鲁 (Blanc & Giroux)",
}

TROPHY_CN: dict[str, tuple[str, str]] = {
    "vice_got_a_price": ("罪恶自有代价！", "获得游戏中的所有其他奖杯。"),
    "just_like_paradise": ("宛如天堂", "完成开场任务「去钓鱼」。"),
    "paradise_lost": ("失乐园", "完成主线剧情第 1 章。"),
    "tits_ass_drug_money": ("酒色财气", "完成主线剧情第 2 章。"),
    "vice_city_baby": ("罪恶城，宝贝！", "完成主线剧情第 3 章。"),
    "top_of_the_world_ma": ("世界之巅，老妈", "完成主线剧情第 4 章。"),
    "you_gotta_know": ("见好就收", "完成最终主线剧情任务。"),
    "trust": ("信任", "完成任务「早餐奔袭」。"),
    "break_the_bank": ("大劫银行", "完成「卡特尔大劫案」。"),
    "family_matters": ("家事", "完成任务「小儿科」。"),
    "dwnfall": ("陨落", "完成任务「头条人物」。"),
    "hi_jacked": ("高空劫机", "完成任务「罪恶城机场突袭」。"),
    "snow_storm": ("暴风雪", "完成任务「野蛮荣耀行动」。"),
    "a_long_road": ("漫漫长路", "达成 100% 游戏完成度。"),
    "cunning_stunts": ("绝技大师", "在雷奥奈达完成 250 次独特特技跳跃。"),
    "master_of_none": ("样样通", "体验地图上每一种娱乐活动至少一局。"),
    "the_shootist": ("神枪手", "在所有靶场挑战中获得金牌。"),
    "top_fun": ("顶级乐趣", "在每个顶级乐趣场地赢得一次无人机竞速。"),
    "earn_cash_not_kudos": ("要钱不要名", "赢得 20 场不同的竞速赛。"),
    "baited_my_tackle": ("钓竿之争", "在钓鱼挑战中击败卡尔。"),
    "stick_fiddler": ("摇杆达人", "通关任意一款街机电子游戏。"),
    "road_to_rehabilitation": ("重获新生之路", "完成安迪的最后一个支线任务。"),
    "this_was_no_boat_accident": ("这可不是翻船事故", "完成肯顿的最后一个支线任务。"),
    "the_lone_rider": ("独行骑士", "完成比利的最后一个支线任务。"),
    "strangers_and_freaks": ("陌生人与怪咖", "完成 8 条陌生人支线任务线。"),
    "supply_and_demand": ("供需关系", "完成兰迪的最后一个支线任务。"),
    "spin_on_this": ("转这个看看！", "完成泰隆的最后一个支线任务。"),
    "positive_mental_attitude": ("积极心态", "在所有冥想点完成冥想。"),
    "fair_game": ("公平狩猎", "为布雷特猎杀一只独特动物。"),
    "dont_touch_my_deck": ("别碰我的卡组", "收集并集齐 3 套完整收藏卡。"),
    "you_wainker": ("AI 爽窥狂人！", "在 100 个不同地点使用 WAiNK 应用扫描。"),
    "one_last_thing": ("最后一件事", "完成地图上的 50 项挑战。"),
    "hot_together": ("患难与共", "与搭档一起达到 4 星通缉并共同甩掉警察。"),
    "retail_therapy": ("购物疗法", "在通缉星级不消失的情况下连续抢劫 3 家商店。"),
    "whip_it_good": ("座驾收藏家", "驾驶或扫描 100 种不同载具。"),
    "gunslinger": ("快枪手", "在单次战斗专注时间内连续击杀 5 个目标。"),
    "catch_me_if_you_can": ("猫鼠游戏", "在机场劫持一架正在起飞的客机。"),
    "challenging_tank": ("钢铁洪流", "偷走一辆犀牛坦克并投入战斗。"),
    "sneakthief": ("神偷", "在未触发警报且无目击者的情况下洗劫一家珠宝店。"),
    "maximum_withdrawal": ("最高额提款", "攻破 5 座银行金库并每次成功逃脱。"),
    "a_classic_blitz_play": ("经典闪电战", "抢劫一辆运钞车并甩掉追捕。"),
    "the_goodtime_state": ("欢乐之州", "探索并揭开地图上的全部区域。"),
    "pest_control": ("除害行动", "打击每一个帮派的至少一处非法作业点。"),
    "in_the_beginning": ("梦开始的地方…", "在俯瞰大洋海滩的地方点一杯鸡尾酒。"),
    "capital_offense": ("冲撞展厅", "驾车直接撞穿车行展示窗。"),
    "lets_go_bowling": ("一起打保龄球吧", "洗劫寇特联帮保龄球馆并成功逃脱。"),
    "personal_best": ("个人巅峰", "将杰森与露西亚的力量属性均练至满级。"),
    "actions_speak_louder": ("行动胜于雄辩", "完成 500 次影响犯罪档案的行动。"),
    "bad_luck_i_guess": ("大概是运气不好", "在第二次尝试时成功完成某项挑战。"),
    "the_truth_is_out_there": ("真相就在那里", "在雷奥奈达发现一处神秘奇异事件。"),
    "ten_pin": ("十瓶全倒", "在驾车时用近战攻击击倒一名目标。"),
    "dime_on_the_dollar": ("洗钱大户", "通过联系人洗白 $250,000 标记钞票。"),
    "treat_yo_self": ("犒劳自己", "在游戏各商店累计消费 $100,000。"),
    "little_boxes": ("小小车库", "购买地图上所有车库房产。"),
    "on_the_spot": ("当场登记", "通过 Scooter Bros 注册 10 辆载具。"),
}

SG_ART_PICTURES = SG_ROOT / "ui" / "art" / "pictures.js"


def _load_art_maps() -> tuple[dict[str, str], dict[str, str]]:
    w_map: dict[str, str] = {}
    v_map: dict[str, str] = {}
    if not SG_ART_PICTURES.exists():
        return w_map, v_map
    try:
        txt = SG_ART_PICTURES.read_text(encoding="utf-8")
        data = json.loads(txt[txt.index("{") : txt.rindex("}") + 1])
        for k, arr in (data.get("weapons") or {}).items():
            if isinstance(arr, list) and len(arr) >= 2:
                url = f"/api/sg-art/weapons/{arr[1]}"
                w_map[k.lower()] = url
                if arr[0]:
                    w_map[str(arr[0]).lower()] = url
        for k, arr in (data.get("vehicles") or {}).items():
            if isinstance(arr, list) and len(arr) >= 2:
                url = f"/api/sg-art/vehicles/{arr[1]}"
                v_map[k.lower()] = url
                if arr[0]:
                    v_map[str(arr[0]).lower()] = url
    except Exception:
        pass
    return w_map, v_map


def find_newest_story_slot(save_folder: Path) -> Path:
    editable = save_folder / "editable"
    search_root = editable if editable.exists() else save_folder
    best_path: Path | None = None
    best_time = -1
    for p in search_root.rglob("0000-Save Game Data"):
        raw = p.read_bytes()
        det = xboxsave.detect(raw)
        if det.get("story") and det.get("supported"):
            t = int(det.get("time") or 0)
            if t > best_time:
                best_time = t
                best_path = p
    if best_path is None:
        raise FileNotFoundError(f"未在 {save_folder} 中找到可解密的故事模式存档槽位")
    return best_path


def _extract_profile(jsav: bytes, feat: list[dict[str, Any]], fc: dict[str, Any], ms: dict[str, Any]) -> dict[str, Any]:
    by_id = {f["id"]: {e["owner"]: e["value"] for e in (f.get("entries") or [])} for f in feat}

    earnings = []
    for eid, cn in EARNING_CN.items():
        if eid in by_id:
            v = by_id[eid]
            earnings.append({
                "id": eid,
                "label": cn,
                "total": int(v.get(0, 0)),
                "lucia": int(v.get(1, 0)),
                "jason": int(v.get(2, 0)),
            })

    fenced = []
    for line in (fc.get("lines") or []):
        bc = line.get("byCharacter") or {}
        fenced.append({
            "key": line.get("key"),
            "label": CHECKLIST_CN.get(line.get("key") or "", line.get("label")),
            "total": int(line.get("value") or 0),
            "target": int(line.get("of") or 0),
            "lucia": int(bc.get("lucia") or 0),
            "jason": int(bc.get("jason") or 0),
        })

    skills = []
    for sid, cn in SKILL_CN.items():
        if sid in by_id:
            v = by_id[sid]
            skills.append({
                "id": sid,
                "label": cn,
                "total": int(v.get(0, 0)),
                "lucia": int(v.get(1, 0)),
                "jason": int(v.get(2, 0)),
            })

    tp = by_id.get("time_played", {})
    dt = by_id.get("dist_total", {})
    return {
        "chapter": int(ms.get("chapter") or 0),
        "chapters": ms.get("chapters") or [],
        "playtimeHours": {
            "total": round(float(tp.get(0, 0)) / 3600000.0, 1),
            "lucia": round(float(tp.get(1, 0)) / 3600000.0, 1),
            "jason": round(float(tp.get(2, 0)) / 3600000.0, 1),
        },
        "distanceKm": round(float(dt.get(0, 0)) / 1000.0, 1),
        "vehiclesFencedCount": int(fc.get("vehiclesFencedCount") or 0),
        "earnings": earnings,
        "fenced": fenced,
        "skills": skills,
    }


def _extract_weapons(jsav: bytes, cp: dict[str, Any], w_pics: dict[str, str]) -> dict[str, Any]:
    inv_txt = savedit.section(jsav, money.SEC_INV)
    owned_raw = savedit.weapons(inv_txt)
    inv_owner = {0: "露西亚", 1: "杰森"}
    owned = []
    for w in owned_raw:
        lbl = w.get("label") or w.get("name") or w.get("id") or ""
        wname = w.get("name") or ""
        kind_raw = w.get("kind") or ""
        type_raw = w.get("type") or ""
        pic = w_pics.get(wname.lower()) or w_pics.get(lbl.lower()) or ""
        owned.append({
            "owner": inv_owner.get(w.get("inv"), f"槽位{w.get('inv')}"),
            "label": compendium_i18n.translate_weapon(lbl),
            "enLabel": lbl,
            "kind": WEAPON_KIND_CN.get(kind_raw, kind_raw),
            "type": WEAPON_TYPE_CN.get(type_raw, type_raw),
            "image": pic,
        })

    w_type = next((t for t in (cp.get("types") or []) if "weapons" in str(t.get("group") or "") or (t.get("entries") and "weapons" in (t["entries"][0].get("counts") or []))), None)
    discovered_list = []
    total_entries = 0
    if w_type:
        entries = w_type.get("entries") or []
        total_entries = len(entries)
        for e in entries:
            if e.get("discovered"):
                raw_dn = e.get("label") or e.get("name") or e.get("id")
                discovered_list.append(compendium_i18n.translate_weapon(str(raw_dn)))

    return {
        "ownedCount": len(owned),
        "owned": owned,
        "compendiumDiscovered": len(discovered_list),
        "compendiumTotal": total_entries,
        "discoveredNames": sorted(set(discovered_list)),
    }


PAINT_FINISH_CN: dict[str, str] = {
    "Solid Metallic": "金属漆",
    "Premium Metallic": "高级金属漆",
    "Solid Matte": "纯哑光漆",
    "Matte": "哑光漆",
    "Classic": "经典漆",
    "Chrome": "电镀铬",
    "Brushed Metal": "拉丝金属",
    "Pearlescent": "珠光漆",
    "Large Flake Glitter Flip": "大亮片变色龙漆",
    "Glitter Flip": "炫彩变色龙漆",
    "Chameleon": "变色龙漆",
    "Satin": "缎面漆",
}

INDUCTION_CN: dict[str, str] = {
    "turbo": "涡轮增压",
    "supercharger": "机械增压",
}

BOOST_CN: dict[str, str] = {
    "nitrous": "氮气加速",
}

PROTECTION_CN: dict[str, str] = {
    "bulletproof_tyres": "防弹轮胎",
    "armour": "装甲强化",
    "bulletproof_glass": "防弹玻璃",
    "bulletproof": "防弹车身",
}


def _translate_standout_name(raw_name: str) -> str:
    """将常见出众/绝版载具英文名优雅转为中文参考名。"""
    s = str(raw_name or "").strip()
    known = {
        "Smuggler Caracara": "走私者卡拉卡拉",
        "Hornet Growler": "大黄蜂咆哮者",
        "Purple Drank Emerus": "紫醉艾梅鲁斯",
        "Royal Ruby Emerus": "皇家红宝石艾梅鲁斯",
        "Black Widow Emerus": "黑寡妇艾梅鲁斯",
        "Yago's Elegy": "亚戈的挽歌",
        "Sal's Chino": "萨尔的奇诺",
        "Cherry Bomb Chino": "樱桃炸弹奇诺",
        "Vanessa's Growler": "凡妮莎的咆哮者",
        "Red Hot Hustler": "赤热风流",
        "DriveShaft Hustler": "传动轴风流",
        "Chameleon Elegy": "变色龙挽歌",
    }
    if s in known:
        return known[s]
    return compendium_i18n.translate_vehicle(s)


TRACKER_KIND_CN: dict[str, str] = {
    "integrated": "集成防盗追踪器",
    "advanced": "高级防盗追踪器",
    "aircraft": "航空防盗追踪器",
    "military": "军用防盗追踪器",
}


def _load_unowned_garages_from_map(owned_landmark_ids: set[int]) -> list[dict[str, Any]]:
    """从 data/landmarks.json 读取尚未拥有的 10291 车库资产，提取简洁解锁/价格摘要供前端定位。"""
    lm_path = DATA_DIR / "landmarks.json"
    if not lm_path.exists():
        return []
    import re
    try:
        raw = json.loads(lm_path.read_text(encoding="utf-8"))
        items = raw.get("landmarks") if isinstance(raw, dict) else raw
    except Exception:
        return []
    # 反查 landmark_id -> 获取方式简标
    tag_by_lid = {info[0]: info[3] for info in GARAGE_PROP_TO_LANDMARK.values()}
    unowned: list[dict[str, Any]] = []
    for lm in (items or []):
        if lm.get("landmarkCatalogId") != 10291:
            continue
        lid = int(lm.get("id") or 0)
        if not lid or lid in owned_landmark_ids:
            continue
        name = str(lm.get("name") or "").strip()
        desc_plain = re.sub(r"<[^>]+>", " ", str(lm.get("description") or ""))
        desc_plain = " ".join(desc_plain.split())
        # 优先提取价格或简短解锁提示
        hint = ""
        m_price = re.search(r"\$\s*([0-9,]+)|([0-9,]+)\s*美元", desc_plain)
        if m_price:
            num = (m_price.group(1) or m_price.group(2) or "").replace(",", "")
            if num.isdigit():
                hint = f"${int(num):,} 购买"
        if not hint:
            m_unlock = re.search(r"解锁方式[：:]\s*(.+?)(?:停车位|$)", desc_plain)
            if m_unlock:
                raw_h = m_unlock.group(1).strip()
                first_clause = re.split(r"[。；！!]", raw_h, maxsplit=1)[0].strip()
                hint = (first_clause if first_clause else raw_h)
                if len(hint) > 28:
                    hint = hint[:27].rstrip("，,、 ") + "…"
        if not hint:
            hint = tag_by_lid.get(lid, "未解锁")
        unowned.append({
            "landmarkId": lid,
            "catalogId": 10291,
            "label": name,
            "tag": tag_by_lid.get(lid, "未解锁"),
            "hint": hint,
        })
    # 按购买价格优先 -> 名称排序
    def _sort_key(x: dict[str, Any]) -> tuple[int, str]:
        return (0 if x["tag"] == "购买" else (1 if "剧情" in x["tag"] else 2), x["label"])
    unowned.sort(key=_sort_key)
    return unowned


def _extract_garage_deep(jsav: bytes, v_pics: dict[str, str]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """深度解析车库实车、绝版/出众指纹识别、车牌、追踪器、喷漆、改装等级与车位容量体检。"""
    g = garage.read(jsav)
    owner_cn = {"lucia": "露西亚", "jason": "杰森"}

    # 1. 构建车库房产映射表（property_id -> 中文名/英文名/地图点位 ID）
    prop_label_map: dict[str, str] = {}
    prop_en_map: dict[str, str] = {}
    owned_landmark_ids: set[int] = set()
    owned_props: list[dict[str, Any]] = []
    for pr in (g.get("properties") or []):
        pid = str(pr.get("id") or "").lower().removeprefix("0x")
        en_lbl = str(pr.get("label") or pr.get("name") or pid)
        gmap = GARAGE_PROP_TO_LANDMARK.get(pid)
        cn_lbl = gmap[2] if gmap else IMPOUND_NAME_CN.get(pid, en_lbl)
        if pid:
            prop_label_map[pid] = cn_lbl
            prop_en_map[pid] = en_lbl
        if pr.get("owned") and gmap and gmap[1] == 10291:
            owned_landmark_ids.add(gmap[0])

    # 按 spots 统计每处已拥有车库的车位与占用
    spots_by_prop: dict[str, dict[str, Any]] = {}
    for sp in (g.get("spots") or []):
        if sp.get("experimental") or sp.get("notInGame"):
            continue
        pid = str(sp.get("property") or "").lower().removeprefix("0x")
        en_lbl = str(sp.get("label") or prop_en_map.get(pid) or pid)
        gmap = GARAGE_PROP_TO_LANDMARK.get(pid)
        cn_lbl = gmap[2] if gmap else prop_label_map.get(pid, en_lbl)
        if gmap and gmap[1] == 10291:
            owned_landmark_ids.add(gmap[0])
        if pid not in spots_by_prop:
            spots_by_prop[pid] = {
                "id": pid,
                "label": cn_lbl,
                "enLabel": en_lbl,
                "landmarkId": gmap[0] if gmap else None,
                "catalogId": gmap[1] if gmap else None,
                "tag": gmap[3] if gmap else "",
                "total": 0,
                "free": 0,
                "occupied": 0,
            }
        spots_by_prop[pid]["total"] += 1
        if sp.get("free"):
            spots_by_prop[pid]["free"] += 1
        else:
            spots_by_prop[pid]["occupied"] += 1
    owned_props = sorted(spots_by_prop.values(), key=lambda x: (-x["free"], x["label"]))
    unowned_garages = _load_unowned_garages_from_map(owned_landmark_ids)

    # 2. 构建出众/绝版载具指纹索引（车牌 + 改装词集合）
    so_by_model: dict[str, list[dict[str, Any]]] = {}
    for s in (g.get("standouts") or []):
        m = str(s.get("model") or "")
        mp = s.get("mmParts") or ""
        sw = {mp[i : i + 8] for i in range(0, len(mp), 8)} if mp else set()
        so_by_model.setdefault(m, []).append({
            "name": str(s.get("name") or ""),
            "plate": str(s.get("plate") or "").replace(" ", "").upper(),
            "image": str(s.get("image") or ""),
            "words": sw,
            "mission": s.get("mission"),
            "note": s.get("note"),
        })

    vehicles_raw = g.get("vehicles") or []
    model_counts: dict[str, int] = {}
    for v in vehicles_raw:
        m = str(v.get("model") or v.get("label") or "")
        model_counts[m] = model_counts.get(m, 0) + 1

    garage_list: list[dict[str, Any]] = []
    standout_cnt = 0
    chameleon_cnt = 0
    has_tracker_cnt = 0
    unregistered_cnt = 0
    tracker_car_names: list[str] = []
    unregistered_car_names: list[str] = []
    damaged_cnt = 0
    total_repair_cost = 0
    bulletproof_cnt = 0
    police_cnt = 0
    tracker_unlock_state = str((g.get("tracker") or {}).get("state") or "")

    for v in vehicles_raw:
        lbl = str(v.get("label") or v.get("model") or "")
        cn_lbl = compendium_i18n.translate_vehicle(lbl)
        model = str(v.get("model") or "")
        where_raw = str(v.get("where") or "")
        stor_raw = str(v.get("storage") or "")
        prop_id = str(v.get("property") or "").lower().removeprefix("0x")
        gmap_car = GARAGE_PROP_TO_LANDMARK.get(prop_id) if prop_id else None
        prop_lbl = prop_label_map.get(prop_id, "") if prop_id else ""
        prop_en_lbl = prop_en_map.get(prop_id, "") if prop_id else ""
        spot_idx = v.get("spot")

        # 绝版/出众载具匹配（车牌精准匹配 或 >=70% 改装词重合）
        vw = set((v.get("mods") or {}).get("words") or [])
        plate_raw = str(v.get("plate") or "").strip()
        plate_clean = " ".join(plate_raw.split())
        plate_norm = plate_raw.replace(" ", "").upper()
        matched_so = None
        best_ratio = 0.0
        for cand in so_by_model.get(model, []):
            if cand["plate"] and plate_norm and cand["plate"] == plate_norm:
                matched_so = cand
                best_ratio = 1.0
                break
            if cand["words"] and vw:
                inter = len(cand["words"] & vw)
                ratio = inter / max(1, len(cand["words"]))
                if ratio >= 0.70 and ratio > best_ratio:
                    best_ratio = ratio
                    matched_so = cand

        so_info = None
        pic = v_pics.get(lbl.lower()) or v_pics.get(model.lower()) or ""
        if matched_so:
            standout_cnt += 1
            so_img = f"/api/sg-art/standouts/{matched_so['image']}" if matched_so.get("image") else ""
            if so_img:
                pic = so_img
            so_info = {
                "name": matched_so["name"],
                "cnName": _translate_standout_name(matched_so["name"]),
                "ratio": int(round(best_ratio * 100)),
                "image": so_img,
            }

        # 车漆工艺与变色龙稀有漆
        pf = v.get("paintFinish") if isinstance(v.get("paintFinish"), dict) else {}
        pf_raw = str(pf.get("name") or "").strip()
        is_chameleon = bool(pf.get("shift")) or ("flip" in pf_raw.lower()) or ("chameleon" in pf_raw.lower())
        if is_chameleon:
            chameleon_cnt += 1
            pf_cn = PAINT_FINISH_CN.get(pf_raw, pf_raw or "变色龙稀有漆")
        else:
            pf_cn = PAINT_FINISH_CN.get(pf_raw, pf_raw) if pf_raw else ""

        # 性能改装与防弹/警用
        perf_raw = v.get("perf") if isinstance(v.get("perf"), dict) else {}
        perf = {
            "engine": int(perf_raw.get("engine") or 0),
            "transmission": int(perf_raw.get("transmission") or 0),
            "induction": INDUCTION_CN.get(str(perf_raw.get("induction") or "").lower(), str(perf_raw.get("induction") or "")),
            "boost": BOOST_CN.get(str(perf_raw.get("boost") or "").lower(), str(perf_raw.get("boost") or "")),
        }
        prot_list = [PROTECTION_CN.get(str(x).lower(), str(x)) for x in (v.get("protection") or []) if x]
        if prot_list:
            bulletproof_cnt += 1

        is_police = bool(v.get("policeLook") or v.get("siren") or v.get("policeVariantLabel"))
        if is_police:
            police_cnt += 1

        # 活跃出库状态、防盗追踪器（偷来车未拆追踪器不可改装/登记）与红标未登记检测
        is_active = bool(v.get("tracked"))  # ScriptVehicleTracking: 当前停在街头的活跃车
        tracker_kind = str(v.get("trackerKind") or "")
        tracker_kind_cn = TRACKER_KIND_CN.get(tracker_kind, tracker_kind) if tracker_kind else ""
        is_tagged = bool(v.get("tagged"))  # VehicleBitSets 0x10: 红标 / 未合法登记标记
        is_pool_only = (where_raw == "storage" and stor_raw == "pool")
        is_unregistered_risk = is_tagged or is_pool_only

        if tracker_kind:
            has_tracker_cnt += 1
            tracker_car_names.append(so_info["cnName"] if so_info else cn_lbl)
        if is_unregistered_risk:
            unregistered_cnt += 1
            unregistered_car_names.append(so_info["cnName"] if so_info else cn_lbl)

        cond = v.get("condition") if isinstance(v.get("condition"), dict) else {}
        repair_cost = int(v.get("repairCost") or 0)
        damaged = bool(cond.get("damaged")) or repair_cost > 0
        if damaged:
            damaged_cnt += 1
            total_repair_cost += repair_cost

        is_dup = model_counts.get(model, 0) > 1
        highlights: list[str] = []
        risks: list[str] = []
        if so_info:
            highlights.append(f"疑似绝版：{so_info['cnName']} ({so_info['ratio']}%)")
        if is_chameleon:
            highlights.append(pf_cn or "变色龙稀有漆")
        if prot_list:
            highlights.append(" / ".join(prot_list))
        if is_police:
            highlights.append(str(v.get("policeVariantLabel") or "警用特勤版"))
        if perf["boost"]:
            highlights.append(perf["boost"])
        if perf["induction"]:
            highlights.append(perf["induction"])

        if tracker_kind_cn:
            risks.append(f"带{tracker_kind_cn} · 改装受限")
        if is_tagged:
            risks.append("红标 / 未登记（可能无法改装或易丢失）")
        elif is_pool_only:
            risks.append("暂存池未入车库 · 建议尽快登记入库")
        if repair_cost >= 1000:
            risks.append(f"车损待修 ${repair_cost:,}")
        elif repair_cost > 0:
            risks.append(f"轻微待修 ${repair_cost:,}")
        if is_dup:
            risks.append("车库重复车型")

        garage_list.append({
            "label": cn_lbl,
            "enLabel": lbl,
            "model": model,
            "appName": str(v.get("appName") or ""),
            "owner": owner_cn.get(str(v.get("owner") or "").lower(), "共享"),
            "where": WHERE_CN.get(where_raw, where_raw),
            "storage": WHERE_CN.get(stor_raw, stor_raw),
            "propertyId": prop_id,
            "propertyLabel": prop_lbl,
            "propertyEnLabel": prop_en_lbl,
            "propertyLandmarkId": gmap_car[0] if gmap_car else None,
            "propertyCatalogId": gmap_car[1] if gmap_car else None,
            "spot": (int(spot_idx) + 1) if spot_idx is not None else None,
            "modded": bool(v.get("modded") or perf["engine"] > 0 or perf["boost"] or perf["induction"] or is_chameleon),
            "activeInWorld": is_active,
            "tracked": is_active,
            "trackerKind": tracker_kind,
            "trackerKindCn": tracker_kind_cn,
            "tagged": is_tagged,
            "unregisteredRisk": is_unregistered_risk,
            "plate": plate_clean,
            "standout": so_info,
            "paintFinish": pf_cn,
            "isChameleon": is_chameleon,
            "perf": perf,
            "protection": prot_list,
            "isPolice": is_police,
            "repairCost": repair_cost,
            "damaged": damaged,
            "fuelPct": int(round(float(cond["fuel"]) * 100)) if cond.get("fuel") is not None else None,
            "dirtPct": int(round(float(cond["dirt"]) * 100)) if cond.get("dirt") is not None else None,
            "installedPartsCount": len(v.get("installedParts") or []),
            "trunkCount": len(v.get("trunk") or []),
            "isDuplicate": is_dup,
            "highlights": highlights,
            "risks": risks,
            "image": pic,
        })

    # 按稀有度（绝版/变色龙优先）→ 个人随身 → 名称排序
    garage_list.sort(key=lambda x: (
        0 if x["standout"] else (1 if x["isChameleon"] else 2),
        0 if x["owner"] != "共享" else 1,
        x["label"],
    ))

    dup_summary = []
    seen_dup: set[str] = set()
    for c in garage_list:
        if c["isDuplicate"] and c["model"] not in seen_dup:
            seen_dup.add(c["model"])
            dup_summary.append({"label": c["label"], "count": model_counts[c["model"]]})

    total_spots = sum(p["total"] for p in owned_props)
    free_spots = sum(p["free"] for p in owned_props)
    empty_garages = [p["label"] for p in owned_props if p["free"] > 0]

    audit = {
        "totalCars": len(garage_list),
        "maxVehicles": int(g.get("maxVehicles") or 40),
        "propertiesOwned": len(owned_props),
        "totalSpots": total_spots,
        "freeSpots": free_spots,
        "emptyGarages": empty_garages,
        "standoutCount": standout_cnt,
        "chameleonCount": chameleon_cnt,
        "hasTrackerCount": has_tracker_cnt,
        "trackerCarNames": tracker_car_names,
        "trackerUnlockState": tracker_unlock_state,
        "unregisteredCount": unregistered_cnt,
        "unregisteredCarNames": unregistered_car_names,
        "damagedCount": damaged_cnt,
        "totalRepairCost": total_repair_cost,
        "bulletproofCount": bulletproof_cnt,
        "policeCount": police_cnt,
        "duplicateModels": dup_summary,
        "plateClashes": len(g.get("numberClashes") or []),
        "properties": owned_props,
        "unownedGarages": unowned_garages,
        "mappedGarageCount": sum(1 for p in owned_props if p.get("landmarkId")),
    }
    return garage_list, audit


def inspect_garage_from_save_path(save_path: Path, keys_path: Path) -> dict[str, Any]:
    """独立只读车库体检入口（兼容旧 save_report.json，无需重新导档即可立即展示）。"""
    raw = save_path.read_bytes()
    if _is_jsav(raw):
        jsav = raw
    else:
        det = xboxsave.detect(raw)
        if det.get("format") == "slayer":
            raw = xboxsave.unwrap_slayer(raw)
        keys = xboxsave.parse_keys(keys_path.read_bytes())
        jsav, _ = xboxsave.decode(raw, keys)
    _, v_pics = _load_art_maps()
    garage_list, audit = _extract_garage_deep(jsav, v_pics)
    return {"ok": True, "garageCount": len(garage_list), "garage": garage_list, "garageAudit": audit}


def _extract_vehicles(jsav: bytes, cp: dict[str, Any], v_pics: dict[str, str]) -> dict[str, Any]:
    garage_list, audit = _extract_garage_deep(jsav, v_pics)

    vc = vehicles_compendium.read(jsav)
    v_type = next((t for t in (cp.get("types") or []) if t.get("entries") and "vehicles" in (t["entries"][0].get("counts") or [])), None)
    discovered_names = []
    if v_type:
        for e in (v_type.get("entries") or []):
            if e.get("discovered"):
                raw_vn = e.get("label") or e.get("name") or e.get("id")
                discovered_names.append(compendium_i18n.translate_vehicle(str(raw_vn)))

    return {
        "garageCount": len(garage_list),
        "garage": garage_list,
        "garageAudit": audit,
        "studiedCount": int(vc.get("studiedVehicles") or 0),
        "compendiumPercent": round(float(vc.get("percent") or 0.0), 1),
        "discoveredNames": sorted(set(discovered_names)),
    }


def _extract_wardrobe(jsav: bytes, c2: dict[str, Any]) -> dict[str, Any]:
    have = wardrobecheck._have(jsav) or {}
    clothing_meta = {int(e["id"], 16): e for e in itemcatalog.ITEMS if e.get("k") == "clothing"}
    total_catalog = len(clothing_meta)

    by_char = {}
    for who in ("lucia", "jason"):
        ids = have.get(who) or set()
        owned_clothing = [clothing_meta[i] for i in ids if i in clothing_meta]
        sub_counts: dict[str, int] = {}
        for item in owned_clothing:
            sub = str(item.get("sub") or item.get("cat") or item.get("slot") or "other")
            sub_cn = WARDROBE_CAT_CN.get(sub, sub)
            sub_counts[sub_cn] = sub_counts.get(sub_cn, 0) + 1
        by_char[who] = {
            "ownedClothing": len(owned_clothing),
            "totalInventoryItems": len(ids),
            "categories": sorted(sub_counts.items(), key=lambda kv: -kv[1])[:12],
            "ownedIds": sorted(f"{i:08x}" for i in ids if i in clothing_meta),
        }

    watches_cat = next((c for c in (c2.get("categories") or []) if c.get("key") == "watches"), {})
    brands_cn = {WATCH_BRAND_CN.get(k, k): v for k, v in (watches_cat.get("brands") or {}).items()}
    return {
        "catalogTotal": total_catalog,
        "lucia": by_char["lucia"],
        "jason": by_char["jason"],
        "watchesFound": int(watches_cat.get("found") or 0),
        "watchesTotal": int(watches_cat.get("gameTotal") or 34),
        "watchBrands": brands_cn,
    }


def _extract_trophies(jsav: bytes, platform: str) -> dict[str, Any]:
    tr = trophydata.read(jsav)
    aw_list = ((tr.get("awards") or {}).get("awards") or [])
    meta_path = DATA_DIR / "trophies_meta.json"
    if not meta_path.exists():
        bundled_meta = BASE_DIR / "bundled_data" / "trophies_meta.json"
        if bundled_meta.exists():
            meta_path = bundled_meta
    gs_list: list[dict[str, Any]] = []
    if meta_path.exists():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            gs_list = meta.get("xbox" if platform == "xbox" else "ps5") or []
        except Exception:
            gs_list = []

    items = []
    done_by_grade = {"platinum": 0, "gold": 0, "silver": 0, "bronze": 0}
    total_by_grade = {"platinum": 0, "gold": 0, "silver": 0, "bronze": 0}
    total_gs = 0
    done_gs = 0
    non_plat_done = 0

    raw_trophies = tr.get("trophies") or []
    for idx, t in enumerate(raw_trophies):
        tid = t.get("id") or ""
        grade = t.get("grade") or "bronze"
        if grade in total_by_grade:
            total_by_grade[grade] += 1

        # 结合存档 awards 54项精确解锁位 + settable 统计进度
        award_done = bool(idx > 0 and (idx - 1) < len(aw_list) and aw_list[idx - 1].get("done"))
        raw_state = t.get("state")
        if award_done or raw_state == "done":
            state = "done"
        elif raw_state == "partial":
            state = "partial"
        else:
            state = "none"

        if state == "done":
            if grade in done_by_grade:
                done_by_grade[grade] += 1
            if idx > 0:
                non_plat_done += 1

        # Xbox 列表中「罪城有价！」(0G) 在最后一位 [54]，其余 [0..53] 对应 trophydata [1..54]
        mapped_idx = ((idx - 1) if idx > 0 else 54) if platform == "xbox" else idx
        gs_item = gs_list[mapped_idx] if mapped_idx < len(gs_list) else {}

        cn_name, cn_req = TROPHY_CN.get(tid, (t.get("name") or tid, t.get("req") or ""))
        official_title = gs_item.get("title") or cn_name
        official_desc = gs_item.get("description") or cn_req
        g_score = int(gs_item.get("gamerScore") or 0)
        total_gs += g_score
        if state == "done":
            done_gs += g_score

        items.append({
            "id": tid,
            "name": official_title,
            "enName": t.get("name") or "",
            "grade": grade,
            "gamerScore": g_score,
            "earnedRate": gs_item.get("earnedRate") or "",
            "icon": gs_item.get("localIcon") or "",
            "req": official_desc,
            "state": state,
            "detail": t.get("detail"),
        })

    # 若全部 54 项非白金成就均已完成，则白金/全成就自动标为 done
    if items and non_plat_done >= 54 and items[0]["state"] != "done":
        items[0]["state"] = "done"
        done_by_grade["platinum"] += 1

    # 排序：已解锁优先，其次进行中，最后未解锁
    order_rank = {"done": 0, "partial": 1, "none": 2}
    items.sort(key=lambda x: order_rank.get(x["state"], 9))

    return {
        "platform": platform,
        "summary": {
            "total": len(items),
            "doneTotal": sum(done_by_grade.values()),
            "totalGamerscore": total_gs,
            "doneGamerscore": done_gs,
            "totalByGrade": total_by_grade,
            "doneByGrade": done_by_grade,
        },
        "items": items,
    }


def _apply_169_upstream_mappings(
    jsav: bytes,
    matched_ids: set[int],
    matched_details: list[dict[str, Any]],
    category_floors: dict[str, int],
) -> None:
    """save-garage v1.69.1 新增模块的有源码依据映射；每个模块独立容错，单个模块异常绝不影响存档导入。"""
    # 1) engine/moseslist.py：ScriptAmbientObjective(86572177) 中摩西 7 个差事的逐项 Flags/State，
    #    done = Flags&0x41==0x41 且 State==3，failed = Flags&0x43==0x42 且 State==0（二者互斥）。
    #    已直达车辆数 = jobsOver - jobsFailed；上游未公开 7 个任务哈希与具体车名的对应，
    #    故仅作为「摩西差事」(10281, 共 7 点) 的分类保底计数，不猜测单点映射。
    try:
        import moseslist
        sv = fl.Save(jsav)
        info = moseslist.read_fix(sv) if hasattr(moseslist, "read_fix") else None
        if info is not None:
            delivered = max(0, min(7, int(info.get("jobsOver", 0)) - int(info.get("jobsFailed", 0))))
        else:
            got = moseslist._look(sv)
            delivered = max(0, min(7, int(got[1]) - int(got[2]))) if got is not None else 0
        if delivered > 0:
            category_floors["10281"] = max(category_floors.get("10281", 0), delivered)
    except Exception:
        pass

    # 2) engine/safehouse.py：homes() 的 'open' 表示产权 + 房产行 + 内容标签 + Discovery 全部就绪；
    #    house_state() 的 'chapter1'/'standing' 表示杰森的房子仍在（未被剧情烧毁或已修复）。
    try:
        import safehouse
        homes = safehouse.homes(jsav)
        for key, (sid, _cn, en) in SAFEHOUSE_HOME_TO_GAMERSKY.items():
            if homes.get(key) == "open" and sid not in matched_ids:
                matched_ids.add(sid)
                matched_details.append({"id": sid, "category": "藏身处", "enName": en})
        if safehouse.house_state(jsav) in ("chapter1", "standing") and 915670 not in matched_ids:
            matched_ids.add(915670)
            matched_details.append({"id": 915670, "category": "藏身处", "enName": "Jason's Keys House"})
    except Exception:
        pass

    # 3) 自动勾选玩家已拥有的 10291 车库资产（严格基于 GARAGE_PROP_TO_LANDMARK 已核对映射）
    try:
        g_info = garage.read(jsav)
        for pr in (g_info.get("properties") or []):
            if not pr.get("owned"):
                continue
            pid = str(pr.get("id") or "").lower().removeprefix("0x")
            gmap = GARAGE_PROP_TO_LANDMARK.get(pid)
            if not gmap or gmap[1] != 10291:
                continue
            lid, _cid, cn_name, _tag = gmap
            if lid not in matched_ids:
                matched_ids.add(lid)
                matched_details.append({
                    "id": lid,
                    "category": "车库",
                    "enName": str(pr.get("label") or cn_name),
                })
    except Exception:
        pass


def parse_jsav_and_sync(
    jsav: bytes,
    slot: str,
    title: str,
    story_percent: float,
    platform: str,
    save_path: Path,
    merge_existing: bool = True,
) -> dict[str, Any]:
    w_pics, v_pics = _load_art_maps()

    cl = checklist.read(jsav)
    c2 = collectibles2.read(jsav)
    gg = gangs.read(jsav)
    rb = robberies.read(jsav)
    hp = hoops.read(jsav)
    tk = tasks.read(jsav)
    ms = missions.read(jsav)
    act = activities2.read(jsav)
    fc = fencing.read(jsav)
    cp = compendium.read(jsav)
    st_txt = savedit.section(jsav, money.SEC_STAT)
    feat = savedit.featured(st_txt)

    # 1. 整理 100% 官方进度清单
    checklist_rows = []
    for line in cl.get("lines", []):
        k = line.get("key") or ""
        checklist_rows.append({
            "key": k,
            "label": CHECKLIST_CN.get(k, line.get("label") or k),
            "enLabel": line.get("label") or "",
            "section": line.get("section") or "",
            "value": line.get("shown"),
            "of": line.get("of"),
            "unit": line.get("unit"),
            "percent": round(float(line.get("percent") or 0.0), 2),
            "done": bool(line.get("done")),
        })

    # 2. 匹配可精准定位到游民地图的已完成点位 ID
    matched_ids: set[int] = set()
    matched_details: list[dict[str, Any]] = []

    cleared_gangs = [g for g in (gg.get("locations") or []) if g.get("cleared")]
    for g in cleared_gangs:
        lbl = g.get("label") or ""
        gid = GANG_TO_GAMERSKY.get(lbl)
        if gid:
            matched_ids.add(gid)
            matched_details.append({"id": gid, "category": "帮派作业点", "enName": lbl})

    fully_robberies = [r for r in (rb.get("locations") or []) if r.get("fullyHit")]
    for r in fully_robberies:
        lbl = r.get("label") or ""
        sz = r.get("size")
        rid = ROBBERY_TO_GAMERSKY.get((lbl, sz)) or ROBBERY_TO_GAMERSKY.get((lbl, None))
        if rid:
            matched_ids.add(rid)
            matched_details.append({"id": rid, "category": f"差事({r.get('type')})", "enName": lbl})

    cur_chapter = int(ms.get("chapter") or 0)
    for req_ch, sid, sname in SAFEHOUSE_BY_CHAPTER:
        if cur_chapter >= req_ch:
            matched_ids.add(sid)
            matched_details.append({"id": sid, "category": "藏身处", "enName": f"Chapter {req_ch} ({sname})"})

    for line in (act.get("lines") or []):
        if line.get("key") == "drones":
            for it in (line.get("items") or []):
                if (it.get("routesCompleted") or 0) > 0:
                    did = DRONE_TO_GAMERSKY.get(it.get("id") or "")
                    if did:
                        matched_ids.add(did)
                        matched_details.append({"id": did, "category": "无人机", "enName": it.get("id")})

    s_obj = fl.Save(jsav)
    tabs = collectibles2._tables(s_obj.text(collectibles2.SEC))
    for c in carddata.CARDS:
        k, _item, team, _player, label = c
        if collectibles2._found(tabs, "U", [k])[0] or collectibles2._found(tabs, "I", [k])[0]:
            cid = CARD_TO_GAMERSKY.get((team, label))
            if cid:
                matched_ids.add(cid)
                matched_details.append({"id": cid, "category": f"收藏卡({team})", "enName": label})

    # 3. 仅解析出总计数的子分类保底表 (catalogId -> saveFloorCount)
    c2_by_key = {c.get("key"): c for c in (c2.get("categories") or [])}
    act_by_key = {a.get("key"): a for a in (act.get("lines") or [])}
    feat_by_id = {f["id"]: {e["owner"]: e["value"] for e in (f.get("entries") or [])} for f in feat}

    category_floors: dict[str, int] = {}
    def _set_floor(cat_id: int, val: int) -> None:
        if val > 0:
            category_floors[str(cat_id)] = int(val)

    _set_floor(10299, int((c2_by_key.get("magazines") or {}).get("found") or 0))
    _set_floor(10295, int((c2_by_key.get("underwater") or {}).get("found") or 0))
    _set_floor(10373, int((c2_by_key.get("extras") or {}).get("ahol") or 0))
    _set_floor(10310, int(hp.get("scored") or 0))
    _set_floor(10302, int((feat_by_id.get("meditations") or {}).get(0, 0)))
    _set_floor(10304, int((c2_by_key.get("watches") or {}).get("found") or 0))
    _set_floor(10393, int(((c2_by_key.get("kenton") or {}).get("treasures") or {}).get("found") or 0))
    _set_floor(10313, int((act_by_key.get("races") or {}).get("done") or 0))
    _set_floor(10370, int((act_by_key.get("videogames") or {}).get("done") or 0))
    _apply_169_upstream_mappings(jsav, matched_ids, matched_details, category_floors)

    # 4. 合并写入 data/progress.json
    progress_path = DATA_DIR / "progress.json"
    existing_ids: set[int] = set()
    existing_ids: set[int] = set()
    existing_ops: dict[str, Any] = {}
    existing_pins: list[dict[str, Any]] = []
    if progress_path.exists():
        try:
            old = json.loads(progress_path.read_text(encoding="utf-8"))
            if merge_existing:
                existing_ids = {int(x) for x in (old.get("collectedIds") or [])}
                if isinstance(old.get("ops"), dict):
                    existing_ops = dict(old.get("ops"))
            if isinstance(old.get("customPins"), list):
                existing_pins = list(old.get("customPins"))
        except Exception:
            existing_ids = set()

    merged_ids = sorted(existing_ids | matched_ids)
    now_ms = int(time.time() * 1000)
    for mid in matched_ids:
        if str(mid) not in existing_ops:
            existing_ops[str(mid)] = [1, now_ms]
    progress_payload = {
        "count": len(merged_ids),
        "updatedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
        "rev": now_ms,
        "sourceSave": f"[{platform.upper()}] {slot} ({title})",
        "collectedIds": merged_ids,
        "ops": existing_ops,
        "customPins": existing_pins,
    }
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    progress_path.write_text(json.dumps(progress_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    # 5. 保存完整存档档案报告 data/save_report.json
    compendium_hashes: dict[str, dict[str, int]] = {"animals": {}, "vehicles": {}, "weapons": {}}
    for t in (cp.get("types") or []):
        g = str(t.get("group") or "")
        if g in compendium_hashes:
            for e in (t.get("entries") or []):
                if e.get("discovered"):
                    try:
                        h_int = int(str(e["id"]).replace("0x", ""), 16)
                        compendium_hashes[g][str(h_int)] = int(e.get("flag") or 1)
                    except Exception:
                        continue

    report = {
        "parsedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
        "savePath": str(save_path),
        "platform": platform,
        "slot": slot,
        "title": title,
        "storyPercent": round(float(story_percent), 2),
        "overallPercent": round(float((cl.get("overall") or {}).get("computed") or 0.0), 2),
        "checklistComplete": cl.get("complete"),
        "checklistTotal": cl.get("of"),
        "optionalTasksDone": len(tk.get("done") or []),
        "mappedToMapCount": len(matched_ids),
        "totalProgressCount": len(merged_ids),
        "categoryFloors": category_floors,
        "checklist": checklist_rows,
        "profile": _extract_profile(jsav, feat, fc, ms),
        "trophies": _extract_trophies(jsav, platform),
        "weapons": _extract_weapons(jsav, cp, w_pics),
        "vehicles": _extract_vehicles(jsav, cp, v_pics),
        "wardrobe": _extract_wardrobe(jsav, c2),
        "compendiumHashes": compendium_hashes,
        "mappedItems": matched_details,
    }
    report_path = DATA_DIR / "save_report.json"
    prev_report: dict[str, Any] | None = None
    if report_path.exists():
        try:
            prev_report = json.loads(report_path.read_text(encoding="utf-8"))
        except Exception:
            prev_report = None

    report["sessionDiff"] = _compute_session_diff_and_save_history(report, prev_report)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def _compute_session_diff_and_save_history(report: dict[str, Any], prev_report: dict[str, Any] | None) -> dict[str, Any]:
    """计算本次存档同步相对上次快照的进度变化战报，并追加轻量化历史曲线快照至 data/save_history.json。"""
    history_path = DATA_DIR / "save_history.json"
    snapshots: list[dict[str, Any]] = []
    if history_path.exists():
        try:
            raw = json.loads(history_path.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                snapshots = raw
            elif isinstance(raw, dict) and isinstance(raw.get("snapshots"), list):
                snapshots = raw["snapshots"]
        except Exception:
            snapshots = []

    def _to_snap(r: dict[str, Any]) -> dict[str, Any]:
        prof = r.get("profile") or {}
        tr_items = (r.get("trophies") or {}).get("items") or []
        tr_done_ids = sorted(str(t.get("id") or "") for t in tr_items if t.get("state") == "done" and t.get("id"))
        ch = r.get("compendiumHashes") or {}
        m_ids = sorted(int(x["id"]) for x in (r.get("mappedItems") or []) if x.get("id") is not None)
        cl_map = {str(c.get("label") or ""): float(c.get("value") or 0) for c in (r.get("checklist") or []) if c.get("label")}
        return {
            "parsedAt": r.get("parsedAt") or "",
            "platform": r.get("platform") or "xbox",
            "slot": r.get("slot") or "",
            "title": r.get("title") or "",
            "chapter": int(prof.get("chapter") or 0),
            "storyPercent": round(float(r.get("storyPercent") or 0.0), 2),
            "overallPercent": round(float(r.get("overallPercent") or 0.0), 2),
            "mappedToMapCount": int(r.get("mappedToMapCount") or 0),
            "trophiesDoneCount": len(tr_done_ids),
            "trophiesDoneIds": tr_done_ids,
            "mappedLandmarkIds": m_ids,
            "playtimeHours": round(float((prof.get("playtimeHours") or {}).get("total") or 0.0), 2),
            "compendiumCounts": {
                "vehicles": len(ch.get("vehicles") or {}),
                "weapons": len(ch.get("weapons") or {}),
                "animals": len(ch.get("animals") or {}),
            },
            "checklistVals": cl_map,
        }

    # 若尚无历史记录但已有旧 save_report，先补记旧快照作对比基线
    if not snapshots and prev_report and prev_report.get("slot"):
        snapshots.append(_to_snap(prev_report))

    cur_snap = _to_snap(report)
    prev_snap = snapshots[-1] if snapshots else None

    diff: dict[str, Any] = {
        "hasPrev": bool(prev_snap),
        "prevParsedAt": prev_snap.get("parsedAt", "") if prev_snap else "",
        "prevSlot": prev_snap.get("slot", "") if prev_snap else "",
        "prevTitle": prev_snap.get("title", "") if prev_snap else "",
        "overallDelta": 0.0,
        "storyDelta": 0.0,
        "playtimeDelta": 0.0,
        "chapterPrev": int(prev_snap.get("chapter") or 0) if prev_snap else cur_snap["chapter"],
        "chapterCur": cur_snap["chapter"],
        "newTrophies": [],
        "newLandmarks": [],
        "compendiumDelta": {"vehicles": 0, "weapons": 0, "animals": 0},
        "checklistDeltas": [],
        "hasAnyChange": False,
    }

    if prev_snap:
        diff["overallDelta"] = round(cur_snap["overallPercent"] - float(prev_snap.get("overallPercent") or 0.0), 2)
        diff["storyDelta"] = round(cur_snap["storyPercent"] - float(prev_snap.get("storyPercent") or 0.0), 2)
        diff["playtimeDelta"] = round(cur_snap["playtimeHours"] - float(prev_snap.get("playtimeHours") or 0.0), 2)

        prev_tr_set = set(prev_snap.get("trophiesDoneIds") or [])
        cur_tr_items = (report.get("trophies") or {}).get("items") or []
        new_trs = []
        for t in cur_tr_items:
            tid = str(t.get("id") or "")
            if t.get("state") == "done" and tid and tid not in prev_tr_set:
                new_trs.append({"id": tid, "name": t.get("name") or tid, "gamerScore": t.get("gamerScore") or 0, "grade": t.get("grade") or ""})
        diff["newTrophies"] = new_trs

        prev_lm_set = set(prev_snap.get("mappedLandmarkIds") or [])
        new_lms = []
        for x in (report.get("mappedItems") or []):
            lid = x.get("id")
            if lid is not None and int(lid) not in prev_lm_set:
                new_lms.append({"id": int(lid), "name": x.get("name") or str(lid), "cat": x.get("cat") or ""})
        diff["newLandmarks"] = new_lms[:30]

        p_cc = prev_snap.get("compendiumCounts") or {}
        c_cc = cur_snap["compendiumCounts"]
        diff["compendiumDelta"] = {
            "vehicles": int(c_cc["vehicles"]) - int(p_cc.get("vehicles") or 0),
            "weapons": int(c_cc["weapons"]) - int(p_cc.get("weapons") or 0),
            "animals": int(c_cc["animals"]) - int(p_cc.get("animals") or 0),
        }

        p_cl = prev_snap.get("checklistVals") or {}
        cl_deltas = []
        for row in (report.get("checklist") or []):
            lbl = str(row.get("label") or "")
            if not lbl or lbl not in p_cl:
                continue
            d_val = round(float(row.get("value") or 0.0) - float(p_cl.get(lbl) or 0.0), 2)
            if abs(d_val) >= 0.01:
                cl_deltas.append({"label": lbl, "delta": d_val, "cur": row.get("value"), "of": row.get("of")})
        diff["checklistDeltas"] = cl_deltas[:12]

        diff["hasAnyChange"] = bool(
            abs(diff["overallDelta"]) >= 0.01
            or abs(diff["storyDelta"]) >= 0.01
            or diff["chapterCur"] != diff["chapterPrev"]
            or len(new_trs) > 0
            or len(new_lms) > 0
            or any(v != 0 for v in diff["compendiumDelta"].values())
            or len(cl_deltas) > 0
        )

    # 仅当无历史或本次有实质进度变化/切换了不同存档槽位时追加新快照，避免反复重导同一份存档刷屏
    is_same_as_last = bool(
        prev_snap
        and prev_snap.get("slot") == cur_snap["slot"]
        and not diff["hasAnyChange"]
    )
    if not is_same_as_last:
        snapshots.append(cur_snap)
        snapshots = snapshots[-30:]
        try:
            history_path.write_text(json.dumps({"snapshots": snapshots}, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass

    return diff


def _is_jsav(raw: bytes) -> bool:
    if raw[:4] == b"JSAV":
        return True
    try:
        xboxsave.check_jsav(raw)
        return True
    except Exception:
        return False


def parse_and_sync(save_path: Path, keys_path: Path, merge_existing: bool = True) -> dict[str, Any]:
    raw = save_path.read_bytes()
    # 兼容 PS5 明文 JSAV 与 Xbox 加密 ASAV
    if _is_jsav(raw):
        ms = missions.read(raw)
        pct = float(ms.get("percent") or 0.0)
        slot_name = save_path.parent.name if save_path.name == "memory.dat" else save_path.stem
        return parse_jsav_and_sync(raw, slot_name, f"PS5 存档 ({slot_name})", pct, "ps5", save_path, merge_existing)

    det = xboxsave.detect(raw)
    platform = str(det.get("platform") or "xbox").lower()
    if det.get("format") == "slayer":
        raw = xboxsave.unwrap_slayer(raw)
    keys = xboxsave.parse_keys(keys_path.read_bytes())
    jsav, hdr = xboxsave.decode(raw, keys)
    return parse_jsav_and_sync(jsav, hdr.slot, hdr.title, float(hdr.percent), platform, save_path, merge_existing)


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="解析 GTA 6 Xbox 存档并更新本地地图档案与进度")
    parser.add_argument("--save", default=str(SAVES_DIR / "2026-12-20_22-10-47_677367"))
    parser.add_argument("--keys", default=str(SAVES_DIR / "keys.json"))
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    sp = Path(args.save)
    if sp.is_dir():
        sp = find_newest_story_slot(sp)
    report = parse_and_sync(sp, Path(args.keys), merge_existing=not args.overwrite)

    print(f"存档解析成功: {report['slot']} 「{report['title']}」")
    print(f"官方总完成度: {report['overallPercent']}% | 主线: {report['storyPercent']}% | 第 {report['profile']['chapter']} 章")
    print(f"精准点位映射: {report['mappedToMapCount']} 个 (总勾选 {report['totalProgressCount']} 个)")
    print(f"总计数保底表 (categoryFloors): {report['categoryFloors']}")
    print(
        f"档案统计: 武器持有 {report['weapons']['ownedCount']} / 图鉴 {report['weapons']['compendiumDiscovered']}, "
        f"车库载具 {report['vehicles']['garageCount']} / 图鉴 {report['vehicles']['studiedCount']}, "
        f"服装 Lucia {report['wardrobe']['lucia']['ownedClothing']} / Jason {report['wardrobe']['jason']['ownedClothing']}, "
        f"奖杯已确认 {report['trophies']['summary']['doneTotal']}/{report['trophies']['summary']['total']}"
    )


if __name__ == "__main__":
    main()
