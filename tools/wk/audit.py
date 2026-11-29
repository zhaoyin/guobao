"""源数据一致性审计：数量、逐省条数、源文件 sha256、字段覆盖、重复与批次。"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

from . import db, ingest, stats

CHECKS = ("源文件数", "逐省条数", "源文件 sha256", "总条数", "字段覆盖", "重复与批次", "全文索引")


@dataclass
class AuditReport:
    items: int = 0
    provinces: int = 0
    checks: list[tuple[str, bool, str]] = field(default_factory=list)
    seconds: float = 0.0

    @property
    def ok(self) -> bool:
        return all(ok for _, ok, _ in self.checks)


def audit(conn: sqlite3.Connection, data_root: Path) -> AuditReport:
    import time

    t0 = time.time()
    rep = AuditReport()

    if not data_root.is_dir():
        # 包内只有 DB（WorkBuddy 包不附源 JSON）：做库内一致性检查
        total = conn.execute("SELECT count(*) FROM heritage").fetchone()[0]
        fts = conn.execute("SELECT count(*) FROM heritage_fts").fetchone()[0]
        q = stats.quality(conn)
        rep.items = total
        rep.provinces = conn.execute("SELECT count(DISTINCT province_code) FROM heritage").fetchone()[0]
        meta = {r[0]: r[1] for r in conn.execute("SELECT key,value FROM meta")}
        deduped = int(meta.get("deduped") or 0)
        rep.checks = [
            ("库内记录数", total > 0, f"{total} 条（源 {meta.get('source_items', '?')} 条，去重 {deduped} 条）"),
            ("全文索引", fts == total, f"库 {total} / 索引 {fts}"),
            ("重复编号", q["duplicate_uid"] == 0, f"重复 {q['duplicate_uid']} 条"),
            ("批次范围", q["bad_batch"] == 0, f"越界 {q['bad_batch']} 条"),
        ]
        rep.seconds = time.time() - t0
        return rep

    db_rows = {r["province_code"]: r for r in conn.execute("SELECT * FROM source_file")}
    files = sorted(data_root.glob("*.json"))
    codes = {p.stem for p in files}
    rep.provinces = len(files)

    # 1/2/3：逐省条数与 sha256（库内条数按「源 - 已登记去重」比对）
    count_bad, sha_bad, total = [], [], 0
    db_counts = {r["province_code"]: r["n"] for r in conn.execute(
        "SELECT province_code, count(*) AS n FROM heritage GROUP BY province_code")}
    fixes_by_prov: dict[str, int] = {}
    for _uid, (prov, _reason) in ingest.DEDUPE.items():
        fixes_by_prov[prov] = fixes_by_prov.get(prov, 0) + 1
    for p in files:
        raw = p.read_bytes()
        items, _ = ingest.iter_items(p)
        n = len([x for x in items if isinstance(x, dict) and x.get("id") and x.get("name")])
        total += n
        row = db_rows.get(p.stem)
        expected = n - fixes_by_prov.get(p.stem, 0)
        got = db_counts.get(p.stem, 0)
        if row is None or row["items"] != n:
            count_bad.append(f"{p.stem}: 源文件表 {(row['items'] if row else '缺')} ≠ 源 {n}")
        elif got != expected:
            count_bad.append(f"{p.stem}: 源 {n}（去重后 {expected}）/ 库 {got}")
        if row is None or row["sha256"] != hashlib.sha256(raw).hexdigest():
            sha_bad.append(p.stem)
    rep.items = total
    rep.checks.append(("源文件数", len(files) == 31, f"{len(files)} 个省级文件"))
    rep.checks.append(("逐省条数", not count_bad, "; ".join(count_bad[:5]) or "全部一致（按去重后预期）"))
    rep.checks.append(("源文件 sha256", not sha_bad, "; ".join(sha_bad[:5]) or "全部一致"))

    # 4：总条数（源 - 已登记去重）
    db_total = conn.execute("SELECT count(*) FROM heritage").fetchone()[0]
    expected_total = total - len(ingest.DEDUPE)
    rep.checks.append(("总条数", db_total == expected_total,
                       f"源 {total} - 去重 {len(ingest.DEDUPE)} = {expected_total} / 库 {db_total}"))
    rep.checks.append(("去重修订", True,
                       "; ".join(f"{uid} {reason}" for uid, (_p, reason) in ingest.DEDUPE.items())
                       or "无"))

    # 5：字段覆盖——核心字段必须齐全；简介/价值/地址是上游可选字段，只报告不判失败
    q = stats.quality(conn)
    core = {}
    for field in ("name", "batch", "province", "category"):
        n = conn.execute(
            f"SELECT count(*) FROM heritage WHERE {field} IS NOT NULL AND trim({field}) <> ''").fetchone()[0]
        core[field] = n
    core_bad = [f"{k} 缺 {db_total - v} 条" for k, v in core.items() if v < db_total]
    rich = q["coverage"]
    rich_note = "；".join(f"{k} {v['pct']}%" for k, v in rich.items())
    rep.checks.append(("字段覆盖", not core_bad,
                       ("核心字段齐全；上游可选字段：" + rich_note) if not core_bad
                       else "; ".join(core_bad)))

    # 6：重复与批次
    problems = []
    if q["duplicate_uid"]:
        problems.append(f"重复 uid {q['duplicate_uid']}")
    if q["bad_batch"]:
        problems.append(f"批次越界 {q['bad_batch']}")
    if q["empty_name"]:
        problems.append(f"空名称 {q['empty_name']}")
    rep.checks.append(("重复与批次", not problems, "; ".join(problems) or "通过"))

    # 7：全文索引条数
    fts = conn.execute("SELECT count(*) FROM heritage_fts").fetchone()[0]
    rep.checks.append(("全文索引", fts == db_total, f"库 {db_total} / 索引 {fts}"))

    rep.seconds = time.time() - t0
    return rep


def report_text(rep: AuditReport) -> str:
    lines = [f"源数据审计：{'PASS' if rep.ok else 'FAIL'}"
             f"（{rep.items} 条 / {rep.provinces} 个省级文件 / {rep.seconds:.2f}s）", ""]
    for name, ok, detail in rep.checks:
        lines.append(f"{'OK  ' if ok else 'FAIL'} {name}：{detail}")
    return "\n".join(lines)
