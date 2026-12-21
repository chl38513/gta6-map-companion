"""
构建免安装、零环境依赖的 Windows 独立桌面应用便携目录与压缩包 (.zip)：
根目录仅包含：
  GTA6MapCompanion/
  ├── GTA6MapCompanion.exe    # 原生 WebView2 桌面应用窗口（不打开浏览器、无黑框）
  └── app/                    # exe 需要的所有脚本、便携 Python、WebView2 控件与 save-garage 引擎
      ├── app.py / qr_svg.py / sync_data.py / ...
      ├── static/index.html
      ├── runtime/python/
      ├── runtime/webview2/
      └── vendor/save-garage/
整个 GTA6MapCompanion 文件夹可直接复制到任意 Windows 10/11 电脑运行。
"""

from __future__ import annotations

import shutil
import subprocess
import time
import urllib.request
import zipfile
from pathlib import Path

VERSION = "v1.2.0"
BASE_DIR = Path(__file__).resolve().parent
DIST_DIR = BASE_DIR / "dist"
STAGE_DIR = DIST_DIR / "GTA6MapCompanion"
APP_SUBDIR = STAGE_DIR / "app"
ZIP_PATH = DIST_DIR / f"gta6-map-companion-{VERSION}-win64-portable.zip"

SG_ROOT = BASE_DIR.parent / "save-garage"
SG_PYTHON = BASE_DIR.parent / "Save Garage" / "app" / "python"
WV2_CACHE_DIR = BASE_DIR / "launcher" / "webview2"
WV2_NUGET_URL = "https://www.nuget.org/api/v2/package/Microsoft.Web.WebView2/1.0.2903.40"

CSC_EXE = Path(r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe")

CORE_FILES = [
    "app.py",
    "qr_svg.py",
    "compendium_catalog.py",
    "compendium_i18n.py",
    "animal_images_map.json",
    "sync_data.py",
    "download_hq.py",
    "download_trophies.py",
    "download_animals.py",
    "import_save.py",
    "save_manager.py",
    "ps5_manager.py",
    "query.py",
    "README.md",
]


def _ignore_pycache(_src: str, names: list[str]) -> set[str]:
    return {n for n in names if n == "__pycache__" or n.endswith((".pyc", ".pyo"))}


def _ensure_webview2_dlls() -> Path:
    WV2_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    needed = (
        "Microsoft.Web.WebView2.Core.dll",
        "Microsoft.Web.WebView2.WinForms.dll",
        "WebView2Loader.dll",
    )
    if all((WV2_CACHE_DIR / f).exists() for f in needed):
        return WV2_CACHE_DIR

    print("[0/5] 下载微软官方 WebView2 控件 DLL ...")
    nupkg = WV2_CACHE_DIR / "wv2.zip"
    urllib.request.urlretrieve(WV2_NUGET_URL, nupkg)
    mapping = {
        "lib/net462/Microsoft.Web.WebView2.Core.dll": "Microsoft.Web.WebView2.Core.dll",
        "lib/net462/Microsoft.Web.WebView2.WinForms.dll": "Microsoft.Web.WebView2.WinForms.dll",
        "runtimes/win-x64/native/WebView2Loader.dll": "WebView2Loader.dll",
    }
    with zipfile.ZipFile(nupkg, "r") as zf:
        for src_name, dst_name in mapping.items():
            (WV2_CACHE_DIR / dst_name).write_bytes(zf.read(src_name))
    nupkg.unlink(missing_ok=True)
    return WV2_CACHE_DIR


def _compile_desktop_exe(out_exe: Path, wv2_dir: Path) -> None:
    src = BASE_DIR / "launcher" / "GTA6MapCompanion.cs"
    if not CSC_EXE.exists():
        raise FileNotFoundError(f"未找到 .NET 编译器: {CSC_EXE}")
    print(f"[1/5] 编译原生 WebView2 桌面应用 {out_exe.name} ...")
    subprocess.run(
        [
            str(CSC_EXE),
            "/nologo",
            "/target:winexe",
            "/platform:x64",
            "/optimize+",
            "/utf8output",
            f"/out:{out_exe}",
            "/r:System.Windows.Forms.dll",
            "/r:System.Drawing.dll",
            f"/r:{wv2_dir / 'Microsoft.Web.WebView2.Core.dll'}",
            f"/r:{wv2_dir / 'Microsoft.Web.WebView2.WinForms.dll'}",
            str(src),
        ],
        check=True,
    )


def main() -> None:
    t0 = time.perf_counter()
    if not SG_PYTHON.exists():
        raise FileNotFoundError(f"未找到便携 Python 运行时: {SG_PYTHON}")
    if not (SG_ROOT / "engine").exists():
        raise FileNotFoundError(f"未找到 save-garage 源码目录: {SG_ROOT}")

    wv2_dir = _ensure_webview2_dlls()

    if STAGE_DIR.exists():
        shutil.rmtree(STAGE_DIR)
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    APP_SUBDIR.mkdir(parents=True)

    _compile_desktop_exe(STAGE_DIR / "GTA6MapCompanion.exe", wv2_dir)

    print("[2/5] 复制应用核心脚本与前端界面到 app/ ...")
    for fname in CORE_FILES:
        src = BASE_DIR / fname
        if src.exists():
            shutil.copy2(src, APP_SUBDIR / fname)
    shutil.copytree(BASE_DIR / "static", APP_SUBDIR / "static")

    print("[3/5] 打包便携 Python 与 WebView2 控件到 app/runtime/ ...")
    shutil.copytree(SG_PYTHON, APP_SUBDIR / "runtime" / "python", ignore=_ignore_pycache)
    wv2_dst = APP_SUBDIR / "runtime" / "webview2"
    wv2_dst.mkdir(parents=True, exist_ok=True)
    for dll in ("Microsoft.Web.WebView2.Core.dll", "Microsoft.Web.WebView2.WinForms.dll", "WebView2Loader.dll"):
        shutil.copy2(wv2_dir / dll, wv2_dst / dll)

    print("[4/5] 打包 save-garage 引擎、PS5 传输模块、高清图与 GPLv3 许可文件到 app/vendor/save-garage/ ...")
    v_sg = APP_SUBDIR / "vendor" / "save-garage"
    shutil.copytree(SG_ROOT / "engine", v_sg / "engine", ignore=_ignore_pycache)
    if (SG_ROOT / "vendor" / "poc").exists():
        shutil.copytree(SG_ROOT / "vendor" / "poc", v_sg / "vendor" / "poc", ignore=_ignore_pycache)
    shutil.copytree(SG_ROOT / "ui" / "art", v_sg / "ui" / "art", ignore=_ignore_pycache)
    for doc in ("LICENSE", "NOTICE", "CREDITS.md"):
        if (SG_ROOT / doc).exists():
            shutil.copy2(SG_ROOT / doc, v_sg / doc)

    print(f"[5/5] 压缩生成 {ZIP_PATH.name} ...")
    if ZIP_PATH.exists():
        ZIP_PATH.unlink()
    with zipfile.ZipFile(ZIP_PATH, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for fp in sorted(STAGE_DIR.rglob("*")):
            if fp.is_file():
                rel = fp.relative_to(DIST_DIR)
                zf.write(fp, rel)

    mb = ZIP_PATH.stat().st_size / (1024 * 1024)
    print(f"构建完成!\n  独立便携目录: {STAGE_DIR}\n  发布压缩包:   {ZIP_PATH} ({mb:.2f} MB, 耗时 {time.perf_counter() - t0:.1f}s)")


if __name__ == "__main__":
    main()
