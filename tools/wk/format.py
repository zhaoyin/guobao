"""人读文本、Markdown 与 JSON 渲染。"""
from __future__ import annotations

import json
import sqlite3


def row_dict(row: sqlite3.Row) -> dict:
    d = {k: row[k] for k in row.keys()}
    for key in ("sources_json", "contributors"):
        if d.get(key):
            try:
                d[key.replace("_json", "")] = json.loads(d[key])
            except (json.JSONDecodeError, TypeError):
                pass
            d.pop(key, None)
    return d


def place(r) -> str:
    parts = []
    for key in ("province", "city", "district"):
        v = r[key] if hasattr(r, "keys") else r.get(key)
        if v and v not in parts:
            parts.append(v)
    return "·".join(parts)


def _batch(batch: int, year: int | None) -> str:
    return f"第{batch}批" + (f"（{year}）" if year else "")


def render_list(rows: list[sqlite3.Row], *, title: str = "", total: int | None = None) -> str:
    lines = []
    if title:
        lines.append(title)
    if not rows:
        lines.append("（无匹配记录）")
        return "\n".join(lines)
    for i, r in enumerate(rows, 1):
        lines.append(
            f"{i:>2}. {r['name']}｜{place(r) or '—'}｜{_batch(r['batch'], r['batch_year'])}"
            f"｜{r['category'] or '—'}｜{r['era'] or '年代未填'}"
        )
    if total is not None and total > len(rows):
        lines.append(f"…… 共 {total} 条，已显示 {len(rows)} 条（用 --limit/--offset 翻页）")
    return "\n".join(lines)


def render_detail(r: sqlite3.Row) -> str:
    out = [
        f"# {r['name']}",
        "",
        f"- 编号：{r['uid']}",
        f"- 级别：{r['level'] or '国家级'}（全国重点文物保护单位）",
        f"- 批次：{_batch(r['batch'], r['batch_year'])}",
        f"- 类别：{r['category'] or '—'}",
        f"- 位置：{place(r) or '—'}",
        f"- 地址：{r['address'] or '—'}",
        f"- 年代：{r['era'] or '—'}",
    ]
    if r["description"]:
        out += ["", "## 简介", "", r["description"]]
    if r["historical_value"]:
        out += ["", "## 历史价值", "", r["historical_value"]]
    src = row_dict(r).get("sources")
    if src:
        out += ["", "## 来源", ""]
        if isinstance(src, list):
            for s in src:
                out.append(f"- {s if isinstance(s, str) else json.dumps(s, ensure_ascii=False)}")
        else:
            out.append(f"- {json.dumps(src, ensure_ascii=False)}")
    if r["data_quality"]:
        out += ["", f"> 数据质量：{r['data_quality']}｜更新：{r['last_updated'] or '—'}"]
    return "\n".join(out)


def render_counts(rows: list[tuple[str, int]], *, title: str = "", total: int | None = None) -> str:
    total = total or sum(n for _, n in rows) or 1
    width = max((len(str(k)) for k, _ in rows), default=4)
    lines = [title] if title else []
    for k, n in rows:
        bar = "█" * max(1, round(24 * n / total))
        lines.append(f"{k:>{width}} {n:>5}  {n/total:5.1%} {bar}")
    lines.append(f"{'合计':>{width}} {total:>5}")
    return "\n".join(lines)


def render_cross(data: dict) -> str:
    rows, cols, matrix = data["rows"], data["cols"], data["matrix"]
    head = ["维度"] + cols + ["合计"]
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    col_tot = {c: 0 for c in cols}
    for r in rows:
        cells = [r]
        row_total = 0
        for c in cols:
            n = matrix[r][c]
            col_tot[c] += n
            row_total += n
            cells.append(str(n) if n else "·")
        cells.append(str(row_total))
        lines.append("| " + " | ".join(cells) + " |")
    lines.append("| 合计 | " + " | ".join(str(col_tot[c]) for c in cols) + " |")
    return "\n".join(lines)


def render_quality(q: dict) -> str:
    lines = [f"# 数据质量（{q['total']} 条）", "", "| 字段 | 已填 | 覆盖率 |", "|---|---|---|"]
    for k, v in q["coverage"].items():
        lines.append(f"| {k} | {v['filled']} | {v['pct']}% |")
    lines += ["", f"- 重复编号：{q['duplicate_uid']}｜重复名称组：{q['duplicate_name_groups']}"
                 f"｜批次越界：{q['bad_batch']}｜空名称：{q['empty_name']}"]
    return "\n".join(lines)


def to_json(value) -> str:
    if isinstance(value, sqlite3.Row):
        return json.dumps(row_dict(value), ensure_ascii=False, indent=2)
    return json.dumps(value, ensure_ascii=False, indent=2, default=str)
