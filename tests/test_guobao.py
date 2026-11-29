"""国保技能测试：建库、审计、检索、统计、导出、CLI。"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from wk import audit, db, ingest, search, stats  # noqa: E402

DATA = ROOT / "sources" / "data" / "national-level"
PY = sys.executable
CLI = str(ROOT / "tools" / "guobao.py")


class TestBuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.db = pathlib.Path(cls.tmp.name) / "t.db"
        cls.conn = db.open_db(cls.db)
        cls.rep = ingest.build(cls.conn, DATA)

    @classmethod
    def tearDownClass(cls):
        cls.conn.close()
        cls.tmp.cleanup()

    def test_counts(self):
        self.assertEqual(self.rep.items, 5108)
        self.assertEqual(self.rep.source_items, 5109)
        self.assertEqual(len(self.rep.deduped), 1)
        self.assertEqual(self.rep.provinces, 31)
        self.assertEqual(self.rep.batches, 8)

    def test_deduped_duplicate(self):
        rows = search.search(self.conn, search.Query(kw="八宝山", limit=10))
        self.assertEqual([r["uid"] for r in rows], ["7-1991-5-330"])
        self.assertEqual(rows[0]["era"], "近现代")

    def test_audit_passes(self):
        r = audit.audit(self.conn, DATA)
        self.assertTrue(r.ok, [c for c in r.checks if not c[1]])

    def test_search_name(self):
        rows = search.search(self.conn, search.Query(kw="故宫", limit=5))
        self.assertTrue(any("故宫" in r["name"] for r in rows))

    def test_filter_province_batch(self):
        rows = search.search(self.conn, search.Query(province="山西", batch=7, limit=1000))
        self.assertGreater(len(rows), 100)
        self.assertTrue(all(r["province"] == "山西省" and r["batch"] == 7 for r in rows))

    def test_count_total(self):
        n = search.count(self.conn, search.Query(kw="寺"))
        self.assertGreater(n, 100)

    def test_batch_sums(self):
        rows = stats.counts(self.conn, "batch")
        self.assertEqual(sum(n for _, n in rows), 5108)
        self.assertEqual(dict(rows)["7"], 1944)

    def test_cross_matrix(self):
        data = stats.cross(self.conn, "batch", "category")
        self.assertEqual(sum(sum(v.values()) for v in data["matrix"].values()), 5108)

    def test_quality_core_fields(self):
        q = stats.quality(self.conn)
        self.assertEqual(q["coverage"]["era"]["pct"], 100.0)
        self.assertEqual(q["duplicate_uid"], 0)
        self.assertEqual(q["bad_batch"], 0)

    def test_get_detail(self):
        row = search.get(self.conn, "故宫")
        self.assertIsNotNone(row)
        self.assertEqual(row["batch"], 1)


class TestCli(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.db = pathlib.Path(cls.tmp.name) / "cli.db"
        subprocess.run([PY, CLI, "build", "--db", str(cls.db)], check=True,
                       capture_output=True, text=True)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_cli(self, *args):
        return subprocess.run([PY, CLI, *args, "--db", str(self.db)],
                              capture_output=True, text=True)

    def test_search_json(self):
        r = self.run_cli("search", "故宫", "--json")
        data = json.loads(r.stdout)
        self.assertTrue(any("故宫" in x["name"] for x in data["rows"]))

    def test_stats(self):
        r = self.run_cli("stats", "--by", "batch")
        self.assertIn("合计", r.stdout)

    def test_export_csv(self):
        out = pathlib.Path(self.tmp.name) / "all.csv"
        r = self.run_cli("export", "--format", "csv", "--out", str(out))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(out.read_text("utf-8").splitlines()) - 1, 5108)

    def test_audit_cli(self):
        r = self.run_cli("audit")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("PASS", r.stdout)


if __name__ == "__main__":
    unittest.main()
