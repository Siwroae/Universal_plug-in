"""壁纸收藏、分组和分组轮换。"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

_home = tempfile.TemporaryDirectory()
_env = patch.dict(os.environ, LOCALAPPDATA=_home.name)
_env.start()

from src.core import config, favorites, library, policy, rotation  # noqa: E402


def _image(path: Path) -> None:
    Image.new("RGB", (32, 24), "navy").save(path, format="PNG")


class FavoriteTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(config, "app_dir", return_value=self.base))
        self.enterContext(patch.object(favorites, "app_dir", return_value=self.base))
        self.enterContext(patch.object(library, "library_path", return_value=self.base / "library.json"))
        self.enterContext(patch.object(rotation, "_state_path", return_value=self.base / "rotation.json"))
        self.enterContext(patch.object(favorites, "adult_allowed", return_value=False))
        self.item = {
            "id": "abc",
            "source": "wallhaven",
            "origin": "wallhaven",
            "title": "sea",
            "thumb": "https://th.wallhaven.cc/orig/ab/abc.jpg",
            "url": "https://w.wallhaven.cc/full/ab/wallhaven-abc.jpg",
            "page_url": "https://wallhaven.cc/w/abc",
            "width": 1920,
            "height": 1080,
            "tags": ["sea"],
            "nsfw": False,
        }

    def test_favorite_group_and_rotation_use_local_file(self):
        saved = favorites.add(self.item)
        self.assertEqual(saved["id"], "wallhaven:abc")
        group = favorites.create_group("夜景")
        favorites.set_groups(saved["id"], [group["id"]])
        favorites.configure_rotation(group["id"], True, 15, 0, 24)
        self.assertEqual(favorites.active_rotation()["id"], group["id"])

        local = self.base / "sea.png"
        _image(local)
        with patch.object(favorites, "ensure_local", return_value={**saved, "path": str(local), "downloaded": True}), \
                patch.object(rotation, "_set_wallpaper"), \
                patch.object(rotation, "_current_wallpaper", return_value=""):
            changed = rotation.next_wallpaper()
        self.assertEqual(changed["path"], str(local))

        admitted = favorites.admit(saved)
        self.assertEqual(admitted["id"], "abc")
        self.assertEqual(policy.resolve(admitted)["url"], self.item["url"])

        from src.api import routes
        with patch.object(favorites, "ensure_local", return_value={**saved, "path": str(local), "downloaded": True}), \
                patch.object(routes, "apply_desktop_wallpaper") as apply:
            result = routes.set_favorite_desktop(saved["id"])
            fallback = routes.set_desktop(routes.SetWallpaperBody(item=saved))
        self.assertEqual(result["path"], str(local))
        self.assertEqual(fallback["path"], str(local))
        self.assertEqual(apply.call_count, 2)

        favorites.remove(saved["id"])
        self.assertEqual(favorites.snapshot()["items"], [])

    def test_default_group_cannot_be_deleted_and_nsfw_stays_hidden(self):
        with self.assertRaisesRegex(ValueError, "默认收藏"):
            favorites.delete_group("default")
        hidden = {**self.item, "id": "nsfw1", "nsfw": True}
        with patch.object(favorites, "adult_allowed", return_value=True):
            favorites.add(hidden)
        self.assertEqual(favorites.snapshot()["items"], [])


if __name__ == "__main__":
    unittest.main()
