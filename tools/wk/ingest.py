"""31 个省级 JSON → SQLite：heritage 表 + 全文倒排 + 源文件指纹。"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import time
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from . import db

_PUNCT = "，。、；：！？（）〔〕【】《》〈〉·…—～「」『』“”‘’\"'.,;:!?()[]{}<>"

# 上游快照里的重复记录（2026-11-29 对账）：同一处「八宝山革命公墓」登记了两行。
# 保留 7-1991-5-330（"北京市八宝山革命公墓"，年代「近现代」，国务院 2014 年增补、编号见官方名录），
# 剔除 7-1944-5-331（"八宝山革命公墓"，年代「1950年」）——第七批新增 1943 处 + 增补 1 处 = 1944 处，
# 重复行正是第七批多出的那 1 条（库内 1945）。
DEDUPE = {
    "7-1944-5-331": ("11", "与 7-1991-5-330 重复（同一处八宝山革命公墓），保留官方编号行"),
}

CATEGORY_CN = {
    "archaeological-sites": "古遗址",
    "ancient-tombs": "古墓葬",
    "ancient-buildings": "古建筑",
    "stone-carvings": "石窟寺及石刻",
    "modern-historic": "近现代重要史迹及代表性建筑",
    "others": "其他",
}


def category_cn(value: str | None) -> tuple[str | None, str | None]:
    raw = (value or "").strip()
    if not raw:
        return None, None
    return CATEGORY_CN.get(raw, raw), raw


def fold(s: str | None) -> str:
    if not s:
        return ""
    t = unicodedata.normalize("NFKC", str(s)).lower()
    return re.sub(r"[\s%s]+" % re.escape(_PUNCT), "", t)


def bigrams(s: str) -> str:
    out: list[str] = []
    prev = ""
    for ch in s:
        if ch.isspace():
            prev = ""
            continue
        if prev:
            out.append(prev + ch)
        prev = ch
    return " ".join(out)


@dataclass
class BuildReport:
    items: int = 0            # 入库条数（去重后）
    source_items: int = 0     # 源 JSON 条数（去重前）
    provinces: int = 0
    batches: int = 0
    seconds: float = 0.0
    missing: list[str] = field(default_factory=list)
    deduped: list[str] = field(default_factory=list)


def iter_items(path: Path):
    data = json.loads(path.read_text("utf-8"))
    items = data.get("items", data) if isinstance(data, dict) else data
    if isinstance(items, dict):
        items = list(items.values())
    return items, data


def build(conn: sqlite3.Connection, data_root: Path, verbose: bool = False) -> BuildReport:
    t0 = time.time()
    rep = BuildReport()
    db.create_schema(conn)
    for tbl in ("heritage", "source_file", "heritage_fts"):
        conn.execute(f"DELETE FROM {tbl}")

    files = sorted(data_root.glob("*.json"))
    seen_uid: set[str] = set()
    hid = 0
    for path in files:
        code = path.stem
        raw = path.read_bytes()
        items, doc = iter_items(path)
        province = (doc.get("province") if isinstance(doc, dict) else None) or (items[0].get("province") if items else "")
        valid = [i for i in items if isinstance(i, dict)
                 and str(i.get("id") or "").strip() and str(i.get("name") or "").strip()]
        upstream = len(valid)
        count = 0
        for item in items:
            if not isinstance(item, dict):
                continue
            uid = str(item.get("id") or "").strip()
            name = str(item.get("name") or "").strip()
            if not uid or not name:
                rep.missing.append(f"{code}: 缺 id/name 的记录")
                continue
            if uid in DEDUPE:
                rep.deduped.append(f"{uid}（{code}）")
                continue
            if uid in seen_uid:
                rep.missing.append(f"{code}: 重复 id {uid}")
                continue
            seen_uid.add(uid)
            batch = int(item.get("batch") or 0)
            search_text = fold(" ".join(str(item.get(k) or "") for k in (
                "name", "province", "city", "district", "address", "era",
                "category", "description", "historical_value")))
            cat_cn, cat_slug = category_cn(item.get("category"))
            hid += 1
            conn.execute(
                """INSERT INTO heritage(id,uid,name,level,batch,batch_year,category,category_slug,
                       province,province_code,city,district,address,era,description,historical_value,
                       sources_json,last_updated,data_quality,contributors,search_text)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (hid, uid, name, item.get("level") or "国家级", batch,
                 db.BATCH_YEARS.get(batch), cat_cn, cat_slug,
                 item.get("province") or province, code,
                 item.get("city"), item.get("district"), item.get("address"), item.get("era"),
                 item.get("description"), item.get("historical_value"),
                 json.dumps(item.get("sources"), ensure_ascii=False) if item.get("sources") else None,
                 item.get("last_updated"), item.get("data_quality"),
                 json.dumps(item.get("contributors"), ensure_ascii=False) if item.get("contributors") else None,
                 search_text),
            )
            conn.execute("INSERT INTO heritage_fts(rowid,bigram) VALUES(?,?)",
                         (hid, bigrams(search_text)))
            count += 1
        conn.execute(
            "INSERT OR REPLACE INTO source_file(province_code,path,items,sha256,mtime) VALUES(?,?,?,?,?)",
            (code, path.name, upstream, hashlib.sha256(raw).hexdigest(),
             time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(path.stat().st_mtime))),
        )
        rep.items += count
        rep.source_items += upstream
        rep.provinces += 1
        if verbose:
            print(f"  {path.name}: {count}", flush=True)

    rep.batches = conn.execute("SELECT count(DISTINCT batch) FROM heritage").fetchone()[0]
    rep.seconds = time.time() - t0
    db.set_meta(conn, "schema_version", str(db.SCHEMA_VERSION))
    db.set_meta(conn, "build_id", time.strftime("%Y-%m-%dT%H:%M:%S"))
    db.set_meta(conn, "items", str(rep.items))
    db.set_meta(conn, "source_items", str(rep.source_items))
    db.set_meta(conn, "deduped", str(len(rep.deduped)))
    db.set_meta(conn, "provinces", str(rep.provinces))
    db.set_meta(conn, "source_snapshot", _snapshot(conn))
    conn.commit()
    try:
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        conn.execute("PRAGMA journal_mode=DELETE")
    except sqlite3.OperationalError:
        pass
    return rep


def _snapshot(conn: sqlite3.Connection) -> str:
    rows = conn.execute("SELECT province_code,items,sha256 FROM source_file ORDER BY province_code").fetchall()
    blob = json.dumps([list(r) for r in rows], ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()
