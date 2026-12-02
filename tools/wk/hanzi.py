"""繁简变体：zhconv 仅作可选增强，缺失时原样返回、不报错。

zhconv 不是硬依赖：建库与查询在缺少它的环境下行为不变，只是不做繁简互转。
"""
from __future__ import annotations

try:  # zhconv 仅作可选增强，禁止变成硬依赖
    import zhconv  # type: ignore

    AVAILABLE = True
except ImportError:  # pragma: no cover - 取决于运行环境
    zhconv = None  # type: ignore[assignment]
    AVAILABLE = False


def to_simplified(text: str | None) -> str:
    """繁体 → 简体；zhconv 缺失时原样返回。"""
    if not text:
        return ""
    if not AVAILABLE:
        return str(text)
    return zhconv.convert(str(text), "zh-cn")


def to_traditional(text: str | None) -> str:
    """简体 → 繁体；zhconv 缺失时原样返回。"""
    if not text:
        return ""
    if not AVAILABLE:
        return str(text)
    return zhconv.convert(str(text), "zh-hant")


def variants(text: str | None) -> list[str]:
    """原文 + 简繁变体（去重、保持原顺序）；zhconv 缺失时只有原文。"""
    raw = (text or "").strip()
    if not raw:
        return []
    out = [raw]
    for candidate in (to_simplified(raw), to_traditional(raw)):
        if candidate and candidate not in out:
            out.append(candidate)
    return out
