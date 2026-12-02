#!/usr/bin/env python3
"""guobao 命令行：全国重点文物保护单位查询与分析。

  python3 tools/guobao.py build [--data-root sources/data/national-level] [--db data/heritage.db]
  python3 tools/guobao.py search 故宫 [--province 北京] [--batch 1] [--category 古建筑]
  python3 tools/guobao.py search "山西 石窟" [--any] [--limit 10] [--total]
  python3 tools/guobao.py query --dynasty 宋 --century 11 --city-level 市
  python3 tools/guobao.py show 1-1-001
  python3 tools/guobao.py show 兴国寺塔 [--pick 2]
  python3 tools/guobao.py stats --by province --top 15
  python3 tools/guobao.py stats --by dynasty
  python3 tools/guobao.py stats --cross batch,category
  python3 tools/guobao.py rank --by city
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
    conn = db.open_db(p, readonly=True)
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    if version != db.SCHEMA_VERSION:
        conn.close()
        sys.exit(f"数据库 schema v{version}，当前代码需要 v{db.SCHEMA_VERSION}；"
                 "请重新运行：python3 tools/guobao.py build")
    return conn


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
    unnorm = conn.execute("SELECT count(*) FROM heritage WHERE era_dynasty IS NULL").fetchone()[0]
    print(f"建库完成：{out}")
    print(f"  记录 {rep.items}｜省级文件 {rep.provinces}｜批次 {rep.batches}"
          f"｜体积 {out.stat().st_size/1e6:.1f} MB｜耗时 {rep.seconds:.2f}s")
    print(f"  年代归一 {rep.items - unnorm}/{rep.items} 条（余下为非断代文本，保留原 era）")
    for m in rep.missing[:10]:
        print("  ⚠", m)
    return 0


def _query(args) -> search.Query:
    return search.Query(
        kw=args.keyword, province=args.province, city=args.city, batch=args.batch,
        category=args.category, era=args.era, level=args.level,
        dynasty=args.dynasty, century=args.century, year=args.year,
        city_level=args.city_level, any_token=args.any,
        sort=args.sort, limit=args.limit, offset=args.offset,
    )


def cmd_search(args) -> int:
    conn = _conn(args)
    q = _query(args)
    t0 = time.perf_counter()
    try:
        rows = search.search(conn, q)
        total = search.count(conn, q) if args.total else None
    except ValueError as exc:   # --century 等参数口径错误
        sys.exit(str(exc))
    ms = (time.perf_counter() - t0) * 1000
    if args.json:
        print(fmt.to_json({"total": total, "rows": [fmt.row_dict(r) for r in rows]}))
        return 0
    title = f"# 检索「{q.kw or '结构化条件'}」→ {len(rows)} 条｜{ms:.0f} ms"
    print(fmt.render_list(rows, title=title, total=total))
    return 0


def cmd_show(args) -> int:
    conn = _conn(args)
    rows = search.get(conn, args.key, all_matches=True)
    if not rows:
        print(f"未找到：{args.key}")
        return 1
    if args.pick is not None:
        if not 1 <= args.pick <= len(rows):
            print(f"--pick 超出范围：1~{len(rows)}")
            return 1
        rows = [rows[args.pick - 1]]
    if args.json:
        # 单条保持旧格式（单对象）；同名多条返回 {"matches": [...]}，--pick 取单条
        payload = fmt.row_dict(rows[0]) if len(rows) == 1 else {
            "matches": [fmt.row_dict(r) for r in rows]}
        print(fmt.to_json(payload))
        return 0
    if len(rows) == 1:
        print(fmt.render_detail(rows[0]))
    else:
        exact = all(r["name"] == args.key for r in rows)
        title = (f"# 「{args.key}」有 {len(rows)} 条同名记录" if exact
                 else f"# 「{args.key}」有 {len(rows)} 条名称匹配记录")
        note = None if exact or len(rows) < 50 else "仅列出前 50 条，请用更精确的名称"
        print(fmt.render_candidates(rows, title=title, note=note))
    return 0


def cmd_stats(args) -> int:
    conn = _conn(args)
    if args.cross:
        a, _, b = args.cross.replace("，", ",").partition(",")
        try:
            data = stats.cross(conn, a.strip(), b.strip())
        except ValueError as exc:
            sys.exit(str(exc))
        print(fmt.to_json(data) if args.json else fmt.render_cross(data))
        return 0
    if args.by:
        try:
            rows = stats.counts(conn, args.by, limit=args.top)
        except ValueError as exc:
            sys.exit(str(exc))
        total, note = None, None
        if args.by == "city":
            total = conn.execute(
                "SELECT count(*) FROM heritage WHERE admin_level='市'").fetchone()[0]
            note = stats.city_note(conn)
        elif args.by == "dynasty":
            total = conn.execute("SELECT count(*) FROM heritage").fetchone()[0]
            note = "多朝代记录在每个标签下各计一次，故标签合计大于记录总数"
        title = f"# 按 {args.by} 统计（Top {args.top}）"
        print(fmt.to_json(rows) if args.json
              else fmt.render_counts(rows, title=title, total=total, note=note))
        return 0
    ov = stats.overview(conn)
    if args.json:
        print(fmt.to_json(ov))
        return 0
    print(f"# 国保全景：{ov['total']} 项｜{ov['provinces']} 个省级行政区"
          f"｜{ov['cities']} 个市级城市名（区/县另计）")
    print()
    print(fmt.render_counts(ov["batches"], title="## 批次"))
    print()
    print(fmt.render_counts(ov["categories"], title="## 类别"))
    print()
    print(fmt.render_counts(ov["provinces_top"], title="## 省份 Top 10"))
    return 0


def cmd_rank(args) -> int:
    conn = _conn(args)
    try:
        rows = stats.counts(conn, args.by, limit=args.top)
    except ValueError as exc:
        sys.exit(str(exc))
    if args.json:
        print(fmt.to_json(rows))
        return 0
    note, total = None, None
    if args.by == "city":
        total = conn.execute(
            "SELECT count(*) FROM heritage WHERE admin_level='市'").fetchone()[0]
        note = stats.city_note(conn)
    print(fmt.render_counts(rows, title=f"# {args.by} 排行", total=total, note=note))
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
    ap = argparse.ArgumentParser(
        prog="guobao", description="国保：全国重点文物保护单位查询分析",
        epilog="示例：guobao search '山西 石窟' --total｜guobao search 紫禁城"
               "｜guobao show 兴国寺塔 --pick 2｜guobao query --dynasty 宋 --century 11")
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
        s.add_argument("--dynasty", help="朝代标签（北宋/南宋归一到宋；多值逗号分隔并按 OR 命中）")
        s.add_argument("--century", type=int, help="公元第 N 世纪（按年代区间重叠命中；公元前请用 --year 负数）")
        s.add_argument("--year", type=int, help="年份（公元前用负数，如 -2000）")
        s.add_argument("--city-level", choices=search.CITY_LEVELS,
                       help="city 字段的行政层级（市/区/县/其他）")
        s.add_argument("--any", action="store_true", help="多词按 OR 匹配（默认 AND）")
        s.add_argument("--sort", default="batch", choices=["batch", "name", "province", "era"])
        s.add_argument("--limit", type=int, default=20); s.add_argument("--offset", type=int, default=0)
        s.add_argument("--total", action="store_true", help="附带总数")
        s.add_argument("--json", action="store_true")

    sh = add("show", cmd_show, "按编号/名称查看详情（同名多条列候选）")
    sh.add_argument("key")
    sh.add_argument("--pick", type=int, help="同名多条时选择第 N 条（1 起）")
    sh.add_argument("--json", action="store_true")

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
