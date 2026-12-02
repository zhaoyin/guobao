"""同一处的别名组：查询期把 token 展开为组内写法。

收录原则：只收「确实同指一处、且不会误伤同名他处」的别名，宁缺勿滥。
泛称（如「石窟」「塔」）与同名不同地（如「晋祠 / 晋祠庙」）一律不收。
展开只影响关键词召回；每个变体仍会在 search_text 上做子串校验。
"""
from __future__ import annotations

from . import hanzi

# 每组第一项是推荐写法；组内成员视为同指一处。
ALIAS_GROUPS: tuple[tuple[str, ...], ...] = (
    ("故宫", "紫禁城"),
    ("莫高窟", "千佛洞"),
    ("云冈石窟", "云岗石窟"),
    ("赵州桥", "安济桥"),
    ("十三陵", "明十三陵"),
    ("大雁塔", "慈恩寺塔"),
    ("都江堰", "都江堰水利工程"),
)

_INDEX: dict[str, tuple[str, ...]] = {}
for _group in ALIAS_GROUPS:
    for _name in _group:
        _INDEX.setdefault(_name, _group)


def group_of(token: str | None) -> tuple[str, ...]:
    """返回 token 所在的别名组；不在表中则返回自身。"""
    raw = (token or "").strip()
    return _INDEX.get(raw, (raw,) if raw else ())


def expansions(token: str | None) -> list[tuple[str, bool]]:
    """token → [(变体, 是否别名展开)]；别名展开用于精确名称匹配，原写法用于子串匹配。"""
    base_variants = hanzi.variants(token)
    self_set = set(base_variants)
    out: list[tuple[str, bool]] = [(v, False) for v in base_variants]
    for base in base_variants:
        for name in group_of(base):
            for variant in hanzi.variants(name):
                if variant and variant not in self_set and all(variant != v for v, _ in out):
                    out.append((variant, True))
    return out


def expand(token: str | None) -> list[str]:
    """token → 别名组写法 + 各自繁简变体（去重，推荐写法在前）。"""
    return [variant for variant, _is_alias in expansions(token)]
