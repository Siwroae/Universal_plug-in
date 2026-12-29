"""以来源的标题和标签为依据，进行安全过滤、双语检索与精排。"""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from typing import Any, Iterable

from src.core.categories import CATEGORIES
from src.providers.base import WallpaperItem

BANNED_TERMS = (
    "loli",
    "shota",
    "lolicon",
    "shotacon",
    "child",
    "children",
    "underage",
    "under_age",
    "underaged",
    "under aged",
    "kid",
    "kids",
    "toddler",
    "toddlers",
    "infant",
    "infants",
    "baby",
    "babies",
    "preteen",
    "preteens",
    "young_girl",
    "little_girl",
    "little_boy",
    "childhood",
    "minor",
    "minors",
    "小学生",
    "幼女",
    "正太",
    "萝莉",
    "未成年",
)

NSFW_TERMS = (
    "nsfw",
    "nude",
    "nudes",
    "nudity",
    "naked",
    "explicit",
    "porn",
    "porno",
    "pornography",
    "pornographic",
    "hentai",
    "uncensored",
    "nipples",
    "nipple",
    "pussy",
    "penis",
    "sex",
    "sexual",
    "cum",
    "ahegao",
    "r18",
    "r-18",
    "18+",
    "18 plus",
    "erotic",
    "erotica",
    "topless",
    "bottomless",
    "no_bra",
    "nobra",
    "aftersex",
    "spread_legs",
    "裸体",
    "色情",
    "无码",
    "露点",
)

BOORU_EXCLUDE = (
    "-loli",
    "-shota",
    "-child",
    "-underage",
    "-lolicon",
    "-shotacon",
)

BOORU_SFW_EXCLUDE = (
    "-nude",
    "-sex",
    "-pussy",
    "-penis",
    "-explicit",
    "-uncensored",
    "-nipples",
)

ANIME_TERMS = (
    "anime",
    "manga",
    "hentai",
    "waifu",
    "1girl",
    "2girls",
    "vocaloid",
    "hololive",
    "pixiv",
    "anime girl",
    "anime landscape",
    "二次元",
    "动漫",
    "漫画",
)

ANIME_SOURCES = {"safebooru", "zerochan", "animepictures", "konachan", "yandere", "xbooru", "tbib"}

# 安全模式不请求这些以成人为主的源
NSFW_ONLY_SOURCES: set[str] = set()
# 成人模式不请求这些几乎只有安全图的源
SFW_ONLY_SOURCES = {
    "bing",
    "artic",
    "cleveland",
    "flickr",
    "nasa",
    "wikimedia",
    "peapix",
    "met",
    "picsum",
    "openverse",
}


def normalize_purity(raw: str | None) -> str:
    value = str(raw or "sfw").strip().lower()
    if value in {"nsfw", "all", "sketchy", "adult", "explicit"}:
        return "nsfw"
    return "sfw"


_HAN = re.compile(r"[\u3400-\u9fff]+")


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "").casefold()
    text = _HAN.sub(r" \g<0> ", text)
    return re.sub(r"[\W_]+", " ", text.replace("18+", "18 plus ")).strip()


def item_blob(item: WallpaperItem) -> str:
    # 字段间保留硬边界，避免两个无关标签拼成一个短语。首行始终是标题。
    return "\n".join(_norm(str(p or "")) for p in (item.title, *item.tags))


@lru_cache(maxsize=512)
def _pattern(terms: tuple[str, ...]) -> re.Pattern[str]:
    alternatives = []
    for term in terms:
        text = _norm(term)
        if not text:
            continue
        if _HAN.fullmatch(text) and (len(text) > 1 or text in {"猫", "狗"}):
            # 上海上空、熊猫、猫头鹰、热狗等不能被分类短词命中。
            prefix = {"海": r"(?<!上)", "猫": r"(?<!熊)", "狗": r"(?<!热)"}.get(text[0], "")
            suffix = {"猫": r"(?!头鹰|熊)", "狗": r"(?!尾草)"}.get(text[-1], "")
            alternatives.append(prefix + re.escape(text) + suffix)
        elif text == "雪":
            alternatives.append(r"(?<!\w)雪(?!\w)|雪(?=山|峰|松|林)")
        elif text in {"dog", "dogs"}:
            alternatives.append(r"(?<!hot )\b" + text + r"\b")
        elif text in {"黑", "白", "红", "蓝", "绿", "黄", "橙", "橘", "紫"}:
            alternatives.append(rf"(?<!\w){text}(?!\w)|{text}(?=猫|狗|犬|花|玫瑰|莲|牡丹|海|山|天|云)")
        else:
            # 英文和单个汉字按词匹配：cat ≠ cathedral，海 ≠ 上海。
            alternatives.append(r"(?<!\w)" + re.escape(text) + r"(?!\w)")
    return re.compile("|".join(alternatives) or r"(?!)")


def _safety_pattern(terms: tuple[str, ...]) -> re.Pattern[str]:
    # 保留 young_girl / young girl / younggirl 等写法，不跨词拼接正文。
    return _pattern(terms + tuple(_norm(t).replace(" ", "") for t in terms if " " in _norm(t)))


_BANNED = _safety_pattern(BANNED_TERMS)
_NSFW = _safety_pattern(NSFW_TERMS)
_ANIME = _safety_pattern(ANIME_TERMS)


def is_anime_item(item: WallpaperItem) -> bool:
    return item.source in ANIME_SOURCES or bool(_ANIME.search(item_blob(item)))


def is_banned(item: WallpaperItem) -> bool:
    return bool(_BANNED.search(item_blob(item)))


def is_nsfw_item(item: WallpaperItem) -> bool:
    return bool(item.nsfw or _NSFW.search(item_blob(item)))


def rating_is_nsfw(raw: Any) -> bool:
    value = str(raw or "").strip().lower()
    return value in {"e", "explicit", "q", "questionable", "nsfw", "sketchy"}


def source_allowed(source: str, purity: str) -> bool:
    mode = normalize_purity(purity)
    if mode == "sfw" and source in NSFW_ONLY_SOURCES:
        return False
    if mode == "nsfw" and source in SFW_ONLY_SOURCES:
        return False
    return True


def _category_query(cat: dict[str, Any] | None) -> str:
    if not cat or cat.get("show_all") or cat.get("id") == "all":
        return ""
    if cat.get("id") == "city":
        return "city"
    if cat.get("id") == "starry":
        return "starry sky"
    queries = cat.get("wallhaven_queries") or []
    if queries:
        return _norm(queries[0])
    return _norm(cat.get("booru") or next((t for t in cat.get("match", []) if t.isascii()), ""))


# 仅泛称可以复用分类的整组匹配词。黑猫、雪山等组合不能降级为大类。
_CATEGORY_TERMS = {
    "cat": ("猫", "猫咪", "家猫", "cats"), "dog": ("犬", "狗", "狗狗", "家犬", "dogs"),
    "forest": ("森林", "树林", "林地", "forests"), "city": ("城市", "都市", "cities"),
    "mountain": ("山", "山川", "山景", "山脉", "群山", "高山", "mountains"),
    "ocean": ("海", "大海", "海景", "海洋", "sea", "seas", "oceans"),
    "starry": ("星空", "星夜", "starry"), "sunset": ("日落", "夕阳", "落日", "晚霞", "sunsets"),
    "painting": ("绘画", "画作", "paintings"), "flower": ("花", "花卉", "鲜花", "花朵", "flowers"),
    "still_life": ("静物", "stilllife", "still lifes"),
}

# 每一组的首项用于远端检索，其余为本地等义词。
_VOCABULARY = {
    "landscape": ("landscapes", "风景", "风光", "山水", "景观"),
    "nature": ("自然", "大自然"), "photography": ("摄影", "照片", "photo"),
    "kitten": ("kittens", "kitty", "幼猫", "小猫"), "puppy": ("puppies", "幼犬", "小狗"),
    "tabby": ("狸花猫", "虎斑猫"), "shiba inu": ("柴犬",), "corgi": ("柯基",),
    "golden retriever": ("金毛", "金毛犬"), "husky": ("哈士奇",),
    "black": ("黑色", "黑"), "white": ("白色", "白"), "orange": ("橘色", "橙色", "橘", "橙"),
    "red": ("红色", "红"), "blue": ("蓝色", "蓝"), "green": ("绿色", "绿"),
    "yellow": ("黄色", "黄"), "purple": ("紫色", "紫"), "pink": ("粉色", "粉红色"),
    "golden": ("金色",), "cute": ("可爱",), "sleeping": ("asleep", "睡觉", "熟睡"),
    "snow": ("snowy", "snowfall", "雪", "雪景", "下雪", "积雪", "白雪", "雪地"),
    "rain": ("rainy", "雨", "下雨", "雨天", "雨中"), "fog": ("foggy", "mist", "misty", "雾", "雾气", "薄雾", "迷雾", "云雾", "晨雾"),
    "spring": ("春天", "春季", "春"), "summer": ("夏天", "夏季", "夏"),
    "autumn": ("fall", "秋天", "秋季", "秋色", "秋"), "winter": ("冬季", "冬天", "冬"),
    "morning": ("清晨", "早晨"), "night": ("nighttime", "夜晚", "夜景", "夜色", "夜间", "夜"),
    "sunrise": ("日出", "朝阳"), "dawn": ("黎明", "晨曦"), "dusk": ("黄昏", "暮色", "twilight"),
    "beach": ("beaches", "海滩", "沙滩"), "coast": ("coastline", "海岸", "海岸线", "海边", "seaside"),
    "waves": ("wave", "海浪", "波浪", "浪花"), "island": ("islands", "岛屿", "海岛"),
    "lake": ("lakes", "湖", "湖泊", "湖面", "湖畔", "湖水"), "river": ("rivers", "河流", "河畔"),
    "waterfall": ("waterfalls", "瀑布"), "clouds": ("cloud", "云", "白云", "云朵", "云海"),
    "sky": ("天空",), "blue sky": ("蓝天",), "moon": ("月亮", "月光", "明月", "moonlight"),
    "milky way": ("银河", "银河系"), "stars": ("繁星", "星星"), "nebula": ("星云",),
    "galaxy": ("galaxies", "星系"), "aurora": ("northern lights", "极光"),
    "pine": ("pines", "松树", "松林"), "bamboo": ("竹林", "竹子"),
    "tree": ("trees", "树", "树木"), "maple": ("枫叶", "枫树", "枫林"),
    "skyline": ("天际线",), "street": ("streets", "街道", "街景"), "bridge": ("bridges", "桥", "大桥"),
    "architecture": ("建筑", "建筑物"), "neon": ("霓虹", "霓虹灯"),
    "new york": ("nyc", "纽约"), "paris": ("巴黎",), "london": ("伦敦",),
    "tokyo": ("东京",), "shanghai": ("上海",), "beijing": ("北京",),
    "mount fuji": ("富士山", "mt fuji"), "alps": ("阿尔卑斯山", "阿尔卑斯"), "peak": ("peaks", "山峰", "山顶"),
    "rose": ("roses", "玫瑰", "玫瑰花"), "lotus": ("荷花", "莲花"), "peony": ("peonies", "牡丹"),
    "cherry blossom": ("cherry blossoms", "樱花"), "sunflower": ("sunflowers", "向日葵"),
    "tulip": ("tulips", "郁金香"), "orchid": ("orchids", "兰花"), "lily": ("lilies", "百合花"),
    "vase": ("vases", "花瓶"), "fruit": ("fruits", "水果"), "apple": ("apples", "苹果"),
    "oil painting": ("oil paintings", "oil on canvas", "oil on panel", "油画"),
    "watercolor": ("watercolour", "水彩", "水彩画"), "ink painting": ("水墨", "水墨画"),
    "impressionism": ("impressionist", "印象派", "印象主义"),
    "monet": ("莫奈",), "van gogh": ("梵高",), "abstract": ("抽象",),
}


def _build_vocabulary() -> dict[str, tuple[str, ...]]:
    index = {}
    for cat in CATEGORIES:
        if cat["id"] in _CATEGORY_TERMS:
            query = _category_query(cat)
            group = (query, *cat["match"])
            for alias in (query, *_CATEGORY_TERMS[cat["id"]]):
                index[alias] = group
    for query, aliases in _VOCABULARY.items():
        group = (query, *aliases)
        for alias in group:
            index[alias] = group
    return index


_TERMS = _build_vocabulary()
_PHRASES = re.compile("|".join(re.escape(t) + r"(?!\w)" for t in _TERMS if " " in t) + r"|\S+")
_CHINESE = re.compile("|".join(sorted((t for t in _TERMS if _HAN.fullmatch(t)), key=len, reverse=True)))


@lru_cache(maxsize=256)
def _keyword_groups(keyword: str) -> tuple[tuple[str, ...], ...]:
    groups = []
    for word in _PHRASES.findall(_norm(keyword)):
        # 只拆可完整识别的中文组合，保留未知专名，不丢掉额外限制。
        chinese = word.replace("的", "") if _HAN.fullmatch(word) else ""
        parts = _CHINESE.findall(chinese)
        if not parts or "".join(parts) != chinese:
            parts = [word]
        for part in parts:
            groups.append(_TERMS.get(part, (part,)))
    return tuple(dict.fromkeys(groups))


def search_text(cat: dict[str, Any] | None, keyword: str) -> str:
    """生成图源检索式；无分类且无关键词时，landscape 只用于召回。"""
    base = _category_query(cat)
    extra = " ".join(group[0] for group in _keyword_groups(keyword))
    if base and f" {base} " not in f" {extra} ":
        return f"{base} {extra}".strip()
    return extra or "landscape"


def _groups(cat: dict[str, Any] | None, keyword: str) -> tuple[tuple[str, ...], ...]:
    groups = _keyword_groups(keyword)
    if cat and not cat.get("show_all") and cat.get("id") != "all" and cat.get("match"):
        return (tuple(cat["match"]), *groups)
    return groups


def needles_for(cat: dict[str, Any] | None, keyword: str) -> list[str]:
    return list(dict.fromkeys(term for group in _groups(cat, keyword) for term in group))


def _score(blob: str, group: tuple[str, ...]) -> int:
    hit = _pattern(group).search(blob)
    if not hit:
        return 0
    return 1 if "\n" in blob[:hit.start()] else 3


def score_item(item: WallpaperItem, needles: Iterable[str]) -> int:
    blob = item_blob(item)
    return sum(_score(blob, (needle,)) for needle in needles)


def keep_item(
    item: WallpaperItem,
    cat: dict[str, Any] | None,
    keyword: str,
    *,
    require_match: bool = True,
    purity: str = "sfw",
    allow_anime: bool = False,
) -> bool:
    blob = item_blob(item)
    if _BANNED.search(blob):
        return False
    if not allow_anime and item.source not in ANIME_SOURCES and _ANIME.search(blob):
        return False
    mode = normalize_purity(purity)
    nsfw = item.nsfw or _NSFW.search(blob)
    if mode == "sfw" and nsfw:
        return False
    if mode == "nsfw" and not nsfw and item.source in NSFW_ONLY_SOURCES:
        return False
    if cat and cat.get("exclude") and _pattern(tuple(cat["exclude"])).search(blob):
        return False
    return not require_match or all(_pattern(group).search(blob) for group in _groups(cat, keyword))


def match_size(item: WallpaperItem, min_w: int, min_h: int, ratio: float | None) -> bool:
    if min_w <= 0 and min_h <= 0 and ratio is None:
        return True
    if item.width <= 0 or item.height <= 0:
        return False
    if item.width < min_w or item.height < min_h:
        return False
    if ratio is not None:
        current = item.width / max(1, item.height)
        if abs(current - ratio) / ratio > 0.08:
            return False
    return True


def sort_matches(items: list[WallpaperItem], cat: dict[str, Any] | None, keyword: str) -> list[WallpaperItem]:
    groups = _groups(cat, keyword)

    def rank(item: WallpaperItem) -> tuple[int, int, int]:
        blob = item_blob(item)
        scores = [_score(blob, group) for group in groups]
        # 先比较命中条件数，再偏向标题，分辨率仅用于打破同分。
        return (-sum(s > 0 for s in scores), -sum(scores), -item.width * item.height)

    return sorted(items, key=rank)
