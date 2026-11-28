#!/usr/bin/env python3
"""guobao 命令行：全国重点文物保护单位查询与分析。

  python3 tools/guobao.py build [--data-root sources/data/national-level] [--db data/heritage.db]
  python3 tools/guobao.py search 故宫 [--province 北京] [--batch 1] [--category 古建筑]
  python3 tools/guobao.py show 1-1-001
  python3 tools/guobao.py stats --by province --top 15
  python3 tools/guobao.py stats --cross batch,category
  python3 tools/guobao.py rank --by province
  python3 tools/guobao.py timeline
  python3 tools/guobao.py quality
  python3 tools/guobao.py export --format csv --out out.csv
  python3 tools/guobao.py audit
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

from wk import __version__, audit as audit_mod, db, format as fmt, ingest, search, stats  # noqa: E402

DEFAULT_DATA = ROOT / "sources" / "data" / "national-level"
DEFAULT_DB = ROOT / "data" / "heritage.db"


def _conn(args):
    p = Path(args.db)
    if not p.exists():
        sys.exit(f"数据库不存在：{p}\n先运行：python3 tools/guobao.py build")
    return db.open_db(p, readonly=True)


def cmd_build(args) -> int:
    data = Path(args.data_root)
    if not data.is_dir():
        sys.exit(f"数据目录不存在：{data}")
    out = Path(args.db)
    out.parent.mkdir(parents=True, exist_ok=True)
    for suf in ("", "-wal", "-shm"):
        p = Path(str(out) + suf)
        if p.exists():
            p.unlink()
    conn = db.open_db(out)
    rep = ingest.build(conn, data, verbose=args.verbose)
    conn.commit()
    print(f"建库完成：{out}")
    print(f"  记录 {rep.items}｜省级文件 {rep.provinces}｜批次 {rep.batches}"
          f"｜体积 {out.stat().st_size/1e6:.1f} MB｜耗时 {rep.seconds:.2f}s")
    for m in rep.missing[:10]:
        print("  ⚠", m)
    return 0


def _query(args) -> search.Query:
    return search.Query(
        kw=args.keyword, province=args.province, city=args.city, batch=args.batch,
        category=args.category, era=args.era, level=args.level,
        sort=args.sort, limit=args.limit, offset=args.offset,
    )


def cmd_search(args) -> int:
    conn = _conn(args)
    q = _query(args)
    t0 = time.perf_counter()
    rows = search.search(conn, q)
    total = search.count(conn, q) if args.total else None
    ms = (time.perf_counter() - t0) * 1000
    if args.json:
        print(fmt.to_json({"total": total, "rows": [fmt.row_dict(r) for r in rows]}))
        return 0
    title = f"# 检索「{q.kw or '结构化条件'}」→ {len(rows)} 条｜{ms:.0f} ms"
    print(fmt.render_list(rows, title=title, total=total))
    return 0


def cmd_show(args) -> int:
    conn = _conn(args)
    row = search.get(conn, args.key)
    if not row:
        print(f"未找到：{args.key}")
        return 1
    print(fmt.to_json(row) if args.json else fmt.render_detail(row))
    return 0


def cmd_stats(args) -> int:
    conn = _conn(args)
    if args.cross:
        a, _, b = args.cross.replace("，", ",").partition(",")
        data = stats.cross(conn, a.strip(), b.strip())
        print(fmt.to_json(data) if args.json else fmt.render_cross(data))
        return 0
    if args.by:
        rows = stats.counts(conn, args.by, limit=args.top)
        print(fmt.to_json(rows) if args.json else fmt.render_counts(rows, title=f"# 按 {args.by} 统计（Top {args.top}）"))
        return 0
    ov = stats.overview(conn)
    if args.json:
        print(fmt.to_json(ov))
        return 0
    print(f"# 国保全景：{ov['total']} 项｜{ov['provinces']} 个省级行政区｜{ov['cities']} 个城市")
    print()
    print(fmt.render_counts(ov["batches"], title="## 批次"))
    print()
    print(fmt.render_counts(ov["categories"], title="## 类别"))
    print()
    print(fmt.render_counts(ov["provinces_top"], title="## 省份 Top 10"))
    return 0


def cmd_rank(args) -> int:
    conn = _conn(args)
    rows = stats.counts(conn, args.by, limit=args.top)
    print(fmt.to_json(rows) if args.json else fmt.render_counts(rows, title=f"# {args.by} 排行"))
    return 0


def cmd_timeline(args) -> int:
    conn = _conn(args)
    rows = conn.execute(
        "SELECT batch, batch_year, count(*) n FROM heritage GROUP BY batch ORDER BY batch").fetchall()
    data = [{"batch": r[0], "year": r[1], "count": r[2]} for r in rows]
    if args.json:
        print(fmt.to_json(data))
        return 0
    print("# 批次时间线")
    for d in data:
        print(f"  第{d['batch']}批 {d['year'] or '—'}  {d['count']:>5} 项")
    return 0


def cmd_quality(args) -> int:
    conn = _conn(args)
    q = stats.quality(conn)
    print(fmt.to_json(q) if args.json else fmt.render_quality(q))
    return 0


def cmd_export(args) -> int:
    conn = _conn(args)
    rows = search.search(conn, search.Query(limit=100000, sort=args.sort))
    out = Path(args.out)
    if args.format == "json":
        out.write_text(json.dumps([fmt.row_dict(r) for r in rows], ensure_ascii=False, indent=2), "utf-8")
    else:
        with out.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(list(search.FIELDS))
            for r in rows:
                w.writerow([r[k] for k in search.FIELDS])
    print(f"已导出 {len(rows)} 条 → {out}")
    return 0


def cmd_audit(args) -> int:
    conn = _conn(args)
    rep = audit_mod.audit(conn, Path(args.data_root))
    print(fmt.to_json({"ok": rep.ok, "items": rep.items,
                       "checks": [{"name": n, "ok": ok, "detail": d} for n, ok, d in rep.checks]})
          if args.json else audit_mod.report_text(rep))
    return 0 if rep.ok else 1


def cmd_stat(args) -> int:
    conn = _conn(args)
    meta = {r["key"]: r["value"] for r in conn.execute("SELECT key,value FROM meta")}
    print(fmt.to_json({"version": __version__, "db": str(Path(args.db)),
                       "size_mb": round(Path(args.db).stat().st_size / 1e6, 1), "meta": meta}))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="guobao", description="国保：全国重点文物保护单位查询分析")
    ap.add_argument("--version", action="version", version=f"guobao {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add(name, func, help_text):
        sp = sub.add_parser(name, help=help_text)
        sp.add_argument("--db", default=str(DEFAULT_DB))
        sp.set_defaults(func=func)
        return sp

    b = add("build", cmd_build, "从省级 JSON 建库")
    b.add_argument("--data-root", default=str(DEFAULT_DATA))
    b.add_argument("--verbose", action="store_true")

    for name in ("search", "query"):
        s = add(name, cmd_search, "关键词 + 结构化过滤")
        s.add_argument("keyword", nargs="?")
        s.add_argument("--province"); s.add_argument("--city")
        s.add_argument("--batch", type=int); s.add_argument("--category")
        s.add_argument("--era"); s.add_argument("--level")
        s.add_argument("--sort", default="batch", choices=["batch", "name", "province", "era"])
        s.add_argument("--limit", type=int, default=20); s.add_argument("--offset", type=int, default=0)
        s.add_argument("--total", action="store_true", help="附带总数")
        s.add_argument("--json", action="store_true")

    sh = add("show", cmd_show, "按编号/名称查看详情")
    sh.add_argument("key"); sh.add_argument("--json", action="store_true")

    st = add("stats", cmd_stats, "全景/维度/交叉统计")
    st.add_argument("--by"); st.add_argument("--cross"); st.add_argument("--top", type=int, default=15)
    st.add_argument("--json", action="store_true")

    r = add("rank", cmd_rank, "维度排行")
    r.add_argument("--by", default="province"); r.add_argument("--top", type=int, default=20)
    r.add_argument("--json", action="store_true")

    t = add("timeline", cmd_timeline, "批次时间线"); t.add_argument("--json", action="store_true")
    q = add("quality", cmd_quality, "数据质量与覆盖"); q.add_argument("--json", action="store_true")
    e = add("export", cmd_export, "导出 CSV/JSON")
    e.add_argument("--format", choices=["csv", "json"], default="csv")
    e.add_argument("--out", required=True); e.add_argument("--sort", default="batch")
    a = add("audit", cmd_audit, "源数据一致性审计")
    a.add_argument("--data-root", default=str(DEFAULT_DATA)); a.add_argument("--json", action="store_true")
    add("stat", cmd_stat, "库规模与元信息")

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
