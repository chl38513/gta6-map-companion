"""
游民星空《GTA 6》互动地图本地秒查 & 自动标注脚本
用法示例:
  python query.py 蓝色丝绸瓦尔顿
  python query.py 瓦尔顿 --limit 10
  python query.py 藏身处 --cat 藏身处 --no-map
  python query.py 蓝色丝绸瓦尔顿 --detail
"""

from __future__ import annotations

import argparse
import html
import json
import math
import re
import sys
import time
from pathlib import Path
from typing import Any
from urllib.parse import quote

from PIL import Image, ImageDraw, ImageFont

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "output"

MAP_ID = 261
MAP_API_BASE = "https://mapapi.gamersky.com"


def load_data() -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
    map_info_path = DATA_DIR / "map_info.json"
    landmarks_path = DATA_DIR / "landmarks.json"
    meta_path = DATA_DIR / "basemap_meta.json"

    if not map_info_path.exists() or not landmarks_path.exists():
        raise FileNotFoundError(
            "本地缓存尚未生成，请先运行: python sync_data.py"
        )

    map_info = json.loads(map_info_path.read_text(encoding="utf-8"))
    landmarks_blob = json.loads(landmarks_path.read_text(encoding="utf-8"))
    landmarks = landmarks_blob.get("landmarks") or []
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    return map_info, landmarks, meta


def get_mercator_params(bounds: list[float]) -> tuple[float, float, float]:
    u, q, x, lt = bounds
    st = x - u
    _t = lt - q
    rt = 1.4
    world_size = float(2 ** math.ceil(math.log2(max(st, _t) * 360.0 / rt)))
    half_rt = rt / 2.0
    ct = math.asinh(math.tan(half_rt * math.pi / 180.0)) / (2.0 * math.pi)
    ox = u + st / 2.0 + world_size * half_rt / 360.0
    oy = q + _t / 2.0 + world_size * ct
    return world_size, ox, oy


def lnglat_to_world(lng: float, lat: float, bounds: list[float]) -> tuple[float, float]:
    world_size, ox, oy = get_mercator_params(bounds)
    wx = ox + world_size * (lng / 360.0)
    wy = oy - world_size * math.asinh(math.tan(lat * math.pi / 180.0)) / (2.0 * math.pi)
    return wx, wy


def compass_direction(dx: float, dy: float) -> str:
    """
    计算目标相对于地标的方位（世界坐标系中 +x 为东，+y 为南）。
    """
    if math.hypot(dx, dy) < 120:
        return "附近"
    # atan2(-dy, dx): 东=0°, 北=90°, 西=180°, 南=-90°
    angle = math.degrees(math.atan2(-dy, dx)) % 360.0
    dirs = ["正东", "东北", "正北", "西北", "正西", "西南", "正南", "东南"]
    idx = int((angle + 22.5) // 45.0) % 8
    return dirs[idx] + "方向"


def nearest_areas(
    lng: float, lat: float, areas: list[dict[str, Any]], bounds: list[float], top_n: int = 3
) -> list[tuple[str, str, float]]:
    wx, wy = lnglat_to_world(lng, lat, bounds)
    scored: list[tuple[float, str, str]] = []
    for a in areas:
        ax = a.get("x")
        ay = a.get("y")
        name = a.get("name")
        if ax is None or ay is None or not name:
            continue
        awx, awy = lnglat_to_world(float(ax), float(ay), bounds)
        dx = wx - awx
        dy = wy - awy
        dist = math.hypot(dx, dy)
        scored.append((dist, name, compass_direction(dx, dy)))
    scored.sort(key=lambda item: item[0])
    return [(name, direction, dist) for dist, name, direction in scored[:top_n]]


def clean_html(text: str | None) -> str:
    if not text:
        return ""
    s = re.sub(r"<br\s*/?>", "\n", text, flags=re.IGNORECASE)
    s = re.sub(r"</p\s*>", "\n", s, flags=re.IGNORECASE)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s)
    lines = [line.strip() for line in s.splitlines() if line.strip()]
    return "\n".join(lines)


def search_landmarks(
    landmarks: list[dict[str, Any]],
    keyword: str,
    category: str | None = None,
    group: str | None = None,
    limit: int = 10,
) -> list[dict[str, Any]]:
    kw = keyword.strip().lower()
    tokens = [t for t in kw.split() if t]
    cat_kw = category.strip().lower() if category else None
    grp_kw = group.strip().lower() if group else None

    results: list[tuple[int, dict[str, Any]]] = []
    for lm in landmarks:
        name = str(lm.get("name") or "")
        cname = str(lm.get("landmarkCatalogName") or "")
        gname = str(lm.get("landmarkCatalogGroupName") or "")
        desc = str(lm.get("description") or "")

        if cat_kw and cat_kw not in cname.lower():
            continue
        if grp_kw and grp_kw not in gname.lower():
            continue

        if not kw:
            results.append((10, lm))
            continue

        nl = name.lower()
        cl = cname.lower()
        dl = desc.lower()

        score = 0
        if nl == kw:
            score = 100
        elif nl.startswith(kw):
            score = 80
        elif kw in nl:
            score = 60
        elif all(t in nl for t in tokens):
            score = 50
        elif kw in cl:
            score = 30
        elif kw in dl:
            score = 20
        else:
            # 简单字符重合模糊匹配
            overlap = sum(1 for ch in set(kw) if ch in nl)
            if len(kw) >= 2 and overlap / len(set(kw)) >= 0.75:
                score = 10

        if score > 0:
            results.append((score, lm))

    results.sort(key=lambda item: (-item[0], len(str(item[1].get("name") or ""))))
    return [lm for _, lm in results[:limit]]


def fetch_live_detail(landmark_id: int) -> dict[str, Any] | None:
    import requests

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Referer": "https://www.gamersky.com/tools/map/gta6/",
        "Origin": "https://www.gamersky.com",
        "Content-Type": "application/json",
    }
    r = requests.post(
        f"{MAP_API_BASE}/landmark/getLandmark",
        headers=headers,
        json={"landmarkId": landmark_id, "userId": ""},
        timeout=15,
    )
    r.raise_for_status()
    data = r.json()
    if data.get("error"):
        return None
    return data.get("landmark")


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        r"C:\Windows\Fonts\msyhbd.ttc",
        r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\simhei.ttf",
        r"C:\Windows\Fonts\simsun.ttc",
    ]
    for fp in candidates:
        if Path(fp).exists():
            try:
                return ImageFont.truetype(fp, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def render_annotated_map(
    lm: dict[str, Any],
    areas: list[dict[str, Any]],
    meta: dict[str, Any],
    crop_size: int = 1100,
) -> Path | None:
    basemap_path = DATA_DIR / "basemap.png"
    if not basemap_path.exists() or not meta:
        return None

    bounds = meta["bounds"]
    scale = float(meta["scale"])
    bx0, by0 = bounds[0], bounds[1]

    lng = float(lm["x"])
    lat = float(lm["y"])
    wx, wy = lnglat_to_world(lng, lat, bounds)
    px = (wx - bx0) * scale
    py = (wy - by0) * scale

    img = Image.open(basemap_path).convert("RGB")
    img_w, img_h = img.size

    half = crop_size // 2
    x0 = int(max(0, min(img_w - crop_size, round(px - half))))
    y0 = int(max(0, min(img_h - crop_size, round(py - half))))
    x1 = min(img_w, x0 + crop_size)
    y1 = min(img_h, y0 + crop_size)

    crop = img.crop((x0, y0, x1, y1)).convert("RGBA")
    draw = ImageDraw.Draw(crop)

    # 1. 绘制裁剪区域内的中文地名标签
    area_font = _load_font(20)
    for a in areas:
        ax, ay, aname = a.get("x"), a.get("y"), a.get("name")
        if ax is None or ay is None or not aname:
            continue
        awx, awy = lnglat_to_world(float(ax), float(ay), bounds)
        apx = (awx - bx0) * scale - x0
        apy = (awy - by0) * scale - y0
        if -80 <= apx <= (x1 - x0) + 80 and -40 <= apy <= (y1 - y0) + 40:
            bbox = draw.textbbox((0, 0), aname, font=area_font)
            tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
            tx, ty = apx - tw / 2, apy - th / 2
            draw.text(
                (tx, ty),
                aname,
                font=area_font,
                fill=(226, 255, 182, 235),
                stroke_width=3,
                stroke_fill=(15, 11, 9, 235),
            )

    # 2. 绘制目标红点、十字准星与名称标牌
    tx = px - x0
    ty = py - y0

    # 半透明定位光环
    draw.ellipse((tx - 32, ty - 32, tx + 32, ty + 32), fill=(255, 45, 45, 55), outline=(255, 60, 60, 220), width=3)
    draw.ellipse((tx - 10, ty - 10, tx + 10, ty + 10), fill=(235, 25, 25, 255), outline=(255, 255, 255, 255), width=3)
    # 十字准星线
    draw.line((tx - 44, ty, tx - 14, ty), fill=(255, 255, 255, 220), width=2)
    draw.line((tx + 14, ty, tx + 44, ty), fill=(255, 255, 255, 220), width=2)
    draw.line((tx, ty - 44, tx, ty - 14), fill=(255, 255, 255, 220), width=2)
    draw.line((tx, ty + 14, tx, ty + 44), fill=(255, 255, 255, 220), width=2)

    # 名称标牌
    label = f"{lm.get('name', '')} [{lm.get('landmarkCatalogName', '')}]"
    label_font = _load_font(22)
    lb = draw.textbbox((0, 0), label, font=label_font)
    lw, lh = lb[2] - lb[0], lb[3] - lb[1]
    pad_x, pad_y = 12, 7
    bx_left = max(10, min((x1 - x0) - lw - pad_x * 2 - 10, tx - (lw + pad_x * 2) / 2))
    by_top = ty - 42 - lh - pad_y * 2
    if by_top < 10:
        by_top = ty + 40
    draw.rounded_rectangle(
        (bx_left, by_top, bx_left + lw + pad_x * 2, by_top + lh + pad_y * 2),
        radius=8,
        fill=(18, 18, 22, 225),
        outline=(255, 70, 70, 255),
        width=2,
    )
    draw.text((bx_left + pad_x, by_top + pad_y - 2), label, font=label_font, fill=(255, 245, 210, 255))

    # 3. 右上角小地图总览框
    mini_w = 210
    mini_h = int(round(mini_w * img_h / img_w))
    mini = img.resize((mini_w, mini_h), Image.Resampling.BILINEAR).convert("RGBA")
    mdraw = ImageDraw.Draw(mini)
    rx0 = x0 * mini_w / img_w
    ry0 = y0 * mini_h / img_h
    rx1 = x1 * mini_w / img_w
    ry1 = y1 * mini_h / img_h
    mdraw.rectangle((rx0, ry0, rx1, ry1), outline=(255, 220, 60, 255), width=2)
    mpx = px * mini_w / img_w
    mpy = py * mini_h / img_h
    mdraw.ellipse((mpx - 4, mpy - 4, mpx + 4, mpy + 4), fill=(255, 40, 40, 255), outline=(255, 255, 255, 255), width=1)
    mdraw.rectangle((0, 0, mini_w - 1, mini_h - 1), outline=(240, 240, 240, 220), width=2)

    margin = 16
    crop.alpha_composite(mini, ((x1 - x0) - mini_w - margin, margin))

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r'[\\/:*?"<>|\s]+', "_", str(lm.get("name") or "landmark")).strip("_")
    out_path = OUTPUT_DIR / f"{safe_name}_{lm.get('id', 0)}.png"
    crop.convert("RGB").save(out_path, optimize=True)
    return out_path


def main() -> None:
    # Windows 控制台 UTF-8 输出
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="本地秒查游民星空 GTA 6 地图点位并生成标注图")
    parser.add_argument("keyword", nargs="?", default="", help="搜索关键词（名称/载具/收集品）")
    parser.add_argument("--cat", default=None, help="按子分类名称过滤（如 出众载具、藏身处）")
    parser.add_argument("--group", default=None, help="按主分类组过滤（如 重要、收藏、差事）")
    parser.add_argument("--limit", type=int, default=5, help="最多显示结果数（默认 5）")
    parser.add_argument("--no-map", action="store_true", help="不生成标注截图")
    parser.add_argument("--all-maps", action="store_true", help="为全部匹配结果都生成标注截图（默认仅生成第 1 条）")
    parser.add_argument("--detail", action="store_true", help="额外实时请求单点详情接口（需要联网）")
    parser.add_argument("--crop", type=int, default=1100, help="裁剪图片边长像素（默认 1100）")
    args = parser.parse_args()

    t0 = time.perf_counter()
    map_info, landmarks, meta = load_data()
    areas = map_info.get("gameMapAreas") or []
    bounds = meta.get("bounds") or [5120, 5120, 21504, 25600]

    matches = search_landmarks(landmarks, args.keyword, category=args.cat, group=args.group, limit=args.limit)
    elapsed_ms = (time.perf_counter() - t0) * 1000

    print(f"查询「{args.keyword}」共匹配 {len(matches)} 条结果 (本地检索耗时 {elapsed_ms:.1f} ms)")
    if not matches:
        return

    for idx, lm in enumerate(matches, 1):
        name = lm.get("name") or ""
        lm_id = lm.get("id")
        cname = lm.get("landmarkCatalogName") or ""
        gname = lm.get("landmarkCatalogGroupName") or ""
        lng = lm.get("x")
        lat = lm.get("y")

        print("-" * 60)
        print(f"[{idx}] {name}  (ID: {lm_id})")
        print(f"    分类: {gname} -> {cname}" if gname else f"    分类: {cname}")

        if lng is not None and lat is not None:
            near = nearest_areas(float(lng), float(lat), areas, bounds, top_n=3)
            near_str = " / ".join(f"{aname}{direction}" for aname, direction, _ in near)
            print(f"    位置参考: {near_str}")
            print(f"    坐标: x={float(lng):.6f}, y={float(lat):.6f}")

        url = f"https://www.gamersky.com/tools/map/gta6/?mapId={MAP_ID}&name={quote(name)}"
        print(f"    直达链接: {url}")

        detail_lm = lm
        if args.detail and lm_id:
            try:
                live = fetch_live_detail(int(lm_id))
                if live:
                    detail_lm = live
            except Exception as exc:
                print(f"    (实时详情拉取失败: {exc})")

        desc = clean_html(detail_lm.get("description") or detail_lm.get("defaultIntro"))
        if desc:
            print("    详情说明:")
            for line in desc.splitlines()[:12]:
                print(f"      {line}")

        if not args.no_map and (args.all_maps or idx == 1) and lng is not None and lat is not None:
            t_img = time.perf_counter()
            img_path = render_annotated_map(lm, areas, meta, crop_size=args.crop)
            if img_path:
                print(f"    标注图片: {img_path} ({(time.perf_counter() - t_img)*1000:.0f} ms)")


if __name__ == "__main__":
    main()
