"""关键词 + 结构化过滤检索。

关键词走「二元字 FTS 粗筛 → search_text 子串校验」，结构化条件直接走索引列。
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from . import ingest

FIELDS = ("id", "uid", "name", "batch", "batch_year", "category", "province", "city",
          "district", "address", "era", "description", "historical_value",
          "sources_json", "last_updated", "data_quality")


@dataclass
class Query:
    kw: str | None = None
    province: str | None = None
    city: str | None = None
    batch: int | None = None
    category: str | None = None
    era: str | None = None
    level: str | None = None
    sort: str = "batch"
    limit: int = 20
    offset: int = 0


def _expr(folded: str) -> str | None:
    grams: list[str] = []
    prev = ""
    for ch in folded:
        if ch.isspace():
            prev = ""
            continue
        if prev:
            grams.append(prev + ch)
        prev = ch
    if not grams:
        return None
    return " AND ".join(f'"{g}"' for g in grams[:10])


def search(conn: sqlite3.Connection, q: Query) -> list[sqlite3.Row]:
    where: list[str] = []
    params: list[object] = []
    if q.kw:
        folded = ingest.fold(q.kw)
        expr = _expr(folded)
        ids: list[int] = []
        if expr:
            try:
                ids = [r[0] for r in conn.execute(
                    "SELECT rowid FROM heritage_fts WHERE heritage_fts MATCH ? LIMIT 2000", (expr,))]
            except sqlite3.OperationalError:
                ids = []
        if ids:
            where.append(f"id IN ({','.join('?' * len(ids))})")
            params += ids
        where.append("instr(search_text, ?) > 0")   # 精确子串复核，剔除跨字假阳性
        params.append(folded)
    for col, val in (("province", q.province), ("city", q.city), ("category", q.category),
                     ("era", q.era), ("level", q.level)):
        if val:
            where.append(f"{col} LIKE ?")
            params.append(f"%{val}%")
    if q.batch:
        where.append("batch = ?")
        params.append(q.batch)
    order = {"batch": "batch, id", "name": "name", "province": "province, batch, id",
             "era": "era, batch, id"}.get(q.sort, "batch, id")
    sql = f"""SELECT {','.join(FIELDS)} FROM heritage
              {'WHERE ' + ' AND '.join(where) if where else ''}
              ORDER BY {order} LIMIT ? OFFSET ?"""
    params += [max(1, q.limit), max(0, q.offset)]
    return list(conn.execute(sql, params))


def count(conn: sqlite3.Connection, q: Query) -> int:
    # 复用过滤条件，去掉排序与分页
    q2 = Query(**{**q.__dict__, "limit": 10**9, "offset": 0})
    rows = search(conn, q2)
    return len(rows)


def get(conn: sqlite3.Connection, key: str) -> sqlite3.Row | None:
    key = (key or "").strip()
    row = conn.execute(f"SELECT {','.join(FIELDS)} FROM heritage WHERE uid=? OR id=?", (key, key)).fetchone()
    if row:
        return row
    rows = conn.execute(f"SELECT {','.join(FIELDS)} FROM heritage WHERE name=? LIMIT 2", (key,)).fetchall()
    if len(rows) == 1:
        return rows[0]
    if len(rows) > 1:
        return rows[0]
    rows = conn.execute(f"SELECT {','.join(FIELDS)} FROM heritage WHERE name LIKE ? LIMIT 2", (f"%{key}%",)).fetchall()
    return rows[0] if rows else None
