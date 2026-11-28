"""SQLite schema（v1）：一条国保 = 一行 heritage，附全文倒排与源数据指纹。"""
from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA_VERSION = 1

BATCH_YEARS = {1: 1961, 2: 1982, 3: 1988, 4: 1996, 5: 2001, 6: 2006, 7: 2013, 8: 2019}

DDL = """
PRAGMA user_version = 1;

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
  era              TEXT,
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
