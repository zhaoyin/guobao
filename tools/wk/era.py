"""年代归一：自由文本 era → 规范朝代标签 + 起止年。

上游 era 是 745 个自由文本值（「北宋」「宋至清」「1930年」「新石器时代至商」…）。
本模块把文本切成朝代片段与年份区间，输出：

- labels：规范朝代标签（父级归一：北宋→宋、西汉→汉、北魏→南北朝），入库为逗号分隔串；
- (year_from, year_to)：覆盖区间，公元前为负整数，供 ``--century`` / ``--year`` 做重叠查询。

断代取通行整数年（如唐 618–907）；旧石器/新石器是近似值。多段文本按首尾取区间
（「宋至清」→ 960–1912），因此区间会覆盖中间朝代，这是区间表示的固有近似，已在文档说明。
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from . import hanzi

# 规范朝代/时代表：标签 -> (起始年, 结束年, 父级标签)
# 父级标签用于「父级归一」：北宋/南宋 → 宋，西汉/东汉 → 汉，西晋/东晋 → 晋，
# 北魏/东魏/西魏/北齐/北周/南朝/北朝/十六国/六朝 → 南北朝。
# 西周/东周在规范表里是独立条目（表内没有更上层的「周」），因此不向上归并；
# 上游写作单字「周」的记录保留为「周」标签。
# 「现代」止年取 2100，表示仍在延续；旧石器/新石器为近似断代。
DYNASTIES: dict[str, tuple[int, int, str | None]] = {
    "旧石器": (-1000000, -10000, None),
    "新石器": (-10000, -2070, None),
    "青铜时代": (-2070, -221, None),
    "夏": (-2070, -1600, None),
    "商": (-1600, -1046, None),
    "周": (-1046, -256, None),
    "西周": (-1046, -771, None),
    "东周": (-770, -256, None),
    "春秋": (-770, -476, None),
    "战国": (-475, -221, None),
    "秦": (-221, -206, None),
    "汉": (-202, 220, None),
    "西汉": (-202, 8, "汉"),
    "东汉": (25, 220, "汉"),
    "三国": (220, 280, None),
    "晋": (266, 420, None),
    "西晋": (266, 316, "晋"),
    "东晋": (317, 420, "晋"),
    "南北朝": (420, 589, None),
    "隋": (581, 618, None),
    "唐": (618, 907, None),
    "五代十国": (907, 979, None),
    "宋": (960, 1279, None),
    "北宋": (960, 1127, "宋"),
    "南宋": (1127, 1279, "宋"),
    "辽": (907, 1125, None),
    "金": (1115, 1234, None),
    "西夏": (1038, 1227, None),
    "元": (1271, 1368, None),
    "明": (1368, 1644, None),
    "清": (1644, 1912, None),
    "民国": (1912, 1949, None),
    "近现代": (1840, 1949, None),
    "现代": (1949, 2100, None),
    # 上游出现的区域政权，单列以免被误归入同期中原朝代
    "渤海": (698, 926, None),
    "高句丽": (-37, 668, None),
    "南诏": (738, 902, None),
    "大理": (937, 1253, None),
    "高昌": (460, 640, None),
}

# 非规范写法 → 规范标签。细分纪年在这里归入父级；简称/写法差异也在此统一。
ALIASES: dict[str, str] = {
    "北魏": "南北朝", "东魏": "南北朝", "西魏": "南北朝",
    "北齐": "南北朝", "北周": "南北朝", "北朝": "南北朝", "南朝": "南北朝",
    "十六国": "南北朝", "六朝": "南北朝",
    "五代": "五代十国", "后周": "五代十国",
    "民國": "民国", "民初": "民国", "民国时期": "民国",
    "清代": "清", "明代": "明", "元代": "元", "宋代": "宋",
    "唐代": "唐", "汉代": "汉", "秦代": "秦", "隋代": "隋",
    "辽代": "辽", "金代": "金", "周代": "周",
    "中华人民共和国": "现代", "近代": "近现代", "今": "现代",
    "新石器时代": "新石器", "旧石器时代": "旧石器", "新时器": "新石器",  # 末项为上游错字
    "青铜器时代": "青铜时代", "殷": "商",
}

# 查询期不认识的标签直接忽略；这里只做「原文标签 → 规范标签」的归并。
_TOKENS = sorted(set(DYNASTIES) | set(ALIASES), key=len, reverse=True)
_CN_DIGITS = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5,
              "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}

# 年份片段：先抽公元世纪/年代，再抽数值区间，最后抽单年（避免重复计数）。
_DECADE_RE = re.compile(r"(公元前)?\s*([0-9]{1,2})\s*世纪\s*([0-9]{1,2})\s*年代")
_CENTURY_RE = re.compile(r"(公元前)?\s*([0-9]{1,2}|[一二三四五六七八九十]{1,3})\s*世纪")
_RANGE_RE = re.compile(
    r"(公元前)?\s*(\d{3,4})\s*年?\s*(?:至|[-–—－~～])\s*(公元前)?\s*(\d{3,4})\s*年?")
_YEAR_RE = re.compile(r"(公元前)?\s*(\d{3,4})\s*年")


@dataclass
class EraInfo:
    """一段 era 文本的归一结果；无法识别时三段皆为默认值。"""

    labels: list[str]
    year_from: int | None = None
    year_to: int | None = None


def _normalize(text: str | None) -> str:
    t = unicodedata.normalize("NFKC", str(text or "")).strip()
    t = hanzi.to_simplified(t)          # zhconv 缺失时原样返回
    for sep in ("～", "~", "—", "–", "－"):
        t = t.replace(sep, "-")
    return re.sub(r"\s+", "", t)


def _cn_int(raw: str) -> int | None:
    if raw.isdigit():
        return int(raw)
    if raw == "十":
        return 10
    if raw.startswith("十"):
        return 10 + _CN_DIGITS.get(raw[1:], 0)
    if "十" in raw:
        tens, _, ones = raw.partition("十")
        return _CN_DIGITS.get(tens, 0) * 10 + (_CN_DIGITS.get(ones, 0) if ones else 0)
    return _CN_DIGITS.get(raw)


def _dynasty_hits(text: str) -> list[tuple[str, int, int]]:
    """最长优先扫描朝代 token，返回 (规范标签, 起年, 止年) 列表（保持文本顺序）。"""
    hits: list[tuple[str, int, int]] = []
    i = 0
    while i < len(text):
        for token in _TOKENS:
            if text.startswith(token, i):
                label = ALIASES.get(token, token)
                start, end, parent = DYNASTIES[label]
                hits.append((parent or label, start, end))
                i += len(token)
                break
        else:
            i += 1
    return hits


def _blank(text: str, start: int, end: int) -> str:
    return text[:start] + " " * (end - start) + text[end:]


def _year_ranges(text: str) -> tuple[list[int], list[int]]:
    """抽出文本中的年份，返回 (全部年份, 明确四位数年份)。

    世纪/年代只推算区间，不用于补朝代标签——「13世纪至18世纪」横跨明/清，
    单凭端点年份归到某一朝代会误导，故补标签只用明确的四位数年份。
    """
    years: list[int] = []
    explicit: list[int] = []
    for m in _DECADE_RE.finditer(text):
        century, decade = int(m.group(2)), int(m.group(3))
        start = (century - 1) * 100 + decade
        years += [start, start + 9]
        text = _blank(text, m.start(), m.end())
    for m in _CENTURY_RE.finditer(text):
        century = _cn_int(m.group(2))
        if not century:
            continue
        if m.group(1):  # 公元前 N 世纪 = 前 N*100 年～前 (N-1)*100-1 年
            years += [-century * 100, -(century - 1) * 100 - 1]
        else:
            years += [(century - 1) * 100 + 1, century * 100]
        text = _blank(text, m.start(), m.end())
    for m in _RANGE_RE.finditer(text):
        low = -int(m.group(2)) if m.group(1) else int(m.group(2))
        high = -int(m.group(4)) if m.group(3) else int(m.group(4))
        years += [low, high]
        explicit += [low, high]
        text = _blank(text, m.start(), m.end())
    for m in _YEAR_RE.finditer(text):
        year = -int(m.group(2)) if m.group(1) else int(m.group(2))
        years.append(year)
        explicit.append(year)
    return sorted(set(years)), sorted(set(explicit))


def _label_for_year(year: int) -> str | None:
    """仅对 1644 年后的单年补朝代标签，避免宋/辽/金、明/清等重叠期归错。"""
    if year >= 1949:
        return "现代"
    if year >= 1912:
        return "民国"
    if year >= 1644:
        return "清"
    return None


def parse(text: str | None) -> EraInfo:
    """把 era 文本解析为规范标签与起止年。"""
    norm = _normalize(text)
    if not norm:
        return EraInfo([])
    # 「公元前/公元」里的「元」不是元朝，先抹掉再做朝代扫描
    hits = _dynasty_hits(norm.replace("公元前", "    ").replace("公元", "  "))
    labels: list[str] = []
    for label, _start, _end in hits:
        if label not in labels:
            labels.append(label)
    years, explicit_years = _year_ranges(norm)
    if not hits and not years:
        return EraInfo([])
    starts = [start for _label, start, _end in hits] + years
    ends = [end for _label, _start, end in hits] + years
    for year in explicit_years:
        label = _label_for_year(year)
        if label and label not in labels:
            labels.append(label)
    return EraInfo(labels, min(starts), max(ends))


def normalize_labels(text: str | None) -> list[str]:
    """查询期把用户输入的朝代写法归一（北宋→宋、西汉→汉）。"""
    return parse(text).labels


def century_window(century: int) -> tuple[int, int]:
    """公元第 N 世纪的年份闭区间，如 11 世纪 = (1001, 1100)。"""
    return 100 * (century - 1) + 1, 100 * century


def label_starts() -> dict[str, int]:
    """规范标签 → 起点年，供统计按时间排序时使用。"""
    return {label: start for label, (start, _end, _parent) in DYNASTIES.items()}
