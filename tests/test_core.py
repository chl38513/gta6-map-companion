"""核心模块回归测试（零第三方依赖，直接运行 python -m unittest tests/test_core.py）。"""

from __future__ import annotations

import gzip
import io
import json
import sys
import tempfile
import threading
import unittest
from collections import OrderedDict
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import app as map_app
import compendium_i18n
import guides_catalog
import import_save


class _FakeResp:
    def __init__(self, body: bytes, ctype: str) -> None:
        self._body = body
        self.headers = {"Content-Type": ctype}

    def read(self, n: int = -1) -> bytes:
        return self._body[:n] if n >= 0 else self._body

    def __enter__(self) -> "_FakeResp":
        return self

    def __exit__(self, *args: object) -> bool:
        return False


def _make_handler(state: map_app.MapState, client_ip: str = "127.0.0.1", headers: dict[str, str] | None = None, path: str = "/"):
    cls = map_app.make_handler(state)
    h = cls.__new__(cls)
    h.path = path
    h.client_address = (client_ip, 50000)
    h.headers = headers or {}
    h.sent_headers = {}
    h.sent_status = None
    h.wfile = io.BytesIO()
    h.send_response = lambda s: setattr(h, "sent_status", int(s))
    h.send_header = lambda k, v: h.sent_headers.__setitem__(k, v)
    h.end_headers = lambda: None
    return h


class CoreTests(unittest.TestCase):
    def setUp(self) -> None:
        st = map_app.MapState.__new__(map_app.MapState)
        st.lock = threading.Lock()
        st.tile_size = 512.0
        st.z6_cache = OrderedDict()
        st.z6_cache_bytes = 0
        st.api_payload_gz = b""
        st.api_payload_etag = ""
        st.mesh_path = None
        self.state = st

    def test_standout_vehicle_translations_match_official_dict(self) -> None:
        cases = {
            "Smuggler Caracara": "走私贩卡拉卡拉",
            "Hornet Growler": "大黄蜂嚎叫者",
            "Purple Drank Emerus": "紫水艾梅鲁斯",
            "Royal Ruby Emerus": "皇家红宝石艾梅鲁斯",
            "Black Widow Emerus": "黑寡妇艾梅鲁斯",
            "Yago's Elegy": "亚戈的挽歌",
            "Sal's Chino": "萨尔的奇诺",
            "Cherry Bomb Chino": "樱桃炸弹奇诺",
            "Vanessa's Growler": "凡妮莎的嚎叫者",
            "Red Hot Hustler": "红色超劲赫斯勒",
            "DriveShaft Hustler": "《传动轴》赫斯勒",
            "Chameleon Elegy": "变色龙挽歌",
        }
        for en, expected in cases.items():
            self.assertEqual(import_save._translate_standout_name(en), expected, msg=en)
            self.assertEqual(compendium_i18n.translate_vehicle(en.replace("'", "\u2019")), expected, msg=f"curly:{en}")

    def test_loopback_detection(self) -> None:
        for ip in ("127.0.0.1", "::1", "::ffff:127.0.0.1"):
            self.assertTrue(map_app._is_loopback_ip(ip), ip)
        for ip in ("192.168.1.20", "10.0.0.2", "172.16.0.5", "8.8.8.8", ""):
            self.assertFalse(map_app._is_loopback_ip(ip), ip)

    def test_require_local_blocks_lan(self) -> None:
        h_lan = _make_handler(self.state, client_ip="192.168.1.99")
        self.assertFalse(h_lan._require_local())
        self.assertEqual(h_lan.sent_status, 403)
        h_loc = _make_handler(self.state, client_ip="127.0.0.1")
        self.assertTrue(h_loc._require_local())

    def test_z6_cache_lru_eviction(self) -> None:
        with patch.object(map_app, "Z6_CACHE_MAX_BLOCKS", 3), \
             patch.object(map_app, "parse_lmv_block_to_verts", side_effect=lambda p, ts: (b"x" * 16, 1, 0)), \
             patch.object(Path, "exists", return_value=True):
            self.state.get_z6_block("0_0")
            self.state.get_z6_block("0_1")
            self.state.get_z6_block("0_2")
            self.assertEqual(list(self.state.z6_cache.keys()), ["0_0", "0_1", "0_2"])
            self.state.get_z6_block("0_0")
            self.assertEqual(list(self.state.z6_cache.keys()), ["0_1", "0_2", "0_0"])
            self.state.get_z6_block("0_3")
            self.assertEqual(list(self.state.z6_cache.keys()), ["0_2", "0_0", "0_3"])

    def test_atomic_write_json_no_leftover_tmp(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "sample.json"
            map_app._atomic_write_json(target, {"ok": True, "name": "罪恶城"})
            self.assertEqual(json.loads(target.read_text(encoding="utf-8")), {"ok": True, "name": "罪恶城"})
            self.assertEqual([p.name for p in Path(td).iterdir()], ["sample.json"])

    def test_send_gzip_precompressed_and_etag_304(self) -> None:
        payload = json.dumps({"msg": "gta6" * 800}).encode("utf-8")
        pre_gz = gzip.compress(payload, compresslevel=5)
        h1 = _make_handler(self.state, headers={"Accept-Encoding": "gzip"})
        h1._send(payload, "application/json; charset=utf-8", gz_content=pre_gz, etag='"abc123"')
        self.assertEqual(h1.sent_status, 200)
        self.assertEqual(h1.sent_headers.get("Content-Encoding"), "gzip")
        self.assertEqual(h1.sent_headers.get("ETag"), '"abc123"')
        self.assertEqual(h1.sent_headers.get("Vary"), "Accept-Encoding")
        self.assertEqual(h1.wfile.getvalue(), pre_gz)

        h_304 = _make_handler(self.state, headers={"If-None-Match": '"abc123"', "Accept-Encoding": "gzip"})
        h_304._send(payload, "application/json; charset=utf-8", gz_content=pre_gz, etag='"abc123"')
        self.assertEqual(h_304.sent_status, 304)
        self.assertEqual(h_304.wfile.getvalue(), b"")

        h_weak = _make_handler(self.state, headers={"If-None-Match": 'W/"abc123"'})
        h_weak._send(payload, "application/json; charset=utf-8", gz_content=pre_gz, etag='"abc123"')
        self.assertEqual(h_weak.sent_status, 304)

        h_plain = _make_handler(self.state, headers={"Accept-Encoding": "identity"})
        h_plain._send(payload, "application/json; charset=utf-8")
        self.assertNotIn("Content-Encoding", h_plain.sent_headers)
        self.assertEqual(h_plain.wfile.getvalue(), payload)
        self.assertTrue(h_plain.sent_headers.get("ETag"))

        h_bin = _make_handler(self.state, headers={"Accept-Encoding": "gzip"})
        h_bin._send(b"\x01" * 4096, "application/octet-stream")
        self.assertNotIn("Content-Encoding", h_bin.sent_headers)

    def test_img_proxy_guards(self) -> None:
        url = "/api/img-proxy?url=https%3A%2F%2Fimg1.gamersky.com%2Ftest.jpg"
        cases = [
            (_FakeResp(b"<html>bad</html>", "text/html; charset=utf-8"), 415, b""),
            (_FakeResp(b"x" * (map_app.MAX_IMG_PROXY_BYTES + 100), "image/jpeg"), 413, b""),
            (_FakeResp(b"", "image/png"), 502, b""),
            (_FakeResp(b"\x89PNGdata", "image/png"), 200, b"\x89PNGdata"),
        ]
        for resp, expected_status, expected_body in cases:
            h = _make_handler(self.state, path=url)
            with patch.object(map_app.urllib.request, "urlopen", return_value=resp):
                h.do_GET()
            self.assertEqual(h.sent_status, expected_status)
            if expected_status == 200:
                self.assertEqual(h.wfile.getvalue(), expected_body)

    def test_animal_img_guards_and_atomic_cache(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            img_dir = Path(td)
            with patch.object(map_app, "ANIMAL_IMG_DIR", img_dir), \
                 patch.object(map_app, "_resolve_asset", return_value=None):
                h_html = _make_handler(self.state, path="/api/animal-img/bad.jpg")
                with patch.object(map_app.urllib.request, "urlopen", return_value=_FakeResp(b"<html>" + b"a" * 800, "text/html")):
                    h_html.do_GET()
                self.assertEqual(h_html.sent_status, 404)
                self.assertFalse((img_dir / "bad.jpg").exists())

                good_bytes = b"\xff\xd8\xff" + b"z" * 800
                h_ok = _make_handler(self.state, path="/api/animal-img/good.jpg")
                with patch.object(map_app.urllib.request, "urlopen", return_value=_FakeResp(good_bytes, "image/jpeg")):
                    h_ok.do_GET()
                self.assertEqual(h_ok.sent_status, 200)
                self.assertEqual((img_dir / "good.jpg").read_bytes(), good_bytes)
                self.assertEqual([p.name for p in img_dir.iterdir()], ["good.jpg"])

    def test_index_html_cache_returns_consistent_gzip(self) -> None:
        html_path = ROOT / "static" / "index.html"
        raw, gz, etag = map_app._get_index_html_cached(html_path)
        self.assertGreater(len(raw), 10000)
        self.assertEqual(gzip.decompress(gz), raw)
        self.assertTrue(etag.startswith('"') and etag.endswith('"'))
        raw2, gz2, etag2 = map_app._get_index_html_cached(html_path)
        self.assertIs(raw, raw2)
        self.assertIs(gz, gz2)
        self.assertEqual(etag, etag2)

    def test_static_serving_gzip_etag_and_traversal_block(self) -> None:
        h_css = _make_handler(self.state, path="/static/styles.css", headers={"Accept-Encoding": "gzip"})
        h_css.do_GET()
        self.assertEqual(h_css.sent_status, 200)
        self.assertIn("text/css", h_css.sent_headers.get("Content-Type", ""))
        self.assertEqual(h_css.sent_headers.get("Content-Encoding"), "gzip")
        etag = h_css.sent_headers.get("ETag")
        self.assertTrue(etag)

        h_304 = _make_handler(self.state, path="/static/styles.css", headers={"If-None-Match": etag})
        h_304.do_GET()
        self.assertEqual(h_304.sent_status, 304)

        h_trav = _make_handler(self.state, path="/static/../app.py")
        h_trav.do_GET()
        self.assertEqual(h_trav.sent_status, 404)

        h_js = _make_handler(self.state, path="/static/js/guides.js", headers={"Accept-Encoding": "gzip"})
        h_js.do_GET()
        self.assertEqual(h_js.sent_status, 200)
        self.assertIn("javascript", h_js.sent_headers.get("Content-Type", ""))

    def test_custom_guides_lifecycle_and_validation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            old_dir = guides_catalog.DATA_DIR
            guides_catalog.DATA_DIR = Path(td)
            try:
                with self.assertRaises(ValueError):
                    guides_catalog.validate_and_normalize_guide({"title": "空步骤", "steps": []})
                with self.assertRaises(ValueError):
                    guides_catalog.validate_and_normalize_guide({"title": "无坐标", "steps": [{"title": "s1"}]})

                imported = guides_catalog.import_custom_guides({
                    "id": "missing_persons",  # 故意与内置 ID 冲突，应自动重命名
                    "title": "我的测试路线",
                    "steps": [{"order": 1, "title": "起点", "x": 0.1, "y": -0.2, "summary": "测试"}],
                })
                self.assertEqual(len(imported), 1)
                gid = imported[0]["id"]
                self.assertTrue(gid.startswith("custom_"))
                self.assertNotEqual(gid, "missing_persons")

                payload = guides_catalog.build_guides_payload()
                self.assertEqual(payload["customCount"], 1)
                custom_entries = [g for g in payload["guides"] if g["isCustom"]]
                self.assertEqual(len(custom_entries), 1)
                self.assertEqual(custom_entries[0]["title"], "我的测试路线")

                exported = guides_catalog.export_guides_json(gid)
                self.assertEqual(exported["id"], gid)
                self.assertFalse(guides_catalog.delete_custom_guide("missing_persons"))
                self.assertTrue(guides_catalog.delete_custom_guide(gid))
                self.assertEqual(guides_catalog.build_guides_payload()["customCount"], 0)
            finally:
                guides_catalog.DATA_DIR = old_dir

    def test_guides_import_delete_require_local(self) -> None:
        h_imp = _make_handler(self.state, client_ip="192.168.1.50", path="/api/guides/import")
        h_imp.do_POST()
        self.assertEqual(h_imp.sent_status, 403)
        h_del = _make_handler(self.state, client_ip="192.168.1.50", path="/api/guides/delete")
        h_del.do_POST()
        self.assertEqual(h_del.sent_status, 403)

    def test_rotating_logger_writes_file(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            import logging
            from logging.handlers import RotatingFileHandler
            log_path = Path(td) / "app.log"
            logger = logging.getLogger("gta6_map_test_rot")
            logger.handlers.clear()
            fh = RotatingFileHandler(log_path, maxBytes=256, backupCount=2, encoding="utf-8")
            logger.addHandler(fh)
            for i in range(15):
                logger.warning("entry-%d %s", i, "x" * 30)
            fh.close()
            self.assertTrue(log_path.exists())
            self.assertTrue((Path(td) / "app.log.1").exists())

    def test_frontend_split_and_safe_storage(self) -> None:
        html = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
        self.assertIn('/static/styles.css', html)
        for mod in ("core.js", "map-ui.js", "save-compendium.js", "guides.js", "compendium-mobile.js", "pins-sweep.js"):
            self.assertIn(f"/static/js/{mod}", html)
            txt = (ROOT / "static" / "js" / mod).read_text(encoding="utf-8")
            self.assertTrue(txt.strip())
            for ln in txt.splitlines():
                if "localStorage." in ln:
                    self.assertIn("window.localStorage.", ln, msg=f"{mod}: {ln}")
        core_txt = (ROOT / "static" / "js" / "core.js").read_text(encoding="utf-8")
        self.assertIn("function safeGetStorage(", core_txt)
        self.assertIn("function safeSetStorage(", core_txt)


    def test_friendly_sync_error_and_retry_helper(self) -> None:
        tb = "Traceback (most recent call last):\n  ...\nTimeoutError: _ssl.c:1067: The handshake operation timed out"
        msg = map_app._friendly_sync_error(tb)
        self.assertIn("SSL 握手超时", msg)
        self.assertNotIn("Traceback", msg)
        self.assertIn("429", map_app._friendly_sync_error("urllib.error.HTTPError: HTTP Error 429: Too Many Requests"))

        import sync_data
        import ssl
        calls = {"n": 0}
        class _DummyResp:
            def read(self) -> bytes: return b'{"ok":true}'
            def __enter__(self): return self
            def __exit__(self, *a): return False
        def _flaky_open(req, timeout=30):
            calls["n"] += 1
            if calls["n"] < 3:
                raise ssl.SSLError("The handshake operation timed out")
            return _DummyResp()
        with patch.object(sync_data.urllib.request, "urlopen", side_effect=_flaky_open), \
             patch.object(sync_data.time, "sleep", return_value=None):
            raw = sync_data._urlopen_with_retry(sync_data.urllib.request.Request("https://example.com"), timeout=5, retries=3)
        self.assertEqual(raw, b'{"ok":true}')
        self.assertEqual(calls["n"], 3)

    def test_memory_optimizations_stream_mesh_and_gz_only_data(self) -> None:
        self.assertLessEqual(map_app.Z6_CACHE_MAX_BLOCKS, 12)
        with tempfile.TemporaryDirectory() as td:
            mesh_file = Path(td) / "mesh.bin"
            mesh_bytes = b"\x01\x02\x03\x04" * 70000  # 280 KB (multi-chunk)
            mesh_file.write_bytes(mesh_bytes)
            self.state.mesh_path = mesh_file
            h_m = _make_handler(self.state, path="/api/mesh")
            h_m.do_GET()
            self.assertEqual(h_m.sent_status, 200)
            self.assertEqual(h_m.wfile.getvalue(), mesh_bytes)
            etag_m = h_m.sent_headers.get("ETag")
            h_m304 = _make_handler(self.state, path="/api/mesh", headers={"If-None-Match": etag_m})
            h_m304.do_GET()
            self.assertEqual(h_m304.sent_status, 304)

        payload = json.dumps({"landmarks": [1, 2, 3] * 400}).encode("utf-8")
        self.state.api_payload_gz = gzip.compress(payload, compresslevel=5)
        self.state.api_payload_etag = '"data-v1"'
        h_gz = _make_handler(self.state, path="/api/data", headers={"Accept-Encoding": "gzip"})
        h_gz.do_GET()
        self.assertEqual(h_gz.sent_status, 200)
        self.assertEqual(h_gz.sent_headers.get("Content-Encoding"), "gzip")
        self.assertEqual(gzip.decompress(h_gz.wfile.getvalue()), payload)

        h_plain = _make_handler(self.state, path="/api/data", headers={"Accept-Encoding": "identity"})
        h_plain.do_GET()
        self.assertEqual(h_plain.sent_status, 200)
        self.assertNotIn("Content-Encoding", h_plain.sent_headers)
        self.assertEqual(h_plain.wfile.getvalue(), payload)

        h_304 = _make_handler(self.state, path="/api/data", headers={"If-None-Match": '"data-v1"'})
        h_304.do_GET()
        self.assertEqual(h_304.sent_status, 304)

        core_txt = (ROOT / "static" / "js" / "core.js").read_text(encoding="utf-8")
        for marker in ("gl.deleteBuffer(entry.vbo)", "gl.deleteVertexArray(entry.vao)", "const glDpr = Math.min(dpr, 2)", "visibilitychange", 'if (cpb) cpb.innerHTML = ""', 'if (smb) smb.innerHTML = ""', "compendiumData = null;", "Z6_MAX_CONCURRENCY = 2"):
            self.assertIn(marker, core_txt, marker)
        self.assertNotIn("gl.viewport(0, 0, pw, ph)", core_txt)

        cm_txt = (ROOT / "static" / "js" / "compendium-mobile.js").read_text(encoding="utf-8")
        self.assertIn("catMetaById", cm_txt)
        app_txt = (ROOT / "app.py").read_text(encoding="utf-8")
        self.assertNotIn('"cat": lm.get("landmarkCatalogName")', app_txt)
        self.assertNotIn('"grp": lm.get("landmarkCatalogGroupName")', app_txt)

    def test_cat_icon_auto_fetch_and_mime_detection(self) -> None:
        webp_bytes = b"RIFF\x20\x00\x00\x00WEBPVP8 " + b"\x00" * 32
        self.assertEqual(map_app._detect_image_mime(webp_bytes), "image/webp")
        self.assertEqual(map_app._detect_image_mime(b"\x89PNG\r\n\x1a\n1234"), "image/png")
        with tempfile.TemporaryDirectory() as td:
            old_data = map_app.DATA_DIR
            map_app.DATA_DIR = Path(td)
            self.state.cat_icon_urls = {10451: "https://img1b.gamersky.com/new/recommend/2026/12/28/origin_6624212_9737642.webp"}
            try:
                with patch.object(map_app, "_resolve_asset", return_value=None), \
                     patch.object(map_app.urllib.request, "urlopen", return_value=_FakeResp(webp_bytes, "image/webp")):
                    h = _make_handler(self.state, path="/api/icon/10451.png")
                    h.do_GET()
                self.assertEqual(h.sent_status, 200)
                self.assertEqual(h.sent_headers.get("Content-Type"), "image/webp")
                self.assertEqual(h.wfile.getvalue(), webp_bytes)
                self.assertTrue((Path(td) / "icons" / "10451.png").exists())
            finally:
                map_app.DATA_DIR = old_data


if __name__ == "__main__":
    unittest.main()
