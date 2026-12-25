"""
GTA 6 全量图鉴构建器（载具 + 武器 + 动物）
- 复用 save-garage 引擎的 compendium.CANDIDATES、vehicles_compendium.PAGE_OF 与 ui/art 高清图
- 自动融合本地 save_report.json 中的存档解锁状态（未发现 / 已发现 / 已驾驶或研究）
- 无存档时也可完整浏览全部图鉴目录
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("GTA6_DATA_DIR") or (BASE_DIR / "data"))
ANIMAL_IMG_MAP_PATH = BASE_DIR / "animal_images_map.json"
_BUNDLED_SG = BASE_DIR / "vendor" / "save-garage"
SG_ROOT = _BUNDLED_SG if _BUNDLED_SG.exists() else Path(os.environ.get("SAVE_GARAGE_ROOT") or (BASE_DIR.parent / "save-garage"))
SG_ENGINE = SG_ROOT / "engine"
SG_ART = SG_ROOT / "ui" / "art"

for _p in (str(BASE_DIR), str(SG_ENGINE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import compendium_i18n

VEH_CAT_CN: dict[str, str] = {
    "Supercars": "超跑",
    "Sports": "跑车",
    "Coupes": "轿跑",
    "Muscle Cars": "肌肉车",
    "Sedans": "轿车",
    "SUVs": "SUV",
    "Pickups": "皮卡",
    "Off-Road": "越野车",
    "Bikes": "摩托与单车",
    "Vans": "厢型车",
    "Trucks": "卡车",
    "Utility": "工程与工具",
    "Industrial": "工业重型",
    "Transport": "公共交通",
    "Emergency": "警用与救援",
    "Military": "军用载具",
    "Watercraft": "船艇",
    "Aircraft": "飞行器",
}

WARDROBE_CAT_CN: dict[str, str] = {
    "tops": "上衣",
    "bottoms": "下装",
    "shoes": "鞋履",
    "hats": "帽子",
    "glasses": "眼镜",
    "underwear": "内衣",
    "jewellery": "珠宝配饰",
    "piercings": "穿孔饰品",
    "bags": "包袋",
    "other": "其他服饰",
}

CN_COLOR_HEX: list[tuple[str, str]] = [
    ("海军蓝", "#1e3a5f"), ("藏蓝", "#1d3557"), ("天蓝", "#56ccf2"), ("浅蓝", "#7ec8e3"), ("深蓝", "#1d4ed8"), ("宝蓝", "#2563eb"), ("蓝", "#3b82f6"),
    ("酒红", "#7f1d1d"), ("暗红", "#991b1b"), ("猩红", "#dc2626"), ("玫红", "#ec4899"), ("桃红", "#f43f5e"), ("粉红", "#f472b6"), ("浅粉", "#fbcfe8"), ("粉", "#f472b6"), ("红", "#ef4444"),
    ("大地绿", "#556b2f"), ("军绿", "#4d5d33"), ("橄榄", "#6b7c32"), ("墨绿", "#14532d"), ("薄荷", "#6ee7b7"), ("翠绿", "#10b981"), ("荧光绿", "#84cc16"), ("浅绿", "#86efac"), ("深绿", "#166534"), ("绿", "#22c55e"),
    ("金黄", "#eab308"), ("鹅黄", "#fde047"), ("柠檬", "#facc15"), ("土黄", "#ca8a04"), ("米黄", "#e8d8b5"), ("黄", "#facc15"), ("金", "#eab308"),
    ("深紫", "#581c87"), ("浅紫", "#c084fc"), ("薰衣草", "#a78bfa"), ("紫红", "#a21caf"), ("紫", "#9333ea"),
    ("青绿", "#14b8a6"), ("蓝绿", "#0d9488"), ("青", "#06b6d4"),
    ("深橙", "#c2410c"), ("橘", "#fb923c"), ("橙", "#f97316"), ("珊瑚", "#fb7185"),
    ("深棕", "#5c3a21"), ("浅棕", "#a47551"), ("咖啡", "#6f4e37"), ("卡其", "#c3b091"), ("驼色", "#c19a6b"), ("沙色", "#d6c29f"), ("米白", "#f3ead8"), ("米色", "#e6d8b9"), ("棕", "#8b5a2b"), ("褐", "#7c4a2d"),
    ("暗灰", "#4b5563"), ("深灰", "#374151"), ("浅灰", "#cbd5e1"), ("炭黑", "#27272a"), ("银", "#cbd5e1"), ("灰", "#9ca3af"),
    ("纯白", "#f8fafc"), ("象牙", "#fefce8"), ("白", "#f1f5f9"),
    ("纯黑", "#18181b"), ("黑", "#1f2937"),
    ("豹纹", "#c68b3e"), ("迷彩", "#5a6b47"), ("牛仔", "#466a8f"), ("彩虹", "#ec4899"), ("透明", "#94a3b8"),
]

_WARDROBE_HAVE_CACHE: dict[str, tuple[float, set[str], set[str]]] = {}


def _parse_cn_garment_colors(cn_name: str) -> tuple[str, str, list[str]]:
    """拆出款式名与括号配色，并解析最多 2 个色块十六进制值。"""
    m = re.search(r"\s*[（(]([^()（）]+)[)）]\s*$", cn_name)
    if not m:
        return cn_name.strip(), "", []
    base = cn_name[: m.start()].strip() or cn_name.strip()
    color_txt = m.group(1).strip()
    parts = [p.strip() for p in re.split(r"[&/、与和\+]+", color_txt) if p.strip()]
    swatches: list[str] = []
    for part in parts[:2]:
        for kw, hx in CN_COLOR_HEX:
            if kw in part:
                if hx not in swatches:
                    swatches.append(hx)
                break
    if not swatches:
        for kw, hx in CN_COLOR_HEX:
            if kw in color_txt:
                swatches.append(hx)
                if len(swatches) >= 2:
                    break
    return base, color_txt, swatches


def _clean_story_note_cn(sn: str) -> str:
    s = re.sub(r"\s*\(issue #\d+\)", "", sn).strip()
    s = re.sub(r";\s*the mission asks.*?stops\.?", "（任务内限定购买，错过无法再买）", s)
    s = s.replace("Given early in Chapter ", "第").replace("Given in Chapter ", "第")
    s = re.sub(r"Chapter\s*(\d+)", r"第\1章", s)
    s = s.replace("Sold at the ", "仅售于 ").replace("Sold at ", "仅售于 ")
    s = s.replace(", and nowhere else", "，其他店铺不售")
    s = s.replace("after ", "完成 ").replace(" and before ", " 后至 ")
    return s


def _resolve_wardrobe_source(item: dict[str, Any], cn_name: str) -> tuple[str, str, list[int], str]:
    """返回 (sourceKind, sourceText, shopCatIds, shopBtnLabel)。"""
    tags = set(item.get("tg") or [])
    cat = str(item.get("cat") or "other")
    if "watch" in tags:
        return "watch", "奢侈手表 · 帮派作业点 / 特定隐藏点拾取", [10285, 10304], "帮派/造型点"
    if "story" in tags or item.get("sn"):
        sn = _clean_story_note_cn(str(item.get("sn") or "").strip())
        txt = f"剧情/任务限定：{sn}" if sn else "主线或支线剧情自动解锁"
        return "story", txt, [10358, 10359], "任务点"
    if item.get("shop"):
        shop_s = str(item.get("shop")).strip()
        return "shop", f"门店：{shop_s}", [10337, 10338, 10339, 10342], "服装店"
    if cat == "shoes":
        return "normal", "鞋类服装店购买 / 探索获取", [10342], "鞋类店"
    if any(k in cn_name for k in ("球衣", "运动", "跑鞋", "瑜伽", "健身", "篮球", "足球", "训练")):
        return "normal", "运动装店购买 / 探索获取", [10338], "运动装店"
    if any(k in cn_name for k in ("西装", "西服", "礼服", "领带", "衬衫", "正装", "燕尾")):
        return "normal", "正装店购买 / 探索获取", [10339], "正装店"
    if any(k in cn_name for k in ("泳衣", "泳裤", "比基尼", "沙滩", "冲浪", "纪念", "夏威夷", "度假")):
        return "normal", "纪念品与泳装店购买", [10340], "泳装/纪念店"
    if any(k in cn_name for k in ("复古", "怀旧", "做旧", "二手", "褪色")):
        return "normal", "旧货店 / 街头探索获取", [10341, 10304], "旧货/造型"
    if cat in ("jewellery", "piercings"):
        return "normal", "珠宝配饰 / 服装店与造型点获取", [10337, 10339, 10304], "服装/造型"
    return "normal", "服装店购买 / 地图造型点拾取", [10337, 10304], "服装/造型"


def _read_owned_wardrobe_ids_fallback(rep: dict[str, Any]) -> tuple[set[str], set[str]]:
    """优先读取 save_report.json 中的 ownedIds；若为旧报告则按需只读解析当前存档槽位。"""
    wd = rep.get("wardrobe") or {}
    lu_list = (wd.get("lucia") or {}).get("ownedIds")
    ja_list = (wd.get("jason") or {}).get("ownedIds")
    if isinstance(lu_list, list) and isinstance(ja_list, list):
        return {str(x).lower() for x in lu_list}, {str(x).lower() for x in ja_list}

    sp_str = str(rep.get("savePath") or "").strip()
    if not sp_str:
        return set(), set()
    sp = Path(sp_str)
    if not sp.exists():
        return set(), set()
    try:
        mtime = sp.stat().st_mtime
        cached = _WARDROBE_HAVE_CACHE.get(sp_str)
        if cached and cached[0] == mtime:
            return cached[1], cached[2]
        import wardrobecheck
        import xboxsave
        raw = sp.read_bytes()
        if raw[:4] == b"JSAV":
            jsav = raw
        else:
            det = xboxsave.detect(raw)
            if det.get("format") == "slayer":
                raw = xboxsave.unwrap_slayer(raw)
            keys_p = DATA_DIR.parent / "saves" / "keys.json"
            if not keys_p.exists():
                keys_p = BASE_DIR / "saves" / "keys.json"
            if not keys_p.exists():
                return set(), set()
            keys = xboxsave.parse_keys(keys_p.read_bytes())
            jsav, _ = xboxsave.decode(raw, keys)
        have = wardrobecheck._have(jsav) or {}
        lu_set = {f"{int(i):08x}" for i in (have.get("lucia") or set())}
        ja_set = {f"{int(i):08x}" for i in (have.get("jason") or set())}
        _WARDROBE_HAVE_CACHE[sp_str] = (mtime, lu_set, ja_set)
        return lu_set, ja_set
    except Exception:
        return set(), set()


def _classify_weapon(name: str, label: str, is_std: bool) -> str:
    s = f"{name} {label}".lower()
    if any(k in s for k in ("knife", "bat", "hammer", "crowbar", "machete", "axe", "knuckle", "golf", "pool", "bottle", "melee", "wrench", "nightstick", "taser", "shocker")):
        return "近战武器"
    if any(k in s for k in ("grenade", "molotov", "mine", "c4", "flare", "smoke", "pipebomb", "thrown", "sticky", "bzgas")):
        return "投掷与爆炸物"
    if any(k in s for k in ("rpg", "launcher", "minigun", "railgun", "heavy")):
        return "重型武器"
    if any(k in s for k in ("sniper", "marksman", "dmr")):
        return "狙击步枪"
    if any(k in s for k in ("shotgun", "pump", "sawed", "sweeper", "bullhead")):
        return "霰弹枪"
    if any(k in s for k in ("lmg", "mg_", "machinegun")):
        return "轻机枪"
    if any(k in s for k in ("smg", "pdw", "submachine", "micro", "mp5", "uzi", "mac")):
        return "冲锋枪"
    if any(k in s for k in ("rifle", "carbine", "ak", "m4", "kz-59", "assault", "bullpup")):
        return "突击步枪"
    if any(k in s for k in ("pistol", "revolver", "handgun", "deagle", "9mm", "glock", "beretta", "colt")):
        return "手枪"
    return "标准武器" if is_std else "特色变体"


def _classify_animal(name: str, label: str) -> tuple[str, str]:
    """返回 (中文分类, 直观图标 emoji)。"""
    s = f"{name} {label}".lower()
    if any(k in s for k in ("dog", "cat", "puppy", "kitten", "retriever", "shepherd", "pug", "poodle", "bulldog", "terrier", "husky", "rottweiler", "chihuahua", "dachshund", "pitbull", "beagle", "boxer", "corgi", "labrador", "dalmatian", "doberman", "hound", "spaniel", "tabby", "siamese", "persian", "calico")):
        ico = "🐱" if any(k in s for k in ("cat", "kitten", "tabby", "siamese", "persian", "calico")) else "🐶"
        return "猫狗与宠物", ico
    if any(k in s for k in ("shark", "dolphin", "whale", "orca", "manatee", "ray", "stingray", "jellyfish", "octopus", "squid", "crab", "lobster", "shrimp", "starfish", "seahorse", "clam", "conch", "sea_turtle", "seaturtle")):
        ico = "🦈" if "shark" in s else ("🐬" if any(k in s for k in ("dolphin", "whale", "orca")) else ("🦀" if any(k in s for k in ("crab", "lobster")) else "🌊"))
        return "海洋与水生", ico
    if any(k in s for k in ("fish", "bass", "trout", "salmon", "tuna", "marlin", "tarpon", "snook", "snapper", "grouper", "perch", "catfish", "gar", "carp", "pike", "mullet", "mackerel", "mahi", "barracuda", "flounder", "bluegill", "crappie", "tilapia", "eel", "minnow", "shad", "drum", "pompano", "cobia", "wahoo", "sailfish", "swordfish")):
        return "鱼类与垂钓", "🐟"
    if any(k in s for k in ("alligator", "gator", "croc", "snake", "python", "viper", "boa", "rattlesnake", "iguana", "lizard", "gecko", "anole", "turtle", "tortoise", "frog", "toad", "salamander", "newt", "skink")):
        ico = "🐊" if any(k in s for k in ("alligator", "gator", "croc")) else ("🐍" if any(k in s for k in ("snake", "python", "viper", "boa")) else ("🐢" if any(k in s for k in ("turtle", "tortoise")) else "🦎"))
        return "爬行与两栖", ico
    if any(k in s for k in ("bird", "eagle", "hawk", "owl", "falcon", "osprey", "vulture", "crow", "raven", "gull", "seagull", "pelican", "heron", "egret", "flamingo", "ibis", "stork", "duck", "goose", "swan", "pigeon", "dove", "parrot", "macaw", "parakeet", "toucan", "cardinal", "jay", "robin", "sparrow", "finch", "wren", "woodpecker", "kingfisher", "hummingbird", "turkey", "chicken", "rooster", "peacock", "cormorant", "plover", "sandpiper", "tern", "crane", "spoonbill", "oriole", "mockingbird", "warbler", "swallow", "martin", "starling", "grackle", "cowbird", "thrasher", "kestrel", "kite", "harrier", "loon", "grebe", "coot", "rail", "quail")):
        ico = "🦅" if any(k in s for k in ("eagle", "hawk", "falcon", "osprey", "vulture", "owl")) else ("🦩" if "flamingo" in s else ("🦜" if any(k in s for k in ("parrot", "macaw", "parakeet")) else "🐦"))
        return "鸟类", ico
    if any(k in s for k in ("deer", "buck", "doe", "boar", "hog", "pig", "bear", "panther", "cougar", "puma", "bobcat", "lynx", "coyote", "fox", "wolf", "raccoon", "opossum", "possum", "skunk", "armadillo", "otter", "beaver", "squirrel", "rabbit", "hare", "rat", "mouse", "bat", "monkey", "cow", "bull", "calf", "horse", "goat", "sheep", "donkey", "mule", "llama", "alpaca", "capybara", "ferret", "weasel", "mink", "badger")):
        ico = "🦌" if any(k in s for k in ("deer", "buck", "doe")) else ("🐻" if "bear" in s else ("🐗" if any(k in s for k in ("boar", "hog", "pig")) else ("🦝" if "raccoon" in s else "🐾")))
        return "陆地野生动物", ico
    return "野生动物", "🐾"


def _load_art_lookup() -> tuple[dict[str, str], dict[str, str], set[str], list[tuple[str, str]]]:
    """从 pictures.js 与 ui/art 目录构建完整的武器/载具图片索引。"""
    w_map: dict[str, str] = {}
    v_map: dict[str, str] = {}
    pic_js = SG_ART / "pictures.js"
    if pic_js.exists():
        try:
            txt = pic_js.read_text(encoding="utf-8")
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

    veh_files: set[str] = set()
    vdir = SG_ART / "vehicles"
    if vdir.exists():
        for p in vdir.glob("*-320.webp"):
            stem = p.name[:-9].lower()
            veh_files.add(stem)
            v_map.setdefault(stem, f"/api/sg-art/vehicles/{p.name}")

    wpn_tokens: list[tuple[str, str]] = []
    wdir = SG_ART / "weapons"
    if wdir.exists():
        for p in wdir.glob("*-192.webp"):
            stem = p.name[:-9].lower()
            url = f"/api/sg-art/weapons/{p.name}"
            w_map.setdefault(stem, url)
            w_map.setdefault(stem.replace("-", " "), url)
            wpn_tokens.append((stem.replace("-", " "), url))
    return w_map, v_map, veh_files, wpn_tokens


def _match_weapon_image(name: str, label: str, w_map: dict[str, str], wpn_tokens: list[tuple[str, str]]) -> str:
    low_l = label.lower()
    low_n = name.lower()
    if low_l in w_map:
        return w_map[low_l]
    if low_n in w_map:
        return w_map[low_n]
    # 针对变体武器（如 "Pete's KZ-59"），按后缀或包含匹配基础武器图
    best_url = ""
    best_len = 0
    for tok, url in wpn_tokens:
        if len(tok) >= 3 and tok in low_l and len(tok) > best_len:
            best_len = len(tok)
            best_url = url
    return best_url


def _load_save_discovered() -> tuple[dict[str, dict[str, int]], dict[str, Any]]:
    """从 data/save_report.json 读取当前存档已发现哈希与状态。"""
    rep_path = DATA_DIR / "save_report.json"
    empty = {"animals": {}, "vehicles": {}, "weapons": {}}
    if not rep_path.exists():
        return empty, {}
    try:
        rep = json.loads(rep_path.read_text(encoding="utf-8"))
    except Exception:
        return empty, {}

    ch = rep.get("compendiumHashes") or {}
    out = {
        "animals": {str(k): int(v) for k, v in (ch.get("animals") or {}).items()},
        "vehicles": {str(k): int(v) for k, v in (ch.get("vehicles") or {}).items()},
        "weapons": {str(k): int(v) for k, v in (ch.get("weapons") or {}).items()},
    }
    # 兼容旧版 save_report.json（尚未包含 compendiumHashes 时按名称匹配回退）
    meta = {
        "hasSave": bool(rep.get("slot")),
        "slot": rep.get("slot") or "",
        "title": rep.get("title") or "",
        "platform": rep.get("platform") or "",
        "legacyVehNames": {str(x).lower() for x in ((rep.get("vehicles") or {}).get("discoveredNames") or [])},
        "legacyWpnNames": {str(x).lower() for x in ((rep.get("weapons") or {}).get("discoveredNames") or [])},
        "rawReport": rep,
    }
    return out, meta


def _load_animal_img_map() -> tuple[dict[str, str], dict[str, str]]:
    exact: dict[str, str] = {}
    normed: dict[str, str] = {}
    if not ANIMAL_IMG_MAP_PATH.exists():
        return exact, normed
    try:
        raw = json.loads(ANIMAL_IMG_MAP_PATH.read_text(encoding="utf-8"))
        for k, rel in raw.items():
            fname = Path(rel).name
            url = f"/api/animal-img/{fname}"
            kl = k.strip().lower()
            exact[kl] = url
            normed[re.sub(r"[^a-z0-9]", "", kl)] = url
    except Exception:
        pass
    return exact, normed


def build_compendium_payload() -> dict[str, Any]:
    import compendium
    import vehicles_compendium

    w_map, v_map, _veh_files, wpn_tokens = _load_art_lookup()
    ani_exact, ani_norm = _load_animal_img_map()
    disc, save_meta = _load_save_discovered()
    page_of: dict[str, str] = getattr(vehicles_compendium, "PAGE_OF", {}) or {}
    game_names: dict[str, str] = getattr(vehicles_compendium, "GAME_NAMES", {}) or {}

    # 1. 载具图鉴
    vehicles = []
    seen_v: set[int] = set()
    for e in (compendium.CANDIDATES.get(3) or []):
        h = int(e["hash"])
        if h in seen_v:
            continue
        seen_v.add(h)
        model = str(e.get("name") or "")
        en_label = str(e.get("label") or model or f"0x{h:08x}")
        cn_label = compendium_i18n.translate_vehicle(en_label)
        raw_cat = page_of.get(model) or page_of.get(model.lower()) or ""
        cat_cn = VEH_CAT_CN.get(raw_cat, "其他载具")
        img = (
            v_map.get(model.lower())
            or v_map.get(en_label.lower())
            or v_map.get(str(game_names.get(model, "")).lower())
            or ""
        )
        flag = disc["vehicles"].get(str(h), 0)
        if not flag and save_meta.get("legacyVehNames"):
            if en_label.lower() in save_meta["legacyVehNames"] or model.lower() in save_meta["legacyVehNames"]:
                flag = 1
        state = "studied" if flag >= 3 else ("discovered" if flag >= 1 else "none")
        vehicles.append({
            "id": str(h),
            "name": cn_label,
            "enName": en_label,
            "code": model,
            "cat": cat_cn,
            "image": img,
            "state": state,
            "isBase": "base" in (e.get("counts") or ()),
        })
    vehicles.sort(key=lambda x: (0 if x["state"] != "none" else 1, x["cat"], x["name"]))

    # 2. 武器图鉴
    weapons = []
    seen_w: set[int] = set()
    for e in (compendium.CANDIDATES.get(5) or []):
        h = int(e["hash"])
        if h in seen_w:
            continue
        seen_w.add(h)
        code = str(e.get("name") or "")
        en_label = str(e.get("label") or code or f"0x{h:08x}")
        cn_label = compendium_i18n.translate_weapon(en_label)
        is_std = "standard" in (e.get("counts") or ()) or code.startswith("weaponspec_")
        cat_cn = _classify_weapon(code, en_label, is_std)
        img = _match_weapon_image(code, en_label, w_map, wpn_tokens)
        flag = disc["weapons"].get(str(h), 0)
        if not flag and save_meta.get("legacyWpnNames"):
            if en_label.lower() in save_meta["legacyWpnNames"] or code.lower() in save_meta["legacyWpnNames"]:
                flag = 1
        state = "discovered" if flag >= 1 else "none"
        weapons.append({
            "id": str(h),
            "name": cn_label,
            "enName": en_label,
            "code": code,
            "cat": cat_cn,
            "isStandard": is_std,
            "image": img,
            "state": state,
        })
    weapons.sort(key=lambda x: (0 if x["isStandard"] else 1, 0 if x["state"] != "none" else 1, x["cat"], x["name"]))

    # 3. 动物图鉴
    animals = []
    seen_a: set[int] = set()
    for e in (compendium.CANDIDATES.get(1) or []):
        h = int(e["hash"])
        if h in seen_a:
            continue
        seen_a.add(h)
        code = str(e.get("name") or "")
        en_label = str(e.get("label") or code.replace("discoverable_name_", "").replace("_", " ").title())
        cn_label = compendium_i18n.translate_animal(en_label)
        cat_cn, emoji = _classify_animal(code, en_label)
        ani_img = ani_exact.get(en_label.lower()) or ani_norm.get(re.sub(r"[^a-z0-9]", "", en_label.lower())) or ""
        flag = disc["animals"].get(str(h), 0)
        state = "studied" if flag >= 3 else ("discovered" if flag >= 1 else "none")
        animals.append({
            "id": str(h),
            "name": cn_label,
            "enName": en_label,
            "code": code,
            "cat": cat_cn,
            "emoji": emoji,
            "image": ani_img,
            "state": state,
        })
    animals.sort(key=lambda x: (0 if x["state"] != "none" else 1, x["cat"], x["name"]))

    def _sum(lst: list[dict[str, Any]]) -> dict[str, int]:
        done = sum(1 for x in lst if x["state"] != "none")
        studied = sum(1 for x in lst if x["state"] == "studied")
        return {"total": len(lst), "discovered": done, "studied": studied}

    # 4. 服装图鉴（代码已保留，入口暂隐藏不开放；开启时改为 True 即可恢复）
    INCLUDE_WARDROBE = False
    wardrobe: list[dict[str, Any]] = []
    if INCLUDE_WARDROBE:
        try:
            import garmentnames_i18n
            import itemcatalog

            zh_names = garmentnames_i18n.names("zh-CN") or {}
            en_names = garmentnames_i18n.names("en") or {} if hasattr(garmentnames_i18n, "names") else {}
            lu_owned, ja_owned = _read_owned_wardrobe_ids_fallback(save_meta.get("rawReport") or {})
            for it in itemcatalog.ITEMS:
                if it.get("k") != "clothing":
                    continue
                iid = str(it.get("id") or "").lower()
                if not iid:
                    continue
                char_code = str(it.get("c") or "L").upper()
                raw_cat = str(it.get("cat") or "other")
                cat_cn = WARDROBE_CAT_CN.get(raw_cat, "其他服饰")
                cn_full = str(zh_names.get(iid) or en_names.get(iid) or it.get("n") or iid)
                en_full = str(en_names.get(iid) or it.get("n") or "")
                base_name, color_txt, swatches = _parse_cn_garment_colors(cn_full)
                tags = set(it.get("tg") or [])
                owned = (iid in lu_owned) if char_code == "L" else (iid in ja_owned)
                is_normal = bool(owned or (tags & {"game", "story", "watch"}))
                src_kind, src_txt, shop_cats, shop_lbl = _resolve_wardrobe_source(it, cn_full)
                wardrobe.append({
                    "id": iid,
                    "name": cn_full,
                    "baseName": base_name,
                    "colorText": color_txt,
                    "swatches": swatches,
                    "enName": en_full,
                    "char": char_code,
                    "cat": cat_cn,
                    "rawCat": raw_cat,
                    "tier": "normal" if is_normal else "extra",
                    "sourceKind": src_kind,
                    "source": src_txt,
                    "shopCats": shop_cats,
                    "shopLabel": shop_lbl,
                    "state": "discovered" if owned else "none",
                })
            wardrobe.sort(key=lambda x: (0 if x["state"] != "none" else 1, 0 if x["tier"] == "normal" else 1, x["cat"], x["name"]))
        except Exception:
            wardrobe = []

    wd_normal = [x for x in wardrobe if x["tier"] == "normal"]
    wd_lu = [x for x in wd_normal if x["char"] == "L"]
    wd_ja = [x for x in wd_normal if x["char"] == "J"]
    wd_summary = {
        "total": len(wardrobe),
        "discovered": sum(1 for x in wardrobe if x["state"] != "none"),
        "normalTotal": len(wd_normal),
        "normalDiscovered": sum(1 for x in wd_normal if x["state"] != "none"),
        "luciaTotal": len(wd_lu),
        "luciaDiscovered": sum(1 for x in wd_lu if x["state"] != "none"),
        "jasonTotal": len(wd_ja),
        "jasonDiscovered": sum(1 for x in wd_ja if x["state"] != "none"),
    }

    return {
        "ok": True,
        "save": {
            "hasSave": bool(save_meta.get("hasSave")),
            "slot": save_meta.get("slot") or "",
            "title": save_meta.get("title") or "",
            "platform": save_meta.get("platform") or "",
        },
        "summary": {
            "vehicles": _sum(vehicles),
            "weapons": _sum(weapons),
            "animals": _sum(animals),
            "wardrobe": wd_summary,
        },
        "vehicles": vehicles,
        "weapons": weapons,
        "animals": animals,
        "wardrobe": wardrobe,
    }
