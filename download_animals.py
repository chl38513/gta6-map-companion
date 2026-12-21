"""
从 GTABase 公开动物图鉴缓存全部《GTA 6》真实游戏内动物图片（320x180 JPG）到 data/animals/ 目录
纯标准库（urllib + ThreadPoolExecutor），零第三方依赖，仅首次需要联网。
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
ANIMAL_DIR = DATA_DIR / "animals"
MAP_FILE = BASE_DIR / "animal_images_map.json"

GTABASE_HOST = "https://www.gtabase.com"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
    "Referer": "https://www.gtabase.com/gta-6/animals/",
}


def _download_one(rel_path: str) -> tuple[str, bool]:
    fname = Path(rel_path).name
    dst = ANIMAL_DIR / fname
    if dst.exists() and dst.stat().st_size > 1000:
        return fname, True
    url = f"{GTABASE_HOST}/{rel_path.lstrip('/')}"
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=15) as r:
            raw = r.read()
        if len(raw) > 500:
            dst.write_bytes(raw)
            return fname, True
    except Exception:
        pass
    return fname, False


def main() -> None:
    if not MAP_FILE.exists():
        print(f"未找到映射表: {MAP_FILE}")
        return
    ANIMAL_DIR.mkdir(parents=True, exist_ok=True)
    mapping: dict[str, str] = json.loads(MAP_FILE.read_text(encoding="utf-8"))
    unique_paths = sorted(set(mapping.values()))
    t0 = time.perf_counter()
    ok = 0
    with ThreadPoolExecutor(max_workers=12) as pool:
        futs = [pool.submit(_download_one, rp) for rp in unique_paths]
        for fut in as_completed(futs):
            _, success = fut.result()
            if success:
                ok += 1
    print(f"动物真实图鉴缓存完成: {ok}/{len(unique_paths)} 张 ({time.perf_counter() - t0:.1f}s) -> {ANIMAL_DIR}")


if __name__ == "__main__":
    main()
