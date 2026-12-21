"""
下载游民星空 GTA 6 地图最高精度原图矢量块 (LOD z=6, 99 块) 与全部分类图标到本地。
"""
import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import requests

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
LMV_DIR = DATA_DIR / "lmv"
Z6_DIR = LMV_DIR / "z6"
ICON_DIR = DATA_DIR / "icons"

LMV_BASE_URL = "https://image.gamersky.com/webimg13/db/game_map/gta6_shiliang/gta6_vector/v1/"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
    "Referer": "https://www.gamersky.com/tools/map/gta6/",
}

def main():
    Z6_DIR.mkdir(parents=True, exist_ok=True)
    ICON_DIR.mkdir(parents=True, exist_ok=True)

    manifest = json.loads((LMV_DIR / "manifest.json").read_text(encoding="utf-8"))
    lod = json.loads((LMV_DIR / "lod.json").read_text(encoding="utf-8"))
    map_info = json.loads((DATA_DIR / "map_info.json").read_text(encoding="utf-8"))

    lv6 = next(lv for lv in lod["levels"] if lv["z"] == 6)
    tpl = manifest["blockTemplate"]
    session = requests.Session()
    session.headers.update(HEADERS)

    # 1. 下载 99 个 z=6 最高精度矢量块
    block_tasks = []
    for g in lv6["groups"]:
        gx, gy = g["key"].split("/")
        url = LMV_BASE_URL + tpl.replace("{x}", gx).replace("{y}", gy)
        dst = Z6_DIR / f"{gx}_{gy}.bin.gz"
        block_tasks.append((url, dst))

    # 2. 下载全部分类图标
    icon_tasks = []
    seen = set()
    for grp in (map_info.get("landmarkCatalogGroups") or []):
        for c in (grp.get("landmarkCatalogs") or []):
            cid = c["id"]
            iurl = c.get("iconUrl") or ""
            if iurl.startswith("//"):
                iurl = "https:" + iurl
            if iurl and cid not in seen:
                seen.add(cid)
                icon_tasks.append((iurl, ICON_DIR / f"{cid}.png"))

    def dl(item):
        url, dst = item
        if dst.exists() and dst.stat().st_size > 0:
            return dst.stat().st_size
        r = session.get(url, timeout=30)
        r.raise_for_status()
        dst.write_bytes(r.content)
        return len(r.content)

    t0 = time.perf_counter()
    print(f"正在下载 {len(block_tasks)} 个 z=6 原图矢量块 + {len(icon_tasks)} 个分类图标...")
    total_bytes = 0
    with ThreadPoolExecutor(max_workers=12) as pool:
        futs = [pool.submit(dl, t) for t in block_tasks + icon_tasks]
        for f in as_completed(futs):
            total_bytes += f.result()

    print(f"完成! 总计 {total_bytes / (1024*1024):.2f} MB, 耗时 {time.perf_counter() - t0:.1f}s")

if __name__ == "__main__":
    main()
