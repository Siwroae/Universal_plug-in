"""离线运行：python -B -m unittest discover -s tests -p test_relevance.py"""

import json
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from src.core.categories import get_category, match_category, public_categories
from src.core.filter import keep_item, score_item, search_text, sort_matches
from src.providers import reddit, sohu360, wallhaven
from src.providers.base import ProviderError, WallpaperItem


def item(title="", *tags, **kwargs):
    return WallpaperItem(
        id=kwargs.pop("id", "fixture"), source=kwargs.pop("source", "artic"),
        title=title, tags=list(tags), thumb="", url="", **kwargs,
    )


class RelevanceTests(unittest.TestCase):
    def test_labelled_queries(self):
        # 每条样本的 accept / reject 均为 [标题, *真实标签]。
        data = json.loads(Path(__file__).with_name("relevance_cases.json").read_text(encoding="utf-8"))
        self.assertEqual(len(data), 10)
        for cid, cases in data.items():
            cat = get_category(cid)
            self.assertIsNotNone(cat)
            self.assertEqual(len({case["keyword"] for case in cases}), 5)
            for case in cases:
                keyword = case["keyword"]
                with self.subTest(category=cid, keyword=keyword):
                    self.assertEqual(search_text(cat, keyword), case["query"])
                    self.assertTrue(keep_item(item(*case["accept"]), cat, keyword))
                    self.assertFalse(keep_item(item(*case["reject"]), cat, keyword))

    def test_public_categories_and_legacy_lookups(self):
        categories = public_categories()
        ids = {c["id"] for c in categories}
        self.assertTrue({"all", "beauty", "sexy", "bikini", "cat", "ocean"} <= ids)
        self.assertTrue(any(c["adult"] for c in categories))
        self.assertTrue(get_category("all")["show_all"])
        for cid in ("beauty", "bikini", "hanfu", "cherry", "anime", "nude", "topless", "breasts", "wet",
                    "beach", "fantasy", "miku", "mecha", "bunny"):
            self.assertIn(cid, ids)
        self.assertFalse(get_category("anime")["adult"])
        self.assertFalse(get_category("miku")["adult"])
        self.assertTrue(get_category("bunny")["adult"])
        self.assertTrue(get_category("fantasy")["anime"])
        self.assertTrue(get_category("hanfu")["wallhaven_categories"].endswith("1"))
        self.assertEqual(get_category("nude")["name"], "人体艺术")
        self.assertEqual(match_category("性感")["id"], "sexy")
        self.assertEqual(match_category("星空")["id"], "starry")
        self.assertIsNone(match_category("帽子"))
        self.assertTrue(all(get_category(cid)["adult"] for cid in ("nude", "topless", "breasts", "wet", "curvy")))
        for cid in ("bing", "cosplay", "game"):
            self.assertIsNotNone(get_category(cid))
            self.assertNotIn(cid, ids)

    def test_default_is_for_retrieval_only(self):
        for cat in (None, get_category("all")):
            self.assertEqual(search_text(cat, "  "), "landscape")
            self.assertTrue(keep_item(item("Vase"), cat, ""))
            self.assertEqual(search_text(cat, "黑色小猫"), "black kitten")
            self.assertTrue(keep_item(item("Black kitten"), cat, "黑色小猫"))
            self.assertFalse(keep_item(item("White kitten"), cat, "黑色小猫"))
            self.assertEqual(search_text(cat, "上海"), "shanghai")
            self.assertEqual(search_text(cat, "青岚镇"), "青岚镇")
            self.assertFalse(keep_item(item("青竹"), cat, "青岚镇"))

    def test_no_id_category_or_url_as_evidence(self):
        candidate = item("White horse", id="cat black", category="cat")
        candidate.url = "https://example.org/black-cat.jpg"
        self.assertFalse(keep_item(candidate, get_category("cat"), ""))
        self.assertFalse(keep_item(candidate, None, "black"))
        self.assertEqual(score_item(candidate, ["cat", "black"]), 0)

    def test_chinese_compounds_and_named_entities(self):
        self.assertEqual(search_text(None, "春天的森林"), "spring forest")
        self.assertEqual(search_text(None, "黑色的猫"), "black cat")
        for cid, match, reject in (
            ("cat", "黑猫", "大熊猫咪咪"), ("dog", "幼犬", "Hot dogs"),
            ("mountain", "阿尔卑斯山", "中山公园"), ("ocean", "海上日出", "上海上空"),
            ("flower", "红花", "花费"), ("starry", "星星", "明星"),
        ):
            with self.subTest(category=cid):
                self.assertTrue(keep_item(item(match), get_category(cid), ""))
                self.assertFalse(keep_item(item(reject), get_category(cid), ""))

    def test_each_condition_can_be_in_a_different_field(self):
        cat = get_category("ocean")
        self.assertEqual(search_text(cat, "日落"), "ocean sunset")
        self.assertTrue(keep_item(item("SUNSET", "sea", "cloud"), cat, "日落 云"))
        for fields in (("Sunset", "cloud"), ("Beach", "cloud"), ("Beach", "sunset")):
            self.assertFalse(keep_item(item(*fields), cat, "日落 云"))
        self.assertFalse(keep_item(item("Milky", "way"), get_category("starry"), ""))

    def test_exclusions_are_always_applied_by_word(self):
        portrait = get_category("portrait")
        for require in (True, False):
            self.assertFalse(keep_item(item("Portrait of Paris", "car"), portrait, "巴黎", require_match=require))
            self.assertTrue(keep_item(item("Portrait of Paris", "carpet"), portrait, "巴黎", require_match=require))
        self.assertTrue(keep_item(item("Blue sea"), get_category("dog"), "red", require_match=False))

    def test_safety_and_word_boundaries(self):
        for text in ("Sussex", "Essex", "Cumulus clouds", "Document", "Skid trail",
                     "Minority", "Orchid", "Cucumber", "18th century"):
            with self.subTest(text=text):
                self.assertTrue(keep_item(item(text), None, ""))
        for text in ("under_age", "young-girl", "littleboy", "Kids", "minor", "未成年", "萝莉", "正太", "幼女"):
            with self.subTest(text=text):
                for mode in ("sfw", "nsfw"):
                    self.assertFalse(keep_item(item("Forest", text), None, "", purity=mode, require_match=False))
        for text in ("NSFW", "nude", "R-18", "18+", "色情", "anime", "漫画", "no_bra", "pornography"):
            with self.subTest(text=text):
                self.assertFalse(keep_item(item("Forest", text), None, "", require_match=False))
        self.assertFalse(keep_item(item("Forest", nsfw=True), None, ""))
        self.assertTrue(keep_item(item("Forest", nsfw=True, source="wallhaven"), None, "", purity="nsfw"))

    def test_ranking_rewards_both_conditions_before_pixels(self):
        cat = get_category("forest")
        partial_keyword = item("Autumn", width=9000, height=9000)
        partial_category = item("Forest", width=8000, height=8000)
        both_tags = item("A path", "forest", "fall", width=4000, height=2000)
        both_title = item("Autumn forest", width=800, height=600)
        bigger = item("Autumn woods", width=1600, height=1200)
        candidates = [partial_keyword, partial_category, both_tags, both_title, bigger]
        self.assertEqual(sort_matches(candidates, cat, "秋天"),
                         [bigger, both_title, both_tags, partial_keyword, partial_category])


class ProviderMetadataTests(unittest.TestCase):
    def test_360_preserves_metadata_without_fabricating_a_title(self):
        rows = sohu360._parse_list({"data": [
            {"url": "https://example.org/1.jpg", "id": "cat"},
            {"url": "https://example.org/2.jpg", "title": "Black", "utag": "Cat"},
        ]})
        self.assertFalse(keep_item(rows[0], None, "360"))
        self.assertTrue(keep_item(rows[1], get_category("cat"), "black"))

    @patch.object(wallhaven, "http_get")
    def test_wallhaven_uses_only_real_metadata(self, get):
        response = Mock(status_code=200)
        response.json.return_value = {"data": [
            {"id": "cat", "path": "https://example.org/1.jpg"},
            {"id": "123", "path": "https://example.org/2.jpg", "title": "Black", "tags": [{"name": "Cat"}]},
        ]}
        get.return_value = response
        rows, _ = wallhaven.search("cat black")
        self.assertEqual(rows[0].tags, [])
        self.assertFalse(keep_item(rows[0], get_category("cat"), ""))
        self.assertTrue(keep_item(rows[1], get_category("cat"), "black"))

    @patch.object(wallhaven, "http_get")
    def test_wallhaven_thumb_keeps_full_frame(self, get):
        response = Mock(status_code=200)
        response.json.return_value = {"data": [{
            "id": "abc",
            "path": "https://w.wallhaven.cc/full/ab/wallhaven-abc.jpg",
            "dimension_x": 2160,
            "dimension_y": 3232,
            "thumbs": {
                "large": "https://th.wallhaven.cc/lg/ab/abc.jpg",
                "original": "https://th.wallhaven.cc/orig/ab/abc.jpg",
                "small": "https://th.wallhaven.cc/small/ab/abc.jpg",
            },
        }], "meta": {"last_page": 1}}
        get.return_value = response
        rows, _ = wallhaven.search("girl")
        self.assertEqual(rows[0].thumb, "https://th.wallhaven.cc/orig/ab/abc.jpg")
        self.assertEqual((rows[0].width, rows[0].height), (2160, 3232))

    @patch.object(reddit, "http_get")
    def test_reddit_uses_only_real_metadata(self, get):
        response = Mock(status_code=200, headers={"content-type": "application/json"})
        response.json.return_value = {"data": {"children": [
            {"data": {"title": "Sunset", "url": "https://i.redd.it/a.jpg"}},
            {"data": {"title": "Sunset", "url": "https://i.redd.it/b.jpg", "link_flair_text": "Ocean"}},
        ]}}
        get.return_value = response
        rows, _ = reddit.search("ocean sunset")
        self.assertTrue(get.call_args.args[0].endswith("/search.json"))
        self.assertEqual(rows[0].tags, [])
        self.assertFalse(keep_item(rows[0], get_category("ocean"), "sunset"))
        self.assertTrue(keep_item(rows[1], get_category("ocean"), "sunset"))

    @patch.object(sohu360, "by_category")
    @patch.object(sohu360, "_request")
    def test_360_avoids_category_fallback(self, request, by_category):
        request.return_value = {"data": [], "errno": "3"}
        by_category.return_value = ([
            item("海景日落", source="360"),
            item("城市夜景", source="360"),
        ], 4)
        rows, last = sohu360.search("海景", page=2)
        self.assertEqual([row.title for row in rows], ["海景日落"])
        self.assertEqual(last, 4)
        by_category.assert_called()
        request.side_effect = ProviderError("offline")
        by_category.side_effect = ProviderError("offline")
        with self.assertRaises(ProviderError):
            sohu360.search("海景")
        by_category.side_effect = None
        by_category.return_value = ([], 1)
        sohu360.search(" ", cid="36")
        by_category.assert_called_with("36", page=1, count=24)


if __name__ == "__main__":
    unittest.main()
