"""
从游民星空成就接口拉取《GTA 6》官方简体中文 Xbox 成就 (55项含G点与图标) 与
PS5 奖杯 (55项含杯型与图标)，并全部离线缓存到 data/trophies/ 目录（纯标准库，零第三方依赖）。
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
TROPHY_DIR = DATA_DIR / "trophies"

API_URL = "https://router.gamersky.com/@/gameAchievementPage/index_v2/6.26.10/0/App_iOS"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
    "Referer": "https://www.gamersky.com/tools/map/gta6/",
    "Origin": "https://www.gamersky.com",
    "Content-Type": "application/json",
}


def fetch_platform(plat: str) -> list[dict]:
    body = {
        "objectUserId": 0,
        "contentUrl": "?gsGameId=390549&gsAppChannel=chengJiu",
        "gamePlatformName": plat,
        "pageIndex": 0,
        "pageSize": 100,
        "justTopFive": False,
        "order": "lastedEarned",
        "rarityFilter": "",
        "earnedStatus": -1,
        "refreshScope": "singleGame",
        "refreshUserGames": False,
    }
    req = urllib.request.Request(API_URL, data=json.dumps(body).encode("utf-8"), headers=HEADERS, method="POST")
    with urllib.request.urlopen(req, timeout=25) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    items = []
    for el in data.get("listElements") or []:
        t = el.get("type") or ""
        if t in ("youXi_ChengJiu_ChengJiu", "YouXi_Xbox_ChengJiu"):
            thumbs = el.get("thumbnailUrls") or []
            items.append({
                "achievementId": str(el.get("achievementId") or ""),
                "title": el.get("title") or "",
                "description": el.get("description") or "",
                "trophyType": el.get("trophyType") or "",
                "gamerScore": int(el.get("gamerScore") or 0),
                "earnedRate": el.get("earnedRateCaption") or "",
                "iconUrl": thumbs[0] if thumbs else "",
            })
    return items


def main() -> None:
    t0 = time.perf_counter()
    ps5_items = fetch_platform("PS5")
    xbox_items = fetch_platform("Xbox")
    print(f"拉取完成: PS5 奖杯 {len(ps5_items)} 项, Xbox 成就 {len(xbox_items)} 项 (总G点 {sum(x['gamerScore'] for x in xbox_items)}G)")

    (TROPHY_DIR / "ps5").mkdir(parents=True, exist_ok=True)
    (TROPHY_DIR / "xbox").mkdir(parents=True, exist_ok=True)

    dl_tasks: list[tuple[str, Path]] = []
    for idx, it in enumerate(ps5_items):
        dst = TROPHY_DIR / "ps5" / f"{idx}.jpg"
        it["localIcon"] = f"/api/trophy-icon/ps5/{idx}.jpg"
        if it["iconUrl"]:
            dl_tasks.append((it["iconUrl"], dst))

    for idx, it in enumerate(xbox_items):
        dst = TROPHY_DIR / "xbox" / f"{idx}.jpg"
        it["localIcon"] = f"/api/trophy-icon/xbox/{idx}.jpg"
        if it["iconUrl"]:
            dl_tasks.append((it["iconUrl"], dst))

    def dl(item: tuple[str, Path]) -> int:
        url, dst = item
        if dst.exists() and dst.stat().st_size > 200:
            return dst.stat().st_size
        req = urllib.request.Request(url, headers={"User-Agent": HEADERS["User-Agent"]}, method="GET")
        with urllib.request.urlopen(req, timeout=25) as resp:
            raw = resp.read()
        dst.write_bytes(raw)
        return len(raw)

    ok_cnt = 0
    total_bytes = 0
    with ThreadPoolExecutor(max_workers=12) as pool:
        futs = [pool.submit(dl, t) for t in dl_tasks]
        for f in as_completed(futs):
            try:
                total_bytes += f.result()
                ok_cnt += 1
            except Exception as e:
                print("  图标下载失败:", e)

    meta = {
        "syncedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
        "ps5": ps5_items,
        "xbox": xbox_items,
    }
    (DATA_DIR / "trophies_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"图标缓存完成: {ok_cnt}/{len(dl_tasks)} 张 ({total_bytes / 1024:.1f} KB, 耗时 {time.perf_counter() - t0:.1f}s)")


if __name__ == "__main__":
    main()
