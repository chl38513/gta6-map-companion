"""
下载游民星空 GTA 6 地图矢量配置、概览块 (LOD z=2)、最高精度原图矢量块 (LOD z=6, 99 块)
以及全部 108 个原版分类图标到本地（纯标准库，零第三方依赖）。
"""

from __future__ import annotations

import json
import os
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("GTA6_DATA_DIR") or (BASE_DIR / "data"))
LMV_DIR = DATA_DIR / "lmv"
Z2_DIR = LMV_DIR / "z2"
Z6_DIR = LMV_DIR / "z6"
ICON_DIR = DATA_DIR / "icons"

LMV_BASE_URL = "https://image.gamersky.com/webimg13/db/game_map/gta6_shiliang/gta6_vector/v1/"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
    "Referer": "https://www.gamersky.com/tools/map/gta6/",
}


def _http_get(url: str, timeout: int = 30) -> bytes:
    req = urllib.request.Request(url, headers=HEADERS, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def main(progress_cb=None, skip_icons: bool = False) -> None:
    Z2_DIR.mkdir(parents=True, exist_ok=True)
    Z6_DIR.mkdir(parents=True, exist_ok=True)
    ICON_DIR.mkdir(parents=True, exist_ok=True)

    manifest_path = LMV_DIR / "manifest.json"
    lod_path = LMV_DIR / "lod.json"
    if not manifest_path.exists():
        manifest_path.write_bytes(_http_get(LMV_BASE_URL + "manifest.json", timeout=20))
    if not lod_path.exists():
        lod_path.write_bytes(_http_get(LMV_BASE_URL + "lod.json", timeout=20))

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    lod = json.loads(lod_path.read_text(encoding="utf-8"))
    map_info = json.loads((DATA_DIR / "map_info.json").read_text(encoding="utf-8"))

    # 1. 下载 z=2 概览块 (30 块) + z=6 原图高精度块 (99 块)
    block_tasks: list[tuple[str, Path]] = []
    lv2 = next(lv for lv in lod["levels"] if lv["z"] == 2)
    tpl2 = manifest["lodTemplate"]
    for g in lv2["groups"]:
        gx, gy = g["key"].split("/")
        url = LMV_BASE_URL + tpl2.replace("{z}", "2").replace("{x}", gx).replace("{y}", gy)
        block_tasks.append((url, Z2_DIR / f"{gx}_{gy}.bin.gz"))

    lv6 = next(lv for lv in lod["levels"] if lv["z"] == 6)
    tpl6 = manifest["blockTemplate"]
    for g in lv6["groups"]:
        gx, gy = g["key"].split("/")
        url = LMV_BASE_URL + tpl6.replace("{x}", gx).replace("{y}", gy)
        block_tasks.append((url, Z6_DIR / f"{gx}_{gy}.bin.gz"))

    # 2. 下载全部分类图标
    icon_tasks: list[tuple[str, Path]] = []
    if not skip_icons:
        seen: set[int] = set()
        for grp in (map_info.get("landmarkCatalogGroups") or []):
            for c in (grp.get("landmarkCatalogs") or []):
                cid = c["id"]
                iurl = c.get("iconUrl") or ""
                if iurl.startswith("//"):
                    iurl = "https:" + iurl
                if iurl and cid not in seen:
                    seen.add(cid)
                    icon_tasks.append((iurl, ICON_DIR / f"{cid}.png"))

    all_tasks = block_tasks + icon_tasks
    total_tasks = len(all_tasks)

    def dl(item: tuple[str, Path]) -> int:
        url, dst = item
        if dst.exists() and dst.stat().st_size > 0:
            return dst.stat().st_size
        raw = _http_get(url, timeout=30)
        dst.write_bytes(raw)
        return len(raw)

    t0 = time.perf_counter()
    print(f"正在下载 {len(block_tasks)} 个矢量地图分块 (LOD2+LOD6) + {len(icon_tasks)} 个分类图标...")
    total_bytes = 0
    done_cnt = 0
    if progress_cb:
        progress_cb(0, total_tasks, 0)
    with ThreadPoolExecutor(max_workers=12) as pool:
        futs = [pool.submit(dl, t) for t in all_tasks]
        for f in as_completed(futs):
            total_bytes += f.result()
            done_cnt += 1
            if progress_cb:
                progress_cb(done_cnt, total_tasks, total_bytes)

    print(f"完成! 总计 {total_bytes / (1024 * 1024):.2f} MB, 耗时 {time.perf_counter() - t0:.1f}s")


if __name__ == "__main__":
    main()
