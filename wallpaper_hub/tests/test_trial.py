"""试用版接口回归：不访问真实图源、用户配置或桌面。"""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from src.api.server import create_app
from src.core import aggregator, config, health, policy, search_cache
from src.providers import artic, cleveland, met, openverse, sohu360, wallhaven
from src.providers.base import CC0_URL, WallpaperItem


def picture(source="met", title="Cat", ident="1"):
    url = f"https://example.org/{source}/{ident}"
    return WallpaperItem(id=ident, source=source, title=title, thumb=url + "-thumb", url=url,
                         page_url=url + "-page", license="CC0", license_url=CC0_URL,
                         author="Artist", attribution="Cat, Artist")


class TrialTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        for change in (
            patch.object(config, "app_dir", return_value=self.folder),
            patch.dict(config.DEFAULTS, download_dir=str(self.folder / "pictures")),
            patch.dict(search_cache._cache, clear=True),
            patch.dict(health._stats, clear=True),
            patch.dict(health._pause, clear=True),
            patch.dict(policy._items, clear=True),
            patch.dict(policy._urls, clear=True),
            patch("src.api.routes.detect_system_proxy", return_value=""),
        ):
            change.start()
            self.addCleanup(change.stop)
        self.client = TestClient(create_app())
        self.addCleanup(self.client.close)
        self.client.post("/api/config", json={"sources": list(policy.SOURCES), "purity": "sfw"})

    def search(self, sources, **params):
        return self.client.post("/api/search", json={"sources": sources, "category_id": "cat", **params}).json()

    def test_old_config_and_source_overrides(self):
        blocked = ["pexels", "unsplash", "reddit", "picsum", "bing", "peapix"]
        config.config_path().write_text(json.dumps({
            "sources": ["wallhaven", "360", "beauty", *blocked], "purity": "nsfw", "source_policy": "trial-2",
        }))
        cfg = self.client.get("/api/config").json()
        self.assertEqual(cfg["purity"], "nsfw")
        self.assertEqual(cfg["sources"], ["wallhaven", "360", "beauty"])
        with patch.object(aggregator, "_page", return_value={"items": [], "last_page": 1, "raw_count": 0, "size_dropped": 0, "size_unknown": 0}) as fetch:
            self.assertTrue(self.search(blocked)["errors"])
            self.assertEqual(self.search(["wallhaven"], category_id="beauty")["errors"], [])
            fetch.assert_called()
        row = picture().to_dict()
        self.assertEqual(self.client.post("/api/download", json={"items": [row]}).status_code, 400)
        self.assertEqual(self.client.post("/api/wallpaper/set", json={"item": row}).status_code, 400)
        self.assertEqual(self.client.get("/api/proxy", params={"url": row["url"]}).status_code, 400)

    def test_verified_items_only_and_real_category(self):
        row = picture(title="Black cat")
        other = picture(title="Black stones", ident="2")
        unknown = picture(title="Black cat", ident="3")
        unknown.license = ""
        with patch.object(met, "search", return_value=([row, row, other, unknown], 1)):
            data = self.search(["met"], query="黑色")
        self.assertEqual(len(data["items"]), 1)
        match = data["items"][0]
        self.assertEqual(match["category"], "cat")
        self.assertEqual(policy.image_source(match["thumb"]), "met")
        match["author"] = "Changed in UI"
        with patch("src.api.routes.enqueue_download", return_value={}) as queue:
            self.client.post("/api/download", json={"items": [match], "category_id": "cat"})
            self.assertEqual(queue.call_args.args[0][0]["author"], "Artist")
            self.assertEqual(queue.call_args.args[1], "猫")

    def test_cache_survives_peer_error_and_backoff(self):
        with patch.object(met, "search", return_value=([picture()], 4)) as success, \
             patch.object(cleveland, "search", side_effect=RuntimeError("429 Too Many Requests")) as limited:
            for _ in range(2):
                data = self.search(["met", "cleveland"])
                self.assertEqual(len(data["items"]), 1)
                self.assertEqual(len(data["errors"]), 1)
            self.assertEqual(success.call_count, 1)
            self.assertEqual(limited.call_count, 1)
            self.assertGreater(health.cooldown("cleveland"), 0)
            self.assertEqual(len(self.client.get("/api/network/check").json()["results"]), 2)

    def test_timeouts_do_not_become_empty_success(self):
        with patch.object(met, "search", side_effect=TimeoutError()) as timed_out:
            for _ in range(3):
                self.assertIn("超时", self.search(["met"])["errors"][0])
            self.assertIn("暂时停用", self.search(["met"])["errors"][0])
            self.assertEqual(timed_out.call_count, 3)

    def test_size_unknown_not_network_error(self):
        with patch.object(met, "search", return_value=([picture()], 2)):
            self.client.post("/api/config", json={"size": "4k"})
            data = self.search(["met"])
            self.assertEqual((data["size_dropped"], data["size_unknown"]), (1, 1))
            self.assertEqual(data["errors"], [])

    def test_same_url_from_two_sources_both_download(self):
        # Wallhaven 与 美女人像 会返回同一张图（URL 相同、图源不同），两条都必须能下载。
        wh = {**picture("wallhaven", ident="shared").to_dict(), "nsfw": False}
        bt = {**wh, "source": "beauty"}
        policy.register(wh)
        policy.register(bt)
        self.assertEqual(policy.resolve(wh)["source"], "wallhaven")
        self.assertEqual(policy.resolve(bt)["source"], "beauty")
        with self.assertRaises(ValueError):
            policy.resolve({**wh, "url": wh["url"] + "?tampered"})

    def test_providers_require_positive_rights_signal(self):
        for provider, payload in (
            (artic, {"data": [{"image_id": "id", "is_public_domain": False}]}),
            (cleveland, {"data": [{"images": {"web": {"url": "https://example.org/x"}}}]}),
            (openverse, {"results": [{"url": "https://example.org/x", "license": "by-nc"}]}),
        ):
            with patch.object(provider, "http_get", return_value=Mock(json=lambda: payload)):
                self.assertEqual(provider.search("cat")[0], [])
        self.assertFalse(policy.approved({**picture().to_dict(), "origin": "unsplash"}))

    def test_local_api_import_favorite_and_rotation(self):
        from PIL import Image
        path = self.folder / "test.jpg"
        Image.new("RGB", (16, 16)).save(path)
        data = self.client.post("/api/library/import", json={"path": str(self.folder)}).json()
        self.assertEqual(data["imported"], 1)
        row = self.client.get("/api/library").json()["items"][0]
        self.assertEqual(self.client.get("/api/local", params={"path": row["path"]}).status_code, 200)
        self.client.post("/api/library/favorite", params={"record_id": row["id"], "favorite": True})
        self.assertTrue(self.client.get("/api/library").json()["items"][0]["favorite"])
        cfg = self.client.get("/api/rotation").json()
        cfg.update(favorites_only=True, minutes=20)
        self.assertEqual(self.client.post("/api/rotation", json=cfg).json()["minutes"], 20)
        self.client.post("/api/library/delete", params={"record_id": row["id"], "remove_file": True})
        self.assertTrue(path.exists())

    def test_wallhaven_key_unlocks_nsfw_results(self):
        saved = self.client.post("/api/config", json={"wallhaven_api_key": " abc123KEY "}).json()
        self.assertEqual(saved["wallhaven_api_key"], "abc123KEY")
        self.assertEqual(
            wallhaven.auth_headers("https://w.wallhaven.cc/full/ab/x.jpg"),
            {"X-API-Key": "abc123KEY"},
        )
        self.assertEqual(wallhaven.auth_headers("https://example.org/a.jpg"), {})
        response = Mock(status_code=200)
        response.json.return_value = {"data": [], "meta": {"last_page": 1}}
        with patch.object(wallhaven, "http_get", return_value=response) as get:
            wallhaven.search("sexy", purity="nsfw", api_key="abc123KEY")
        self.assertEqual(get.call_args.kwargs["headers"]["X-API-Key"], "abc123KEY")
        self.assertEqual(get.call_args.kwargs["params"]["purity"], "011")
        self.assertIn("-loli", get.call_args.kwargs["params"]["q"])
        self.assertIn("-shota", get.call_args.kwargs["params"]["q"])

        item = WallpaperItem(
            id="abc", source="wallhaven", title="portrait", tags=["sexy", "woman"], nsfw=True,
            thumb="https://th.wallhaven.cc/small/ab/abc.jpg",
            url="https://w.wallhaven.cc/full/ab/wallhaven-abc.jpg",
            page_url="https://wallhaven.cc/w/abc", width=1920, height=1080,
        )
        self.client.post("/api/config", json={"purity": "nsfw", "sources": ["wallhaven"]})
        with patch.object(wallhaven, "search", return_value=([item], 1)) as fetch:
            data = self.search(["wallhaven"], category_id="sexy")
        self.assertEqual(fetch.call_args.kwargs["api_key"], "abc123KEY")
        self.assertEqual(fetch.call_args.kwargs["purity"], "nsfw")
        self.assertEqual(len(data["items"]), 1)
        self.assertTrue(data["items"][0]["nsfw"])
        self.assertEqual(policy.image_source(item.url), "wallhaven")

        untagged = WallpaperItem(
            id="bare", source="wallhaven", title="", tags=[], nsfw=True,
            thumb="https://th.wallhaven.cc/small/ab/bare.jpg",
            url="https://w.wallhaven.cc/full/ab/wallhaven-bare.jpg",
            page_url="https://wallhaven.cc/w/bare", width=1920, height=1080,
        )
        with patch.object(wallhaven, "search", return_value=([untagged], 1)):
            adult = self.search(["wallhaven"], category_id="lingerie")
        self.assertEqual(len(adult["items"]), 1)
        self.client.post("/api/config", json={"purity": "nsfw", "sources": ["beauty"]})
        via_beauty = self.search(["beauty"], category_id="sexy")
        self.assertEqual(via_beauty["items"], [])
        self.assertTrue(via_beauty["errors"])
        plain = WallpaperItem(
            id="plain", source="wallhaven", title="", tags=[], nsfw=False,
            thumb="https://th.wallhaven.cc/small/ab/plain.jpg",
            url="https://w.wallhaven.cc/full/ab/wallhaven-plain.jpg",
            page_url="https://wallhaven.cc/w/plain", width=1920, height=1080,
        )
        self.client.post("/api/config", json={"purity": "sfw", "sources": ["wallhaven"]})
        with patch.object(wallhaven, "search", return_value=([plain], 1)):
            safe = self.search(["wallhaven"], category_id="beauty")
        self.assertEqual(len(safe["items"]), 1)
        self.assertFalse(safe["items"][0]["nsfw"])
        marked = WallpaperItem(
            id="marked", source="wallhaven", title="", tags=[], nsfw=True,
            thumb="https://th.wallhaven.cc/small/ab/marked.jpg",
            url="https://w.wallhaven.cc/full/ab/wallhaven-marked.jpg",
            page_url="https://wallhaven.cc/w/marked", width=1920, height=1080,
        )
        with patch.object(wallhaven, "search", return_value=([marked], 1)):
            blocked = self.search(["wallhaven"], category_id="bikini")
        self.assertEqual(blocked["items"], [])

    def test_nude_uses_wallhaven_instead_of_empty_360(self):
        def fresh(*_args, **_kwargs):
            return [WallpaperItem(
                id="nude1", source="wallhaven", title="", tags=[], nsfw=True,
                thumb="https://th.wallhaven.cc/small/ab/nude1.jpg",
                url="https://w.wallhaven.cc/full/ab/wallhaven-nude1.jpg",
                page_url="https://wallhaven.cc/w/nude1", width=1920, height=1080,
            )], 3

        self.client.post("/api/config", json={
            "purity": "nsfw", "wallhaven_api_key": "abc123KEY", "sources": ["wallhaven", "360", "beauty"],
        })
        with patch.object(wallhaven, "search", side_effect=fresh) as fetch, patch.object(sohu360, "by_category") as browse:
            data = self.search(["wallhaven", "360", "beauty"], category_id="nude")
        self.assertEqual(browse.call_count, 0)
        self.assertGreaterEqual(fetch.call_count, 1)
        self.assertEqual(fetch.call_args.kwargs["categories"], "001")
        self.assertEqual(len(data["items"]), 1)
        self.assertEqual(data["items"][0]["category"], "nude")
        self.assertEqual(data["errors"], [])

    def test_nsfw_save_requires_wallhaven_key(self):
        denied = self.client.post("/api/config", json={"purity": "nsfw", "wallhaven_api_key": "  "})
        self.assertEqual(denied.status_code, 400)
        self.assertIn("API Key", denied.json()["detail"])
        self.assertEqual(self.client.get("/api/config").json()["purity"], "sfw")
        hidden = self.search(["wallhaven"], category_id="nude")
        self.assertEqual(hidden["items"], [])
        self.assertTrue(hidden["errors"])
        saved = self.client.post("/api/config", json={"purity": "nsfw", "wallhaven_api_key": "abc123KEY"})
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(saved.json()["purity"], "nsfw")
        cleared = self.client.post("/api/config", json={"wallhaven_api_key": ""})
        self.assertEqual(cleared.status_code, 400)
        self.assertEqual(self.client.get("/api/config").json()["wallhaven_api_key"], "abc123KEY")
        blocked = self.folder / "not-a-directory"
        blocked.write_text("x", encoding="utf-8")
        denied = self.client.post("/api/config", json={"download_dir": str(blocked)})
        self.assertEqual(denied.status_code, 400)
        self.assertIn("拒绝", denied.json()["detail"])


class ConfigFallbackTests(unittest.TestCase):
    def test_blocked_app_dir_keeps_existing_settings(self):
        root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(root, ignore_errors=True))
        blocked = root / "blocked"
        blocked.mkdir()
        (blocked / "config.json").write_text(
            json.dumps({"purity": "nsfw", "wallhaven_api_key": "keptkey", "source_policy": "trial-2"}),
            encoding="utf-8",
        )
        fallback = root / "fallback"
        fallback.mkdir()
        config._app_dir_cache = None
        self.addCleanup(setattr, config, "_app_dir_cache", None)
        with (
            patch.object(config, "_dir_candidates", return_value=[blocked, fallback]),
            patch.object(config, "_ensure_writable", side_effect=lambda path: path == fallback),
        ):
            chosen = config.app_dir()
            saved = config.save_config({"purity": "nsfw"})
        self.assertEqual(chosen, fallback)
        self.assertEqual(saved["wallhaven_api_key"], "keptkey")
        self.assertEqual(saved["purity"], "nsfw")

    def test_unwritable_download_dir_moves_into_app_data(self):
        root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(root, ignore_errors=True))
        app = root / "app"
        app.mkdir()
        blocked = root / "not-a-directory"
        blocked.write_text("x", encoding="utf-8")
        (app / "config.json").write_text(json.dumps({
            "download_dir": str(blocked),
            "wallhaven_api_key": "keptkey",
            "source_policy": "trial-2",
            "purity": "sfw",
        }), encoding="utf-8")
        config._app_dir_cache = None
        config._writable_download_dir = None
        self.addCleanup(setattr, config, "_app_dir_cache", None)
        self.addCleanup(setattr, config, "_writable_download_dir", None)
        with patch.object(config, "app_dir", return_value=app):
            data = config.load_config()
        self.assertEqual(data["download_dir"], str(app / "Downloads"))
        self.assertEqual(data["wallhaven_api_key"], "keptkey")
        self.assertTrue((app / "Downloads").is_dir())
        saved = json.loads((app / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["download_dir"], str(app / "Downloads"))
        self.assertEqual(saved["wallhaven_api_key"], "keptkey")
