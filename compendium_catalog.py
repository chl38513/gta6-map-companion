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
        },
        "vehicles": vehicles,
        "weapons": weapons,
        "animals": animals,
    }
