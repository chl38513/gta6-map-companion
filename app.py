"""
游民星空《GTA 6》本地离线互动地图应用
- WebGL2 原版双通道矢量渲染 (Pass 1 几何+深度 + Pass 2 调色板+描边轮廓)
- 缩放时自动按需加载最高精度 z=6 原图矢量块 (300 万三角面)
- 原版游民布局：可收起左侧分类网格 + 底部悬浮搜索条 + 右下黄色缩放键 + 原版标点详情弹窗
"""

from __future__ import annotations

import argparse
from collections import OrderedDict
import gzip
import hashlib
import json
import logging
from logging.handlers import RotatingFileHandler
import os
import socket
import struct
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
import zipfile
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

BASE_DIR = Path(__file__).resolve().parent
APP_VERSION = "v1.4.1"
GITHUB_REPO = "chl38513/gta6-map-companion"
ASSETS_BACKUP_TAG = "assets-backup"
LMV_BACKUP_FILENAME = "gta6-map-lmv-backup.zip"
IS_ANDROID = os.environ.get("GTA6_ANDROID") == "1"
Z6_CACHE_MAX_BLOCKS = 4 if IS_ANDROID else 12
Z6_CACHE_MAX_BYTES = (6 if IS_ANDROID else 16) * 1024 * 1024
MAX_IMG_PROXY_BYTES = 10 * 1024 * 1024
_GZIP_MIN_BYTES = 2048
_GZIP_TYPES = (
    "text/",
    "application/json",
    "application/javascript",
    "application/manifest+json",
    "image/svg+xml",
)


def _is_loopback_ip(ip: str) -> bool:
    return str(ip or "").strip() in ("127.0.0.1", "::1", "::ffff:127.0.0.1")


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{threading.get_ident()}.tmp")
    try:
        tmp.write_bytes(data)
        tmp.replace(path)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise


def _atomic_write_json(path: Path, obj: object) -> None:
    raw = json.dumps(obj, ensure_ascii=False, indent=2).encode("utf-8")
    _atomic_write_bytes(path, raw)


_INDEX_HTML_CACHE: dict[str, object] = {"sig": None, "raw": b"", "gz": b"", "etag": ""}
_INDEX_HTML_LOCK = threading.Lock()
_STATIC_FILE_CACHE: dict[str, tuple[tuple[int, int], bytes, bytes, str, str]] = {}
_STATIC_FILE_LOCK = threading.Lock()
_STATIC_MIME = {
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".ico": "image/x-icon",
}
_APP_LOGGER: logging.Logger | None = None
_APP_LOG_LOCK = threading.Lock()


def _get_logger() -> logging.Logger:
    global _APP_LOGGER
    with _APP_LOG_LOCK:
        if _APP_LOGGER is not None:
            return _APP_LOGGER
        logger = logging.getLogger("gta6_map_companion")
        logger.setLevel(logging.INFO)
        logger.propagate = False
        if not logger.handlers:
            try:
                DATA_DIR.mkdir(parents=True, exist_ok=True)
                fh = RotatingFileHandler(
                    DATA_DIR / "app.log",
                    maxBytes=1_048_576,
                    backupCount=2,
                    encoding="utf-8",
                )
                fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
                logger.addHandler(fh)
            except OSError:
                logger.addHandler(logging.NullHandler())
        _APP_LOGGER = logger
        return logger


def _log_warn(scope: str, exc: BaseException | str) -> None:
    try:
        _get_logger().warning("%s: %s", scope, exc)
    except Exception:
        pass


def _friendly_sync_error(raw: str) -> str:
    txt = str(raw or "").strip()
    low = txt.lower()
    if "handshake operation timed out" in low or "timed out" in low or "timeouterror" in low:
        return "连接游民星空接口超时（SSL 握手超时），请检查网络或代理/VPN 设置后重试；详细信息已写入 data/app.log。"
    if "certificate_verify_failed" in low or "ssl:" in low:
        return "连接游民星空时 SSL 证书或 TLS 握手异常，请检查系统时间或代理设置后重试；详情见 data/app.log。"
    if "getaddrinfo failed" in low or "nameresolutionerror" in low or "temporary failure in name resolution" in low:
        return "域名解析失败，请检查网络连接或 DNS 设置后重试；详情见 data/app.log。"
    if "http error 403" in low:
        return "游民星空接口拒绝访问 (403)，请稍后再试或切换网络；详情见 data/app.log。"
    if "http error 429" in low:
        return "请求过于频繁被限流 (429)，请等待片刻后再同步。"
    if "http error 5" in low:
        return "游民星空接口暂时异常 (5xx)，请稍后再试。"
    if "connection refused" in low or "connection reset" in low or "winerror 10054" in low:
        return "连接被远端或代理重置，请检查网络后重试；详情见 data/app.log。"
    lines = [ln.strip() for ln in txt.splitlines() if ln.strip()]
    tail = lines[-1] if lines else "未知错误"
    return f"{tail[:180]}（详情见 data/app.log）"


def _get_static_cached(fp: Path, ctype: str) -> tuple[bytes, bytes, str]:
    key = str(fp)
    st = fp.stat()
    sig = (st.st_mtime_ns, st.st_size)
    with _STATIC_FILE_LOCK:
        cached = _STATIC_FILE_CACHE.get(key)
        if cached and cached[0] == sig and cached[4] == ctype:
            return cached[1], cached[2], cached[3]
    raw = fp.read_bytes()
    ct_base = ctype.split(";", 1)[0].strip().lower()
    compressible = any(ct_base.startswith(p) for p in _GZIP_TYPES)
    gz = gzip.compress(raw, compresslevel=5) if (compressible and len(raw) >= _GZIP_MIN_BYTES) else b""
    etag = f'"{hashlib.sha1(raw).hexdigest()}"'
    with _STATIC_FILE_LOCK:
        if len(_STATIC_FILE_CACHE) >= 64:
            _STATIC_FILE_CACHE.pop(next(iter(_STATIC_FILE_CACHE)))
        _STATIC_FILE_CACHE[key] = (sig, raw, gz, etag, ctype)
    return raw, gz, etag


def _get_index_html_cached(html_path: Path) -> tuple[bytes, bytes, str]:
    st = html_path.stat()
    sig = (st.st_mtime_ns, st.st_size)
    with _INDEX_HTML_LOCK:
        if _INDEX_HTML_CACHE["sig"] == sig:
            return (
                _INDEX_HTML_CACHE["raw"],  # type: ignore[return-value]
                _INDEX_HTML_CACHE["gz"],   # type: ignore[return-value]
                _INDEX_HTML_CACHE["etag"], # type: ignore[return-value]
            )
    raw = html_path.read_bytes()
    gz = gzip.compress(raw, compresslevel=5) if len(raw) >= _GZIP_MIN_BYTES else b""
    etag = f'"{hashlib.sha1(raw).hexdigest()}"'
    with _INDEX_HTML_LOCK:
        _INDEX_HTML_CACHE.update(sig=sig, raw=raw, gz=gz, etag=etag)
    return raw, gz, etag
DATA_DIR = Path(os.environ.get("GTA6_DATA_DIR") or (BASE_DIR / "data"))
APP_LOG_PATH = DATA_DIR / "app.log"
BUNDLED_DATA_DIR = BASE_DIR / "bundled_data"
LMV_DIR = DATA_DIR / "lmv"
Z6_DIR = LMV_DIR / "z6"
ICON_DIR = DATA_DIR / "icons"
TROPHY_ICON_DIR = DATA_DIR / "trophies"
ANIMAL_IMG_DIR = DATA_DIR / "animals"
STATIC_DIR = BASE_DIR / "static"
SERVER_PORT = 8765


def _resolve_asset(rel: str) -> Path | None:
    """优先从用户 data/ 读取，不存在时只读回退到内置 bundled_data/（0 双倍占盘）。"""
    p = DATA_DIR / rel
    if p.exists():
        return p
    b = BUNDLED_DATA_DIR / rel
    if b.exists():
        return b
    return None


def _restore_map_from_github_backup(bg_mode: bool = False) -> bool:
    """当游民星空原接口无法下载时，自动从 GitHub Release 备份包（优先国内镜像）恢复矢量地图与点位。"""
    orig = f"https://github.com/{GITHUB_REPO}/releases/download/{ASSETS_BACKUP_TAG}/{LMV_BACKUP_FILENAME}"
    urls = [f"https://gh-proxy.com/{orig}", orig]
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp_zip = DATA_DIR / "_lmv_backup.zip.tmp"
    for u in urls:
        try:
            if bg_mode:
                HQ_STATUS.update(state="downloading", source="github", percent=0, message="正在从 GitHub 镜像下载高精矢量图备份包...")
            else:
                INIT_STATUS.update(ready=False, stage="backup", message="原网站暂不可用，正在从 GitHub 镜像拉取矢量地图备份包...")
            req = urllib.request.Request(u, headers={"User-Agent": "GTA6-Map-Companion/1.3"})
            with urllib.request.urlopen(req, timeout=60) as r:
                total_len = int(r.headers.get("Content-Length") or 0)
                buf = bytearray()
                while True:
                    chunk = r.read(131072)
                    if not chunk:
                        break
                    buf.extend(chunk)
                    if bg_mode and total_len > 0:
                        pct = min(98, int(len(buf) * 100 / total_len))
                        mb_done = len(buf) / (1024 * 1024)
                        mb_tot = total_len / (1024 * 1024)
                        HQ_STATUS.update(
                            state="downloading",
                            source="github",
                            percent=pct,
                            message=f"高精矢量图下载中（镜像）{mb_done:.1f}/{mb_tot:.1f} MB ({pct}%)",
                        )
            raw = bytes(buf)
            if len(raw) < 1024 * 1024 or raw[:4] != b"PK\x03\x04":
                continue
            if bg_mode:
                HQ_STATUS.update(percent=99, message="正在解压高精矢量图分块...")
            tmp_zip.write_bytes(raw)
            with zipfile.ZipFile(tmp_zip, "r") as zf:
                for info in zf.infolist():
                    if info.is_dir():
                        continue
                    rel = Path(info.filename)
                    if rel.is_absolute() or ".." in rel.parts:
                        continue
                    dst = (DATA_DIR / rel).resolve()
                    try:
                        dst.relative_to(DATA_DIR.resolve())
                    except ValueError:
                        continue
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    dst.write_bytes(zf.read(info))
            tmp_zip.unlink(missing_ok=True)
            return (DATA_DIR / "landmarks.json").exists() and (LMV_DIR / "manifest.json").exists()
        except Exception as exc:
            _log_warn(f"backup_restore:{url}", exc)
            tmp_zip.unlink(missing_ok=True)
            continue
    return False

INIT_STATUS: dict[str, object] = {"ready": True, "stage": "ready", "message": "就绪", "error": None}
HQ_STATUS: dict[str, object] = {"state": "idle", "done": 0, "total": 99, "percent": 0, "source": "", "message": "", "error": None}
_HQ_LOCK = threading.Lock()


def _lan_ip_score(ip: str) -> int:
    """给局域网 IP 打分：过滤 VPN/TUN (198.18/15)、回环和链路本地，优先 192.168/10/172.16-31。"""
    parts = ip.split(".")
    if len(parts) != 4:
        return -1
    try:
        a, b = int(parts[0]), int(parts[1])
    except ValueError:
        return -1
    if a == 127 or (a == 169 and b == 254) or (a == 198 and b in (18, 19)):
        return -1
    if a == 192 and b == 168:
        return 30
    if a == 10:
        return 20
    if a == 172 and 16 <= b <= 31:
        return 10
    return 1


def get_lan_ip() -> str:
    candidates: list[str] = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            candidates.append(s.getsockname()[0])
    except Exception:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            candidates.append(info[4][0])
    except Exception:
        pass
    best_ip = "127.0.0.1"
    best_score = -1
    for ip in candidates:
        sc = _lan_ip_score(ip)
        if sc > best_score:
            best_score = sc
            best_ip = ip
    return best_ip


def _resolve_sg_root() -> Path:
    bundled = BASE_DIR / "vendor" / "save-garage"
    if bundled.exists():
        return bundled
    return Path(os.environ.get("SAVE_GARAGE_ROOT") or (BASE_DIR.parent / "save-garage"))


SG_ART_DIR = _resolve_sg_root() / "ui" / "art"
PROGRESS_PATH = DATA_DIR / "progress.json"
SAVE_REPORT_PATH = DATA_DIR / "save_report.json"
SAVE_HISTORY_PATH = DATA_DIR / "save_history.json"
PEER_CONFIG_PATH = DATA_DIR / "peer_config.json"
DISCOVERY_PORT = 18765
DISCOVERY_MAGIC = b"GTA6_MAP_DISCOVER_V1"

# 点位实景截图纯内存缓存（不落盘、最多缓存 300 个点位，进程退出自动清空）
_LANDMARK_MEDIA_CACHE: dict[int, list[dict[str, str]]] = {}
_LANDMARK_MEDIA_LOCK = threading.Lock()
_GARAGE_AUDIT_CACHE: dict[str, tuple[float, dict]] = {}


def _detect_image_mime(data: bytes) -> str:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    return "image/png"


def _normalize_gamersky_img_url(raw_url: str) -> str:
    u = str(raw_url or "").strip()
    if not u:
        return ""
    if u.startswith("//"):
        u = "https:" + u
    elif u.startswith("http://"):
        u = "https://" + u[7:]
    if not u.startswith("https://"):
        return ""
    host = (urlparse(u).hostname or "").lower()
    if not (host == "gamersky.com" or host.endswith(".gamersky.com")):
        return ""
    return u


def _fetch_landmark_media_online(landmark_id: int) -> tuple[bool, list[dict[str, str]]]:
    """按需在线拉取游民单个点位的实景截图列表，纯内存缓存不写硬盘。"""
    with _LANDMARK_MEDIA_LOCK:
        if landmark_id in _LANDMARK_MEDIA_CACHE:
            return True, _LANDMARK_MEDIA_CACHE[landmark_id]

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        ),
        "Referer": "https://www.gamersky.com/tools/map/gta6/",
        "Origin": "https://www.gamersky.com",
        "Content-Type": "application/json",
    }
    body = json.dumps({"landmarkId": int(landmark_id), "gameMapId": 261}).encode("utf-8")
    req = urllib.request.Request(
        "https://mapapi.gamersky.com/landmark/getLandmark",
        data=body,
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=4.5) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        lm = payload.get("landmark") or {}
        metas = lm.get("landmarkMetas") or []
        metas_sorted = sorted(metas, key=lambda m: int(m.get("orderIndex") or 0))
        images: list[dict[str, str]] = []
        seen: set[str] = set()
        for m in metas_sorted:
            raw_u = _normalize_gamersky_img_url(m.get("imageUrl") or "")
            if not raw_u or raw_u in seen:
                continue
            seen.add(raw_u)
            images.append({
                "url": f"/api/img-proxy?url={urllib.parse.quote(raw_u, safe='')}",
                "rawUrl": raw_u,
                "title": str(m.get("contentTitle") or "").strip(),
            })
        with _LANDMARK_MEDIA_LOCK:
            if len(_LANDMARK_MEDIA_CACHE) >= 300:
                _LANDMARK_MEDIA_CACHE.pop(next(iter(_LANDMARK_MEDIA_CACHE)))
            _LANDMARK_MEDIA_CACHE[landmark_id] = images
        return True, images
    except Exception:
        return False, []

_PROGRESS_LOCK = threading.Lock()


def _normalize_custom_pins(raw_pins) -> list[dict]:
    """规范化个人自定义标点列表（支持软删除 tombstone 以供多端 LWW 合并同步）。"""
    if not isinstance(raw_pins, list):
        return []
    out: list[dict] = []
    seen: set[str] = set()
    for p in raw_pins:
        if not isinstance(p, dict):
            continue
        pid = str(p.get("id") or "").strip()[:64]
        if not pid or pid in seen:
            continue
        try:
            x = float(p.get("x"))
            y = float(p.get("y"))
        except Exception:
            continue
        seen.add(pid)
        out.append({
            "id": pid,
            "x": round(x, 6),
            "y": round(y, 6),
            "title": str(p.get("title") or "未命名便签")[:80],
            "note": str(p.get("note") or "")[:600],
            "color": str(p.get("color") or "#f5be58")[:24],
            "icon": str(p.get("icon") or "flag")[:24],
            "updatedAt": int(p.get("updatedAt") or 1),
            "deleted": bool(p.get("deleted", False)),
        })
    return out


def _load_progress_doc() -> dict:
    """读取 progress.json，并兼容旧格式补全 ops 与 customPins 字段（用于双向同步防冲突）。"""
    if PROGRESS_PATH.exists():
        try:
            doc = json.loads(PROGRESS_PATH.read_text(encoding="utf-8"))
        except Exception:
            doc = {}
    else:
        doc = {}
    ids = sorted({int(x) for x in (doc.get("collectedIds") or [])})
    rev = int(doc.get("rev") or 0)
    raw_ops = doc.get("ops") if isinstance(doc.get("ops"), dict) else {}
    ops: dict[str, list[int]] = {}
    for k, v in raw_ops.items():
        try:
            if isinstance(v, (list, tuple)) and len(v) >= 2:
                ops[str(int(k))] = [1 if int(v[0]) else 0, int(v[1])]
        except Exception:
            continue
    base_ts = rev if rev > 0 else 1
    for i in ids:
        sk = str(i)
        if sk not in ops:
            ops[sk] = [1, base_ts]
    custom_pins = _normalize_custom_pins(doc.get("customPins"))
    return {
        "count": len(ids),
        "updatedAt": doc.get("updatedAt") or "",
        "rev": rev,
        "collectedIds": ids,
        "ops": ops,
        "customPins": custom_pins,
    }


def _write_progress_doc(doc: dict) -> dict:
    _atomic_write_json(PROGRESS_PATH, doc)
    return doc


def save_progress_from_ids(new_ids: list[int] | None = None, custom_pins: list[dict] | None = None) -> dict:
    with _PROGRESS_LOCK:
        cur = _load_progress_doc()
        old_set = set(cur["collectedIds"])
        new_set = old_set if new_ids is None else {int(x) for x in new_ids}
        now_ms = int(time.time() * 1000)
        ops = dict(cur["ops"])
        for i in (new_set - old_set):
            ops[str(i)] = [1, now_ms]
        for i in (old_set - new_set):
            ops[str(i)] = [0, now_ms]
        ids_sorted = sorted(new_set)
        pins_final = cur["customPins"] if custom_pins is None else _normalize_custom_pins(custom_pins)
        doc = {
            "count": len(ids_sorted),
            "updatedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
            "rev": now_ms,
            "collectedIds": ids_sorted,
            "ops": ops,
            "customPins": pins_final,
        }
        return _write_progress_doc(doc)


def merge_progress_remote(remote_doc: dict) -> tuple[dict, bool]:
    """按每个点位与便签最后操作时间戳（LWW）双向合并进度，勾选、取消勾选与插旗均不冲突。"""
    with _PROGRESS_LOCK:
        cur = _load_progress_doc()
        merged_ops = dict(cur["ops"])
        r_ops = remote_doc.get("ops") if isinstance(remote_doc.get("ops"), dict) else {}
        r_ids = {int(x) for x in (remote_doc.get("collectedIds") or [])}
        r_rev = int(remote_doc.get("rev") or 1)

        # 若对端是旧格式无 ops，用 collectedIds 构造
        if not r_ops and r_ids:
            r_ops = {str(i): [1, r_rev] for i in r_ids}

        changed = False
        for k, v in r_ops.items():
            try:
                sk = str(int(k))
                rv = 1 if int(v[0]) else 0
                rts = int(v[1])
            except Exception:
                continue
            lv_pair = merged_ops.get(sk)
            if lv_pair is None or rts > lv_pair[1] or (rts == lv_pair[1] and rv > lv_pair[0]):
                if lv_pair != [rv, rts]:
                    merged_ops[sk] = [rv, rts]
                    changed = True

        # LWW 合并个人自定义标点（customPins）
        merged_pins_map = {p["id"]: dict(p) for p in cur["customPins"]}
        for rp in _normalize_custom_pins(remote_doc.get("customPins")):
            lp = merged_pins_map.get(rp["id"])
            if lp is None or rp["updatedAt"] > lp["updatedAt"]:
                if lp != rp:
                    merged_pins_map[rp["id"]] = rp
                    changed = True
        merged_pins = list(merged_pins_map.values())

        new_ids = sorted(int(k) for k, (v, _) in merged_ops.items() if v == 1)
        if not changed and new_ids == cur["collectedIds"]:
            return cur, False

        now_ms = max(int(time.time() * 1000), cur["rev"] + 1)
        doc = {
            "count": len(new_ids),
            "updatedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
            "rev": now_ms,
            "collectedIds": new_ids,
            "ops": merged_ops,
            "customPins": merged_pins,
        }
        return _write_progress_doc(doc), True


def _load_peer_config() -> dict:
    if PEER_CONFIG_PATH.exists():
        try:
            d = json.loads(PEER_CONFIG_PATH.read_text(encoding="utf-8"))
            return {"peerUrl": str(d.get("peerUrl") or "").rstrip("/"), "autoSync": bool(d.get("autoSync", True))}
        except Exception:
            pass
    return {"peerUrl": "", "autoSync": True}


def _save_peer_config(peer_url: str, auto_sync: bool = True) -> dict:
    url = (peer_url or "").strip().rstrip("/")
    if url and not url.startswith(("http://", "https://")):
        url = "http://" + url
    cfg = {"peerUrl": url, "autoSync": bool(auto_sync)}
    _atomic_write_json(PEER_CONFIG_PATH, cfg)
    return cfg


def _parse_ver(v: str) -> tuple[int, ...]:
    nums = []
    for part in (v or "").lstrip("vV").split("."):
        digits = "".join(c for c in part if c.isdigit())
        nums.append(int(digits) if digits else 0)
    return tuple(nums) if nums else (0,)


def check_github_update() -> dict:
    """检查 GitHub 最新 Release，支持直连 API + 国内镜像 API + 网页重定向三路兜底。"""
    api_urls = [
        f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest",
        f"https://gh-proxy.com/https://api.github.com/repos/{GITHUB_REPO}/releases/latest",
    ]
    latest_tag = ""
    title = ""
    notes = ""
    release_url = f"https://github.com/{GITHUB_REPO}/releases/latest"
    apk_url = ""
    win_url = ""
    apk_name = ""
    win_name = ""
    apk_mb = 0.0
    win_mb = 0.0

    last_err: Exception | None = None
    for api_url in api_urls:
        try:
            req = urllib.request.Request(
                api_url,
                headers={"User-Agent": "GTA6-Map-Companion/1.2", "Accept": "application/vnd.github+json"},
            )
            with urllib.request.urlopen(req, timeout=8) as r:
                data = json.loads(r.read().decode("utf-8"))
            tag = str(data.get("tag_name") or "").strip()
            if not tag:
                continue
            latest_tag = tag
            title = str(data.get("name") or latest_tag)
            notes = str(data.get("body") or "")
            release_url = str(data.get("html_url") or release_url)
            for a in (data.get("assets") or []):
                aname = str(a.get("name") or "")
                durl = str(a.get("browser_download_url") or "")
                mb = round(float(a.get("size") or 0) / (1024 * 1024), 2)
                if aname.lower().endswith(".apk"):
                    apk_url, apk_name, apk_mb = durl, aname, mb
                elif aname.lower().endswith(".zip") and "win" in aname.lower():
                    win_url, win_name, win_mb = durl, aname, mb
            break
        except Exception as exc:
            last_err = exc
            continue

    if not latest_tag:
        # 前两路失败时，通过 /releases/latest 302 跳转解析最新 tag
        for web_url in (
            f"https://github.com/{GITHUB_REPO}/releases/latest",
            f"https://gh-proxy.com/https://github.com/{GITHUB_REPO}/releases/latest",
        ):
            try:
                req = urllib.request.Request(web_url, headers={"User-Agent": "GTA6-Map-Companion/1.2"})
                with urllib.request.urlopen(req, timeout=8) as r:
                    final_url = r.geturl()
                if "/releases/tag/" in final_url:
                    latest_tag = final_url.split("/releases/tag/")[-1].strip("/")
                    title = latest_tag
                    release_url = f"https://github.com/{GITHUB_REPO}/releases/tag/{latest_tag}"
                    apk_name = f"gta6-map-companion-{latest_tag}-android.apk"
                    win_name = f"gta6-map-companion-{latest_tag}-win64-portable.zip"
                    apk_url = f"https://github.com/{GITHUB_REPO}/releases/download/{latest_tag}/{apk_name}"
                    win_url = f"https://github.com/{GITHUB_REPO}/releases/download/{latest_tag}/{win_name}"
                    break
            except Exception as exc:
                last_err = exc
                continue

    if not latest_tag:
        raise RuntimeError(f"未能连接 GitHub 获取最新版本（{last_err}）")

    dl_url = apk_url if IS_ANDROID else win_url
    asset_name = apk_name if IS_ANDROID else win_name
    asset_mb = apk_mb if IS_ANDROID else win_mb
    mirror_url = f"https://gh-proxy.com/{dl_url}" if dl_url else ""

    return {
        "ok": True,
        "currentVersion": APP_VERSION,
        "latestVersion": latest_tag,
        "hasUpdate": _parse_ver(latest_tag) > _parse_ver(APP_VERSION),
        "title": title,
        "notes": notes,
        "releaseUrl": release_url,
        "downloadUrl": dl_url,
        "mirrorUrl": mirror_url,
        "assetName": asset_name,
        "assetSizeMb": asset_mb,
        "isAndroid": IS_ANDROID,
        "canAutoInstall": _can_auto_install(),
    }


UPDATE_DIR = DATA_DIR / "_update"
UPDATE_STATUS: dict[str, object] = {
    "state": "idle",        # idle | downloading | verifying | ready | applying | error
    "percent": 0,
    "downloadedMb": 0.0,
    "totalMb": 0.0,
    "version": "",
    "filePath": "",
    "message": "",
    "error": None,
}
_UPDATE_LOCK = threading.Lock()


def _detect_portable_root() -> Path | None:
    """检测当前是否为可写的 Windows 便携版目录（存在同级 GTA6MapCompanion.exe）。"""
    if IS_ANDROID or os.name != "nt":
        return None
    if BASE_DIR.name.lower() == "app" and (BASE_DIR.parent / "GTA6MapCompanion.exe").exists():
        root = BASE_DIR.parent
        try:
            probe = root / ".gta6_write_probe"
            probe.write_bytes(b"ok")
            probe.unlink(missing_ok=True)
            return root
        except Exception:
            return None
    return None


def _can_auto_install() -> bool:
    if IS_ANDROID:
        return True
    return _detect_portable_root() is not None


def _cleanup_old_updates() -> None:
    """启动时自动清理上次更新残留的临时安装包，释放空间。"""
    try:
        if UPDATE_DIR.exists():
            import shutil
            shutil.rmtree(UPDATE_DIR, ignore_errors=True)
    except Exception:
        pass


def _download_update_worker(download_url: str, mirror_url: str, version: str, asset_name: str) -> None:
    """后台流式下载更新包（镜像优先、失败切直连并支持断流重试），完成后校验 ZIP/APK 完整性。"""
    if not _UPDATE_LOCK.acquire(blocking=False):
        return
    try:
        UPDATE_DIR.mkdir(parents=True, exist_ok=True)
        safe_name = Path(asset_name or ("update.apk" if IS_ANDROID else "update.zip")).name
        if not safe_name.lower().endswith((".apk", ".zip")):
            safe_name = "update.apk" if IS_ANDROID else "update.zip"
        dst = UPDATE_DIR / safe_name
        tmp = UPDATE_DIR / (safe_name + ".part")
        tmp.unlink(missing_ok=True)

        candidates = []
        if mirror_url:
            candidates.append(("国内镜像", mirror_url))
        if download_url:
            candidates.append(("GitHub 直连", download_url))
        if not candidates:
            raise RuntimeError("未提供有效的更新包下载地址")

        UPDATE_STATUS.update(
            state="downloading",
            percent=0,
            downloadedMb=0.0,
            totalMb=0.0,
            version=version,
            filePath="",
            message="正在连接下载服务器...",
            error=None,
        )

        last_err: Exception | None = None
        downloaded_ok = False
        for src_label, url in candidates:
            try:
                downloaded = 0
                total_len = 0
                # 单源允许最多 3 次 Range 断点续传，抗国内镜像偶发断流
                for attempt in range(4):
                    headers = {"User-Agent": "GTA6-Map-Companion/1.3"}
                    mode = "wb"
                    if downloaded > 0:
                        headers["Range"] = f"bytes={downloaded}-"
                        mode = "ab"
                    req = urllib.request.Request(url, headers=headers)
                    with urllib.request.urlopen(req, timeout=30) as r:
                        cl = int(r.headers.get("Content-Length") or 0)
                        if downloaded == 0:
                            total_len = cl
                        elif r.status == 200:
                            # 服务器不支持 Range，从头写
                            downloaded = 0
                            total_len = cl
                            mode = "wb"
                        with tmp.open(mode) as fout:
                            while True:
                                chunk = r.read(131072)
                                if not chunk:
                                    break
                                fout.write(chunk)
                                downloaded += len(chunk)
                                mb_d = round(downloaded / (1024 * 1024), 2)
                                mb_t = round(total_len / (1024 * 1024), 2) if total_len > 0 else 0.0
                                pct = min(99, int(downloaded * 100 / total_len)) if total_len > 0 else 0
                                msg = (
                                    f"正在从{src_label}下载 {mb_d:.1f} / {mb_t:.1f} MB ({pct}%)"
                                    if total_len > 0
                                    else f"正在从{src_label}下载 {mb_d:.1f} MB..."
                                )
                                UPDATE_STATUS.update(
                                    state="downloading",
                                    percent=pct,
                                    downloadedMb=mb_d,
                                    totalMb=mb_t,
                                    message=msg,
                                )
                    if total_len == 0 or downloaded >= total_len:
                        break
                    if attempt == 3:
                        raise RuntimeError(f"下载不完整（{downloaded}/{total_len} 字节）")

                if tmp.stat().st_size < 1024 * 1024:
                    raise RuntimeError("下载文件体积异常偏小")
                with tmp.open("rb") as fchk:
                    if fchk.read(4) != b"PK\x03\x04":
                        raise RuntimeError("下载内容不是有效的 ZIP/APK 安装包")

                UPDATE_STATUS.update(state="verifying", percent=99, message="正在校验安装包完整性...")
                with zipfile.ZipFile(tmp, "r") as zf:
                    names = set(zf.namelist())
                    if IS_ANDROID:
                        if "AndroidManifest.xml" not in names:
                            raise RuntimeError("APK 结构校验失败（缺少 AndroidManifest.xml）")
                    else:
                        has_exe = any(n.endswith("GTA6MapCompanion.exe") for n in names)
                        has_app = any(n.endswith("app/app.py") for n in names)
                        if not (has_exe and has_app):
                            raise RuntimeError("Windows 便携包结构校验失败（缺少核心程序文件）")
                    bad = zf.testzip()
                    if bad is not None:
                        raise RuntimeError(f"安装包压缩校验损坏：{bad}")

                if dst.exists():
                    dst.unlink()
                tmp.replace(dst)
                downloaded_ok = True
                break
            except Exception as exc:
                last_err = exc
                tmp.unlink(missing_ok=True)
                continue

        if not downloaded_ok:
            raise RuntimeError(f"下载更新包失败：{last_err}")

        UPDATE_STATUS.update(
            state="ready",
            percent=100,
            filePath=str(dst),
            message="下载完成并校验通过，准备安装！",
            error=None,
        )
    except Exception as exc:
        UPDATE_STATUS.update(
            state="error",
            message="下载或校验更新包失败",
            error=str(exc),
        )
    finally:
        _UPDATE_LOCK.release()


def _apply_windows_update(zip_path: Path) -> None:
    """解压 Windows 便携更新包，启动独立 PowerShell 脚本等待当前客户端退出后安全覆盖（保留 saves/ 与 data/）并重启。"""
    import shutil
    import tempfile

    portable_root = _detect_portable_root()
    if portable_root is None:
        raise RuntimeError("当前不是可写的 Windows 便携版目录，请手动解压覆盖更新。")

    staging = UPDATE_DIR / "staging"
    if staging.exists():
        shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(zip_path, "r") as zf:
        zf.extractall(staging)

    # 兼容压缩包根目录下直接放 GTA6MapCompanion.exe 或嵌套一层 GTA6MapCompanion/ 目录
    src_root = staging
    if not (src_root / "GTA6MapCompanion.exe").exists():
        for sub in staging.iterdir():
            if sub.is_dir() and (sub / "GTA6MapCompanion.exe").exists():
                src_root = sub
                break
    if not (src_root / "GTA6MapCompanion.exe").exists() or not (src_root / "app" / "app.py").exists():
        raise RuntimeError("解压后的更新包目录结构异常，已取消覆盖。")

    cur_pid = os.getpid()
    ps1_path = Path(tempfile.gettempdir()) / f"gta6_apply_update_{cur_pid}.ps1"

    def _ps_quote(p: Path) -> str:
        return str(p).replace("'", "''")

    ps1_code = f"""$ErrorActionPreference = 'SilentlyContinue'
$pyPid = {cur_pid}
$dstRoot = '{_ps_quote(portable_root)}'
$srcRoot = '{_ps_quote(src_root)}'
$updDir  = '{_ps_quote(UPDATE_DIR)}'
$exePath = Join-Path $dstRoot 'GTA6MapCompanion.exe'

# 1. 优雅关闭正在运行的桌面壳与后端 Python 进程
Get-Process -Name 'GTA6MapCompanion' -ErrorAction SilentlyContinue | ForEach-Object {{
    $_.CloseMainWindow() | Out-Null
}}
for ($i = 0; $i -lt 25; $i++) {{
    $exeAlive = Get-Process -Name 'GTA6MapCompanion' -ErrorAction SilentlyContinue
    $pyAlive  = Get-Process -Id $pyPid -ErrorAction SilentlyContinue
    if (-not $exeAlive -and -not $pyAlive) {{ break }}
    if ($i -eq 12) {{
        Get-Process -Name 'GTA6MapCompanion' -ErrorAction SilentlyContinue | Stop-Process -Force
        Stop-Process -Id $pyPid -Force -ErrorAction SilentlyContinue
    }}
    Start-Sleep -Milliseconds 300
}}
Start-Sleep -Milliseconds 400

# 2. 覆盖新版 GTA6MapCompanion.exe 与 app/（显式跳过 app\\data 与 app\\saves 保护全部用户数据）
Copy-Item -Force (Join-Path $srcRoot 'GTA6MapCompanion.exe') $exePath
$srcApp = Join-Path $srcRoot 'app'
$dstApp = Join-Path $dstRoot 'app'
robocopy $srcApp $dstApp /E /XD (Join-Path $srcApp 'data') (Join-Path $srcApp 'saves') /R:3 /W:1 /NFL /NDL /NJH /NJS /NP | Out-Null

# 3. 清理临时目录并自动重启新版客户端
Remove-Item -Recurse -Force $updDir -ErrorAction SilentlyContinue
Start-Process -FilePath $exePath -WorkingDirectory $dstRoot
Remove-Item -Force $MyInvocation.MyCommand.Path -ErrorAction SilentlyContinue
"""
    ps1_path.write_text(ps1_code, encoding="utf-8-sig")

    creation_flags = 0x00000008 | 0x08000000  # DETACHED_PROCESS | CREATE_NO_WINDOW
    subprocess.Popen(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-WindowStyle",
            "Hidden",
            "-File",
            str(ps1_path),
        ],
        creationflags=creation_flags,
        close_fds=True,
    )


def _start_udp_discovery_responder(http_port: int) -> None:
    """桌面端后台监听局域网 UDP 广播，响应手机 App 的自动发现请求。"""
    def _loop() -> None:
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(("", DISCOVERY_PORT))
        except Exception:
            return
        while True:
            try:
                data, addr = sock.recvfrom(1024)
                if data.strip() == DISCOVERY_MAGIC:
                    ip = get_lan_ip()
                    resp = json.dumps({
                        "name": socket.gethostname(),
                        "ip": ip,
                        "port": http_port,
                        "url": f"http://{ip}:{http_port}",
                    }, ensure_ascii=False).encode("utf-8")
                    sock.sendto(resp, addr)
            except Exception:
                continue
    threading.Thread(target=_loop, daemon=True).start()


def discover_lan_peers(timeout: float = 1.2) -> list[dict]:
    """手机端发送局域网 UDP 广播，发现同一 Wi-Fi 下运行的电脑端地图服务。"""
    found: dict[str, dict] = {}
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.settimeout(0.35)
        sock.sendto(DISCOVERY_MAGIC, ("255.255.255.255", DISCOVERY_PORT))
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                data, _ = sock.recvfrom(2048)
                info = json.loads(data.decode("utf-8"))
                u = str(info.get("url") or "").rstrip("/")
                if u:
                    found[u] = info
            except socket.timeout:
                continue
            except Exception:
                break
        sock.close()
    except Exception:
        pass
    return list(found.values())

_SAVE_MANAGER = None
_PS5_MANAGER = None


def _sm():
    global _SAVE_MANAGER
    if _SAVE_MANAGER is None:
        if str(BASE_DIR) not in sys.path:
            sys.path.insert(0, str(BASE_DIR))
        import save_manager
        _SAVE_MANAGER = save_manager
    return _SAVE_MANAGER


def _ps5():
    global _PS5_MANAGER
    if _PS5_MANAGER is None:
        if str(BASE_DIR) not in sys.path:
            sys.path.insert(0, str(BASE_DIR))
        import ps5_manager
        _PS5_MANAGER = ps5_manager
    return _PS5_MANAGER

PACK_VERT = struct.Struct("<fffI").pack


def parse_lmv_block_to_verts(path: Path, tile_size: float) -> tuple[bytes, int, bytes | None]:
    """解析单个 LMV1 .bin.gz 分块为 16 bytes/vertex 的交错顶点数据。"""
    raw = path.read_bytes()
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    mv = memoryview(raw)
    pos = 0
    total_len = len(raw)
    palette_bytes: bytes | None = None
    chunks: list[bytes] = []
    total_verts = 0

    while pos < total_len:
        cx, cy, count = struct.unpack_from("<III", mv, pos + 4)
        if palette_bytes is None:
            palette_bytes = bytes(mv[pos + 16 : pos + 124])
        base_wx = cx * tile_size
        base_wy = cy * tile_size
        data_start = pos + 124
        data_end = data_start + 48 * count

        buf = bytearray(count * 3 * 16)
        offset = 0
        for vx, vy, vz, rgba in struct.iter_unpack("<iiiI", mv[data_start:data_end]):
            wx = base_wx + vx / 1024.0
            wy = base_wy + vy / 1024.0
            buf[offset : offset + 16] = PACK_VERT(wx, wy, float(vz), rgba)
            offset += 16
        chunks.append(bytes(buf))
        total_verts += count * 3
        pos = data_end

    return b"".join(chunks), total_verts, palette_bytes


def build_webgl_mesh(lod_level: int = 2, force: bool = False) -> Path:
    """将本地 LMV1 概览层级打包为单文件 WebGL2 缓冲。"""
    out_path = DATA_DIR / f"lmv_z{lod_level}_mesh.bin"
    if out_path.exists() and not force and out_path.stat().st_size > 1024:
        return out_path

    manifest = json.loads((LMV_DIR / "manifest.json").read_text(encoding="utf-8"))
    tile_size = float(manifest["tileSize"])
    pox, poy = float(manifest["paletteOrigin"][0]), float(manifest["paletteOrigin"][1])
    lod_dir = LMV_DIR / f"z{lod_level}"
    block_paths = sorted(lod_dir.glob("*.bin.gz"))
    if not block_paths:
        raise FileNotFoundError(f"{lod_dir} 下没有 .bin.gz 矢量分块")

    t0 = time.perf_counter()
    palette_bytes: bytes | None = None
    chunks: list[bytes] = []
    total_verts = 0
    for p in block_paths:
        vbytes, vcnt, pal = parse_lmv_block_to_verts(p, tile_size)
        if palette_bytes is None and pal is not None:
            palette_bytes = pal
        chunks.append(vbytes)
        total_verts += vcnt

    header = struct.pack("<IIff", 0x47544136, total_verts, pox, poy) + (palette_bytes or bytes(108))
    with out_path.open("wb") as f:
        f.write(header)
        for ch in chunks:
            f.write(ch)
    print(f"[Mesh] 打包完成: {out_path.name} ({total_verts // 3:,} 面, {time.perf_counter() - t0:.2f}s)")
    return out_path


class MapState:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.api_payload_gz: bytes = b""
        self.api_payload_etag: str = ""
        self.mesh_path: Path | None = None
        self.tile_size: float = 512.0
        self.z6_cache: OrderedDict[str, bytes] = OrderedDict()
        self.z6_cache_bytes: int = 0
        self.cat_icon_urls: dict[int, str] = {}
        self.reload()

    def reload(self) -> None:
        with self.lock:
            map_info = json.loads((DATA_DIR / "map_info.json").read_text(encoding="utf-8"))
            lm_blob = json.loads((DATA_DIR / "landmarks.json").read_text(encoding="utf-8"))
            manifest = json.loads((LMV_DIR / "manifest.json").read_text(encoding="utf-8"))
            lod_path = LMV_DIR / "lod.json"
            lod = json.loads(lod_path.read_text(encoding="utf-8")) if lod_path.exists() else {"levels": []}
            self.tile_size = float(manifest["tileSize"])

            groups = []
            for g in map_info.get("landmarkCatalogGroups") or []:
                groups.append(
                    {
                        "groupName": g.get("groupName") or "",
                        "catalogs": [
                            {
                                "id": c["id"],
                                "name": c.get("name") or "",
                                "count": c.get("landmarksCount") or 0,
                                "isDefault": bool(c.get("isDefaultCatalog")),
                                "icon": f"/api/icon/{c['id']}.png",
                            }
                            for c in (g.get("landmarkCatalogs") or [])
                        ],
                    }
                )

            areas = [
                {
                    "name": a.get("name") or "",
                    "x": a.get("x"),
                    "y": a.get("y"),
                    "fontSize": a.get("nameFontSize") or 20,
                }
                for a in (map_info.get("gameMapAreas") or [])
                if a.get("x") is not None and a.get("y") is not None
            ]

            landmarks = [
                {
                    "id": lm.get("id"),
                    "name": lm.get("name") or "",
                    "cid": lm.get("landmarkCatalogId"),
                    "x": lm.get("x"),
                    "y": lm.get("y"),
                    "desc": lm.get("description") or lm.get("defaultIntro") or "",
                }
                for lm in (lm_blob.get("landmarks") or [])
                if lm.get("x") is not None and lm.get("y") is not None
            ]

            # z=6 原图分块索引
            lv6 = next((lv for lv in lod["levels"] if lv["z"] == 6), None)
            z6_blocks = []
            if lv6 and Z6_DIR.exists():
                step = int(lv6["step"])
                span = step * self.tile_size
                for g in lv6["groups"]:
                    gx_s, gy_s = g["key"].split("/")
                    gx, gy = int(gx_s), int(gy_s)
                    if (Z6_DIR / f"{gx}_{gy}.bin.gz").exists():
                        z6_blocks.append(
                            {
                                "key": f"{gx}_{gy}",
                                "gx": gx,
                                "gy": gy,
                                "x0": gx * span,
                                "y0": gy * span,
                                "x1": (gx + 1) * span,
                                "y1": (gy + 1) * span,
                            }
                        )

            payload = {
                "mapId": 261,
                "syncedAt": lm_blob.get("syncedAt") or "",
                "bounds": manifest["bounds"],
                "center": manifest["center"],
                "groups": groups,
                "areas": areas,
                "landmarks": landmarks,
                "z6Blocks": z6_blocks,
            }
            raw_payload = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            icon_urls: dict[int, str] = {}
            for src_g in (map_info.get("landmarkCatalogGroups") or []) + (map_info.get("heatCatalogs") or []):
                for c in (src_g.get("landmarkCatalogs") or []):
                    cid_val = c.get("id")
                    u_norm = _normalize_gamersky_img_url(c.get("iconUrl") or "")
                    if cid_val is not None and u_norm:
                        icon_urls[int(cid_val)] = u_norm
            self.cat_icon_urls = icon_urls
            self.api_payload_gz = gzip.compress(raw_payload, compresslevel=5)
            self.api_payload_etag = f'"{hashlib.sha1(raw_payload).hexdigest()}"'
            self.mesh_path = build_webgl_mesh(lod_level=2)

    def get_z6_block(self, key: str) -> bytes | None:
        with self.lock:
            cached = self.z6_cache.get(key)
            if cached is not None:
                self.z6_cache.move_to_end(key)
                return cached
        path = Z6_DIR / f"{key}.bin.gz"
        if not path.exists():
            return None
        vbytes, vcnt, _ = parse_lmv_block_to_verts(path, self.tile_size)
        data = struct.pack("<I", vcnt) + vbytes
        with self.lock:
            prev = self.z6_cache.pop(key, None)
            if prev is not None:
                self.z6_cache_bytes = max(0, self.z6_cache_bytes - len(prev))
            self.z6_cache[key] = data
            self.z6_cache_bytes += len(data)
            self.z6_cache.move_to_end(key)
            while len(self.z6_cache) > Z6_CACHE_MAX_BLOCKS or self.z6_cache_bytes > Z6_CACHE_MAX_BYTES:
                _, evicted = self.z6_cache.popitem(last=False)
                self.z6_cache_bytes = max(0, self.z6_cache_bytes - len(evicted))
        return data


def make_handler(state: MapState):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args) -> None:
            pass

        def _send_file_stream(self, fp: Path | None, content_type: str, cache: str = "no-cache") -> None:
            if fp is None or not fp.is_file():
                self._send(b"Not Found", "text/plain", HTTPStatus.NOT_FOUND)
                return
            st = fp.stat()
            etag = f'"{st.st_size:x}-{st.st_mtime_ns:x}"'
            inm = (self.headers.get("If-None-Match") or "").strip()
            if inm:
                candidates = [t.strip() for t in inm.split(",")]
                if "*" in candidates or etag in candidates or f"W/{etag}" in candidates:
                    self.send_response(HTTPStatus.NOT_MODIFIED)
                    self.send_header("ETag", etag)
                    self.send_header("Cache-Control", cache)
                    self.end_headers()
                    return
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", content_type)
            self.send_header("ETag", etag)
            self.send_header("Content-Length", str(st.st_size))
            self.send_header("Cache-Control", cache)
            self.end_headers()
            with fp.open("rb") as f:
                while True:
                    chunk = f.read(262144)
                    if not chunk:
                        break
                    self.wfile.write(chunk)

        def _require_local(self) -> bool:
            client_ip = self.client_address[0] if self.client_address else ""
            if _is_loopback_ip(client_ip):
                return True
            self._send(
                json.dumps({"ok": False, "error": "安全限制：仅允许本机执行此操作"}, ensure_ascii=False).encode("utf-8"),
                "application/json; charset=utf-8",
                HTTPStatus.FORBIDDEN,
            )
            return False

        def _send(
            self,
            content: bytes,
            content_type: str,
            status: int = HTTPStatus.OK,
            cache: str = "no-cache",
            *,
            gz_content: bytes | None = None,
            etag: str | None = None,
        ) -> None:
            ct_base = content_type.split(";", 1)[0].strip().lower()
            compressible = any(ct_base.startswith(p) for p in _GZIP_TYPES)
            tag = etag
            if tag is None and status == HTTPStatus.OK and compressible and len(content) >= _GZIP_MIN_BYTES:
                tag = f'"{hashlib.sha1(content).hexdigest()}"'
            if status == HTTPStatus.OK and tag:
                inm = (self.headers.get("If-None-Match") or "").strip()
                if inm:
                    candidates = [t.strip() for t in inm.split(",")]
                    if "*" in candidates or tag in candidates or f"W/{tag}" in candidates:
                        self.send_response(HTTPStatus.NOT_MODIFIED)
                        self.send_header("ETag", tag)
                        self.send_header("Cache-Control", cache)
                        if compressible:
                            self.send_header("Vary", "Accept-Encoding")
                        self.end_headers()
                        return
            use_gzip = (
                status == HTTPStatus.OK
                and compressible
                and len(content) >= _GZIP_MIN_BYTES
                and "gzip" in (self.headers.get("Accept-Encoding") or "").lower()
            )
            body = (gz_content if gz_content else gzip.compress(content, compresslevel=5)) if use_gzip else content
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            if tag:
                self.send_header("ETag", tag)
            if use_gzip:
                self.send_header("Content-Encoding", "gzip")
            if compressible:
                self.send_header("Vary", "Accept-Encoding")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            path = urlparse(self.path).path
            if path in ("/", "/index.html"):
                if not INIT_STATUS.get("ready"):
                    init_html = (
                        "<!DOCTYPE html><html lang='zh-CN'><head><meta charset='utf-8'>"
                        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
                        "<title>GTA VI 本地地图 - 正在启动</title>"
                        "<style>body{margin:0;height:100vh;display:flex;align-items:center;justify-content:center;"
                        "background:#14161a;color:#eef1f7;font-family:'Microsoft YaHei',sans-serif;}"
                        ".box{width:420px;max-width:90vw;background:#1b1d23;border:1px solid #323640;border-radius:12px;padding:24px;text-align:center;}"
                        ".sp{width:40px;height:40px;margin:0 auto 16px;border:3px solid rgba(255,255,255,.15);border-top-color:#f0c05a;border-radius:50%;animation:s .8s linear infinite;}"
                        "@keyframes s{to{transform:rotate(360deg)}}h2{margin:0 0 10px;font-size:22px;color:#f0c05a;}p{margin:8px 0;font-size:15px;line-height:1.6;color:#c2c9d8;}</style></head>"
                        "<body><div class='box'><div class='sp'></div><h2>GTA VI 本地地图引擎启动中</h2>"
                        "<p id='msg'>正在加载本地矢量地图与点位数据，请稍候...</p>"
                        "<p id='err' style='color:#ff7b86;'></p></div>"
                        "<script>async function p(){try{const r=await fetch('/api/init-status');const d=await r.json();"
                        "document.getElementById('msg').textContent=d.message||'初始化中...';"
                        "if(d.error)document.getElementById('err').textContent='错误：'+d.error;"
                        "if(d.ready)location.reload();else setTimeout(p,1000);}catch{setTimeout(p,1500);}}p();</script></body></html>"
                    ).encode("utf-8")
                    self._send(init_html, "text/html; charset=utf-8")
                    return
                html_path = STATIC_DIR / "index.html"
                raw, gz, etag = _get_index_html_cached(html_path)
                self._send(raw, "text/html; charset=utf-8", gz_content=gz, etag=etag)
                return

            if path.startswith("/static/"):
                rel = path[len("/static/"):].strip("/")
                if rel and ".." not in rel and "\\" not in rel:
                    base_static = STATIC_DIR.resolve()
                    fp = (base_static / rel).resolve()
                    try:
                        fp.relative_to(base_static)
                    except ValueError:
                        fp = None
                    if fp is not None and fp.is_file():
                        ctype = _STATIC_MIME.get(fp.suffix.lower())
                        if ctype:
                            raw, gz, etag = _get_static_cached(fp, ctype)
                            self._send(raw, ctype, cache="no-cache", gz_content=gz or None, etag=etag)
                            return
                self._send(b"Not Found", "text/plain", HTTPStatus.NOT_FOUND)
                return

            if path == "/manifest.json":
                manifest_obj = {
                    "name": "GTA 6 Map Companion",
                    "short_name": "GTA6地图",
                    "start_url": "/",
                    "display": "standalone",
                    "orientation": "portrait",
                    "background_color": "#14161a",
                    "theme_color": "#1b1d22",
                }
                self._send(json.dumps(manifest_obj, ensure_ascii=False).encode("utf-8"), "application/manifest+json; charset=utf-8")
                return

            if path == "/api/init-status":
                self._send(json.dumps(INIT_STATUS, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                return

            if path == "/api/hq-status":
                z6_cnt = len(list(Z6_DIR.glob("*.bin.gz"))) if Z6_DIR.exists() else 0
                payload = dict(HQ_STATUS)
                payload["z6Count"] = z6_cnt
                self._send(json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                return

            if path == "/api/lan-info":
                ip = get_lan_ip()
                lan_url = f"http://{ip}:{SERVER_PORT}"
                qr = ""
                try:
                    if str(BASE_DIR) not in sys.path:
                        sys.path.insert(0, str(BASE_DIR))
                    import qr_svg
                    qr = qr_svg.make_qr_svg(lan_url, module_px=6, quiet=3)
                except Exception:
                    qr = ""
                info = {"lanUrl": lan_url, "ip": ip, "port": SERVER_PORT, "qrSvg": qr, "isAndroid": IS_ANDROID}
                self._send(json.dumps(info, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                return

            if path == "/api/data":
                tag = state.api_payload_etag or None
                if tag:
                    inm = (self.headers.get("If-None-Match") or "").strip()
                    if inm:
                        candidates = [t.strip() for t in inm.split(",")]
                        if "*" in candidates or tag in candidates or f"W/{tag}" in candidates:
                            self.send_response(HTTPStatus.NOT_MODIFIED)
                            self.send_header("ETag", tag)
                            self.send_header("Cache-Control", "no-cache")
                            self.send_header("Vary", "Accept-Encoding")
                            self.end_headers()
                            return
                gz = state.api_payload_gz
                if not gz:
                    self._send(b"{}", "application/json; charset=utf-8")
                    return
                if "gzip" in (self.headers.get("Accept-Encoding") or "").lower():
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    if tag:
                        self.send_header("ETag", tag)
                    self.send_header("Content-Encoding", "gzip")
                    self.send_header("Vary", "Accept-Encoding")
                    self.send_header("Content-Length", str(len(gz)))
                    self.send_header("Cache-Control", "no-cache")
                    self.end_headers()
                    self.wfile.write(gz)
                else:
                    plain = gzip.decompress(gz)
                    self._send(plain, "application/json; charset=utf-8", etag=tag)
                return

            if path == "/api/mesh":
                self._send_file_stream(state.mesh_path, "application/octet-stream", cache="public, max-age=3600")
                return

            if path.startswith("/api/block/"):
                key = path[len("/api/block/"):].strip("/")
                if all(c.isdigit() or c == "_" for c in key):
                    data = state.get_z6_block(key)
                    if data is not None:
                        self._send(data, "application/octet-stream", cache="public, max-age=86400")
                        return
                self._send(b"Not Found", "text/plain", HTTPStatus.NOT_FOUND)
                return

            if path.startswith("/api/icon/"):
                fname = path[len("/api/icon/"):].strip("/")
                if fname.endswith(".png") and fname[:-4].isdigit():
                    cid_int = int(fname[:-4])
                    fp = _resolve_asset(f"icons/{fname}")
                    if fp is None:
                        icon_url = (getattr(state, "cat_icon_urls", {}) or {}).get(cid_int) or ""
                        if icon_url:
                            try:
                                req = urllib.request.Request(
                                    icon_url,
                                    headers={
                                        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
                                        "Referer": "https://www.gamersky.com/tools/map/gta6/",
                                    },
                                )
                                with urllib.request.urlopen(req, timeout=6.0) as r:
                                    ctype = (r.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
                                    if not ctype or ctype.startswith("image/"):
                                        raw_ico = r.read(2 * 1024 * 1024 + 1)
                                        if 0 < len(raw_ico) <= 2 * 1024 * 1024:
                                            fp_local = DATA_DIR / "icons" / fname
                                            _atomic_write_bytes(fp_local, raw_ico)
                                            fp = fp_local
                            except Exception as exc:
                                _log_warn(f"cat_icon:{fname}", exc)
                    if fp is not None and fp.exists():
                        data_ico = fp.read_bytes()
                        self._send(data_ico, _detect_image_mime(data_ico), cache="public, max-age=86400")
                        return
                self._send(b"", "image/png", HTTPStatus.NOT_FOUND)
                return

            if path.startswith("/api/trophy-icon/"):
                rel = path[len("/api/trophy-icon/"):].strip("/")
                parts = rel.split("/")
                if len(parts) == 2 and parts[0] in ("ps5", "xbox") and parts[1].endswith(".jpg") and parts[1][:-4].isdigit():
                    fp = _resolve_asset(f"trophies/{parts[0]}/{parts[1]}")
                    if fp is not None:
                        self._send(fp.read_bytes(), "image/jpeg", cache="public, max-age=86400")
                        return
                self._send(b"", "image/jpeg", HTTPStatus.NOT_FOUND)
                return

            if path.startswith("/api/animal-img/"):
                fname = path[len("/api/animal-img/"):].strip("/")
                if fname and "/" not in fname and "\\" not in fname and ".." not in fname and fname.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                    fp = _resolve_asset(f"animals/{fname}")
                    if fp is None:
                        # 内置与本地均未命中时，按需在线拉取并缓存到 data/animals/
                        fp_local = ANIMAL_IMG_DIR / fname
                        try:
                            ANIMAL_IMG_DIR.mkdir(parents=True, exist_ok=True)
                            url = f"https://www.gtabase.com/images/gta-6/animals/resized/{fname}"
                            req = urllib.request.Request(
                                url,
                                headers={
                                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
                                    "Referer": "https://www.gtabase.com/gta-6/animals/",
                                },
                            )
                            with urllib.request.urlopen(req, timeout=12) as r:
                                rtype = (r.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
                                if rtype and not rtype.startswith("image/"):
                                    raw = b""
                                else:
                                    raw = r.read(MAX_IMG_PROXY_BYTES + 1)
                            if 500 < len(raw) <= MAX_IMG_PROXY_BYTES:
                                _atomic_write_bytes(fp_local, raw)
                                fp = fp_local
                        except Exception as exc:
                            _log_warn(f"animal_img:{fname}", exc)
                    if fp is not None and fp.exists():
                        self._send(fp.read_bytes(), "image/jpeg", cache="public, max-age=86400")
                        return
                self._send(b"", "image/jpeg", HTTPStatus.NOT_FOUND)
                return

            if path.startswith("/api/sg-art/"):
                rel = path[len("/api/sg-art/"):].strip("/")
                if ".." not in rel and SG_ART_DIR.exists():
                    fp = (SG_ART_DIR / rel).resolve()
                    try:
                        fp.relative_to(SG_ART_DIR.resolve())
                    except ValueError:
                        fp = None
                    if fp and fp.is_file():
                        ext = fp.suffix.lower()
                        ctype = (
                            "image/webp" if ext == ".webp"
                            else "image/png" if ext == ".png"
                            else "image/svg+xml" if ext == ".svg"
                            else "image/jpeg"
                        )
                        self._send(fp.read_bytes(), ctype, cache="public, max-age=86400")
                        return
                self._send(b"", "application/octet-stream", HTTPStatus.NOT_FOUND)
                return

            if path == "/api/progress":
                doc = _load_progress_doc()
                self._send(json.dumps(doc, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                return

            if path == "/api/save-report":
                if SAVE_REPORT_PATH.exists():
                    self._send(SAVE_REPORT_PATH.read_bytes(), "application/json; charset=utf-8")
                else:
                    self._send(b"{}", "application/json; charset=utf-8")
                return

            if path == "/api/save-history":
                items: list[dict] = []
                if SAVE_HISTORY_PATH.exists():
                    try:
                        d = json.loads(SAVE_HISTORY_PATH.read_text(encoding="utf-8"))
                        if isinstance(d, list):
                            items = d
                        elif isinstance(d, dict) and isinstance(d.get("snapshots"), list):
                            items = d["snapshots"]
                    except Exception:
                        items = []
                if not items and SAVE_REPORT_PATH.exists():
                    try:
                        rep = json.loads(SAVE_REPORT_PATH.read_text(encoding="utf-8"))
                        if rep.get("slot"):
                            prof = rep.get("profile") or {}
                            tr_sum = (rep.get("trophies") or {}).get("summary") or {}
                            items = [{
                                "parsedAt": rep.get("parsedAt") or "",
                                "platform": rep.get("platform") or "xbox",
                                "slot": rep.get("slot") or "",
                                "title": rep.get("title") or "",
                                "chapter": int(prof.get("chapter") or 0),
                                "storyPercent": float(rep.get("storyPercent") or 0),
                                "overallPercent": float(rep.get("overallPercent") or 0),
                                "mappedToMapCount": int(rep.get("mappedToMapCount") or 0),
                                "trophiesDoneCount": int(tr_sum.get("doneTotal") or 0),
                                "playtimeHours": float((prof.get("playtimeHours") or {}).get("total") or 0),
                            }]
                    except Exception:
                        pass
                self._send(json.dumps({"ok": True, "snapshots": items}, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                return

            if path.startswith("/api/landmark-media/"):
                try:
                    lid = int(path.rsplit("/", 1)[-1])
                except ValueError:
                    self._send(b'{"ok":false,"images":[]}', "application/json; charset=utf-8", HTTPStatus.BAD_REQUEST)
                    return
                ok, imgs = _fetch_landmark_media_online(lid)
                self._send(
                    json.dumps({"ok": ok, "offline": not ok, "images": imgs}, ensure_ascii=False).encode("utf-8"),
                    "application/json; charset=utf-8",
                )
                return

            if path == "/api/img-proxy":
                qs = parse_qs(urlparse(self.path).query)
                raw_u = _normalize_gamersky_img_url((qs.get("url") or [""])[0])
                if not raw_u:
                    self._send(b"", "application/octet-stream", HTTPStatus.BAD_REQUEST)
                    return
                try:
                    req = urllib.request.Request(
                        raw_u,
                        headers={
                            "User-Agent": (
                                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
                            ),
                            "Referer": "https://www.gamersky.com/tools/map/gta6/",
                        },
                        method="GET",
                    )
                    with urllib.request.urlopen(req, timeout=6.0) as resp:
                        ctype = (resp.headers.get("Content-Type") or "").strip()
                        ctype_base = ctype.split(";", 1)[0].strip().lower()
                        if not ctype_base.startswith("image/"):
                            self._send(b"", "application/octet-stream", HTTPStatus.UNSUPPORTED_MEDIA_TYPE)
                            return
                        data = resp.read(MAX_IMG_PROXY_BYTES + 1)
                    if len(data) > MAX_IMG_PROXY_BYTES:
                        self._send(b"", "application/octet-stream", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
                        return
                    if not data:
                        self._send(b"", "application/octet-stream", HTTPStatus.BAD_GATEWAY)
                        return
                    self._send(data, ctype, cache="public, max-age=3600")
                except Exception as exc:
                    _log_warn("img_proxy", exc)
                    self._send(b"", "application/octet-stream", HTTPStatus.BAD_GATEWAY)
                return

            if path == "/api/garage-audit":
                try:
                    if not SAVE_REPORT_PATH.exists():
                        self._send(json.dumps({"ok": False, "error": "尚未导入主机存档"}, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                        return
                    rep = json.loads(SAVE_REPORT_PATH.read_text(encoding="utf-8"))
                    veh = rep.get("vehicles") or {}
                    if isinstance(veh.get("garageAudit"), dict) and isinstance(veh["garageAudit"].get("unownedGarages"), list):
                        self._send(
                            json.dumps({
                                "ok": True,
                                "garageCount": veh.get("garageCount") or len(veh.get("garage") or []),
                                "garage": veh.get("garage") or [],
                                "garageAudit": veh["garageAudit"],
                            }, ensure_ascii=False).encode("utf-8"),
                            "application/json; charset=utf-8",
                        )
                        return
                    sp_str = str(rep.get("savePath") or "").strip()
                    sp = Path(sp_str) if sp_str else None
                    if not sp or not sp.exists():
                        self._send(json.dumps({"ok": False, "error": "当前存档文件不在本地，请重新导入一次存档"}, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                        return
                    mtime = sp.stat().st_mtime
                    cached = _GARAGE_AUDIT_CACHE.get(sp_str)
                    if cached and cached[0] == mtime:
                        payload = cached[1]
                    else:
                        import import_save as _is
                        keys_p = DATA_DIR.parent / "saves" / "keys.json"
                        if not keys_p.exists():
                            keys_p = BASE_DIR / "saves" / "keys.json"
                        payload = _is.inspect_garage_from_save_path(sp, keys_p)
                        _GARAGE_AUDIT_CACHE[sp_str] = (mtime, payload)
                    self._send(json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                except Exception as exc:
                    err = json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False).encode("utf-8")
                    self._send(err, "application/json; charset=utf-8")
                return

            if path == "/api/saves":
                try:
                    res = _sm().list_discovered_saves()
                    self._send(json.dumps(res, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                except Exception as exc:
                    err = json.dumps({"error": str(exc), "saves": []}, ensure_ascii=False).encode("utf-8")
                    self._send(err, "application/json; charset=utf-8", HTTPStatus.INTERNAL_SERVER_ERROR)
                return

            if path == "/api/saves/export-zip":
                try:
                    qs = parse_qs(urlparse(self.path).query)
                    sp = (qs.get("path") or [""])[0]
                    bundle = (qs.get("bundle") or ["1"])[0] != "0"
                    zip_name, zip_bytes = _sm().export_save_zip(save_path=sp or None, include_bundle=bundle)
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Content-Type", "application/zip")
                    self.send_header("Content-Disposition", f'attachment; filename="{zip_name}"')
                    self.send_header("Content-Length", str(len(zip_bytes)))
                    self.send_header("Cache-Control", "no-cache")
                    self.end_headers()
                    self.wfile.write(zip_bytes)
                except Exception as exc:
                    err = json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False).encode("utf-8")
                    self._send(err, "application/json; charset=utf-8", HTTPStatus.BAD_REQUEST)
                return

            if path == "/api/extract/status":
                try:
                    st = _sm().JOBS.status()
                    self._send(json.dumps(st, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                except Exception as exc:
                    err = json.dumps({"running": False, "error": str(exc)}, ensure_ascii=False).encode("utf-8")
                    self._send(err, "application/json; charset=utf-8", HTTPStatus.INTERNAL_SERVER_ERROR)
                return

            if path == "/api/ps5/status":
                try:
                    st = _ps5().PS5_JOBS.status()
                    self._send(json.dumps(st, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                except Exception as exc:
                    err = json.dumps({"running": False, "error": str(exc)}, ensure_ascii=False).encode("utf-8")
                    self._send(err, "application/json; charset=utf-8", HTTPStatus.INTERNAL_SERVER_ERROR)
                return

            if path == "/api/ps5/discover":
                try:
                    consoles = _ps5().discover_ps5_consoles()
                    self._send(json.dumps({"ok": True, "consoles": consoles}, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                except Exception as exc:
                    err = json.dumps({"ok": False, "consoles": [], "error": str(exc)}, ensure_ascii=False).encode("utf-8")
                    self._send(err, "application/json; charset=utf-8")
                return

            if path == "/api/health":
                self._send(b'{"ok":true}', "application/json; charset=utf-8")
                return

            if path == "/api/peer/config":
                self._send(json.dumps(_load_peer_config(), ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                return

            if path == "/api/peer/discover":
                peers = discover_lan_peers()
                self._send(json.dumps({"peers": peers}, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                return

            if path == "/api/check-update":
                try:
                    info = check_github_update()
                    self._send(json.dumps(info, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                except Exception as exc:
                    err = json.dumps({"ok": False, "currentVersion": APP_VERSION, "error": str(exc)}, ensure_ascii=False).encode("utf-8")
                    self._send(err, "application/json; charset=utf-8")
                return

            if path == "/api/update/status":
                payload = dict(UPDATE_STATUS)
                payload["canAutoInstall"] = _can_auto_install()
                payload["isAndroid"] = IS_ANDROID
                self._send(json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                return

            if path == "/api/compendium":
                try:
                    if str(BASE_DIR) not in sys.path:
                        sys.path.insert(0, str(BASE_DIR))
                    import compendium_catalog
                    compendium_catalog.DATA_DIR = DATA_DIR
                    payload = compendium_catalog.build_compendium_payload()
                    self._send(json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                except Exception as exc:
                    err = json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False).encode("utf-8")
                    self._send(err, "application/json; charset=utf-8", HTTPStatus.INTERNAL_SERVER_ERROR)
                return

            if path == "/api/guides":
                try:
                    if str(BASE_DIR) not in sys.path:
                        sys.path.insert(0, str(BASE_DIR))
                    import guides_catalog
                    guides_catalog.DATA_DIR = DATA_DIR
                    payload = guides_catalog.build_guides_payload()
                    self._send(json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                except Exception as exc:
                    _log_warn("api_guides", exc)
                    err = json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False).encode("utf-8")
                    self._send(err, "application/json; charset=utf-8", HTTPStatus.INTERNAL_SERVER_ERROR)
                return

            if path == "/api/guides/export":
                try:
                    if str(BASE_DIR) not in sys.path:
                        sys.path.insert(0, str(BASE_DIR))
                    import guides_catalog
                    guides_catalog.DATA_DIR = DATA_DIR
                    qs = parse_qs(urlparse(self.path).query)
                    gid = (qs.get("id") or [""])[0].strip() or None
                    data = guides_catalog.export_guides_json(gid)
                    raw = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
                    fname = f"{gid}.json" if gid else "custom_guides.json"
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_header("Content-Disposition", f'attachment; filename="{fname}"')
                    self.send_header("Content-Length", str(len(raw)))
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    self.wfile.write(raw)
                except KeyError as exc:
                    err = json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False).encode("utf-8")
                    self._send(err, "application/json; charset=utf-8", HTTPStatus.NOT_FOUND)
                except Exception as exc:
                    _log_warn("api_guides_export", exc)
                    err = json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False).encode("utf-8")
                    self._send(err, "application/json; charset=utf-8", HTTPStatus.INTERNAL_SERVER_ERROR)
                return

            self._send(b"Not Found", "text/plain", HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:
            path = urlparse(self.path).path
            if path.startswith("/api/trophy-icon/"):
                rel = path[len("/api/trophy-icon/"):].strip("/")
                parts = rel.split("/")
                if len(parts) == 2 and parts[0] in ("ps5", "xbox") and parts[1].endswith(".jpg") and parts[1][:-4].isdigit():
                    fp = TROPHY_ICON_DIR / parts[0] / parts[1]
                    if fp.exists():
                        self._send(fp.read_bytes(), "image/jpeg", cache="public, max-age=86400")
                        return
                self._send(b"", "image/jpeg", HTTPStatus.NOT_FOUND)
                return

            if path.startswith("/api/animal-img/"):
                fname = path[len("/api/animal-img/"):].strip("/")
                if fname and "/" not in fname and "\\" not in fname and ".." not in fname and fname.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                    fp = ANIMAL_IMG_DIR / fname
                    if not fp.exists():
                        # 首次按需在线拉取真实 GTA 6 动物图并永久离线缓存到 data/animals/
                        try:
                            ANIMAL_IMG_DIR.mkdir(parents=True, exist_ok=True)
                            url = f"https://www.gtabase.com/images/gta-6/animals/resized/{fname}"
                            req = urllib.request.Request(
                                url,
                                headers={
                                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
                                    "Referer": "https://www.gtabase.com/gta-6/animals/",
                                },
                            )
                            with urllib.request.urlopen(req, timeout=12) as r:
                                raw = r.read()
                            if len(raw) > 500:
                                fp.write_bytes(raw)
                        except Exception:
                            pass
                    if fp.exists():
                        self._send(fp.read_bytes(), "image/jpeg", cache="public, max-age=86400")
                        return
                self._send(b"", "image/jpeg", HTTPStatus.NOT_FOUND)
                return

            if path.startswith("/api/sg-art/"):
                rel = path[len("/api/sg-art/"):].strip("/")
                if ".." not in rel and SG_ART_DIR.exists():
                    fp = (SG_ART_DIR / rel).resolve()
                    try:
                        fp.relative_to(SG_ART_DIR.resolve())
                    except ValueError:
                        fp = None
                    if fp and fp.is_file():
                        ext = fp.suffix.lower()
                        ctype = (
                            "image/webp" if ext == ".webp"
                            else "image/png" if ext == ".png"
                            else "image/svg+xml" if ext == ".svg"
                            else "image/jpeg"
                        )
                        self._send(fp.read_bytes(), ctype, cache="public, max-age=86400")
                        return
                self._send(b"", "application/octet-stream", HTTPStatus.NOT_FOUND)
                return

            if path == "/api/progress":
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    raw = self.rfile.read(length) if length > 0 else b"{}"
                    body = json.loads(raw.decode("utf-8"))
                    c_ids = body.get("collectedIds") if "collectedIds" in body else None
                    c_pins = body.get("customPins") if "customPins" in body else None
                    doc = save_progress_from_ids(c_ids, c_pins)
                    self._send(json.dumps({
                        "ok": True,
                        "count": doc["count"],
                        "pinCount": len([p for p in doc["customPins"] if not p.get("deleted")]),
                        "rev": doc["rev"],
                    }).encode("utf-8"), "application/json; charset=utf-8")
                except Exception as exc:
                    err = json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False).encode("utf-8")
                    self._send(err, "application/json; charset=utf-8", HTTPStatus.BAD_REQUEST)
                return

            if path == "/api/progress/merge":
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    raw = self.rfile.read(length) if length > 0 else b"{}"
                    body = json.loads(raw.decode("utf-8"))
                    doc, changed = merge_progress_remote(body)
                    resp = {"ok": True, "changed": changed, **doc}
                    self._send(json.dumps(resp, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                except Exception as exc:
                    err = json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False).encode("utf-8")
                    self._send(err, "application/json; charset=utf-8", HTTPStatus.BAD_REQUEST)
                return

            if path == "/api/peer/config":
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    body = json.loads((self.rfile.read(length) if length > 0 else b"{}").decode("utf-8"))
                    cfg = _save_peer_config(body.get("peerUrl") or "", bool(body.get("autoSync", True)))
                    self._send(json.dumps({"ok": True, **cfg}, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                except Exception as exc:
                    err = json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False).encode("utf-8")
                    self._send(err, "application/json; charset=utf-8", HTTPStatus.BAD_REQUEST)
                return

            if path == "/api/peer/sync-progress":
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    body = json.loads((self.rfile.read(length) if length > 0 else b"{}").decode("utf-8")) if length > 0 else {}
                    peer_url = (body.get("peerUrl") or _load_peer_config().get("peerUrl") or "").strip().rstrip("/")
                    if not peer_url:
                        self._send(json.dumps({"ok": False, "connected": False, "error": "未配置电脑地址"}, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                        return
                    local_doc = _load_progress_doc()
                    req = urllib.request.Request(
                        f"{peer_url}/api/progress/merge",
                        data=json.dumps(local_doc, ensure_ascii=False).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with urllib.request.urlopen(req, timeout=4) as r:
                        remote_merged = json.loads(r.read().decode("utf-8"))
                    merged_doc, local_changed = merge_progress_remote(remote_merged)
                    self._send(
                        json.dumps({
                            "ok": True,
                            "connected": True,
                            "changed": local_changed,
                            "remoteChanged": bool(remote_merged.get("changed")),
                            "count": merged_doc["count"],
                            "rev": merged_doc["rev"],
                        }, ensure_ascii=False).encode("utf-8"),
                        "application/json; charset=utf-8",
                    )
                except Exception as exc:
                    err = json.dumps({"ok": False, "connected": False, "error": str(exc)}, ensure_ascii=False).encode("utf-8")
                    self._send(err, "application/json; charset=utf-8")
                return

            if path == "/api/peer/list-saves":
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    body = json.loads((self.rfile.read(length) if length > 0 else b"{}").decode("utf-8")) if length > 0 else {}
                    peer_url = (body.get("peerUrl") or _load_peer_config().get("peerUrl") or "").strip().rstrip("/")
                    if not peer_url:
                        raise ValueError("请先连接或输入电脑端地址")
                    req = urllib.request.Request(f"{peer_url}/api/saves", headers={"User-Agent": "GTA6-AndroidApp/1.0"})
                    with urllib.request.urlopen(req, timeout=6) as r:
                        data = json.loads(r.read().decode("utf-8"))
                    self._send(json.dumps({"ok": True, "saves": data.get("saves") or []}, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                except Exception as exc:
                    err = json.dumps({"ok": False, "error": str(exc), "saves": []}, ensure_ascii=False).encode("utf-8")
                    self._send(err, "application/json; charset=utf-8", HTTPStatus.BAD_REQUEST)
                return

            if path == "/api/peer/pull-save":
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    body = json.loads((self.rfile.read(length) if length > 0 else b"{}").decode("utf-8")) if length > 0 else {}
                    peer_url = (body.get("peerUrl") or _load_peer_config().get("peerUrl") or "").strip().rstrip("/")
                    if not peer_url:
                        raise ValueError("请先填写或搜索连接电脑端地址")
                    save_path = str(body.get("savePath") or "").strip()
                    q = f"bundle=1&path={quote(save_path, safe='')}" if save_path else "bundle=1"
                    req = urllib.request.Request(f"{peer_url}/api/saves/export-zip?{q}", headers={"User-Agent": "GTA6-AndroidApp/1.0"})
                    with urllib.request.urlopen(req, timeout=25) as r:
                        zip_bytes = r.read()
                    if len(zip_bytes) < 256 or zip_bytes[:4] != b"PK\x03\x04":
                        raise ValueError("电脑端暂无可导出的本地存档")
                    rep = _sm().import_uploaded_save("pc_sync_bundle.zip", zip_bytes, merge_existing=True)
                    self._send(
                        json.dumps({
                            "ok": True,
                            "slot": rep["slot"],
                            "title": rep["title"],
                            "platform": rep["platform"],
                            "overallPercent": rep["overallPercent"],
                            "importedKeys": bool(rep.get("importedKeys")),
                            "mergedProgressCount": int(rep.get("mergedProgressCount") or 0),
                        }, ensure_ascii=False).encode("utf-8"),
                        "application/json; charset=utf-8",
                    )
                except Exception as exc:
                    err = json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False).encode("utf-8")
                    self._send(err, "application/json; charset=utf-8", HTTPStatus.BAD_REQUEST)
                return

            if path == "/api/saves/delete":
                if not self._require_local():
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    body = json.loads((self.rfile.read(length) if length > 0 else b"{}").decode("utf-8")) if length > 0 else {}
                    if body.get("all"):
                        res = _sm().clear_all_saves()
                    else:
                        sp = body.get("path") or ""
                        if not sp:
                            raise ValueError("缺少要删除的存档路径")
                        res = _sm().delete_saved_slot(sp)
                    self._send(json.dumps({"ok": True, **res}, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                except Exception as exc:
                    err = json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False).encode("utf-8")
                    self._send(err, "application/json; charset=utf-8", HTTPStatus.BAD_REQUEST)
                return

            if path == "/api/saves/parse":
                if not self._require_local():
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    body = json.loads((self.rfile.read(length) if length > 0 else b"{}").decode("utf-8"))
                    sp = body.get("path") or ""
                    overwrite = bool(body.get("overwrite", False))
                    rep = _sm().parse_save_file(sp, merge_existing=not overwrite)
                    self._send(
                        json.dumps({"ok": True, "slot": rep["slot"], "title": rep["title"], "platform": rep["platform"], "overallPercent": rep["overallPercent"]}, ensure_ascii=False).encode("utf-8"),
                        "application/json; charset=utf-8",
                    )
                except Exception as exc:
                    err = json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False).encode("utf-8")
                    self._send(err, "application/json; charset=utf-8", HTTPStatus.BAD_REQUEST)
                return

            if path == "/api/saves/upload":
                if not self._require_local():
                    return
                try:
                    qs = parse_qs(urlparse(self.path).query)
                    fname = (qs.get("filename") or ["uploaded_save.asav"])[0]
                    overwrite = (qs.get("overwrite") or ["0"])[0] == "1"
                    length = int(self.headers.get("Content-Length", "0"))
                    raw = self.rfile.read(length) if length > 0 else b""
                    if len(raw) < 1024:
                        raise ValueError("上传的存档文件过小或为空")
                    rep = _sm().import_uploaded_save(fname, raw, merge_existing=not overwrite)
                    self._send(
                        json.dumps({
                            "ok": True,
                            "slot": rep["slot"],
                            "title": rep["title"],
                            "platform": rep["platform"],
                            "overallPercent": rep["overallPercent"],
                            "importedKeys": bool(rep.get("importedKeys")),
                            "mergedProgressCount": int(rep.get("mergedProgressCount") or 0),
                            "extractedSlotCount": int(rep.get("extractedSlotCount") or 0),
                        }, ensure_ascii=False).encode("utf-8"),
                        "application/json; charset=utf-8",
                    )
                except Exception as exc:
                    err = json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False).encode("utf-8")
                    self._send(err, "application/json; charset=utf-8", HTTPStatus.BAD_REQUEST)
                return

            if path == "/api/xbox/fetch-keys":
                try:
                    dst = _sm().fetch_xbox_keys()
                    self._send(json.dumps({"ok": True, "path": str(dst)}, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                except Exception as exc:
                    err = json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False).encode("utf-8")
                    self._send(err, "application/json; charset=utf-8", HTTPStatus.INTERNAL_SERVER_ERROR)
                return

            if path == "/api/extract/xbox":
                try:
                    ok, msg = _sm().JOBS.start_xbox_extract()
                    self._send(json.dumps({"ok": ok, "message": msg}, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                except Exception as exc:
                    err = json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False).encode("utf-8")
                    self._send(err, "application/json; charset=utf-8", HTTPStatus.INTERNAL_SERVER_ERROR)
                return

            if path == "/api/open-folder":
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    body = json.loads((self.rfile.read(length) if length > 0 else b"{}").decode("utf-8")) if length > 0 else {}
                    target = body.get("target") or "saves"
                    folder = (DATA_DIR if target == "data" else (BASE_DIR / "saves"))
                    folder.mkdir(parents=True, exist_ok=True)
                    os.startfile(str(folder))
                    self._send(json.dumps({"ok": True, "path": str(folder)}, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                except Exception as exc:
                    err = json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False).encode("utf-8")
                    self._send(err, "application/json; charset=utf-8", HTTPStatus.INTERNAL_SERVER_ERROR)
                return

            if path == "/api/extract/ps5/launch":
                try:
                    ok, msg = _sm().JOBS.launch_save_garage_for_ps5()
                    self._send(json.dumps({"ok": ok, "message": msg}, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                except Exception as exc:
                    err = json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False).encode("utf-8")
                    self._send(err, "application/json; charset=utf-8", HTTPStatus.INTERNAL_SERVER_ERROR)
                return

            if path == "/api/ps5/signin":
                try:
                    ok, msg = _ps5().PS5_JOBS.start_garlic_signin()
                    self._send(json.dumps({"ok": ok, "message": msg}, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                except Exception as exc:
                    err = json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False).encode("utf-8")
                    self._send(err, "application/json; charset=utf-8", HTTPStatus.INTERNAL_SERVER_ERROR)
                return

            if path == "/api/ps5/signout":
                _ps5().sign_out_garlic()
                self._send(b'{"ok":true}', "application/json; charset=utf-8")
                return

            if path == "/api/ps5/pair":
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    body = json.loads((self.rfile.read(length) if length > 0 else b"{}").decode("utf-8")) if length > 0 else {}
                    ok, msg = _ps5().PS5_JOBS.start_ps5_pair(
                        body.get("ps5Ip") or "",
                        body.get("hostId") or "",
                        body.get("firmware") or "",
                        body.get("name") or "PS5",
                    )
                    self._send(json.dumps({"ok": ok, "message": msg}, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                except Exception as exc:
                    err = json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False).encode("utf-8")
                    self._send(err, "application/json; charset=utf-8", HTTPStatus.INTERNAL_SERVER_ERROR)
                return

            if path == "/api/ps5/unpair":
                _ps5().clear_ps5_pairing()
                self._send(b'{"ok":true}', "application/json; charset=utf-8")
                return

            if path == "/api/ps5/download":
                try:
                    ok, msg = _ps5().PS5_JOBS.start_ps5_download()
                    self._send(json.dumps({"ok": ok, "message": msg}, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                except Exception as exc:
                    err = json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False).encode("utf-8")
                    self._send(err, "application/json; charset=utf-8", HTTPStatus.INTERNAL_SERVER_ERROR)
                return

            if path == "/api/import-save":
                try:
                    if IS_ANDROID:
                        saves = _sm().list_discovered_saves().get("saves") or []
                        if not saves:
                            raise FileNotFoundError("暂未找到本地存档，请先点击上方选择存档文件导入。")
                        rep = _sm().parse_save_file(saves[0]["path"], merge_existing=True)
                        self._send(json.dumps({"ok": True, "slot": rep["slot"], "overallPercent": rep["overallPercent"]}, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                        return
                    sg_py = Path(os.environ.get("SAVE_GARAGE_APP") or (BASE_DIR.parent / "Save Garage")) / "app" / "python" / "python.exe"
                    py_exe = str(sg_py) if sg_py.exists() else sys.executable
                    proc = subprocess.run(
                        [py_exe, str(BASE_DIR / "import_save.py")],
                        capture_output=True,
                        text=True,
                        timeout=60,
                    )
                    if proc.returncode != 0:
                        err = json.dumps({"ok": False, "error": proc.stderr or proc.stdout}, ensure_ascii=False).encode("utf-8")
                        self._send(err, "application/json; charset=utf-8", HTTPStatus.INTERNAL_SERVER_ERROR)
                        return
                    self._send(json.dumps({"ok": True, "log": proc.stdout}, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                except Exception as exc:
                    err = json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False).encode("utf-8")
                    self._send(err, "application/json; charset=utf-8", HTTPStatus.INTERNAL_SERVER_ERROR)
                return

            if path == "/api/sync":
                try:
                    lm_file = DATA_DIR / "landmarks.json"
                    old_map: dict[int, tuple] = {}
                    if lm_file.exists():
                        try:
                            old_lms = json.loads(lm_file.read_text(encoding="utf-8")).get("landmarks") or []
                            for lm in old_lms:
                                old_map[int(lm["id"])] = (
                                    lm.get("name"),
                                    lm.get("x"),
                                    lm.get("y"),
                                    lm.get("description") or lm.get("defaultIntro"),
                                    lm.get("landmarkCatalogId"),
                                )
                        except Exception:
                            old_map = {}

                    if IS_ANDROID:
                        import sync_data
                        mi = sync_data.sync_map_info()
                        sync_data.sync_landmarks(mi)
                    else:
                        proc = subprocess.run(
                            [sys.executable, str(BASE_DIR / "sync_data.py"), "--landmarks-only"],
                            capture_output=True,
                            text=True,
                            timeout=120,
                        )
                        if proc.returncode != 0:
                            raw_err = (proc.stderr or proc.stdout or "").strip()
                            _log_warn("api_sync_subprocess", raw_err)
                            err = json.dumps({"ok": False, "error": _friendly_sync_error(raw_err)}, ensure_ascii=False).encode("utf-8")
                            self._send(err, "application/json; charset=utf-8", HTTPStatus.INTERNAL_SERVER_ERROR)
                            return

                    new_map: dict[int, tuple] = {}
                    if lm_file.exists():
                        new_lms = json.loads(lm_file.read_text(encoding="utf-8")).get("landmarks") or []
                        for lm in new_lms:
                            new_map[int(lm["id"])] = (
                                lm.get("name"),
                                lm.get("x"),
                                lm.get("y"),
                                lm.get("description") or lm.get("defaultIntro"),
                                lm.get("landmarkCatalogId"),
                            )

                    added = sum(1 for k in new_map if k not in old_map)
                    removed = sum(1 for k in old_map if k not in new_map)
                    updated = sum(1 for k, v in new_map.items() if k in old_map and old_map[k] != v)

                    # 顺手刷新 Xbox/PS5 全球成就达成率（跳过已缓存图标，耗时 < 1 秒）
                    trophies_refreshed = False
                    try:
                        if IS_ANDROID:
                            import download_trophies
                            download_trophies.main()
                        else:
                            subprocess.run(
                                [sys.executable, str(BASE_DIR / "download_trophies.py")],
                                capture_output=True,
                                text=True,
                                timeout=30,
                            )
                        tmeta_p = DATA_DIR / "trophies_meta.json"
                        if tmeta_p.exists() and SAVE_REPORT_PATH.exists():
                            tmeta = json.loads(tmeta_p.read_text(encoding="utf-8"))
                            rep = json.loads(SAVE_REPORT_PATH.read_text(encoding="utf-8"))
                            plat = rep.get("platform") or "xbox"
                            gs_list = tmeta.get("xbox" if plat == "xbox" else "ps5") or []
                            t_items = ((rep.get("trophies") or {}).get("items") or [])
                            for idx, it in enumerate(t_items):
                                if idx < len(gs_list) and gs_list[idx].get("earnedRate"):
                                    it["earnedRate"] = gs_list[idx]["earnedRate"]
                            _atomic_write_json(SAVE_REPORT_PATH, rep)
                            trophies_refreshed = True
                    except Exception as exc:
                        _log_warn("trophies_refresh", exc)

                    state.reload()
                    resp_obj = {
                        "ok": True,
                        "total": len(new_map),
                        "added": added,
                        "updated": updated,
                        "removed": removed,
                        "trophiesRefreshed": trophies_refreshed,
                    }
                    self._send(json.dumps(resp_obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                except Exception as exc:
                    _log_warn("api_sync", exc)
                    err = json.dumps({"ok": False, "error": _friendly_sync_error(str(exc))}, ensure_ascii=False).encode("utf-8")
                    self._send(err, "application/json; charset=utf-8", HTTPStatus.INTERNAL_SERVER_ERROR)
                return
            if path == "/api/hq-retry":
                if HQ_STATUS.get("state") != "downloading":
                    threading.Thread(target=_bg_fetch_z6, args=(state,), daemon=True).start()
                self._send(json.dumps({"ok": True, "status": HQ_STATUS}, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                return

            if path == "/api/update/download":
                if not self._require_local():
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    body = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}
                    dl_url = str(body.get("downloadUrl") or "").strip()
                    mirror_url = str(body.get("mirrorUrl") or "").strip()
                    ver = str(body.get("version") or "").strip()
                    asset_name = str(body.get("assetName") or "").strip()
                    if not dl_url and not mirror_url:
                        info = check_github_update()
                        dl_url = str(info.get("downloadUrl") or "")
                        mirror_url = str(info.get("mirrorUrl") or "")
                        ver = str(info.get("latestVersion") or "")
                        asset_name = str(info.get("assetName") or "")
                    if UPDATE_STATUS.get("state") not in ("downloading", "verifying"):
                        threading.Thread(
                            target=_download_update_worker,
                            args=(dl_url, mirror_url, ver, asset_name),
                            daemon=True,
                        ).start()
                    self._send(json.dumps({"ok": True, "status": UPDATE_STATUS}, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                except Exception as exc:
                    err = json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False).encode("utf-8")
                    self._send(err, "application/json; charset=utf-8", HTTPStatus.INTERNAL_SERVER_ERROR)
                return

            if path == "/api/update/apply":
                if not self._require_local():
                    return
                try:
                    fp_str = str(UPDATE_STATUS.get("filePath") or "")
                    fp = Path(fp_str) if fp_str else None
                    if not fp or not fp.exists():
                        raise RuntimeError("未找到已下载的更新包，请先重新下载。")
                    if IS_ANDROID:
                        self._send(
                            json.dumps({"ok": True, "mode": "android_apk", "filePath": str(fp)}, ensure_ascii=False).encode("utf-8"),
                            "application/json; charset=utf-8",
                        )
                        return
                    UPDATE_STATUS.update(state="applying", message="正在解压并启动自动更新程序，客户端即将重启...")
                    _apply_windows_update(fp)
                    self._send(
                        json.dumps({"ok": True, "mode": "windows_restart"}, ensure_ascii=False).encode("utf-8"),
                        "application/json; charset=utf-8",
                    )
                    # 响应发完后优雅退出当前服务进程，配合 PowerShell 脚本完成覆盖并重启
                    threading.Timer(0.6, lambda: os._exit(0)).start()
                except Exception as exc:
                    UPDATE_STATUS.update(state="error", message="自动安装失败", error=str(exc))
                    _log_warn("update_apply", exc)
                    err = json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False).encode("utf-8")
                    self._send(err, "application/json; charset=utf-8", HTTPStatus.INTERNAL_SERVER_ERROR)
                return

            if path == "/api/guides/import":
                if not self._require_local():
                    return
                try:
                    if str(BASE_DIR) not in sys.path:
                        sys.path.insert(0, str(BASE_DIR))
                    import guides_catalog
                    guides_catalog.DATA_DIR = DATA_DIR
                    length = int(self.headers.get("Content-Length", "0"))
                    if length <= 0 or length > 2 * 1024 * 1024:
                        raise ValueError("JSON 文件大小无效（须小于 2 MB）")
                    body = json.loads(self.rfile.read(length).decode("utf-8"))
                    imported = guides_catalog.import_custom_guides(body)
                    payload = guides_catalog.build_guides_payload()
                    self._send(
                        json.dumps({
                            "ok": True,
                            "importedCount": len(imported),
                            "importedIds": [g["id"] for g in imported],
                            "guides": payload["guides"],
                            "customCount": payload["customCount"],
                        }, ensure_ascii=False).encode("utf-8"),
                        "application/json; charset=utf-8",
                    )
                except Exception as exc:
                    _log_warn("api_guides_import", exc)
                    err = json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False).encode("utf-8")
                    self._send(err, "application/json; charset=utf-8", HTTPStatus.BAD_REQUEST)
                return

            if path == "/api/guides/delete":
                if not self._require_local():
                    return
                try:
                    if str(BASE_DIR) not in sys.path:
                        sys.path.insert(0, str(BASE_DIR))
                    import guides_catalog
                    guides_catalog.DATA_DIR = DATA_DIR
                    length = int(self.headers.get("Content-Length", "0"))
                    body = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}
                    gid = str(body.get("id") or "").strip()
                    ok = guides_catalog.delete_custom_guide(gid)
                    if not ok:
                        err = json.dumps({"ok": False, "error": "仅支持删除已导入的自定义攻略"}, ensure_ascii=False).encode("utf-8")
                        self._send(err, "application/json; charset=utf-8", HTTPStatus.BAD_REQUEST)
                        return
                    payload = guides_catalog.build_guides_payload()
                    self._send(
                        json.dumps({"ok": True, "deletedId": gid, "guides": payload["guides"], "customCount": payload["customCount"]}, ensure_ascii=False).encode("utf-8"),
                        "application/json; charset=utf-8",
                    )
                except Exception as exc:
                    _log_warn("api_guides_delete", exc)
                    err = json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False).encode("utf-8")
                    self._send(err, "application/json; charset=utf-8", HTTPStatus.BAD_REQUEST)
                return

            self._send(b"Not Found", "text/plain", HTTPStatus.NOT_FOUND)

    return Handler


def _seed_from_bundled() -> None:
    """首次启动时，将内置的 LOD2 概览矢量图、4800+ 点位与地图配置秒级复制到 DATA_DIR，实现 0 等待离线启动。"""
    if not BUNDLED_DATA_DIR.exists():
        return
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    for fname in ("landmarks.json", "map_info.json"):
        src = BUNDLED_DATA_DIR / fname
        dst = DATA_DIR / fname
        if src.exists() and not dst.exists():
            try:
                dst.write_bytes(src.read_bytes())
            except Exception:
                pass
    b_lmv = BUNDLED_DATA_DIR / "lmv"
    if b_lmv.exists():
        LMV_DIR.mkdir(parents=True, exist_ok=True)
        for meta_name in ("manifest.json", "lod.json"):
            b_meta = b_lmv / meta_name
            if b_meta.exists() and not (LMV_DIR / meta_name).exists():
                try:
                    (LMV_DIR / meta_name).write_bytes(b_meta.read_bytes())
                except Exception:
                    pass
        b_z2 = b_lmv / "z2"
        if b_z2.exists() and not (LMV_DIR / "z2").exists():
            try:
                import shutil
                shutil.copytree(b_z2, LMV_DIR / "z2")
            except Exception:
                pass


def _bg_fetch_z6(state: MapState) -> None:
    """后台静默拉取最高精度 LOD6 (z6) 分块并实时回报进度（优先游民原站，失败走 GitHub 备份），完成后热刷新地图。"""
    if not _HQ_LOCK.acquire(blocking=False):
        return
    try:
        existing = len(list(Z6_DIR.glob("*.bin.gz"))) if Z6_DIR.exists() else 0
        if existing >= 90:
            HQ_STATUS.update(state="ready", done=existing, total=existing, percent=100, message="高精矢量图已就绪", error=None)
            return

        HQ_STATUS.update(state="downloading", done=0, total=129, percent=0, source="gamersky", message="正在连接游民原站下载高精矢量图...", error=None)

        def on_prog(done: int, total: int, nbytes: int) -> None:
            pct = min(99, int(done * 100 / max(1, total)))
            mb = nbytes / (1024 * 1024)
            HQ_STATUS.update(
                state="downloading",
                done=done,
                total=total,
                percent=pct,
                source="gamersky",
                message=f"高精矢量图下载中 {done}/{total} 块 · {mb:.1f} MB ({pct}%)",
                error=None,
            )

        ok = False
        try:
            if str(BASE_DIR) not in sys.path:
                sys.path.insert(0, str(BASE_DIR))
            import download_hq
            download_hq.main(progress_cb=on_prog, skip_icons=True)
            ok = Z6_DIR.exists() and len(list(Z6_DIR.glob("*.bin.gz"))) >= 90
        except Exception:
            ok = False

        if not ok:
            ok = _restore_map_from_github_backup(bg_mode=True)

        final_cnt = len(list(Z6_DIR.glob("*.bin.gz"))) if Z6_DIR.exists() else 0
        if final_cnt > 0:
            HQ_STATUS.update(percent=99, message="正在加载高精矢量图索引...")
            state.reload()
            HQ_STATUS.update(state="ready", done=final_cnt, total=final_cnt, percent=100, message="高精矢量图已就绪", error=None)
        else:
            HQ_STATUS.update(state="error", message="高精矢量图下载失败（离线或网络受限）", error="未能拉取高精矢量分块")
    except Exception as exc:
        HQ_STATUS.update(state="error", message="高精矢量图下载失败", error=str(exc))
    finally:
        _HQ_LOCK.release()


def needs_initial_data() -> bool:
    _seed_from_bundled()
    has_trophies = _resolve_asset("trophies_meta.json") is not None
    return (
        not (DATA_DIR / "landmarks.json").exists()
        or not (DATA_DIR / "map_info.json").exists()
        or not (LMV_DIR / "manifest.json").exists()
        or not (LMV_DIR / "z2").exists()
        or not has_trophies
    )


def ensure_initial_data(state: MapState) -> None:
    """首次启动拉取地图点位与矢量底图（优先游民原站，失败自动从 GitHub 备份包恢复）；内置图片包存在时免下载。"""
    try:
        need_map = (
            not (DATA_DIR / "landmarks.json").exists()
            or not (DATA_DIR / "map_info.json").exists()
            or not (LMV_DIR / "manifest.json").exists()
            or not (LMV_DIR / "z2").exists()
            or not (LMV_DIR / "z6").exists()
        )
        if need_map:
            try:
                if not (DATA_DIR / "landmarks.json").exists() or not (DATA_DIR / "map_info.json").exists():
                    INIT_STATUS.update(ready=False, stage="landmarks", message="[1/2] 正在从游民原站拉取全部 4,800+ 地图点位与区域地名...")
                    if IS_ANDROID:
                        import sync_data
                        mi = sync_data.sync_map_info()
                        sync_data.sync_landmarks(mi)
                    else:
                        subprocess.run([sys.executable, str(BASE_DIR / "sync_data.py"), "--landmarks-only"], check=True)
                if not (LMV_DIR / "manifest.json").exists() or not (LMV_DIR / "z2").exists() or not (LMV_DIR / "z6").exists():
                    INIT_STATUS.update(ready=False, stage="hq", message="[2/2] 正在下载原图矢量底图分块（约 34 MB）...")
                    if IS_ANDROID:
                        import download_hq
                        download_hq.main()
                    else:
                        subprocess.run([sys.executable, str(BASE_DIR / "download_hq.py")], check=True)
            except Exception as orig_err:
                if not _restore_map_from_github_backup():
                    raise orig_err

        if _resolve_asset("trophies_meta.json") is None:
            INIT_STATUS.update(ready=False, stage="trophies", message="正在下载 110 张 Xbox / PS5 官方成就与奖杯图标...")
            if IS_ANDROID:
                import download_trophies
                download_trophies.main()
            else:
                subprocess.run([sys.executable, str(BASE_DIR / "download_trophies.py")], check=True)

        has_bundled_animals = (BUNDLED_DATA_DIR / "animals").exists() and len(list((BUNDLED_DATA_DIR / "animals").glob("*.jpg"))) >= 200
        has_local_animals = ANIMAL_IMG_DIR.exists() and len(list(ANIMAL_IMG_DIR.glob("*.jpg"))) >= 200
        if not has_bundled_animals and not has_local_animals:
            INIT_STATUS.update(ready=False, stage="animals", message="正在缓存 255 张真实 GTA 6 动物图鉴图片（约 2.6 MB）...")
            try:
                if IS_ANDROID:
                    import download_animals
                    download_animals.main()
                else:
                    subprocess.run([sys.executable, str(BASE_DIR / "download_animals.py")], check=False)
            except Exception:
                pass

        INIT_STATUS.update(ready=False, stage="mesh", message="正在打包 WebGL2 矢量缓存，即将进入地图...")
        state.reload()
        INIT_STATUS.update(ready=True, stage="ready", message="初始化完成！", error=None)
    except Exception as exc:
        INIT_STATUS.update(ready=False, stage="error", message="首次初始化失败（请检查网络连接后重启）", error=str(exc))


def start_server(host: str = "0.0.0.0", port: int = 8765, open_browser: bool = True) -> ThreadingHTTPServer:
    global SERVER_PORT
    SERVER_PORT = port
    state = MapState.__new__(MapState)
    state.lock = threading.Lock()
    state.api_payload_gz = b""
    state.api_payload_etag = ""
    state.mesh_path = None
    state.tile_size = 512.0
    state.z6_cache = OrderedDict()
    state.z6_cache_bytes = 0
    state.cat_icon_urls = {}

    # 必须先绑定端口，再在后台线程加载/初始化地图缓存，避免手机端构建 mesh 阻塞端口导致一直卡开屏页
    INIT_STATUS.update(ready=False, stage="starting", message="正在加载本地地图缓存，即将进入地图...", error=None)
    server = ThreadingHTTPServer((host, port), make_handler(state))

    def _boot_state() -> None:
        try:
            _cleanup_old_updates()
            if needs_initial_data():
                INIT_STATUS.update(ready=False, stage="starting", message="首次启动，准备拉取地图数据...", error=None)
                ensure_initial_data(state)
            else:
                INIT_STATUS.update(ready=False, stage="mesh", message="正在构建 WebGL2 矢量缓存，请稍候...", error=None)
                state.reload()
                INIT_STATUS.update(ready=True, stage="ready", message="就绪", error=None)
                if not Z6_DIR.exists() or len(list(Z6_DIR.glob("*.bin.gz"))) < 90:
                    threading.Thread(target=_bg_fetch_z6, args=(state,), daemon=True).start()
                else:
                    cnt = len(list(Z6_DIR.glob("*.bin.gz")))
                    HQ_STATUS.update(state="ready", done=cnt, total=cnt, percent=100, message="高精矢量图已就绪", error=None)
        except Exception as exc:
            INIT_STATUS.update(ready=False, stage="error", message="启动加载失败", error=str(exc))

    threading.Thread(target=_boot_state, daemon=True).start()

    if not IS_ANDROID:
        _start_udp_discovery_responder(port)
    local_url = f"http://127.0.0.1:{port}"
    lan_url = f"http://{get_lan_ip()}:{port}"
    print(f"GTA 6 本地原版互动地图已启动:")
    print(f"  本机访问: {local_url}")
    if host == "0.0.0.0":
        print(f"  手机局域网副屏访问: {lan_url}")
    if open_browser and not IS_ANDROID:
        threading.Timer(0.5, lambda: webbrowser.open(local_url)).start()
    return server


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="GTA 6 本地原版矢量互动地图")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    server = start_server(host=args.host, port=args.port, open_browser=not args.no_browser)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n服务已停止。")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
