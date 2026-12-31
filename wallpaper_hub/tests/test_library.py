"""图库、下载队列、离线轮换回归测试：无需联网或设置真实桌面。"""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import call, patch

import httpx
from PIL import Image

# config 导入时会创建默认下载目录，必须在导入前隔离用户目录。
_loaded = "src.core.config" in sys.modules
with tempfile.TemporaryDirectory() as _home, patch.object(Path, "home", return_value=Path(_home)), \
        patch.dict(os.environ, LOCALAPPDATA=_home):
    from src.core import config, downloader, health, library, rotation

if not _loaded:
    config.DEFAULTS["download_dir"] = str(Path.home() / "Pictures" / "WallpaperHub")


def image_bytes(fmt="PNG", color="red"):
    stream = io.BytesIO()
    Image.new("RGB", (32, 24), color).save(stream, format=fmt)
    return stream.getvalue()


class LibraryTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root = self.base / "downloads"
        self.root.mkdir()
        self.index = self.base / "app" / "library.json"
        self.backup = self.index.with_suffix(".json.bak")
        self.enterContext(patch.dict(os.environ, LOCALAPPDATA=str(self.base)))
        self.enterContext(patch.object(library, "library_path", return_value=self.index))
        self.enterContext(patch.object(library, "load_config", return_value={"download_dir": str(self.root)}))
        self.proxy = self.enterContext(patch.object(library, "configured_proxy", return_value=None))
        self.health = self.enterContext(patch.object(health, "record"))
        self.current = self.enterContext(patch.object(rotation, "_current_wallpaper", return_value=""))
        self.desktop = self.enterContext(patch.object(rotation, "_set_wallpaper"))
        self.enterContext(patch.object(rotation, "_last_error", ""))
        self.png = image_bytes()
        self.respond = lambda request: httpx.Response(200, content=self.png)
        self.http = self.enterContext(patch.object(
            library, "http_client",
            side_effect=lambda **kw: httpx.Client(transport=httpx.MockTransport(self.respond)),
        ))
        self.item = {
            "source": "openverse", "origin": "met", "id": "42", "title": "作品",
            "url": "https://images.metmuseum.org/42.jpg", "width": 2000,
            "page_url": "https://www.metmuseum.org/art/42", "author": "作者",
            "license": "CC0", "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
            "attribution": "作品 · 作者 · CC0",
        }

    def test_download_validates_dimensions_preserves_credits_and_deduplicates(self):
        row = library.download_one(self.item, "风景")
        self.assertEqual((row["width"], row["height"]), (32, 24))
        self.assertEqual(Path(row["path"]).suffix, ".png")
        self.assertEqual(Path(row["path"]).read_bytes(), self.png)
        for key in ("author", "license", "license_url", "attribution", "origin", "page_url"):
            self.assertEqual(row[key], self.item[key])
        library.set_favorite(row["id"], True)
        cached = library.download_one({**self.item, "source": "met"}, "艺术")
        self.assertTrue(cached["favorite"])
        self.assertEqual(cached["path"], row["path"])
        self.assertEqual(library.load_library(), [cached])
        self.http.assert_called_once()
        self.health.assert_called_once()
        self.assertEqual(self.health.call_args.args[:2], ("openverse", "download"))
        self.assertGreaterEqual(self.health.call_args.args[2], 0)
        self.assertEqual(self.health.call_args.kwargs["error"], "")

    def test_partial_html_truncated_and_lost_connection_never_publish(self):
        def interrupted(request):
            def body():
                yield self.png
                raise httpx.ReadError("连接中断")

            return httpx.Response(200, content=body())

        for response in (
            lambda r: httpx.Response(200, content=b""),
            lambda r: httpx.Response(200, content=b"<html>oops</html>", headers={"Content-Type": "image/png"}),
            lambda r: httpx.Response(200, content=image_bytes("JPEG")[:-8]),
            lambda r: httpx.Response(200, content=self.png[:-4]),
            lambda r: httpx.Response(206, content=self.png),
            lambda r: httpx.Response(200, content=self.png, headers={"Content-Length": "5000"}),
            interrupted,
        ):
            with self.subTest(response=response):
                self.respond = response
                with self.assertRaises(RuntimeError):
                    library.download_one(self.item, "下载")
                self.assertTrue(self.health.call_args.kwargs["error"])
                self.assertFalse(any(p.is_file() for p in self.root.rglob("*")))
                self.assertEqual(library.load_library(), [])
        self.assertEqual(self.health.call_count, 7)

    def test_proxy_fallback_records_one_real_result(self):
        self.proxy.return_value = "http://proxy.invalid"
        responses = iter([b"invalid", self.png])
        self.respond = lambda request: httpx.Response(200, content=next(responses))
        library.download_one(self.item, "下载")
        self.assertEqual([c.kwargs["proxy"] for c in self.http.call_args_list], [True, None])
        self.health.assert_called_once()
        self.assertFalse(self.health.call_args.kwargs["error"])

    def test_corrupt_existing_file_is_not_success_and_no_unrelated_overwrite(self):
        folder = library.classify_folder("下载")
        unrelated = folder / "met_42.png"
        unrelated.write_bytes(image_bytes(color="blue"))
        row = library.download_one(self.item, "下载")
        target = Path(row["path"])
        self.assertNotEqual(target, unrelated)
        self.assertEqual(unrelated.read_bytes(), image_bytes(color="blue"))
        library.set_favorite(row["id"], True)
        target.write_bytes(b"broken")
        self.respond = lambda r: httpx.Response(500)
        with self.assertRaises(RuntimeError):
            library.download_one(self.item, "下载")
        self.assertEqual(target.read_bytes(), b"broken")
        self.respond = lambda r: httpx.Response(200, content=self.png)
        fixed = library.download_one(self.item, "下载")
        self.assertEqual(Path(fixed["path"]).read_bytes(), self.png)
        self.assertTrue(fixed["favorite"])
        library.delete_record(fixed["id"], remove_file=True)
        self.assertFalse(Path(fixed["path"]).exists())
        self.assertTrue(unrelated.exists())

    def test_failed_index_commit_keeps_previous_index_and_cleans_new_files(self):
        library.save_library([{"id": "old"}])
        with patch.object(library.os, "replace", side_effect=OSError("不可写")):
            with self.assertRaises(OSError):
                library.download_one(self.item, "下载")
        self.assertTrue(self.health.call_args.kwargs["error"])
        self.assertEqual(library.load_library(), [{"id": "old"}])
        self.assertFalse(any(p.is_file() for p in self.root.rglob("*")))
        self.assertFalse(list(self.base.rglob("*.part")))

    def test_large_index_recovers_latest_snapshot_and_keeps_corrupt_original(self):
        library.save_library([{"id": str(i)} for i in range(2001)])
        library._upsert({"id": "last"})
        library.set_favorite("0", True)
        rows = library.load_library()
        self.assertEqual(len(rows), 2002)
        self.assertEqual(json.loads(self.backup.read_text(encoding="utf-8")), rows)
        self.index.write_bytes(b"bad json")
        self.assertEqual(library.load_library(), rows)
        self.assertEqual(next(self.base.rglob("*.corrupt")).read_bytes(), b"bad json")
        self.assertEqual(json.loads(self.index.read_text(encoding="utf-8")), rows)
        self.index.unlink()
        self.assertEqual(library.load_library(), rows)

    def test_no_valid_backup_rebuilds_non_destructively(self):
        library.save_library([])
        self.index.write_bytes(b"{}")
        self.backup.write_bytes(b"[null]")
        valid = self.root / "user.png"
        valid.write_bytes(self.png)
        (self.root / "bad.jpg").write_bytes(b"truncated")
        (self.root / "unfinished.part").write_bytes(self.png)
        row, = library.load_library()
        self.assertEqual(row["path"], str(valid))
        self.assertEqual(len(list(self.base.rglob("*.corrupt"))), 2)
        library.set_favorite(row["id"], True)
        self.assertEqual(library.rebuild_library()["imported"], 0)
        self.assertTrue(library.load_library()[0]["favorite"])
        library.delete_record(row["id"], remove_file=True)
        self.assertEqual(valid.read_bytes(), self.png)

    def test_delete_removes_managed_file_left_in_previous_data_dir(self):
        old = self.base / "app" / "Downloads" / "old.png"
        old.parent.mkdir(parents=True)
        old.write_bytes(self.png)
        library.save_library([{
            "id": "wallhaven:old",
            "source": "wallhaven",
            "managed": True,
            "path": str(old),
        }])
        library.delete_record("wallhaven:old", remove_file=True)
        self.assertFalse(old.exists())
        self.assertEqual(library.load_library(), [])

    def test_library_sizes_follow_the_file_on_disk(self):
        path = self.root / "portrait.png"
        Image.new("RGB", (20, 40), "blue").save(path)
        library.save_library([{
            "id": "local:portrait",
            "source": "local",
            "path": str(path),
            "width": 1920,
            "height": 1080,
        }])
        row, = library.refresh_library_sizes(library.load_library())
        self.assertEqual((row["width"], row["height"]), (20, 40))
        saved, = library.load_library()
        self.assertEqual((saved["width"], saved["height"]), (20, 40))

    def test_import_is_recursive_idempotent_and_preserves_external_files(self):
        folder = self.base / "external"
        (folder / "child").mkdir(parents=True)
        paths = [folder / "same.png", folder / "child" / "same.png"]
        for path in paths:
            path.write_bytes(self.png)
        (folder / "broken.jpg").write_bytes(b"no")
        result = library.import_folder(str(folder))
        self.assertEqual((result["imported"], result["failed"]), (2, 1))
        rows = library.load_library()
        self.assertEqual({row["path"] for row in rows}, set(map(str, paths)))
        self.assertEqual(library.import_folder(str(folder))["skipped"], 2)
        for row in rows:
            library.delete_record(row["id"], remove_file=True)
        self.assertEqual(library.load_library(), [])
        library.save_library([{"id": "stale", "source": "met", "managed": True, "path": str(paths[0])}])
        library.delete_record("stale", remove_file=True)
        for path in paths:
            self.assertEqual(path.read_bytes(), self.png)
        with self.assertRaises(ValueError):
            library.import_folder("")

    def test_concurrent_download_delete_favorite_no_lost_updates(self):
        library.save_library([{"id": "remove"}, {"id": "keep"}])
        with ThreadPoolExecutor(max_workers=8) as pool:
            tasks = [pool.submit(library.download_one, {**self.item, "id": str(i % 5)}, str(i))
                     for i in range(15)]
            tasks.append(pool.submit(library.delete_record, "remove"))
            tasks.append(pool.submit(library.set_favorite, "keep", True))
            for task in tasks:
                task.result(timeout=10)
        rows = library.load_library()
        self.assertEqual(len(rows), 6)
        self.assertTrue(next(row["favorite"] for row in rows if row["id"] == "keep"))
        self.assertEqual(self.http.call_count, 5)
        self.assertEqual(len(list(self.root.rglob("*.png"))), 5)

    def test_queue_retries_only_failed_jobs_once_with_original_category(self):
        for name, value in (("_failed", []), ("_seen", set()), ("_session", downloader._session.copy())):
            self.enterContext(patch.object(downloader, name, value))
        calls = []
        failures = set(range(1, 8))

        def download(item, category):
            calls.append((item["id"], category))
            if int(item["id"]) in failures:
                raise RuntimeError("失败")

        def wait_idle():
            with downloader._cv:
                self.assertTrue(downloader._cv.wait_for(lambda: not downloader.status()["busy"], timeout=5))
                return downloader.status()

        with patch.object(downloader, "download_one", side_effect=download):
            jobs = [{**self.item, "id": str(i)} for i in range(8)]
            downloader.enqueue(jobs + [jobs[0]], "原分类")
            first = wait_idle()
            self.assertEqual((first["total"], first["done"], first["failed"]), (8, 1, 7))
            self.assertEqual(len(first["errors"]), 7)
            self.assertTrue(all("openverse:" in error for error in first["errors"]))
            failures.clear()
            calls.clear()
            downloader.retry_failed()
            downloader.retry_failed()
            retried = wait_idle()
            self.assertEqual((retried["done"], retried["failed"], retried["errors"]), (7, 0, []))
            self.assertCountEqual(calls, [(str(i), "原分类") for i in range(1, 8)])
            self.assertEqual(retried["finish_id"], first["finish_id"] + 1)

    def test_rotation_favorites_skips_bad_files_and_restores_previous(self):
        external = self.base / "previous.png"
        external.write_bytes(self.png)
        a, b = self.root / "A.png", self.root / "B.png"
        a.write_bytes(self.png)
        b.write_bytes(image_bytes(color="blue"))
        bad = self.root / "bad.png"
        bad.write_bytes(b"oops")
        library.save_library([
            {"id": "missing", "path": str(self.root / "missing"), "favorite": True},
            {"id": "broken", "path": str(bad), "favorite": True},
            {"id": "a", "path": str(a)}, {"id": "b", "path": str(b), "favorite": True},
        ])
        self.assertFalse(rotation.get_settings()["enabled"])
        rotation.configure(False, 5, 22, 6, True)
        self.current.return_value = str(external)
        self.assertEqual(rotation.next_wallpaper()["id"], "b")
        self.current.return_value = ""
        self.assertTrue(rotation.get_settings()["can_restore"])
        self.assertEqual(rotation.restore()["path"], str(external))
        library.apply_desktop_wallpaper(str(a))
        self.desktop.side_effect = ValueError("系统拒绝")
        with self.assertRaises(ValueError):
            rotation.next_wallpaper()
        self.desktop.side_effect = None
        self.assertEqual(rotation.restore()["path"], str(external))
        self.assertEqual(self.desktop.call_args_list, [
            call(str(b)), call(str(external)), call(str(a)), call(str(b)), call(str(external)),
        ])
        library.set_favorite("b", False)
        with self.assertRaisesRegex(ValueError, "收藏"):
            rotation.next_wallpaper()
        rotation.configure(False, 5, 22, 6, False)
        self.assertEqual([rotation.next_wallpaper()["id"] for _ in range(3)], ["a", "b", "a"])
        self.http.assert_not_called()

    def test_scheduler_is_singleton_and_obeys_overnight_hours(self):
        with patch.object(rotation, "_worker", None), patch.object(rotation.threading, "Thread") as thread:
            rotation.start()
            rotation.start()
            thread.return_value.start.assert_called_once()
        with self.assertRaises(ValueError):
            rotation.configure(True, 0, 0, 24, False)
        self.assertTrue(rotation._active(23, 22, 6))
        self.assertTrue(rotation._active(0, 22, 6))
        self.assertFalse(rotation._active(6, 22, 6))
        self.assertFalse(rotation._active(7, 8, 18))
        self.assertTrue(rotation._active(12, 0, 0))
        rotation.configure(True, 5, 22, 6, False)
        # 启用后先换一张；21:59 不在时段内则等一分钟，22:00 再换。用 BaseException 退出常驻循环。
        with patch.object(rotation._cv, "wait", side_effect=[False, False, KeyboardInterrupt]) as wait, \
                patch.object(rotation.time, "localtime", side_effect=[
                    type("Clock", (), {"tm_hour": 22}),
                    type("Clock", (), {"tm_hour": 21}),
                    type("Clock", (), {"tm_hour": 22}),
                ]), patch.object(rotation, "next_wallpaper") as change:
            with self.assertRaises(KeyboardInterrupt):
                rotation._run()
            self.assertEqual(wait.call_args_list, [call(300), call(60), call(300)])
            self.assertEqual(change.call_count, 2)
            self.desktop.assert_not_called()


class WallpaperSetTests(unittest.TestCase):
    def test_direct_success_skips_powershell(self):
        with patch.object(rotation, "_desktop_changed", return_value=True), \
                patch.object(rotation.subprocess, "run") as run:
            rotation._set_wallpaper(r"C:\a.jpg")
        run.assert_not_called()

    def test_denied_direct_call_uses_powershell_without_embedding_path(self):
        with patch.object(rotation, "_desktop_changed", return_value=False), \
                patch.object(rotation.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)) as run:
            rotation._set_wallpaper(r"C:\a.jpg")
        args = run.call_args.args[0]
        self.assertTrue(str(args[0]).lower().endswith("powershell.exe"))
        self.assertEqual(run.call_args.kwargs["env"]["WALLPAPER_HUB_PATH"], r"C:\a.jpg")
        self.assertNotIn(r"C:\a.jpg", " ".join(str(part) for part in args[1:]))

    def test_powershell_failure_is_reported(self):
        failed = subprocess.CompletedProcess([], 3, stderr="Access is denied")
        with patch.object(rotation, "_desktop_changed", return_value=False), \
                patch.object(rotation.subprocess, "run", return_value=failed):
            with self.assertRaisesRegex(ValueError, "Access is denied"):
                rotation._set_wallpaper(r"C:\a.jpg")


if __name__ == "__main__":
    unittest.main()
