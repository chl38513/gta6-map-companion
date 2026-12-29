"""
游民星空《GTA 6》互动地图本地同步脚本
- 同步地图配置、36 个区域地名、分类目录 -> data/map_info.json
- 同步全部点位数据 -> data/landmarks.json
- 下载 LMV1 矢量地图数据并离线渲染高分辨率底图 -> data/basemap.png
"""

from __future__ import annotations

import argparse
import gzip
import json
import math
import os
import ssl
import struct
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("GTA6_DATA_DIR") or (BASE_DIR / "data"))
LMV_DIR = DATA_DIR / "lmv"

MAP_ID = 261
MAP_API_BASE = "https://mapapi.gamersky.com"
LMV_BASE_URL = "https://image.gamersky.com/webimg13/db/game_map/gta6_shiliang/gta6_vector/v1/"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Referer": "https://www.gamersky.com/tools/map/gta6/",
    "Origin": "https://www.gamersky.com",
    "Content-Type": "application/json",
}


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(path)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise


def _is_retryable_net_error(exc: BaseException) -> bool:
    if isinstance(exc, urllib.error.HTTPError):
        return exc.code in (408, 429, 500, 502, 503, 504)
    return isinstance(exc, (TimeoutError, urllib.error.URLError, ssl.SSLError, ConnectionError, OSError))


def _urlopen_with_retry(req: urllib.request.Request, timeout: int, retries: int = 3) -> bytes:
    last_exc: BaseException | None = None
    for attempt in range(1, retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except Exception as exc:
            last_exc = exc
            if attempt >= retries or not _is_retryable_net_error(exc):
                break
            wait = min(4.0, 1.0 * attempt)
            print(f"      网络波动 ({exc})，{wait:.0f}s 后重试 ({attempt + 1}/{retries})...")
            time.sleep(wait)
    assert last_exc is not None
    raise last_exc


def _http_post_json(url: str, body: dict[str, Any], timeout: int = 30) -> dict[str, Any]:
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=HEADERS, method="POST")
    raw = _urlopen_with_retry(req, timeout=timeout, retries=3)
    return json.loads(raw.decode("utf-8"))


def _http_get_bytes(url: str, timeout: int = 30) -> bytes:
    get_headers = {"User-Agent": HEADERS["User-Agent"], "Referer": HEADERS["Referer"]}
    req = urllib.request.Request(url, headers=get_headers, method="GET")
    return _urlopen_with_retry(req, timeout=timeout, retries=3)


def sync_map_info() -> dict[str, Any]:
    print("[1/4] 正在拉取地图配置与区域地名 (getMap)...")
    payload = _http_post_json(f"{MAP_API_BASE}/map/getMap", {"gameMapId": MAP_ID}, timeout=30)
    if payload.get("error"):
        raise RuntimeError(f"getMap 失败: {payload.get('error')}")
    map_info = payload["map"]
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    out = DATA_DIR / "map_info.json"
    _atomic_write_text(out, json.dumps(map_info, ensure_ascii=False, indent=2))
    areas = map_info.get("gameMapAreas") or []
    groups = map_info.get("landmarkCatalogGroups") or []
    heats = map_info.get("heatCatalogs") or []
    print(f"      已保存 {out.name}: 区域地名 {len(areas)} 个, 主分类组 {len(groups)} 个, 细分载具/生物组 {len(heats)} 个")
    return map_info


def sync_landmarks(map_info: dict[str, Any]) -> list[dict[str, Any]]:
    print("[2/4] 正在拉取全部地图点位 (getLandmarkList)...")
    t0 = time.time()
    req_body = {
        "gameMapId": MAP_ID,
        "keyword": None,
        "catalogIdsSelected": [],
        "userLabelTypeName": None,
        "userId": "",
        "isConditionNoneEnable": True,
    }
    payload = _http_post_json(f"{MAP_API_BASE}/landmark/getLandmarkList", req_body, timeout=60)
    if payload.get("error"):
        raise RuntimeError(f"getLandmarkList 失败: {payload.get('error')}")

    landmarks = payload.get("landmarks") or []
    if not landmarks:
        all_ids: list[int] = []
        for g in (map_info.get("landmarkCatalogGroups") or []):
            for c in (g.get("landmarkCatalogs") or []):
                all_ids.append(c["id"])
        req_body["catalogIdsSelected"] = all_ids
        req_body["isConditionNoneEnable"] = False
        payload = _http_post_json(f"{MAP_API_BASE}/landmark/getLandmarkList", req_body, timeout=60)
        landmarks = payload.get("landmarks") or []

    # 补充 catalogId -> catalogName / groupName 映射
    cat_map: dict[int, tuple[str, str]] = {}
    for src in (map_info.get("landmarkCatalogGroups") or []) + (map_info.get("heatCatalogs") or []):
        gname = src.get("groupName") or ""
        for c in (src.get("landmarkCatalogs") or []):
            cat_map[c["id"]] = (c.get("name") or "", gname)

    for lm in landmarks:
        cid = lm.get("landmarkCatalogId")
        if cid in cat_map:
            cname, gname = cat_map[cid]
            lm.setdefault("landmarkCatalogName", cname)
            lm.setdefault("landmarkCatalogGroupName", gname)

    out = DATA_DIR / "landmarks.json"
    _atomic_write_text(
        out,
        json.dumps(
            {
                "mapId": MAP_ID,
                "syncedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
                "count": len(landmarks),
                "landmarks": landmarks,
            },
            ensure_ascii=False,
        ),
    )
    print(f"      已保存 {out.name}: 共 {len(landmarks)} 个点位 ({time.time() - t0:.1f}s)")
    return landmarks


def sync_lmv_blocks(lod_level: int = 2) -> tuple[dict[str, Any], dict[str, Any], list[Path]]:
    print(f"[3/4] 正在下载 LMV1 矢量地图数据 (LOD z={lod_level})...")
    LMV_DIR.mkdir(parents=True, exist_ok=True)

    manifest = json.loads(_http_get_bytes(LMV_BASE_URL + "manifest.json", timeout=20).decode("utf-8"))
    lod = json.loads(_http_get_bytes(LMV_BASE_URL + "lod.json", timeout=20).decode("utf-8"))
    (LMV_DIR / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    (LMV_DIR / "lod.json").write_text(json.dumps(lod, ensure_ascii=False), encoding="utf-8")

    level_obj = next((lv for lv in lod["levels"] if lv["z"] == lod_level), None)
    if level_obj is None:
        raise ValueError(f"未找到 LOD 层级 z={lod_level}")

    groups = level_obj["groups"]
    template = manifest["blockTemplate"] if lod_level == manifest["baseZoom"] else manifest["lodTemplate"]
    lod_sub = LMV_DIR / f"z{lod_level}"
    lod_sub.mkdir(parents=True, exist_ok=True)

    tasks: list[tuple[str, Path]] = []
    for g in groups:
        gx, gy = g["key"].split("/")
        rel = template.replace("{z}", str(lod_level)).replace("{x}", gx).replace("{y}", gy)
        url = LMV_BASE_URL + rel
        dst = lod_sub / f"{gx}_{gy}.bin.gz"
        tasks.append((url, dst))

    def _download(item: tuple[str, Path]) -> Path:
        url, dst = item
        if dst.exists() and dst.stat().st_size > 0:
            return dst
        dst.write_bytes(_http_get_bytes(url, timeout=30))
        return dst

    t0 = time.time()
    paths: list[Path] = []
    with ThreadPoolExecutor(max_workers=8) as pool:
        futs = [pool.submit(_download, item) for item in tasks]
        for fut in as_completed(futs):
            paths.append(fut.result())

    total_kb = sum(p.stat().st_size for p in paths) / 1024
    print(f"      已完成 {len(paths)} 个矢量分块下载 (总计 {total_kb:.1f} KB, {time.time() - t0:.1f}s)")
    return manifest, lod, paths


def _palette_rgb(palette: list[float], band: int, wx: float, wy: float, origin_x: float, origin_y: float) -> tuple[int, int, int]:
    dist = math.hypot(wx - origin_x, origin_y - wy) * 0.001
    t = min(8.0, dist)
    k = min(7, int(t))
    frac = t - k
    idx0 = (band * 9 + k) * 3
    idx1 = idx0 + 3
    r = int(palette[idx0] + (palette[idx1] - palette[idx0]) * frac)
    g = int(palette[idx0 + 1] + (palette[idx1 + 1] - palette[idx0 + 1]) * frac)
    b = int(palette[idx0 + 2] + (palette[idx1 + 2] - palette[idx0 + 2]) * frac)
    return (max(0, min(255, r)), max(0, min(255, g)), max(0, min(255, b)))


def render_basemap(manifest: dict[str, Any], block_paths: list[Path], scale: float = 0.25) -> Path:
    """
    将 LMV1 矢量三角网渲染为本地高分辨率底图 PNG。
    bounds=[5120, 5120, 21504, 25600] -> 宽 16384, 高 20480。
    scale=0.25 -> 4096 x 5120 像素 (清晰且裁剪极快)。
    """
    from PIL import Image, ImageDraw

    print(f"[4/4] 正在离线渲染高分辨率底图 (scale={scale})...")
    t0 = time.time()
    bx0, by0, bx1, by1 = manifest["bounds"]
    tile_size = manifest["tileSize"]
    pox, poy = manifest["paletteOrigin"]

    img_w = int(round((bx1 - bx0) * scale))
    img_h = int(round((by1 - by0) * scale))

    palette: list[float] | None = None
    # 收集全部三角形: (max_height, x0, y0, x1, y1, x2, y2, r, g, b, a, cell_wx, cell_wy)
    tris: list[tuple[int, float, float, float, float, float, float, int, int, int, int]] = []

    for path in block_paths:
        raw = path.read_bytes()
        if raw[:2] == b"\x1f\x8b":
            raw = gzip.decompress(raw)
        mv = memoryview(raw)
        pos = 0
        total_len = len(raw)
        while pos < total_len:
            magic, cx, cy, count = struct.unpack_from(">I", mv, pos)[0], *struct.unpack_from("<III", mv, pos + 4)
            if magic != 0x4C4D5631:
                # 小端校验兜底
                magic_le = struct.unpack_from("<I", mv, pos)[0]
                if magic_le != 0x4C4D5631:
                    raise ValueError(f"无效 LMV1 魔数: {hex(magic)} @ {path.name}:{pos}")
            if palette is None:
                # 108 bytes = 36 * 3 uint8 RGB values (对应 Float32Array.from(new Uint8Array(_t, 16, 108)))
                palette = [float(b) for b in mv[pos + 16 : pos + 124]]

            base_wx = cx * tile_size
            base_wy = cy * tile_size
            data_start = pos + 124
            data_end = data_start + 48 * count

            # 每个三角形 3 个顶点，每顶点 4 个 int32 (vx, vy, vz, rgba_u32)
            # 为加速直接用 iter_unpack
            for tri in struct.iter_unpack("<iiiIiiiIiiiI", mv[data_start:data_end]):
                vx0, vy0, vz0, c0, vx1, vy1, vz1, c1, vx2, vy2, vz2, c2 = tri
                # 颜色取第一个顶点（平着色三角面）
                r = c0 & 0xFF
                g = (c0 >> 8) & 0xFF
                b = (c0 >> 16) & 0xFF
                a = (c0 >> 24) & 0xFF
                wx0 = base_wx + vx0 / 1024.0
                wy0 = base_wy + vy0 / 1024.0
                wx1 = base_wx + vx1 / 1024.0
                wy1 = base_wy + vy1 / 1024.0
                wx2 = base_wx + vx2 / 1024.0
                wy2 = base_wy + vy2 / 1024.0
                h = max(vz0, vz1, vz2)
                tris.append((h, wx0, wy0, wx1, wy1, wx2, wy2, r, g, b, a))

            pos = data_end

    if palette is None:
        raise RuntimeError("未解析到任何 LMV1 调色板数据")

    # 按高度从低到高排序（模拟 WebGL 深度缓冲，高层覆盖低层）
    tris.sort(key=lambda t: t[0])

    # 背景色（海洋色 band=0）
    bg_color = _palette_rgb(palette, 0, bx0, by0, pox, poy)
    img = Image.new("RGB", (img_w, img_h), bg_color)
    draw = ImageDraw.Draw(img)

    inv_bx0 = bx0
    inv_by0 = by0
    for h, wx0, wy0, wx1, wy1, wx2, wy2, r, g, b, a in tris:
        if a < 47.5:
            band = 0 if a < 4.5 else (1 if a < 17.5 else (2 if a < 18.5 else 3))
            cx_tri = (wx0 + wx1 + wx2) / 3.0
            cy_tri = (wy0 + wy1 + wy2) / 3.0
            color = _palette_rgb(palette, band, cx_tri, cy_tri, pox, poy)
        else:
            color = (r, g, b)
        p0 = ((wx0 - inv_bx0) * scale, (wy0 - inv_by0) * scale)
        p1 = ((wx1 - inv_bx0) * scale, (wy1 - inv_by0) * scale)
        p2 = ((wx2 - inv_bx0) * scale, (wy2 - inv_by0) * scale)
        draw.polygon((p0, p1, p2), fill=color)

    out_png = DATA_DIR / "basemap.png"
    img.save(out_png, optimize=True)
    meta = {
        "bounds": manifest["bounds"],
        "scale": scale,
        "width": img_w,
        "height": img_h,
        "renderedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    (DATA_DIR / "basemap_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    size_mb = out_png.stat().st_size / (1024 * 1024)
    print(f"      已生成底图 {out_png.name} ({img_w}x{img_h}, {size_mb:.2f} MB, 共 {len(tris)} 个三角面, {time.time() - t0:.1f}s)")
    return out_png


def sync_missing_icons(map_info: dict[str, Any]) -> int:
    """自动补齐游民星空新增分类的图标到本地 data/icons/（支持 png/webp/jpg）。"""
    icon_dir = DATA_DIR / "icons"
    icon_dir.mkdir(parents=True, exist_ok=True)
    fetched = 0
    seen: set[int] = set()
    for src in (map_info.get("landmarkCatalogGroups") or []) + (map_info.get("heatCatalogs") or []):
        for c in (src.get("landmarkCatalogs") or []):
            cid = c.get("id")
            if cid is None or int(cid) in seen:
                continue
            seen.add(int(cid))
            fp = icon_dir / f"{int(cid)}.png"
            if fp.exists() and fp.stat().st_size > 0:
                continue
            url = str(c.get("iconUrl") or "").strip()
            if url.startswith("//"):
                url = "https:" + url
            if not url.startswith(("https://", "http://")):
                continue
            try:
                raw = _http_get_bytes(url, timeout=12)
                if 0 < len(raw) <= 2 * 1024 * 1024:
                    tmp = fp.with_name(f".{fp.name}.{os.getpid()}.tmp")
                    tmp.write_bytes(raw)
                    tmp.replace(fp)
                    fetched += 1
            except Exception as exc:
                print(f"      图标下载失败 ({cid} {c.get('name')}): {exc}")
    if fetched:
        print(f"      已自动补齐 {fetched} 个新增分类图标")
    return fetched


def main() -> None:
    parser = argparse.ArgumentParser(description="同步游民星空 GTA 6 地图点位与离线底图")
    parser.add_argument("--lod", type=int, default=2, choices=[1, 2, 3], help="矢量底图精细度 (1=快/24万面, 2=推荐/46万面, 3=精细/75万面)")
    parser.add_argument("--scale", type=float, default=0.25, help="底图缩放比例 (0.25=4096x5120)")
    parser.add_argument("--landmarks-only", action="store_true", help="仅更新点位和地图配置，不重新渲染底图")
    parser.add_argument("--render-only", action="store_true", help="仅从已缓存的 LMV1 重新渲染底图")
    args = parser.parse_args()

    if not args.render_only:
        map_info = sync_map_info()
        sync_landmarks(map_info)
        sync_missing_icons(map_info)

    if not args.landmarks_only:
        if args.render_only and (LMV_DIR / "manifest.json").exists():
            manifest = json.loads((LMV_DIR / "manifest.json").read_text(encoding="utf-8"))
            lod_sub = LMV_DIR / f"z{args.lod}"
            paths = sorted(lod_sub.glob("*.bin.gz"))
            if not paths:
                manifest, _, paths = sync_lmv_blocks(lod_level=args.lod)
        else:
            manifest, _, paths = sync_lmv_blocks(lod_level=args.lod)
        render_basemap(manifest, paths, scale=args.scale)

    print("同步完成！")


if __name__ == "__main__":
    main()
