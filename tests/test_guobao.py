"""国保技能测试：建库、审计、检索、别名、年代归一、行政层级、统计、导出、CLI。"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import tempfile
import unittest
from urllib.parse import quote

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from wk import audit, db, era, format as fmt, hanzi, ingest, search, stats  # noqa: E402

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

    def test_get_all_same_name(self):
        rows = search.get(self.conn, "兴国寺塔", all_matches=True)
        self.assertEqual(len(rows), 3)
        self.assertEqual(len({r["uid"] for r in rows}), 3)
        self.assertEqual(search.get(self.conn, "兴国寺塔")["uid"], rows[0]["uid"])

    def test_detail_map_links(self):
        row = search.get(self.conn, "故宫")
        text = fmt.render_detail(row)
        expected = quote("故宫 北京市", safe="")
        self.assertIn(f"uri.amap.com/search?keyword={expected}", text)
        self.assertIn(f"map.baidu.com/search/{expected}", text)
        self.assertIn("未使用坐标", text)

    def test_multi_token_and(self):
        rows = search.search(self.conn, search.Query(kw="山西 石窟", limit=100))
        self.assertGreaterEqual(len(rows), 10)
        self.assertTrue(all(r["province"] == "山西省" for r in rows))
        self.assertEqual(search.search(self.conn, search.Query(kw="山西 莫高窟")), [])

    def test_multi_token_any(self):
        rows = search.search(self.conn, search.Query(kw="故宫 莫高窟", any_token=True, limit=100))
        names = {r["name"] for r in rows}
        self.assertIn("故宫", names)
        self.assertIn("莫高窟", names)

    def test_alias_gugong(self):
        rows = search.search(self.conn, search.Query(kw="紫禁城", limit=10))
        self.assertEqual([r["name"] for r in rows], ["故宫"])

    def test_alias_mogao(self):
        names = {r["name"] for r in search.search(self.conn, search.Query(kw="千佛洞", limit=50))}
        self.assertIn("莫高窟", names)

    def test_alias_yungang(self):
        rows = search.search(self.conn, search.Query(kw="云岗石窟", limit=10))
        self.assertEqual([r["name"] for r in rows], ["云冈石窟"])

    @unittest.skipUnless(hanzi.AVAILABLE, "需要可选依赖 zhconv")
    def test_traditional_query(self):
        self.assertEqual(
            [r["name"] for r in search.search(self.conn, search.Query(kw="趙州橋", limit=10))],
            ["安济桥"])
        self.assertEqual(
            [r["name"] for r in search.search(self.conn, search.Query(kw="雲岡石窟", limit=10))],
            ["云冈石窟"])

    def test_dynasty_filter_normalized(self):
        song = search.search(self.conn, search.Query(dynasty="宋", limit=10000))
        self.assertGreater(len(song), 400)
        for r in song:
            self.assertIn("宋", (r["era_dynasty"] or "").split(","))
        # 北宋/南宋归一到宋，命中同一集合
        self.assertEqual(len(search.search(self.conn, search.Query(dynasty="北宋", limit=10000))),
                         len(song))
        self.assertEqual(len(search.search(self.conn, search.Query(dynasty="南宋", limit=10000))),
                         len(song))

    def test_century_filter(self):
        rows = search.search(self.conn, search.Query(century=11, limit=10000))
        self.assertGreater(len(rows), 500)
        for r in rows:
            self.assertLessEqual(r["era_from"], 1100)
            self.assertGreaterEqual(r["era_to"], 1001)

    def test_year_filter(self):
        rows = search.search(self.conn, search.Query(year=1930, limit=10000))
        self.assertGreater(len(rows), 100)
        for r in rows:
            self.assertLessEqual(r["era_from"], 1930)
            self.assertGreaterEqual(r["era_to"], 1930)

    def test_city_level_filter(self):
        rows = search.search(self.conn, search.Query(city_level="区", limit=10000))
        self.assertEqual(len(rows), 967)
        self.assertTrue(all(r["admin_level"] == "区" and r["city"].endswith("区") for r in rows))

    def test_city_rank_prefecture_only(self):
        rows = stats.counts(self.conn, "city", limit=5)
        self.assertEqual(rows[0], ("苏州市", 28))
        self.assertNotIn("西城区", [k for k, _ in rows])
        note = stats.city_note(self.conn)
        self.assertIn("区/县级", note)
        self.assertIn("3537", note)

    def test_stats_dynasty(self):
        data = dict(stats.dynasty_counts(self.conn))
        self.assertGreater(data["宋"], 400)
        self.assertNotIn("北宋", data)      # 已归一到宋
        self.assertGreater(sum(data.values()), 5108)   # 多朝代记录重复计数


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

    def test_show_text_detail(self):
        r = self.run_cli("show", "故宫")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("编号：1-0100-3-053", r.stdout)
        self.assertIn("级别：国家级", r.stdout)
        self.assertIn("地图检索", r.stdout)

    def test_show_duplicate_candidates(self):
        r = self.run_cli("show", "兴国寺塔")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("3 条同名记录", r.stdout)
        self.assertIn("7-0953-3-251", r.stdout)
        self.assertIn("7-1163-3-461", r.stdout)
        self.assertIn("--pick", r.stdout)

    def test_show_pick(self):
        r = self.run_cli("show", "兴国寺塔", "--pick", "2", "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)["uid"], "7-1138-3-436")

    def test_show_duplicate_json(self):
        r = self.run_cli("show", "兴国寺塔", "--json")
        data = json.loads(r.stdout)
        self.assertEqual(len(data["matches"]), 3)

    def test_show_single_json_compatible(self):
        r = self.run_cli("show", "故宫", "--json")
        data = json.loads(r.stdout)
        self.assertIsInstance(data, dict)
        self.assertEqual(data["uid"], "1-0100-3-053")

    def test_search_any_cli(self):
        r = self.run_cli("search", "故宫 莫高窟", "--any", "--json")
        names = {x["name"] for x in json.loads(r.stdout)["rows"]}
        self.assertIn("故宫", names)
        self.assertIn("莫高窟", names)

    def test_query_dynasty_cli(self):
        r = self.run_cli("query", "--dynasty", "宋", "--limit", "1", "--total")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("共 503 条", r.stdout)

    def test_rank_city_note(self):
        r = self.run_cli("rank", "--by", "city", "--top", "5")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("苏州市", r.stdout)
        self.assertIn("未计入城市排行", r.stdout)


class TestEra(unittest.TestCase):
    def test_parent_normalization(self):
        self.assertEqual(era.parse("北宋").labels, ["宋"])
        self.assertEqual(era.parse("南宋").labels, ["宋"])
        self.assertEqual(era.parse("西汉").labels, ["汉"])
        self.assertEqual(era.parse("北魏").labels, ["南北朝"])
        self.assertEqual(era.parse("西周").labels, ["西周"])
        self.assertEqual(era.parse("后周").labels, ["五代十国"])

    def test_multi_segment(self):
        info = era.parse("宋至清")
        self.assertEqual(info.labels, ["宋", "清"])
        self.assertEqual((info.year_from, info.year_to), (960, 1912))

    def test_year_value(self):
        info = era.parse("1930年")
        self.assertEqual(info.labels, ["民国"])
        self.assertEqual((info.year_from, info.year_to), (1930, 1930))

    def test_bce_range(self):
        info = era.parse("公元前2000年~公元前1500年")
        self.assertEqual((info.year_from, info.year_to), (-2000, -1500))

    def test_unparsable_text(self):
        info = era.parse("更新世")
        self.assertEqual((info.labels, info.year_from, info.year_to), ([], None, None))


if __name__ == "__main__":
    unittest.main()
