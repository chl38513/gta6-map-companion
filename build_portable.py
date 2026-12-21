"""
构建免安装、零环境依赖的 Windows 便携绿色包 (.zip)：
- 内置便携 Python 运行时 (含 cryptography) -> runtime/python/
- 内置 save-garage 解析引擎与武器/载具/主角图 -> vendor/save-garage/ (含 LICENSE 与 NOTICE)
- 首次在全新电脑双击 启动GTA6地图.bat 时自动拉取地图与图标缓存，无需安装 Python 或任何依赖。
"""

from __future__ import annotations

import shutil
import time
import zipfile
from pathlib import Path

VERSION = "v1.1.0"
BASE_DIR = Path(__file__).resolve().parent
DIST_DIR = BASE_DIR / "dist"
STAGE_DIR = DIST_DIR / f"gta6-map-companion-{VERSION}-win64-portable"
ZIP_PATH = DIST_DIR / f"gta6-map-companion-{VERSION}-win64-portable.zip"

SG_ROOT = BASE_DIR.parent / "save-garage"
SG_PYTHON = BASE_DIR.parent / "Save Garage" / "app" / "python"

CORE_FILES = [
    "app.py",
    "sync_data.py",
    "download_hq.py",
    "download_trophies.py",
    "import_save.py",
    "save_manager.py",
    "query.py",
    "README.md",
    "TODO.md",
    "启动GTA6地图.bat",
]


def _ignore_pycache(_src: str, names: list[str]) -> set[str]:
    return {n for n in names if n == "__pycache__" or n.endswith((".pyc", ".pyo"))}


def main() -> None:
    t0 = time.perf_counter()
    if not SG_PYTHON.exists():
        raise FileNotFoundError(f"未找到便携 Python 运行时: {SG_PYTHON}")
    if not (SG_ROOT / "engine").exists():
        raise FileNotFoundError(f"未找到 save-garage 源码目录: {SG_ROOT}")

    if STAGE_DIR.exists():
        shutil.rmtree(STAGE_DIR)
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    STAGE_DIR.mkdir(parents=True)

    print("[1/4] 复制项目核心文件...")
    for fname in CORE_FILES:
        src = BASE_DIR / fname
        if src.exists():
            shutil.copy2(src, STAGE_DIR / fname)
    shutil.copytree(BASE_DIR / "static", STAGE_DIR / "static")

    print("[2/4] 打包便携 Python 运行时 (runtime/python)...")
    shutil.copytree(SG_PYTHON, STAGE_DIR / "runtime" / "python", ignore=_ignore_pycache)

    print("[3/4] 打包 save-garage 引擎、高清图与 GPLv3 许可文件 (vendor/save-garage)...")
    v_sg = STAGE_DIR / "vendor" / "save-garage"
    shutil.copytree(SG_ROOT / "engine", v_sg / "engine", ignore=_ignore_pycache)
    shutil.copytree(SG_ROOT / "ui" / "art", v_sg / "ui" / "art", ignore=_ignore_pycache)
    for doc in ("LICENSE", "NOTICE", "CREDITS.md"):
        if (SG_ROOT / doc).exists():
            shutil.copy2(SG_ROOT / doc, v_sg / doc)

    print(f"[4/4] 压缩生成 {ZIP_PATH.name} ...")
    if ZIP_PATH.exists():
        ZIP_PATH.unlink()
    with zipfile.ZipFile(ZIP_PATH, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for fp in sorted(STAGE_DIR.rglob("*")):
            if fp.is_file():
                rel = fp.relative_to(DIST_DIR)
                zf.write(fp, rel)

    mb = ZIP_PATH.stat().st_size / (1024 * 1024)
    print(f"构建完成! {ZIP_PATH} ({mb:.2f} MB, 耗时 {time.perf_counter() - t0:.1f}s)")


if __name__ == "__main__":
    main()
