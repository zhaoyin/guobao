"""关键词 + 结构化过滤检索。

关键词按空白/逗号/顿号/分号切成 token：默认 AND（每个 token 都要命中），``any_token``
为 OR。每个 token 先经别名表与繁简变体扩展，再逐变体走
「bigram FTS 粗筛 → ``instr(search_text, 变体)`` 子串校验」——子串校验保证零假阳性，
别名/繁简命中是同一 token 的语义召回。

结构化条件直接走索引列；年代用 ``era_from/era_to`` 做区间重叠匹配，
朝代用 ``era_dynasty`` 做标签精确匹配（``,宋,`` 形式的 token 边界）。
"""
from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass

from . import aliases, era as era_mod, hanzi, ingest

FIELDS = ("id", "uid", "name", "level", "batch", "batch_year", "category", "province",
          "city", "district", "address", "era", "era_dynasty", "era_from", "era_to",
          "admin_level", "description", "historical_value", "sources_json",
          "last_updated", "data_quality")

TOKEN_SPLIT = re.compile(r"[\s,，、;；]+")
CITY_LEVELS = ("市", "区", "县", "其他")
SORTS = {"batch": "batch, id", "name": "name", "province": "province, batch, id",
         "era": "era, batch, id"}


@dataclass
class Query:
    kw: str | None = None
    province: str | None = None
    city: str | None = None
    batch: int | None = None
    category: str | None = None
    era: str | None = None
    level: str | None = None
    dynasty: str | None = None
    century: int | None = None
    year: int | None = None
    city_level: str | None = None
    any_token: bool = False
    sort: str = "batch"
    limit: int = 20
    offset: int = 0


def tokenize(kw: str | None) -> list[str]:
    return [t for t in TOKEN_SPLIT.split((kw or "").strip()) if t]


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


def _fts_ids(conn: sqlite3.Connection, folded: str) -> set[int] | None:
    """FTS 粗筛候选；单字无法走二元索引时返回 None（退回全表子串校验）。"""
    expr = _expr(folded)
    if not expr:
        return None
    try:
        return {r[0] for r in conn.execute(
            "SELECT rowid FROM heritage_fts WHERE heritage_fts MATCH ?", (expr,))}
    except sqlite3.OperationalError:
        return set()


def _token_clause(conn: sqlite3.Connection, token: str) -> tuple[str, list[object]] | None:
    """一个 token 的 WHERE 子句：原写法子串命中，或别名指向的记录名精确命中。"""
    parts = aliases.expansions(token)
    if not parts:
        return None
    self_clauses: list[str] = []
    self_params: list[object] = []
    alias_clauses: list[str] = []
    alias_params: list[object] = []
    ids: set[int] | None = set()
    for variant, is_alias in parts:
        folded = ingest.fold(variant)
        if not folded:
            continue
        if is_alias:
            # 别名指向「同一处」，只认记录名精确相等，避免「故宫」误伤「沈阳故宫」
            alias_clauses.append("name = ?")
            alias_params.append(hanzi.to_simplified(variant))
        else:
            self_clauses.append("instr(search_text, ?) > 0")
            self_params.append(folded)
        got = _fts_ids(conn, folded)
        if got is None or ids is None:
            ids = None
        else:
            ids |= got
    clauses = []
    if self_clauses:
        clauses.append("(" + " OR ".join(self_clauses) + ")")
    if alias_clauses:
        clauses.append("(" + " OR ".join(alias_clauses) + ")")
    if not clauses:
        return None
    params = self_params + alias_params
    cond = "(" + " OR ".join(clauses) + ")"
    # 候选集过大时直接全表 instr（5108 行，毫秒级），避免超 SQLite 变量上限
    if ids and len(ids) <= 2000:
        cond = f"(id IN ({','.join('?' * len(ids))}) AND {cond})"
        params = list(ids) + params
    return cond, params


def _check_city_level(value: str) -> str:
    if value not in CITY_LEVELS:
        raise ValueError(f"未知 --city-level：{value}（可用：{'/'.join(CITY_LEVELS)}）")
    return value


def search(conn: sqlite3.Connection, q: Query) -> list[sqlite3.Row]:
    where: list[str] = []
    params: list[object] = []

    token_clauses = [c for c in (_token_clause(conn, t) for t in tokenize(q.kw)) if c]
    if token_clauses:
        joiner = " OR " if q.any_token else " AND "
        where.append("(" + joiner.join(clause for clause, _ in token_clauses) + ")")
        for _clause, values in token_clauses:
            params += values

    for col, val in (("province", q.province), ("city", q.city), ("category", q.category),
                     ("era", q.era), ("level", q.level)):
        if val:
            where.append(f"{col} LIKE ?")
            params.append(f"%{val}%")
    if q.batch:
        where.append("batch = ?")
        params.append(q.batch)
    if q.city_level:
        where.append("admin_level = ?")
        params.append(_check_city_level(q.city_level))
    if q.dynasty:
        labels = era_mod.normalize_labels(q.dynasty)
        if labels:
            where.append("(" + " OR ".join(
                "instr(',' || era_dynasty || ',', ?) > 0" for _ in labels) + ")")
            params += [f",{label}," for label in labels]
        else:
            where.append("1 = 0")   # 无法识别的朝代标签：明确返回空集，不退化为全量
    if q.century is not None:
        if q.century <= 0:
            raise ValueError("--century 需为正整数（公元第 N 世纪）")
        low, high = era_mod.century_window(q.century)
        where.append("era_from <= ? AND era_to >= ?")
        params += [high, low]
    if q.year is not None:
        where.append("era_from <= ? AND era_to >= ?")
        params += [q.year, q.year]

    order = SORTS.get(q.sort, SORTS["batch"])
    sql = f"""SELECT {','.join(FIELDS)} FROM heritage
              {'WHERE ' + ' AND '.join(where) if where else ''}
              ORDER BY {order} LIMIT ? OFFSET ?"""
    params += [max(1, q.limit), max(0, q.offset)]
    return list(conn.execute(sql, params))


def count(conn: sqlite3.Connection, q: Query) -> int:
    # 复用过滤条件，去掉排序与分页
    q2 = Query(**{**q.__dict__, "limit": 10**9, "offset": 0})
    return len(search(conn, q2))


def get(conn: sqlite3.Connection, key: str, *, all_matches: bool = False):
    """按编号/名称取详情。

    ``all_matches=False`` 保持旧行为（返回第一条，兼容既有调用）；
    ``all_matches=True`` 返回全部同名记录（CLI show 用它列候选）。
    """
    key = (key or "").strip()
    if not all_matches:
        rows = _matches(conn, key)
        return rows[0] if rows else None
    return _matches(conn, key)


def _matches(conn: sqlite3.Connection, key: str) -> list[sqlite3.Row]:
    if not key:
        return []
    cols = ",".join(FIELDS)
    row = conn.execute(f"SELECT {cols} FROM heritage WHERE uid=? OR id=?", (key, key)).fetchone()
    if row:
        return [row]
    rows = list(conn.execute(f"SELECT {cols} FROM heritage WHERE name=? ORDER BY batch, id", (key,)))
    if rows:
        return rows
    return list(conn.execute(
        f"SELECT {cols} FROM heritage WHERE name LIKE ? ORDER BY length(name), batch, id LIMIT 50",
        (f"%{key}%",)))
