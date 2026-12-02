"""SQLite schema（v2）：一条国保 = 一行 heritage，附全文倒排与源数据指纹。

v2 在 v1 上增加 4 列：era_dynasty / era_from / era_to（年代归一）与 admin_level（城市行政层级）。
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA_VERSION = 2

BATCH_YEARS = {1: 1961, 2: 1982, 3: 1988, 4: 1996, 5: 2001, 6: 2006, 7: 2013, 8: 2019}

DDL = """
PRAGMA user_version = 2;

CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);

CREATE TABLE IF NOT EXISTS heritage(
  id               INTEGER PRIMARY KEY,
  uid              TEXT UNIQUE NOT NULL,     -- 上游 id
  name             TEXT NOT NULL,
  level            TEXT,                     -- 国家级（本库只收国保）
  batch            INTEGER NOT NULL,
  batch_year       INTEGER,
  category         TEXT,                     -- 中文类别
  category_slug    TEXT,                     -- 上游英文 slug
  province         TEXT,
  province_code    TEXT,                     -- 省级文件编号（11=北京 …）
  city             TEXT,
  district         TEXT,
  address          TEXT,
  era              TEXT,                     -- 上游自由文本原文（745 个值）
  era_dynasty      TEXT,                     -- 归一后的朝代标签，逗号分隔（如「宋,清」）
  era_from         INTEGER,                  -- 起始年（公元前为负）
  era_to           INTEGER,                  -- 结束年
  admin_level      TEXT,                     -- city 的行政层级：市/区/县/其他
  description      TEXT,
  historical_value TEXT,
  sources_json     TEXT,
  last_updated     TEXT,
  data_quality     TEXT,
  contributors     TEXT,
  search_text      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS heritage_batch ON heritage(batch);
CREATE INDEX IF NOT EXISTS heritage_province ON heritage(province);
CREATE INDEX IF NOT EXISTS heritage_city ON heritage(city);
CREATE INDEX IF NOT EXISTS heritage_category ON heritage(category);
CREATE INDEX IF NOT EXISTS heritage_era ON heritage(era);
CREATE INDEX IF NOT EXISTS heritage_dynasty ON heritage(era_dynasty);
CREATE INDEX IF NOT EXISTS heritage_admin_level ON heritage(admin_level);

-- 二元字全文倒排（contentless + detail=none）：中文 2 字词可原生命中
CREATE VIRTUAL TABLE IF NOT EXISTS heritage_fts USING fts5(
  bigram, content='', tokenize='unicode61', detail=none
);

CREATE TABLE IF NOT EXISTS source_file(
  province_code TEXT PRIMARY KEY,
  path          TEXT,
  items         INTEGER,
  sha256        TEXT,
  mtime         TEXT
);
"""


def open_db(path: str | Path, readonly: bool = False) -> sqlite3.Connection:
    p = Path(path)
    if readonly:
        conn = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
    else:
        conn = sqlite3.connect(p)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    if not readonly:
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA synchronous=NORMAL")
    cur.execute("PRAGMA cache_size=-32768")
    return conn


def create_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(DDL)
    conn.commit()


def get_meta(conn: sqlite3.Connection, key: str, default: str | None = None) -> str | None:
    row = conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


def set_meta(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, str(value)),
    )
