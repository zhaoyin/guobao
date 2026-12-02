"""统计：分布、排行、交叉表、覆盖质量。

``city`` 维度只统计 ``admin_level='市'`` 的地级市口径（区/县级单列说明，见 ``city_note``）；
``dynasty`` 维度把 ``era_dynasty`` 拆成标签逐条计数，多朝代记录会在每个标签下各计一次。
"""
from __future__ import annotations

import sqlite3

from .db import BATCH_YEARS

BATCH_NAMES = {k: f"第{k}批（{v}）" for k, v in BATCH_YEARS.items()}
DIMENSIONS = {
    "province": "province", "city": "city", "batch": "batch",
    "category": "category", "era": "era", "dynasty": "era_dynasty",
    "city_level": "admin_level", "level": "level", "district": "district",
}


def check_dim(name: str) -> str:
    col = DIMENSIONS.get(name)
    if not col:
        raise ValueError(f"未知统计维度：{name}（可用：{'/'.join(DIMENSIONS)}）")
    return col


def dynasty_counts(conn: sqlite3.Connection, *, limit: int | None = None) -> list[tuple[str, int]]:
    """按归一后的朝代标签计数（一条记录可命中多个标签）。"""
    counter: dict[str, int] = {}
    for (text,) in conn.execute(
            "SELECT era_dynasty FROM heritage WHERE era_dynasty IS NOT NULL AND era_dynasty <> ''"):
        for label in str(text).split(","):
            if label:
                counter[label] = counter.get(label, 0) + 1
    rows = sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))
    return rows[:limit] if limit else rows


def counts(conn: sqlite3.Connection, by: str, *, where: str = "", params: tuple = (),
           limit: int | None = None) -> list[tuple[str, int]]:
    if by == "dynasty":
        return dynasty_counts(conn, limit=limit)
    col = check_dim(by)
    conds = [where] if where else []
    if by == "city":
        conds.append("admin_level = '市'")   # 城市排行只算地级市口径
    sql = (f"SELECT coalesce({col},'（未填）') k, count(*) n FROM heritage "
           f"{('WHERE ' + ' AND '.join(conds)) if conds else ''} GROUP BY k ORDER BY n DESC")
    if limit:
        sql += f" LIMIT {int(limit)}"
    rows = [(str(k), n) for k, n in conn.execute(sql, params)]
    if by == "batch":
        rows.sort(key=lambda x: int(x[0]) if x[0].isdigit() else 99)
    return rows


def city_note(conn: sqlite3.Connection) -> str | None:
    """城市排行的口径脚注：区/县级与跨省记录未计入。"""
    row = conn.execute(
        "SELECT coalesce(sum(admin_level='区'),0), coalesce(sum(admin_level='县'),0),"
        " coalesce(sum(admin_level='其他'),0) FROM heritage").fetchone()
    district, county, other = (int(x) for x in row)
    if not (district or county or other):
        return None
    note = f"另有 {district + county} 条为区/县级，未计入城市排行"
    if other:
        note += f"；{other} 条为跨省/其他口径"
    return note


def overview(conn: sqlite3.Connection) -> dict:
    one = lambda sql, *p: conn.execute(sql, p).fetchone()[0]
    total = one("SELECT count(*) FROM heritage")
    return {
        "total": total,
        "provinces": one("SELECT count(DISTINCT province) FROM heritage"),
        "cities": one("SELECT count(DISTINCT city) FROM heritage WHERE admin_level='市'"),
        "batches": counts(conn, "batch"),
        "categories": counts(conn, "category"),
        "provinces_top": counts(conn, "province", limit=10),
        "cities_top": counts(conn, "city", limit=10),
        "eras_top": counts(conn, "era", limit=10),
        "dynasties_top": dynasty_counts(conn, limit=10),
        "batch_years": BATCH_YEARS,
    }


def cross(conn: sqlite3.Connection, a: str, b: str) -> dict:
    ca, cb = check_dim(a), check_dim(b)
    rows = conn.execute(
        f"SELECT coalesce({ca},'（未填）') x, coalesce({cb},'（未填）') y, count(*) n "
        f"FROM heritage GROUP BY x,y").fetchall()
    xs = sorted({r[0] for r in rows})
    ys = sorted({r[1] for r in rows})
    if a in ("batch", "b") or ca == "batch":
        xs.sort(key=lambda v: int(v) if str(v).isdigit() else 99)
    if cb == "batch":
        ys.sort(key=lambda v: int(v) if str(v).isdigit() else 99)
    matrix = {x: {y: 0 for y in ys} for x in xs}
    for x, y, n in rows:
        matrix[x][y] = n
    return {"rows": xs, "cols": ys, "matrix": matrix}


def quality(conn: sqlite3.Connection) -> dict:
    total = conn.execute("SELECT count(*) FROM heritage").fetchone()[0] or 1
    cov = {}
    for field in ("era", "era_dynasty", "description", "historical_value", "address",
                  "city", "district", "sources_json"):
        n = conn.execute(
            f"SELECT count(*) FROM heritage WHERE {field} IS NOT NULL AND trim({field}) <> ''").fetchone()[0]
        cov[field] = {"filled": n, "pct": round(100 * n / total, 1)}
    dup_uid = conn.execute(
        "SELECT count(*) FROM (SELECT uid FROM heritage GROUP BY uid HAVING count(*) > 1)").fetchone()[0]
    dup_name = conn.execute(
        "SELECT count(*) FROM (SELECT name FROM heritage GROUP BY name HAVING count(*) > 1)").fetchone()[0]
    bad_batch = conn.execute("SELECT count(*) FROM heritage WHERE batch NOT BETWEEN 1 AND 8").fetchone()[0]
    empty_name = conn.execute("SELECT count(*) FROM heritage WHERE trim(name) = ''").fetchone()[0]
    return {"total": total, "coverage": cov, "duplicate_uid": dup_uid,
            "duplicate_name_groups": dup_name, "bad_batch": bad_batch, "empty_name": empty_name,
            "per_province": counts(conn, "province")}
