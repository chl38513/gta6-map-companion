"""
内置 PS5 存档提取与 GarlicSaves 云端解密管理器（复用 save-garage 的 garlic.py 与 vendor/poc）
无需安装 Save Garage 桌面端，支持：
  1. GarlicSaves 账号设备码登录（凭证保存在 saves/ps5_state/garlic_auth.json）
  2. 局域网自动发现 PS5 主机 + 数据迁移配对（凭证保存在 saves/ps5_state/approval_prefix.bin）
  3. 一键拉取 PS5 GTA 6 存档 -> 提交 GarlicSaves 云端解密 -> 同步本地地图/奖杯并自动打包 .zip
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("GTA6_DATA_DIR") or (BASE_DIR / "data"))
SAVES_DIR = Path(os.environ.get("GTA6_SAVES_DIR") or (BASE_DIR / "saves"))
_BUNDLED_SG = BASE_DIR / "vendor" / "save-garage"
SG_ROOT = _BUNDLED_SG if _BUNDLED_SG.exists() else Path(os.environ.get("SAVE_GARAGE_ROOT") or (BASE_DIR.parent / "save-garage"))
SG_ENGINE = SG_ROOT / "engine"
SG_VENDOR = SG_ROOT / "vendor"
_BUNDLED_PY = BASE_DIR / "runtime" / "python" / "python.exe"
SG_APP_DIR = Path(os.environ.get("SAVE_GARAGE_APP") or (BASE_DIR.parent / "Save Garage"))
SG_PYTHON = _BUNDLED_PY if _BUNDLED_PY.exists() else (SG_APP_DIR / "app" / "python" / "python.exe")

for _p in (str(BASE_DIR), str(SG_ENGINE), str(SG_VENDOR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def _state_dir() -> Path:
    d = SAVES_DIR / "ps5_state"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _auth_path() -> Path:
    return _state_dir() / "garlic_auth.json"


def _console_path() -> Path:
    return _state_dir() / "console.json"


def _prefix_path() -> Path:
    return _state_dir() / "approval_prefix.bin"


def _load_json(path: Path) -> dict[str, Any]:
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def _save_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _python_exe() -> str:
    return str(SG_PYTHON) if SG_PYTHON.exists() else sys.executable


def _make_garlic():
    import garlic
    auth = _load_json(_auth_path())
    key = auth.get("workerKey") or None
    iid = auth.get("installId") or None
    return garlic.Garlic(key=key, install_id=iid)


def get_ps5_state() -> dict[str, Any]:
    auth = _load_json(_auth_path())
    console = _load_json(_console_path())
    return {
        "signedIn": bool(auth.get("workerKey")),
        "username": auth.get("username") or "",
        "paired": _prefix_path().exists() and _prefix_path().stat().st_size > 0 and bool(console.get("host")),
        "console": console,
        "hasPoc": (SG_VENDOR / "poc" / "dt_pair.py").exists(),
    }


def discover_ps5_consoles(timeout: float = 2.5) -> list[dict[str, Any]]:
    from poc import dt_discovery
    raw_list = dt_discovery.discover("255.255.255.255", timeout) or []
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in raw_list:
        if not isinstance(item, dict):
            continue
        host = str(item.get("host") or item.get("ip") or item.get("address") or "")
        if not host or host in seen:
            continue
        seen.add(host)
        out.append({
            "host": host,
            "name": str(item.get("host_name") or item.get("name") or "PS5"),
            "hostId": str(item.get("host_id") or item.get("hostId") or ""),
            "firmware": str(item.get("system_version") or item.get("firmware") or ""),
        })
    return out


def sign_out_garlic() -> None:
    _auth_path().unlink(missing_ok=True)


def clear_ps5_pairing() -> None:
    _prefix_path().unlink(missing_ok=True)
    _console_path().unlink(missing_ok=True)


class Ps5JobManager:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self._stop_evt = threading.Event()
        self.state: dict[str, Any] = {
            "running": False,
            "action": "idle",
            "stage": "idle",
            "message": "就绪",
            "userCode": "",
            "verifyUrl": "",
            "logs": [],
            "error": None,
            "result": None,
            "updatedAt": "",
        }

    def status(self) -> dict[str, Any]:
        with self.lock:
            out = dict(self.state)
        out["ps5State"] = get_ps5_state()
        return out

    def _update(self, **kwargs) -> None:
        with self.lock:
            self.state.update(kwargs)
            self.state["updatedAt"] = time.strftime("%H:%M:%S")

    def _log(self, msg: str) -> None:
        with self.lock:
            self.state["logs"] = (self.state["logs"] + [f"[{time.strftime('%H:%M:%S')}] {msg}"])[-50:]
            self.state["message"] = msg
            self.state["updatedAt"] = time.strftime("%H:%M:%S")

    def cancel(self) -> None:
        self._stop_evt.set()

    def start_garlic_signin(self) -> tuple[bool, str]:
        with self.lock:
            if self.state["running"]:
                return False, "已有 PS5 任务正在运行，请稍候"
            self._stop_evt.clear()
            self.state.update({
                "running": True,
                "action": "signin",
                "stage": "starting",
                "message": "正在向 GarlicSaves 请求设备授权码...",
                "userCode": "",
                "verifyUrl": "",
                "logs": [],
                "error": None,
                "result": None,
            })

        def _worker() -> None:
            try:
                import garlic
                G = garlic.Garlic()

                def on_code(code: str, url: str, *_args) -> None:
                    self._update(stage="waiting_auth", userCode=code, verifyUrl=url)
                    self._log(f"请在浏览器打开 {url} 并输入授权码：{code}")

                def on_wait(secs: float, *_args) -> None:
                    self._log(f"等待浏览器确认授权中（剩余约 {int(secs)}s）...")

                got = G.sign_in(on_code, self._stop_evt, name="GTA6 Map Companion", on_wait=on_wait)
                if isinstance(got, tuple):
                    wkey, iid = got[0], (got[1] if len(got) > 1 else "")
                elif isinstance(got, dict):
                    wkey = got.get("key") or got.get("worker_key") or ""
                    iid = got.get("install_id") or got.get("installation_id") or ""
                else:
                    wkey, iid = str(got), ""

                username = ""
                try:
                    G2 = garlic.Garlic(key=wkey, install_id=iid or None)
                    acc = G2.account()
                    if isinstance(acc, dict):
                        username = str(acc.get("username") or acc.get("name") or "")
                except Exception:
                    pass

                _save_json(_auth_path(), {"workerKey": wkey, "installId": iid, "username": username})
                self._log(f"GarlicSaves 登录成功！{('账号：' + username) if username else ''}")
                self._update(running=False, stage="done", userCode="", verifyUrl="", result={"username": username})
            except Exception as exc:
                self._log(f"GarlicSaves 登录失败：{exc}")
                self._update(running=False, stage="error", error=str(exc))

        threading.Thread(target=_worker, daemon=True).start()
        return True, "已启动 GarlicSaves 设备码登录"

    def start_ps5_pair(self, ps5_ip: str, host_id: str = "", firmware: str = "", name: str = "PS5") -> tuple[bool, str]:
        st = get_ps5_state()
        if not st["signedIn"]:
            return False, "请先完成第 1 步「登录 GarlicSaves 账号」"
        if not ps5_ip.strip():
            return False, "请输入 PS5 局域网 IP 地址（或先点击自动发现）"

        with self.lock:
            if self.state["running"]:
                return False, "已有 PS5 任务正在运行，请稍候"
            self._stop_evt.clear()
            self.state.update({
                "running": True,
                "action": "pair",
                "stage": "starting",
                "message": "正在启动本地密钥中继并准备与 PS5 配对...",
                "userCode": "",
                "verifyUrl": "",
                "logs": [],
                "error": None,
                "result": None,
            })

        def _worker() -> None:
            relay = None
            try:
                import garlic
                G = _make_garlic()
                relay = garlic.OracleRelay(G, log=lambda m: self._log(f"[中继] {m}"))
                relay.start()

                ip = ps5_ip.strip()
                hid = host_id.strip()
                fw = firmware.strip()
                if not hid or not fw:
                    self._log(f"正在局域网探测 PS5 ({ip}) 的主机 ID 与固件版本...")
                    for c in discover_ps5_consoles(2.5):
                        if c["host"] == ip:
                            hid = hid or c["hostId"]
                            fw = fw or c["firmware"]
                            name_found = c["name"]
                            if name_found:
                                name_val = name_found
                            break
                    else:
                        name_val = name
                else:
                    name_val = name

                if not hid:
                    raise RuntimeError("未能读取 PS5 主机 ID，请确保 PS5 已开机并与电脑处于同一局域网，且未开启 AP 隔离")

                opts = {
                    "ps5Ip": ip,
                    "hostId": hid,
                    "systemVersion": fw or "10.00.00.00",
                    "oracleHost": "127.0.0.1",
                    "oraclePort": relay.port,
                    "prefixPath": str(_prefix_path()),
                    "duration": 300,
                }
                env = os.environ.copy()
                env["PYTHONPATH"] = os.pathsep.join([str(SG_VENDOR), str(SG_ENGINE), env.get("PYTHONPATH", "")])
                env["PYTHONUTF8"] = "1"
                creation = getattr(subprocess, "CREATE_NO_WINDOW", 0)

                self._log("请在 PS5 主机进入「设定 → 系统 → 系统软件 → 数据传输」，选择开始配对...")
                self._update(stage="waiting_console")
                proc = subprocess.Popen(
                    [_python_exe(), "-m", "poc.dt_pair", "-"],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    env=env,
                    creationflags=creation,
                )
                assert proc.stdin and proc.stdout
                proc.stdin.write(json.dumps(opts) + "\n")
                proc.stdin.flush()
                proc.stdin.close()

                paired_ok = False
                for raw_line in proc.stdout:
                    line = raw_line.strip()
                    if not line:
                        continue
                    try:
                        ev = json.loads(line)
                    except ValueError:
                        self._log(line)
                        continue
                    etype = ev.get("type")
                    if etype == "status":
                        self._log(ev.get("message") or line)
                    elif etype == "paired":
                        paired_ok = True
                        self._log("PS5 配对成功！已保存配对凭证到 saves/ps5_state/")
                    elif etype == "error":
                        raise RuntimeError(ev.get("message") or line)
                proc.wait(timeout=10)
                if not paired_ok and not (_prefix_path().exists() and _prefix_path().stat().st_size > 0):
                    raise RuntimeError("配对未完成，请在 PS5 上重试数据传输配对")

                _save_json(_console_path(), {"host": ip, "hostId": hid, "firmware": fw, "name": name_val})
                self._update(running=False, stage="done", result={"host": ip, "name": name_val})
            except Exception as exc:
                self._log(f"PS5 配对失败：{exc}")
                self._update(running=False, stage="error", error=str(exc))
            finally:
                if relay is not None:
                    try:
                        relay.stop()
                    except Exception:
                        pass

        threading.Thread(target=_worker, daemon=True).start()
        return True, "已启动 PS5 配对任务"

    def start_ps5_download(self) -> tuple[bool, str]:
        st = get_ps5_state()
        if not st["signedIn"]:
            return False, "请先完成第 1 步「登录 GarlicSaves 账号」"
        if not st["paired"]:
            return False, "请先完成第 2 步「与 PS5 主机配对」"

        with self.lock:
            if self.state["running"]:
                return False, "已有 PS5 任务正在运行，请稍候"
            self._stop_evt.clear()
            self.state.update({
                "running": True,
                "action": "download",
                "stage": "starting",
                "message": "正在连接 PS5 拉取 GTA 6 存档...",
                "userCode": "",
                "verifyUrl": "",
                "logs": [],
                "error": None,
                "result": None,
            })

        def _worker() -> None:
            relay = None
            try:
                import garlic
                import gtatitles
                import save_manager
                from poc import dt_backend

                G = _make_garlic()
                relay = garlic.OracleRelay(G, log=lambda m: self._log(f"[中继] {m}"))
                relay.start()

                c = _load_json(_console_path())
                stamp = time.strftime("%Y-%m-%d_%H-%M-%S")
                enc_dir = SAVES_DIR / f"ps5_enc_{stamp}"
                dec_dir = SAVES_DIR / f"ps5_{stamp}"
                enc_dir.mkdir(parents=True, exist_ok=True)
                dec_dir.mkdir(parents=True, exist_ok=True)

                opts = {
                    "oracleHost": "127.0.0.1",
                    "oraclePort": relay.port,
                    "clientHost": c["host"],
                    "output": str(enc_dir),
                    "interface": "",
                    "hostId": c["hostId"],
                    "systemVersion": c.get("firmware") or "10.00.00.00",
                    "hardware": 0,
                    "approvalPrefixPath": str(_prefix_path()),
                    "waitForSelection": True,
                    "titles": list(getattr(gtatitles, "KNOWN", ())),
                }
                self._log("请在 PS5 屏幕确认数据传输提示，开始拉取 GTA 6 加密存档...")
                dt_backend.download(opts)

                # 查找下载的加密存档并逐个提交 GarlicSaves 云端解密
                enc_files = [
                    p for p in enc_dir.rglob("*")
                    if p.is_file() and p.stat().st_size >= 65536 and not p.name.endswith((".json", ".db", ".txt"))
                ]
                if not enc_files:
                    raise RuntimeError("未从 PS5 下载到有效的 GTA 6 存档文件")

                self._log(f"拉取完成，发现 {len(enc_files)} 个加密文件，正在提交 GarlicSaves 云端解密...")
                decrypted_files: list[Path] = []
                for idx, ef in enumerate(enc_files, 1):
                    slot_out = dec_dir / f"slot_{idx:02d}_{ef.stem}"
                    slot_out.mkdir(parents=True, exist_ok=True)
                    try:
                        self._log(f"正在解密 ({idx}/{len(enc_files)})：{ef.name} ...")
                        top = Path(G.decrypt(str(ef), str(slot_out), on_status=lambda s: self._log(f"云端解密状态：{s}")))
                        for dp in top.rglob("*"):
                            if dp.is_file() and dp.stat().st_size >= 4096:
                                decrypted_files.append(dp)
                    except Exception as derr:
                        self._log(f"跳过 {ef.name}（{derr}）")

                # 清理临时加密目录，只保留解密后的明文槽位
                shutil.rmtree(enc_dir, ignore_errors=True)

                if not decrypted_files:
                    raise RuntimeError("所有存档解密均未返回有效 JSAV 文件")

                # 挑选最新有效的 PS5 故事模式存档解析
                valid_saves = []
                for dp in decrypted_files:
                    info = save_manager._probe_save_file(dp, "PS5 直连提取")
                    if info:
                        valid_saves.append(info)
                if not valid_saves:
                    raise RuntimeError("解密成功但未识别到 GTA 6 故事模式槽位")

                valid_saves.sort(key=lambda x: (x.get("time") or 0), reverse=True)
                rep = save_manager.parse_save_file(valid_saves[0]["path"], merge_existing=True)

                zip_out = SAVES_DIR / f"GTA6_PS5_{stamp}.zip"
                try:
                    save_manager.export_save_zip(dec_dir, include_bundle=True, out_path=zip_out)
                    self._log(f"已自动生成便携压缩包 saves/{zip_out.name}")
                except Exception:
                    pass

                self._log(f"PS5 存档解析完成：{rep['slot']}（总完成度 {rep['overallPercent']}%）")
                self._update(
                    running=False,
                    stage="done",
                    result={"slot": rep["slot"], "title": rep["title"], "overallPercent": rep["overallPercent"]},
                )
            except Exception as exc:
                self._log(f"PS5 拉取/解密失败：{exc}")
                self._update(running=False, stage="error", error=str(exc))
            finally:
                if relay is not None:
                    try:
                        relay.stop()
                    except Exception:
                        pass

        threading.Thread(target=_worker, daemon=True).start()
        return True, "已启动 PS5 存档拉取与解密任务"


PS5_JOBS = Ps5JobManager()
