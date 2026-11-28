#!/usr/bin/env python3
"""WorkBuddy 打包：SKILL.md 在根层、≤3 MB、无 __MACOSX/.DS_Store。

本技能数据只有 2.2 MB，直接内嵌 `data/heritage.db`，用户安装后零下载即可查询。
"""
from __future__ import annotations

import argparse
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PKG = ROOT / "platform" / "workbuddy"
DIST = ROOT / "dist"
REQUIRED = ["name", "display_name", "display_name_en", "description",
            "description_zh", "description_en", "version", "author"]
MAX_BYTES = 3 * 1024 * 1024
ROOT_ALLOWED = {"SKILL.md", "LICENSE", "scripts", "references", "templates", "assets", "data"}


def validate(skill: Path) -> tuple[dict, list[str]]:
    text = skill.read_text("utf-8")
    if not text.startswith("---"):
        return {}, ["SKILL.md 缺少 YAML frontmatter"]
    body = text.split("---", 2)[1]
    fields = {}
    for line in body.splitlines():
        if ":" not in line or line.strip().startswith("#"):
            continue
        k, v = line.split(":", 1)
        fields[k.strip()] = v.strip().strip('"').strip("'")
    errors = [f"缺少必填字段：{k}" for k in REQUIRED if not fields.get(k)]
    for k, v in fields.items():
        if ": " in v and k.startswith("description"):
            errors.append(f"{k} 含「半角冒号+空格」，会被 YAML 误解析")
    zh = re.findall(r"^\s+-\s", text.split("examples_zh:", 1)[1].split("examples_en:", 1)[0], re.M) \
        if "examples_zh:" in text and "examples_en:" in text else []
    if len(zh) > 3:
        errors.append(f"examples_zh 最多 3 条，当前 {len(zh)} 条")
    lines = len(text.splitlines())
    if lines > 200:
        errors.append(f"SKILL.md 正文 {lines} 行，超过 200 行")
    return fields, errors


def gather() -> list[tuple[str, Path]]:
    entries: list[tuple[str, Path]] = [("SKILL.md", PKG / "SKILL.md")]
    if (ROOT / "LICENSE").exists():
        entries.append(("LICENSE", ROOT / "LICENSE"))
    for name in ("guobao.py",):
        p = ROOT / "tools" / name
        if p.exists():
            entries.append((f"scripts/{name}", p))
    wk = ROOT / "tools" / "wk"
    for p in sorted(wk.glob("*.py")):
        entries.append((f"scripts/wk/{p.name}", p))
    db = ROOT / "data" / "heritage.db"
    if not db.exists():
        sys.exit("缺少 data/heritage.db：先运行 python3 tools/guobao.py build")
    entries.append(("data/heritage.db", db))
    for extra in ("references", "assets", "templates"):
        d = PKG / extra
        if d.is_dir():
            for p in sorted(d.rglob("*")):
                if p.is_file():
                    entries.append((f"{extra}/{p.relative_to(d).as_posix()}", p))
    return entries


def build(check_only: bool = False) -> dict:
    fields, errors = validate(PKG / "SKILL.md")
    entries = gather()
    version = fields.get("version") or "0.0.0"
    out = DIST / f"workbuddy-guobao-{version}.zip"
    total = sum(p.stat().st_size for _, p in entries)
    if total > MAX_BYTES:
        errors.append(f"未压缩总体积 {total/1e6:.2f} MB 超过 3 MB")
    tops = {n.split("/")[0] for n, _ in entries}
    bad = tops - ROOT_ALLOWED
    if bad:
        errors.append(f"根层出现不允许的条目：{sorted(bad)}")
    for name, _ in entries:
        if ".DS_Store" in name or "__MACOSX" in name:
            errors.append(f"包内出现系统元数据：{name}")
    if errors:
        for e in errors:
            print("✗", e, file=sys.stderr)
        return {"ok": False, "errors": errors}
    if check_only:
        print(f"✓ 校验通过（{len(entries)} 条目，未压缩 {total/1e3:.0f} KB）")
        return {"ok": True, "entries": len(entries), "bytes": total}
    DIST.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for arc, path in entries:
            info = zipfile.ZipInfo(arc, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, path.read_bytes())
    size = out.stat().st_size
    if size > MAX_BYTES:
        out.unlink()
        print(f"✗ 打包后 {size/1e6:.2f} MB 超过 3 MB", file=sys.stderr)
        return {"ok": False, "errors": ["超过 3 MB"]}
    print(f"✓ ZIP：{out}")
    print(f"  体积 {size:,} B（{size/1024:.0f} KB）｜条目 {len(entries)}")
    return {"ok": True, "zip": str(out), "bytes": size, "entries": len(entries)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    result = build(check_only=args.check)
    if args.json:
        import json
        print(json.dumps(result, ensure_ascii=False))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
