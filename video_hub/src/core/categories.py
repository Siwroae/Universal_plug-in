"""短视频分类：中英文检索词与 YouTube 公开订阅源。"""

from __future__ import annotations

from typing import Any


def _c(
    cid: str,
    name: str,
    group: str,
    *,
    queries: list[str],
    youtube_channels: list[str] | None = None,
    pinned: bool = False,
    show_all: bool = False,
    adult: bool = False,
) -> dict[str, Any]:
    return {
        "id": cid,
        "name": name,
        "group": group,
        "queries": queries,
        "youtube_channels": youtube_channels or [],
        "pinned": pinned,
        "show_all": show_all,
        "adult": adult,
    }


CATEGORIES: list[dict[str, Any]] = [
    _c(
        "all",
        "推荐",
        "发现",
        queries=["shorts", "short video", "viral short", "funny clip"],
        youtube_channels=[
            "UCX6OQ3DkcsbYNE6H8uQQuVA",  # MrBeast
            "UC-lHJZR3Gqxm24_Vd_AJ5Yw",  # PewDiePie
            "UCq-Fj5jknLsUf-MWSy4_brA",  # T-Series
            "UCRijo3ddMTht_IHyNSNXpNQ",  # Dude Perfect
            "UCBJycsmduvYEL83R_U4JriQ",  # MKBHD
            "UCYl4FAoxtmUTm5WuW4iQ3ow",  # Mark Rober
            "UCvK4bOhULCpmTKYKgNzt5Ng",  # Yes Theory
            "UCXuqSBlHAE6Xw-yeJA0Tunw",  # Linus Tech Tips
            "UCHnyfMqiRRG1u-2MsSQLbXA",  # Veritasium
            "UC0v-tlzsn0QZwJnkiaUSJVQ",  # FBE / React
            "UCY30JRSgfhYXA6i6xX1erWg",  # Smosh
            "UC5l7Romxjd6W1fQZkF5YOoA",  # Ryan Trahan
            "UCaWd5_7JhbQBe4dknZhsHJg",  # WatchMojo
            "UC295-Dw_tDNtPLVvd0E9UjA",  # 5-Minute Crafts
            "UCDVYQ4Zhbm3S2dlz7P1GBDg",  # NFL
            "UCWJ2lWNubArHWmf3FtHqc9A",  # NBA
            "UCblfuW_4rakIf2h6aqANefA",  # Red Bull
            "UCJ5v_MCY6GNUBTO8-D3XoAg",  # WWE
            "UCAuUUnT6oDeKwE6v1NGQxug",  # TED
            "UC-9-kyTW8ZkZNDHQJ6FgpwQ",  # YouTube Music
        ],
        pinned=True,
        show_all=True,
    ),
    _c(
        "funny",
        "搞笑",
        "生活",
        queries=["funny shorts", "comedy short", "prank", "stand up clip"],
        youtube_channels=[
            "UCY30JRSgfhYXA6i6xX1erWg",
            "UC0v-tlzsn0QZwJnkiaUSJVQ",
            "UCX6OQ3DkcsbYNE6H8uQQuVA",
            "UCRijo3ddMTht_IHyNSNXpNQ",
            "UCaWd5_7JhbQBe4dknZhsHJg",
            "UC5l7Romxjd6W1fQZkF5YOoA",
            "UC-lHJZR3Gqxm24_Vd_AJ5Yw",
            "UCvK4bOhULCpmTKYKgNzt5Ng",
            "UC295-Dw_tDNtPLVvd0E9UjA",
            "UCJ5v_MCY6GNUBTO8-D3XoAg",
            "UCYl4FAoxtmUTm5WuW4iQ3ow",
            "UCq-Fj5jknLsUf-MWSy4_brA",
        ],
    ),
    _c(
        "food",
        "美食",
        "生活",
        queries=["food shorts", "cooking short", "recipe", "street food"],
        youtube_channels=[
            "UCJFp8uSYCjXOMnkUyb3CQ3Q",  # Tasty
            "UC8C7QbrJjT01yyLbh8T57Sg",  # First We Feast-ish fallback
            "UCpSgg_ECBj25s9bHZ0DkEsg",  # Preppy Kitchen-ish
            "UCX6OQ3DkcsbYNE6H8uQQuVA",
            "UC295-Dw_tDNtPLVvd0E9UjA",
            "UCaWd5_7JhbQBe4dknZhsHJg",
            "UCAuUUnT6oDeKwE6v1NGQxug",
            "UCvK4bOhULCpmTKYKgNzt5Ng",
            "UCY30JRSgfhYXA6i6xX1erWg",
            "UC5l7Romxjd6W1fQZkF5YOoA",
            "UCYl4FAoxtmUTm5WuW4iQ3ow",
            "UCXuqSBlHAE6Xw-yeJA0Tunw",
        ],
    ),
    _c(
        "travel",
        "旅行",
        "生活",
        queries=["travel shorts", "travel vlog", "city walk", "nature drone"],
        youtube_channels=[
            "UCAuUUnT6oDeKwE6v1NGQxug",
            "UCvK4bOhULCpmTKYKgNzt5Ng",
            "UCYl4FAoxtmUTm5WuW4iQ3ow",
            "UCHnyfMqiRRG1u-2MsSQLbXA",
            "UCblfuW_4rakIf2h6aqANefA",
            "UCX6OQ3DkcsbYNE6H8uQQuVA",
            "UC5l7Romxjd6W1fQZkF5YOoA",
            "UCBJycsmduvYEL83R_U4JriQ",
            "UCXuqSBlHAE6Xw-yeJA0Tunw",
            "UCRijo3ddMTht_IHyNSNXpNQ",
            "UCY30JRSgfhYXA6i6xX1erWg",
            "UCaWd5_7JhbQBe4dknZhsHJg",
        ],
    ),
    _c(
        "pets",
        "萌宠",
        "生活",
        queries=["cute animals shorts", "pets short", "cat video", "dog video"],
        youtube_channels=[
            "UC9obdDRxQkmn_4YpcBMTYLw",
            "UCX6OQ3DkcsbYNE6H8uQQuVA",
            "UCY30JRSgfhYXA6i6xX1erWg",
            "UC0v-tlzsn0QZwJnkiaUSJVQ",
            "UCRijo3ddMTht_IHyNSNXpNQ",
            "UC295-Dw_tDNtPLVvd0E9UjA",
            "UCaWd5_7JhbQBe4dknZhsHJg",
            "UC5l7Romxjd6W1fQZkF5YOoA",
            "UCvK4bOhULCpmTKYKgNzt5Ng",
            "UCAuUUnT6oDeKwE6v1NGQxug",
            "UCYl4FAoxtmUTm5WuW4iQ3ow",
            "UC-lHJZR3Gqxm24_Vd_AJ5Yw",
        ],
    ),
    _c(
        "music",
        "音乐",
        "娱乐",
        queries=["music shorts", "official music video", "dance music", "live performance"],
        youtube_channels=[
            "UC-9-kyTW8ZkZNDHQJ6FgpwQ",
            "UCq-Fj5jknLsUf-MWSy4_brA",
            "UCX6OQ3DkcsbYNE6H8uQQuVA",
            "UCAuUUnT6oDeKwE6v1NGQxug",
            "UCaWd5_7JhbQBe4dknZhsHJg",
            "UCY30JRSgfhYXA6i6xX1erWg",
            "UC0v-tlzsn0QZwJnkiaUSJVQ",
            "UCJ5v_MCY6GNUBTO8-D3XoAg",
            "UCblfuW_4rakIf2h6aqANefA",
            "UCRijo3ddMTht_IHyNSNXpNQ",
            "UC5l7Romxjd6W1fQZkF5YOoA",
            "UCXuqSBlHAE6Xw-yeJA0Tunw",
        ],
    ),
    _c(
        "dance",
        "舞蹈",
        "娱乐",
        queries=["dance shorts", "dance video", "choreography", "street dance"],
        youtube_channels=[
            "UC-9-kyTW8ZkZNDHQJ6FgpwQ",
            "UCq-Fj5jknLsUf-MWSy4_brA",
            "UCY30JRSgfhYXA6i6xX1erWg",
            "UC0v-tlzsn0QZwJnkiaUSJVQ",
            "UCX6OQ3DkcsbYNE6H8uQQuVA",
            "UCRijo3ddMTht_IHyNSNXpNQ",
            "UCJ5v_MCY6GNUBTO8-D3XoAg",
            "UCaWd5_7JhbQBe4dknZhsHJg",
            "UC5l7Romxjd6W1fQZkF5YOoA",
            "UCvK4bOhULCpmTKYKgNzt5Ng",
            "UC295-Dw_tDNtPLVvd0E9UjA",
            "UCblfuW_4rakIf2h6aqANefA",
        ],
    ),
    _c(
        "game",
        "游戏",
        "娱乐",
        queries=["gaming shorts", "game clip", "gameplay highlight", "esports"],
        youtube_channels=[
            "UC-lHJZR3Gqxm24_Vd_AJ5Yw",
            "UCXuqSBlHAE6Xw-yeJA0Tunw",
            "UCBJycsmduvYEL83R_U4JriQ",
            "UCX6OQ3DkcsbYNE6H8uQQuVA",
            "UCY30JRSgfhYXA6i6xX1erWg",
            "UCRijo3ddMTht_IHyNSNXpNQ",
            "UCHnyfMqiRRG1u-2MsSQLbXA",
            "UC5l7Romxjd6W1fQZkF5YOoA",
            "UCYl4FAoxtmUTm5WuW4iQ3ow",
            "UCvK4bOhULCpmTKYKgNzt5Ng",
            "UC0v-tlzsn0QZwJnkiaUSJVQ",
            "UCaWd5_7JhbQBe4dknZhsHJg",
        ],
    ),
    _c(
        "sport",
        "体育",
        "运动",
        queries=["sports shorts", "highlight", "football clip", "basketball dunk"],
        youtube_channels=[
            "UCRijo3ddMTht_IHyNSNXpNQ",
            "UCDVYQ4Zhbm3S2dlz7P1GBDg",
            "UCWJ2lWNubArHWmf3FtHqc9A",
            "UCblfuW_4rakIf2h6aqANefA",
            "UCJ5v_MCY6GNUBTO8-D3XoAg",
            "UCX6OQ3DkcsbYNE6H8uQQuVA",
            "UCYl4FAoxtmUTm5WuW4iQ3ow",
            "UCvK4bOhULCpmTKYKgNzt5Ng",
            "UCaWd5_7JhbQBe4dknZhsHJg",
            "UC5l7Romxjd6W1fQZkF5YOoA",
            "UCY30JRSgfhYXA6i6xX1erWg",
            "UCAuUUnT6oDeKwE6v1NGQxug",
        ],
    ),
    _c(
        "tech",
        "科技",
        "知识",
        queries=["tech shorts", "gadget review", "unboxing", "science clip"],
        youtube_channels=[
            "UCBJycsmduvYEL83R_U4JriQ",
            "UCXuqSBlHAE6Xw-yeJA0Tunw",
            "UCHnyfMqiRRG1u-2MsSQLbXA",
            "UCYl4FAoxtmUTm5WuW4iQ3ow",
            "UCAuUUnT6oDeKwE6v1NGQxug",
            "UCX6OQ3DkcsbYNE6H8uQQuVA",
            "UCvK4bOhULCpmTKYKgNzt5Ng",
            "UCaWd5_7JhbQBe4dknZhsHJg",
            "UC5l7Romxjd6W1fQZkF5YOoA",
            "UCRijo3ddMTht_IHyNSNXpNQ",
            "UCY30JRSgfhYXA6i6xX1erWg",
            "UC-lHJZR3Gqxm24_Vd_AJ5Yw",
        ],
    ),
    _c(
        "fashion",
        "时尚",
        "生活",
        queries=["fashion shorts", "style lookbook", "outfit", "makeup short"],
        youtube_channels=[
            "UC295-Dw_tDNtPLVvd0E9UjA",
            "UC-9-kyTW8ZkZNDHQJ6FgpwQ",
            "UCBJycsmduvYEL83R_U4JriQ",
            "UCY30JRSgfhYXA6i6xX1erWg",
            "UC0v-tlzsn0QZwJnkiaUSJVQ",
            "UCaWd5_7JhbQBe4dknZhsHJg",
            "UCX6OQ3DkcsbYNE6H8uQQuVA",
            "UC5l7Romxjd6W1fQZkF5YOoA",
            "UCvK4bOhULCpmTKYKgNzt5Ng",
            "UCAuUUnT6oDeKwE6v1NGQxug",
            "UCXuqSBlHAE6Xw-yeJA0Tunw",
            "UCYl4FAoxtmUTm5WuW4iQ3ow",
        ],
    ),
    _c(
        "life",
        "日常",
        "生活",
        queries=["daily vlog shorts", "day in the life", "lifestyle", "routine"],
        youtube_channels=[
            "UCvK4bOhULCpmTKYKgNzt5Ng",
            "UC5l7Romxjd6W1fQZkF5YOoA",
            "UCYl4FAoxtmUTm5WuW4iQ3ow",
            "UCX6OQ3DkcsbYNE6H8uQQuVA",
            "UCY30JRSgfhYXA6i6xX1erWg",
            "UCXuqSBlHAE6Xw-yeJA0Tunw",
            "UCBJycsmduvYEL83R_U4JriQ",
            "UCAuUUnT6oDeKwE6v1NGQxug",
            "UCRijo3ddMTht_IHyNSNXpNQ",
            "UC0v-tlzsn0QZwJnkiaUSJVQ",
            "UCaWd5_7JhbQBe4dknZhsHJg",
            "UCHnyfMqiRRG1u-2MsSQLbXA",
        ],
    ),
    _c(
        "mature",
        "限制级",
        "其它",
        queries=["adult", "erotica", "explicit"],
        adult=True,
    ),
]


def public_categories(purity: str = "sfw") -> list[dict[str, Any]]:
    nsfw = purity == "nsfw"
    return [
        {
            "id": c["id"],
            "name": c["name"],
            "group": c["group"],
            "pinned": bool(c.get("pinned")),
            "show_all": bool(c.get("show_all")),
            "adult": bool(c.get("adult")),
        }
        for c in CATEGORIES
        if nsfw or not c.get("adult")
    ]


def get_category(category_id: str) -> dict[str, Any] | None:
    for item in CATEGORIES:
        if item["id"] == category_id:
            return item
    return None


def category_query(cat: dict[str, Any] | None, keyword: str, purity: str = "sfw", page: int = 1) -> str:
    extra = keyword.strip()
    if extra:
        return extra
    if not cat:
        return "shorts"
    queries = list(cat.get("queries") or [])
    if not queries:
        return str(cat.get("name") or "shorts")
    if purity == "nsfw" and cat.get("adult"):
        return str(queries[0])
    idx = (max(1, page) - 1) % len(queries)
    return str(queries[idx])


# 哔哩哔哩只吃中文检索词：分类 id -> 中文词，别把上面的英文 queries 丢给 B 站。
BILIBILI_QUERIES: dict[str, str] = {
    "all": "热门",
    "funny": "搞笑",
    "food": "美食",
    "travel": "旅行",
    "pets": "萌宠",
    "music": "音乐",
    "dance": "舞蹈",
    "game": "游戏",
    "sport": "体育",
    "tech": "科技",
    "fashion": "时尚",
    "life": "日常",
}


def bilibili_query(cat_id: str, keyword: str = "") -> str:
    """返回给 B 站搜索用的中文词：用户关键词优先，其次按分类取中文词。"""
    extra = (keyword or "").strip()
    if extra:
        return extra
    return BILIBILI_QUERIES.get((cat_id or "").strip(), BILIBILI_QUERIES["all"])
