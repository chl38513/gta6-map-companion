"""Android Chaquopy entry point: starts the local GTA 6 map server in a background thread."""

from __future__ import annotations

import os
import sys
import threading

_started = False
_lock = threading.Lock()


def start(files_dir: str, port: int = 8765) -> str:
    global _started
    with _lock:
        if _started:
            return f"http://127.0.0.1:{port}"

        bundled_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bundled")
        if bundled_dir not in sys.path:
            sys.path.insert(0, bundled_dir)

        data_dir = os.path.join(files_dir, "data")
        saves_dir = os.path.join(files_dir, "saves")
        os.makedirs(data_dir, exist_ok=True)
        os.makedirs(saves_dir, exist_ok=True)

        os.environ["GTA6_ANDROID"] = "1"
        os.environ["GTA6_DATA_DIR"] = data_dir
        os.environ["GTA6_SAVES_DIR"] = saves_dir
        os.environ["SAVE_GARAGE_ROOT"] = os.path.join(bundled_dir, "vendor", "save-garage")

        import app as map_app

        # start_server 现已先绑定端口再异步构建缓存，同步调用仅耗时 <10ms，确保返回时 127.0.0.1:port 已就绪
        server = map_app.start_server(host="127.0.0.1", port=port, open_browser=False)

        def _serve() -> None:
            server.serve_forever()

        t = threading.Thread(target=_serve, daemon=True)
        t.start()
        _started = True
        return f"http://127.0.0.1:{port}"
