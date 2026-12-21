"""
游民星空《GTA 6》本地离线互动地图应用
- WebGL2 原版双通道矢量渲染 (Pass 1 几何+深度 + Pass 2 调色板+描边轮廓)
- 缩放时自动按需加载最高精度 z=6 原图矢量块 (300 万三角面)
- 原版游民布局：可收起左侧分类网格 + 底部悬浮搜索条 + 右下黄色缩放键 + 原版标点详情弹窗
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
import struct
import subprocess
import sys
import threading
import time
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
LMV_DIR = DATA_DIR / "lmv"
Z6_DIR = LMV_DIR / "z6"
ICON_DIR = DATA_DIR / "icons"
TROPHY_ICON_DIR = DATA_DIR / "trophies"
STATIC_DIR = BASE_DIR / "static"
def _resolve_sg_root() -> Path:
    bundled = BASE_DIR / "vendor" / "save-garage"
    if bundled.exists():
        return bundled
    return Path(os.environ.get("SAVE_GARAGE_ROOT") or (BASE_DIR.parent / "save-garage"))


SG_ART_DIR = _resolve_sg_root() / "ui" / "art"
PROGRESS_PATH = DATA_DIR / "progress.json"
SAVE_REPORT_PATH = DATA_DIR / "save_report.json"

_SAVE_MANAGER = None


def _sm():
    global _SAVE_MANAGER
    if _SAVE_MANAGER is None:
        if str(BASE_DIR) not in sys.path:
            sys.path.insert(0, str(BASE_DIR))
        import save_manager
        _SAVE_MANAGER = save_manager
    return _SAVE_MANAGER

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
        self.api_payload_bytes: bytes = b"{}"
        self.mesh_bytes: bytes = b""
        self.tile_size: float = 512.0
        self.z6_cache: dict[str, bytes] = {}
        self.reload()

    def reload(self) -> None:
        with self.lock:
            map_info = json.loads((DATA_DIR / "map_info.json").read_text(encoding="utf-8"))
            lm_blob = json.loads((DATA_DIR / "landmarks.json").read_text(encoding="utf-8"))
            manifest = json.loads((LMV_DIR / "manifest.json").read_text(encoding="utf-8"))
            lod = json.loads((LMV_DIR / "lod.json").read_text(encoding="utf-8"))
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
                    "cat": lm.get("landmarkCatalogName") or "",
                    "grp": lm.get("landmarkCatalogGroupName") or "",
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
            self.api_payload_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.mesh_bytes = build_webgl_mesh(lod_level=2).read_bytes()

    def get_z6_block(self, key: str) -> bytes | None:
        cached = self.z6_cache.get(key)
        if cached is not None:
            return cached
        path = Z6_DIR / f"{key}.bin.gz"
        if not path.exists():
            return None
        vbytes, vcnt, _ = parse_lmv_block_to_verts(path, self.tile_size)
        data = struct.pack("<I", vcnt) + vbytes
        self.z6_cache[key] = data
        return data


def make_handler(state: MapState):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args) -> None:
            pass

        def _send(self, content: bytes, content_type: str, status: int = HTTPStatus.OK, cache: str = "no-cache") -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", cache)
            self.end_headers()
            self.wfile.write(content)

        def do_GET(self) -> None:
            path = urlparse(self.path).path
            if path in ("/", "/index.html"):
                html_path = STATIC_DIR / "index.html"
                self._send(html_path.read_bytes(), "text/html; charset=utf-8")
                return

            if path == "/api/data":
                self._send(state.api_payload_bytes, "application/json; charset=utf-8")
                return

            if path == "/api/mesh":
                self._send(state.mesh_bytes, "application/octet-stream", cache="public, max-age=3600")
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
                    fp = ICON_DIR / fname
                    if fp.exists():
                        self._send(fp.read_bytes(), "image/png", cache="public, max-age=86400")
                        return
                self._send(b"", "image/png", HTTPStatus.NOT_FOUND)
                return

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
                if PROGRESS_PATH.exists():
                    self._send(PROGRESS_PATH.read_bytes(), "application/json; charset=utf-8")
                else:
                    self._send(b'{"collectedIds":[],"count":0,"updatedAt":""}', "application/json; charset=utf-8")
                return

            if path == "/api/save-report":
                if SAVE_REPORT_PATH.exists():
                    self._send(SAVE_REPORT_PATH.read_bytes(), "application/json; charset=utf-8")
                else:
                    self._send(b"{}", "application/json; charset=utf-8")
                return

            if path == "/api/saves":
                try:
                    res = _sm().list_discovered_saves()
                    self._send(json.dumps(res, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                except Exception as exc:
                    err = json.dumps({"error": str(exc), "saves": []}, ensure_ascii=False).encode("utf-8")
                    self._send(err, "application/json; charset=utf-8", HTTPStatus.INTERNAL_SERVER_ERROR)
                return

            if path == "/api/extract/status":
                try:
                    st = _sm().JOBS.status()
                    self._send(json.dumps(st, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                except Exception as exc:
                    err = json.dumps({"running": False, "error": str(exc)}, ensure_ascii=False).encode("utf-8")
                    self._send(err, "application/json; charset=utf-8", HTTPStatus.INTERNAL_SERVER_ERROR)
                return

            if path == "/api/health":
                self._send(b'{"ok":true}', "application/json; charset=utf-8")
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
                    ids = sorted({int(x) for x in (body.get("collectedIds") or [])})
                    payload = {
                        "count": len(ids),
                        "updatedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
                        "collectedIds": ids,
                    }
                    DATA_DIR.mkdir(parents=True, exist_ok=True)
                    tmp = PROGRESS_PATH.with_suffix(".json.tmp")
                    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
                    tmp.replace(PROGRESS_PATH)
                    self._send(json.dumps({"ok": True, "count": len(ids)}).encode("utf-8"), "application/json; charset=utf-8")
                except Exception as exc:
                    err = json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False).encode("utf-8")
                    self._send(err, "application/json; charset=utf-8", HTTPStatus.BAD_REQUEST)
                return

            if path == "/api/saves/parse":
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
                        json.dumps({"ok": True, "slot": rep["slot"], "title": rep["title"], "platform": rep["platform"], "overallPercent": rep["overallPercent"]}, ensure_ascii=False).encode("utf-8"),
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

            if path == "/api/import-save":
                try:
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

                    proc = subprocess.run(
                        [sys.executable, str(BASE_DIR / "sync_data.py"), "--landmarks-only"],
                        capture_output=True,
                        text=True,
                        timeout=120,
                    )
                    if proc.returncode != 0:
                        err = json.dumps({"ok": False, "error": proc.stderr or proc.stdout}, ensure_ascii=False).encode("utf-8")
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

                    state.reload()
                    resp_obj = {
                        "ok": True,
                        "total": len(new_map),
                        "added": added,
                        "updated": updated,
                        "removed": removed,
                    }
                    self._send(json.dumps(resp_obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                except Exception as exc:
                    err = json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False).encode("utf-8")
                    self._send(err, "application/json; charset=utf-8", HTTPStatus.INTERNAL_SERVER_ERROR)
                return
            self._send(b"Not Found", "text/plain", HTTPStatus.NOT_FOUND)

    return Handler


def ensure_initial_data() -> None:
    """首次在全新电脑上启动时，自动拉取地图点位、矢量分块与成就图标（仅需联网一次）。"""
    need_landmarks = not (DATA_DIR / "landmarks.json").exists() or not (DATA_DIR / "map_info.json").exists()
    need_hq = not (LMV_DIR / "manifest.json").exists() or not (LMV_DIR / "z2").exists() or not (LMV_DIR / "z6").exists()
    need_trophies = not (DATA_DIR / "trophies_meta.json").exists()

    if need_landmarks:
        print("[首次初始化 1/3] 正在拉取地图点位与区域地名...")
        subprocess.run([sys.executable, str(BASE_DIR / "sync_data.py"), "--landmarks-only"], check=True)
    if need_hq:
        print("[首次初始化 2/3] 正在下载原图矢量分块与分类图标（约 35 MB）...")
        subprocess.run([sys.executable, str(BASE_DIR / "download_hq.py")], check=True)
    if need_trophies:
        print("[首次初始化 3/3] 正在下载 Xbox / PS5 官方成就与奖杯图标...")
        subprocess.run([sys.executable, str(BASE_DIR / "download_trophies.py")], check=True)


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="GTA 6 本地原版矢量互动地图")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    ensure_initial_data()
    state = MapState()
    server = ThreadingHTTPServer((args.host, args.port), make_handler(state))
    url = f"http://{args.host}:{args.port}"
    print(f"GTA 6 本地原版互动地图已启动: {url} (含 {len(state.z6_cache)} 缓存块)")
    if not args.no_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n服务已停止。")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
