"""
GTA 6 本地地图统一存档管理器（整合 save-garage 引擎）
- 自动扫描本机全部 Xbox 与 PS5 存档（gta6/saves + SaveGarage 下载目录）
- 支持 Xbox 加密 ASAV 与 PS5 明文 JSAV/memory.dat 任意槽位一键解析
- 支持网页拖拽上传任意 Xbox / PS5 存档文件
- 支持直接调用 save-garage 引擎进行 Xbox 云端提取 & PS5 局域网配对与提取
"""

from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("GTA6_DATA_DIR") or (BASE_DIR / "data"))
SAVES_DIR = Path(os.environ.get("GTA6_SAVES_DIR") or (BASE_DIR / "saves"))
_BUNDLED_SG = BASE_DIR / "vendor" / "save-garage"
SG_ROOT = _BUNDLED_SG if _BUNDLED_SG.exists() else Path(os.environ.get("SAVE_GARAGE_ROOT") or (BASE_DIR.parent / "save-garage"))
SG_ENGINE = SG_ROOT / "engine"
SG_VENDOR = SG_ROOT / "vendor"
SG_APP_DATA = Path(os.environ.get("LOCALAPPDATA", "")) / "SaveGarage"
SG_APP_DIR = Path(os.environ.get("SAVE_GARAGE_APP") or (BASE_DIR.parent / "Save Garage"))
_BUNDLED_PY = BASE_DIR / "runtime" / "python" / "python.exe"
SG_PYTHON = _BUNDLED_PY if _BUNDLED_PY.exists() else (SG_APP_DIR / "app" / "python" / "python.exe")

for p in (str(BASE_DIR), str(SG_ENGINE), str(SG_VENDOR)):
    if p not in sys.path:
        sys.path.insert(0, p)

import xboxsave
import import_save


def get_python_exe() -> str:
    return str(SG_PYTHON) if SG_PYTHON.exists() else sys.executable


def _build_key_candidate_urls(url: str) -> list[str]:
    """为 raw.githubusercontent.com 自动生成多个国内可直连的 CDN 镜像备选。"""
    urls: list[str] = []
    prefix = "https://raw.githubusercontent.com/"
    if url.startswith(prefix):
        parts = url[len(prefix):].split("/")
        if len(parts) >= 4:
            owner, repo, ref = parts[0], parts[1], parts[2]
            rel_path = "/".join(parts[3:])
            urls.append(f"https://cdn.jsdelivr.net/gh/{owner}/{repo}@{ref}/{rel_path}")
            urls.append(f"https://fastly.jsdelivr.net/gh/{owner}/{repo}@{ref}/{rel_path}")
    urls.append(url)
    urls.append(f"https://gh-proxy.com/{url}")
    return urls


def fetch_xbox_keys(dest: Path | None = None) -> Path:
    """按需从社区公开源（含 CDN 镜像兜底）拉取 Xbox 解密密钥，校验格式后保存到本地 saves/keys.json。"""
    url = getattr(xboxsave, "KEYS_SOURCE_URL", "")
    if not url:
        raise RuntimeError("save-garage 未定义 KEYS_SOURCE_URL")
    max_len = int(getattr(xboxsave, "MAX_KEY_FILE", 262144))
    last_err: Exception | None = None
    raw: bytes | None = None
    for cand in _build_key_candidate_urls(url):
        try:
            req = urllib.request.Request(cand, headers={"User-Agent": "GTA6-LocalMap/1.0", "Accept": "text/plain"})
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = resp.read(max_len + 1)
                if len(data) > max_len:
                    raise RuntimeError("下载的密钥文件超过大小限制")
                xboxsave.parse_keys(data)
                raw = data
                break
        except Exception as exc:
            last_err = exc
            continue
    if raw is None:
        raise RuntimeError(f"所有密钥源均连接失败，最后错误：{last_err}")
    keys = xboxsave.parse_keys(raw)
    out = dest or (SAVES_DIR / "keys.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    kj = xboxsave.keys_json(keys)
    out.write_bytes(kj.encode("utf-8") if isinstance(kj, str) else kj)
    return out


def find_xbox_keys(auto_fetch: bool = False) -> Path:
    c = SAVES_DIR / "keys.json"
    if c.exists() and c.stat().st_size > 10:
        return c
    if auto_fetch:
        return fetch_xbox_keys(SAVES_DIR / "keys.json")
    raise FileNotFoundError("未找到本地 Xbox 解密密钥 saves/keys.json，请点击「🔑 获取密钥」联网拉取一次")


def _probe_save_file(path: Path, source_label: str) -> dict[str, Any] | None:
    try:
        size = path.stat().st_size
        if size < 4096:
            return None
        raw = path.read_bytes()
        # 1. Xbox ASAV / Slayer
        det = xboxsave.detect(raw)
        if det and det.get("story") and det.get("supported"):
            return {
                "path": str(path),
                "platform": str(det.get("platform") or "xbox").lower(),
                "slot": det.get("slot") or path.parent.name,
                "title": det.get("title") or path.name,
                "storyPercent": round(float(det.get("percent") or 0.0), 2),
                "time": int(det.get("time") or path.stat().st_mtime),
                "autosave": bool(det.get("autosave")),
                "source": source_label,
                "size": size,
            }
        # 2. PS5 明文 JSAV / memory.dat
        if import_save._is_jsav(raw):
            slot_name = path.parent.name if path.name.lower() in ("memory.dat", "save.jsav") else path.stem
            return {
                "path": str(path),
                "platform": "ps5",
                "slot": slot_name,
                "title": f"PS5 存档 ({slot_name})",
                "storyPercent": None,
                "time": int(path.stat().st_mtime),
                "autosave": "0015" in slot_name or "auto" in slot_name.lower(),
                "source": source_label,
                "size": size,
            }
    except Exception:
        return None
    return None


def list_discovered_saves() -> dict[str, Any]:
    """仅扫描当前程序自身的 saves 目录中的全部 Xbox / PS5 故事模式存档槽位。"""
    roots: list[tuple[Path, str]] = [
        (SAVES_DIR, "本地 saves"),
    ]
    found: list[dict[str, Any]] = []
    seen_paths: set[str] = set()

    for root, label in roots:
        if not root.exists():
            continue
        for p in root.rglob("*"):
            if not p.is_file():
                continue
            name_low = p.name.lower()
            if name_low not in ("0000-save game data", "memory.dat", "save.jsav") and not name_low.endswith((".asav", ".jsav", ".slayer")):
                continue
            sp = str(p.resolve())
            if sp in seen_paths:
                continue
            seen_paths.add(sp)
            info = _probe_save_file(p, label)
            if info:
                found.append(info)

    found.sort(key=lambda x: (x.get("time") or 0), reverse=True)
    has_keys = (SAVES_DIR / "keys.json").exists() and (SAVES_DIR / "keys.json").stat().st_size > 10
    ps5_paired = (SG_APP_DATA / "pair.json").exists() or (SG_APP_DATA / "pairing.json").exists()
    return {
        "saves": found,
        "hasXboxKeys": has_keys,
        "ps5Paired": ps5_paired,
        "sgAppData": str(SG_APP_DATA),
    }


def delete_saved_slot(save_path: str | Path) -> dict[str, Any]:
    """安全删除 saves 目录内的单个存档文件（若为当前激活存档则同步清空 save_report.json）。"""
    p = Path(save_path).resolve()
    root = SAVES_DIR.resolve()
    try:
        p.relative_to(root)
    except ValueError:
        raise PermissionError("仅允许清理程序 saves 目录内的本地存档")
    if not p.exists():
        return {"deleted": False, "reason": "文件已不存在"}
    if p.name.lower() == "keys.json":
        raise PermissionError("不在此处删除密钥文件 keys.json")

    parent = p.parent
    if p.is_file():
        p.unlink()
    elif p.is_dir():
        shutil.rmtree(p)

    # 若父目录在 saves 内且已空，向上清理空目录
    cur = parent
    while cur != root and cur.exists():
        try:
            if not any(cur.iterdir()):
                cur.rmdir()
                cur = cur.parent
            else:
                break
        except Exception:
            break

    rep_path = DATA_DIR / "save_report.json"
    if rep_path.exists():
        try:
            rep = json.loads(rep_path.read_text(encoding="utf-8"))
            if rep.get("savePath") and Path(rep["savePath"]).resolve() == p:
                rep_path.unlink(missing_ok=True)
        except Exception:
            pass
    return {"deleted": True}


def clear_all_saves() -> dict[str, Any]:
    """清空 saves 目录内全部拉取/导入的存档与 zip 包（保留 keys.json），并清除当前存档报告。"""
    removed = 0
    if SAVES_DIR.exists():
        for child in list(SAVES_DIR.iterdir()):
            if child.name.lower() == "keys.json":
                continue
            try:
                if child.is_dir():
                    shutil.rmtree(child)
                else:
                    child.unlink()
                removed += 1
            except Exception:
                continue
    (DATA_DIR / "save_report.json").unlink(missing_ok=True)
    return {"removed": removed}


def parse_save_file(save_path: str | Path, merge_existing: bool = True) -> dict[str, Any]:
    p = Path(save_path)
    if not p.exists():
        raise FileNotFoundError(f"存档文件不存在: {p}")
    keys_path = find_xbox_keys() if not (p.read_bytes()[:4] == b"JSAV") else (SAVES_DIR / "keys.json")
    return import_save.parse_and_sync(p, keys_path, merge_existing=merge_existing)


def _merge_progress_json(incoming_raw: bytes) -> int:
    """将压缩包中的 progress.json 与本机进度做并集合并（含个人自定义便签插旗 LWW 合并），返回合并后总勾选数。"""
    try:
        inc = json.loads(incoming_raw.decode("utf-8"))
        inc_ids = {int(x) for x in (inc.get("collectedIds") or [])}
        inc_pins = inc.get("customPins") if isinstance(inc.get("customPins"), list) else []
    except Exception:
        return 0
    if not inc_ids and not inc_pins:
        return 0
    prog_path = DATA_DIR / "progress.json"
    cur_ids: set[int] = set()
    cur_ops: dict = {}
    cur_pins: list[dict] = []
    if prog_path.exists():
        try:
            cur = json.loads(prog_path.read_text(encoding="utf-8"))
            cur_ids = {int(x) for x in (cur.get("collectedIds") or [])}
            if isinstance(cur.get("ops"), dict):
                cur_ops = dict(cur["ops"])
            if isinstance(cur.get("customPins"), list):
                cur_pins = list(cur["customPins"])
        except Exception:
            cur_ids = set()
    merged = sorted(cur_ids | inc_ids)
    now_ms = int(time.time() * 1000)
    for i in inc_ids:
        if str(i) not in cur_ops:
            cur_ops[str(i)] = [1, now_ms]
    pin_map: dict[str, dict] = {}
    for p in cur_pins:
        if isinstance(p, dict) and p.get("id"):
            pin_map[str(p["id"])] = dict(p)
    for p in inc_pins:
        if not isinstance(p, dict) or not p.get("id"):
            continue
        pid = str(p["id"])
        ex = pin_map.get(pid)
        if ex is None or int(p.get("updatedAt") or 0) > int(ex.get("updatedAt") or 0):
            pin_map[pid] = dict(p)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "count": len(merged),
        "updatedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
        "rev": now_ms,
        "collectedIds": merged,
        "ops": cur_ops,
        "customPins": list(pin_map.values()),
    }
    tmp = prog_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(prog_path)
    return len(merged)


def export_save_zip(
    save_path: str | Path | None = None,
    include_bundle: bool = True,
    out_path: Path | None = None,
) -> tuple[str, bytes]:
    """将指定存档（或当前/最新存档）打包为便于跨设备转移的 .zip，默认附带 keys.json 与 progress.json。"""
    target: Path | None = Path(save_path) if save_path else None
    if target is None:
        rep_path = DATA_DIR / "save_report.json"
        if rep_path.exists():
            try:
                sp = json.loads(rep_path.read_text(encoding="utf-8")).get("savePath")
                if sp and Path(sp).exists():
                    target = Path(sp)
            except Exception:
                pass
    if target is None:
        saves = list_discovered_saves().get("saves") or []
        if saves:
            target = Path(saves[0]["path"])

    if target is None or not target.exists():
        raise FileNotFoundError("未找到可导出的本地存档，请先提取或导入存档")

    stamp = time.strftime("%Y%m%d_%H%M%S")
    if target.is_dir():
        zip_name = f"GTA6_Save_{target.name}.zip"
    else:
        slot_label = target.parent.name if target.name.lower() in ("0000-save game data", "memory.dat", "save.jsav") else target.stem
        safe_slot = "".join(c if c.isalnum() or c in "._-" else "_" for c in slot_label)
        zip_name = f"GTA6_Save_{safe_slot}_{stamp}.zip"

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        if target.is_dir():
            for fp in sorted(target.rglob("*")):
                if fp.is_file():
                    rel = fp.relative_to(target.parent).as_posix()
                    zf.write(fp, f"saves/{rel}")
        else:
            if target.name.lower() in ("0000-save game data", "memory.dat", "save.jsav"):
                arc = f"saves/{target.parent.name}/{target.name}"
            else:
                arc = f"saves/{target.name}"
            zf.write(target, arc)

        if include_bundle:
            kc = SAVES_DIR / "keys.json"
            if kc.exists() and kc.stat().st_size > 10:
                zf.write(kc, "keys.json")
            prog_path = DATA_DIR / "progress.json"
            if prog_path.exists() and prog_path.stat().st_size > 2:
                zf.write(prog_path, "progress.json")

    data = buf.getvalue()
    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(data)
    return zip_name, data


def _import_zip_bundle(filename: str, raw_bytes: bytes, merge_existing: bool = True) -> dict[str, Any]:
    """安全解压用户上传的 .zip 存档包/迁移包：自动导入 keys.json、合并 progress.json 并解析最新存档槽位。"""
    upload_dir = SAVES_DIR / "uploads"
    stem = "".join(c if c.isalnum() or c in "._-" else "_" for c in Path(filename or "save_bundle.zip").stem) or "save_bundle"
    extract_dir = upload_dir / f"{time.strftime('%Y%m%d_%H%M%S')}_{stem}"
    extract_dir.mkdir(parents=True, exist_ok=True)

    max_total = 128 * 1024 * 1024
    total_written = 0
    imported_keys = False
    merged_progress_count = 0

    with zipfile.ZipFile(io.BytesIO(raw_bytes), "r") as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            rel = Path(info.filename)
            if rel.is_absolute() or ".." in rel.parts:
                continue
            data = zf.read(info)
            total_written += len(data)
            if total_written > max_total:
                raise ValueError("压缩包解压体积超过 128 MB 限制")

            low_name = rel.name.lower()
            if low_name == "keys.json":
                try:
                    keys = xboxsave.parse_keys(data)
                    SAVES_DIR.mkdir(parents=True, exist_ok=True)
                    kj = xboxsave.keys_json(keys)
                    (SAVES_DIR / "keys.json").write_bytes(kj.encode("utf-8") if isinstance(kj, str) else kj)
                    imported_keys = True
                except Exception:
                    pass
                continue

            if low_name == "progress.json":
                merged_progress_count = _merge_progress_json(data)
                continue

            dst = (extract_dir / rel).resolve()
            try:
                dst.relative_to(extract_dir.resolve())
            except ValueError:
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(data)

    # 扫描解压出来的全部故事模式存档，优先解析最新槽位
    candidates: list[dict[str, Any]] = []
    for fp in extract_dir.rglob("*"):
        if not fp.is_file():
            continue
        probe = _probe_save_file(fp, f"导入压缩包 ({filename})")
        if probe:
            candidates.append(probe)

    if not candidates:
        if imported_keys or merged_progress_count > 0:
            raise ValueError("压缩包中未发现 GTA 6 故事模式存档（但其中的密钥/进度已导入）")
        raise ValueError("压缩包中未识别到有效的 Xbox 或 PS5 GTA 6 故事模式存档")

    candidates.sort(key=lambda x: (x.get("time") or 0), reverse=True)
    rep = parse_save_file(candidates[0]["path"], merge_existing=merge_existing)
    rep["importedKeys"] = imported_keys
    rep["mergedProgressCount"] = merged_progress_count
    rep["extractedSlotCount"] = len(candidates)
    return rep


def import_uploaded_save(filename: str, raw_bytes: bytes, merge_existing: bool = True) -> dict[str, Any]:
    if (filename or "").lower().endswith(".zip") or raw_bytes[:4] == b"PK\x03\x04":
        return _import_zip_bundle(filename, raw_bytes, merge_existing=merge_existing)
    upload_dir = SAVES_DIR / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    safe = "".join(c if c.isalnum() or c in "._-" else "_" for c in (filename or "uploaded_save.asav"))
    dst = upload_dir / f"{time.strftime('%Y%m%d_%H%M%S')}_{safe}"
    dst.write_bytes(raw_bytes)
    return parse_save_file(dst, merge_existing=merge_existing)


# ============ 后台提取任务管理 (Xbox 云端 & PS5 局域网) ============
class _SgFail(RuntimeError):
    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else str(code))
        self.code = code
        self.detail = detail


class _MiniSgApp:
    """供 save-garage xbox_cloud.Controller 使用的完整宿主适配器。"""
    def __init__(self, on_stage, on_log) -> None:
        self.DATA = SG_APP_DATA
        self.STATE: dict[str, Any] = {}
        self.LOCK = threading.RLock()
        self.CACHE: dict[str, Any] = {}
        self.LOCAL_PREVIOUS: dict[str, Any] = {}
        self.SESSION_FIELDS: tuple[str, ...] = ()
        self.NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        self.Fail = _SgFail
        self.xboxsave = xboxsave
        self._on_stage = on_stage
        self._on_log = on_log

    def stage(self, name: str) -> None:
        self._on_stage(name)

    def log(self, msg: str, *args) -> None:
        text = (msg % args) if args else str(msg)
        self._on_log(text)

    def xbox_keys(self):
        return xboxsave.parse_keys(find_xbox_keys().read_bytes())

    def xbox_fetch_keys(self) -> None:
        pass


class ExtractJobManager:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.state: dict[str, Any] = {
            "running": False,
            "platform": None,
            "action": None,
            "stage": "idle",
            "message": "就绪",
            "logs": [],
            "error": None,
            "result": None,
            "updatedAt": "",
        }

    def _update(self, **kwargs) -> None:
        with self.lock:
            self.state.update(kwargs)
            self.state["updatedAt"] = time.strftime("%H:%M:%S")

    def _log(self, msg: str) -> None:
        with self.lock:
            self.state["logs"] = (self.state["logs"] + [f"[{time.strftime('%H:%M:%S')}] {msg}"])[-40:]
            self.state["message"] = msg
            self.state["updatedAt"] = time.strftime("%H:%M:%S")

    def status(self) -> dict[str, Any]:
        with self.lock:
            return dict(self.state)

    def start_xbox_extract(self) -> tuple[bool, str]:
        with self.lock:
            if self.state["running"]:
                return False, "已有提取任务正在运行，请稍候"
            self.state.update({
                "running": True,
                "platform": "xbox",
                "action": "download",
                "stage": "starting",
                "message": "正在连接 Xbox 云存档服务...",
                "logs": [],
                "error": None,
                "result": None,
            })

        def _worker() -> None:
            try:
                from xbox_cloud.controller import Controller, GTA6_TITLE_ID

                stage_cn = {
                    "xbox_signing_in": "正在通过 Windows Xbox 应用认证登录（如弹出窗口请确认）...",
                    "xbox_account_ready": "账号已就绪，正在连接 GTA 6 云存储...",
                    "xbox_connecting": "正在建立 GTA 6 云存档连接...",
                    "xbox_connected": "云存档已连接！",
                    "xbox_downloading": "正在从 Xbox 云端下载 GTA 6 最新存档...",
                    "xbox_downloaded": "Xbox 云存档下载完成，正在复制到本地并解析...",
                }
                mini_app = _MiniSgApp(
                    lambda st: self._log(stage_cn.get(st, f"阶段: {st}")),
                    lambda msg: self._log(msg),
                )
                ctrl = Controller(mini_app)
                try:
                    self._log("正在检查 Xbox 登录状态并发现 GTA 6 云存档...")
                    ctrl.sign_in()
                    self._log("登录成功，正在确认连接 GTA 6 云存档...")
                    ctrl.confirm(GTA6_TITLE_ID)
                    self._log("连接成功，开始下载云端存档...")
                    ctrl.download()
                    batch_dir = Path(ctrl.batch)
                    # 复制一份到 d:\pytools\gta6\saves\
                    SAVES_DIR.mkdir(parents=True, exist_ok=True)
                    local_copy = SAVES_DIR / batch_dir.name
                    if not local_copy.exists():
                        shutil.copytree(batch_dir, local_copy)
                    self._log(f"已备份至本地 saves/{batch_dir.name}，正在解析最新故事槽位...")
                    newest = import_save.find_newest_story_slot(local_copy)
                    rep = parse_save_file(newest, merge_existing=True)
                    zip_out = SAVES_DIR / f"GTA6_Xbox_{batch_dir.name}.zip"
                    try:
                        export_save_zip(local_copy, include_bundle=True, out_path=zip_out)
                        self._log(f"已自动生成便携压缩包 saves/{zip_out.name}（附带密钥与进度，可直接发手机导入）")
                    except Exception as zerr:
                        self._log(f"自动打包 zip 失败（不影响本地解析）: {zerr}")
                    self._log(f"解析完成：{rep['slot']}「{rep['title']}」({rep['overallPercent']}%)")
                    self._update(
                        running=False,
                        stage="done",
                        result={
                            "slot": rep["slot"],
                            "title": rep["title"],
                            "overallPercent": rep["overallPercent"],
                            "zipName": zip_out.name if zip_out.exists() else "",
                        },
                    )
                finally:
                    ctrl.close()
            except Exception as exc:
                self._log(f"Xbox 提取失败: {exc}")
                self._update(running=False, stage="error", error=str(exc))

        threading.Thread(target=_worker, daemon=True).start()
        return True, "已启动 Xbox 云存档提取任务"

    def launch_save_garage_for_ps5(self) -> tuple[bool, str]:
        sg_exe = SG_APP_DIR / "Save Garage.exe"
        if not sg_exe.exists():
            return False, f"未找到 Save Garage 主程序: {sg_exe}"
        try:
            subprocess.Popen([str(sg_exe)], cwd=str(sg_exe.parent))
            return True, "已启动 Save Garage，请在其中完成 PS5 配对提取并解密，完成后回到此处点「刷新列表」即可自动扫描并解析。"
        except Exception as exc:
            return False, f"启动 Save Garage 失败: {exc}"


JOBS = ExtractJobManager()
