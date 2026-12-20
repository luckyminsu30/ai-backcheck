import json
import tempfile
import unittest
from pathlib import Path

from backcheck.build import build, page_id

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "samples" / "raw"


class BuildFromSamples(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name)
        cls.index = build(SAMPLES, cls.out)
        cls.pages = {
            c["key"]: json.loads((cls.out / "c" / f"{c['id']}.json").read_text()) for c in cls.index["categories"]
        }

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def brand(self, key, name):
        return next(b for b in self.pages[key]["brands"] if b["name"] == name)

    def check(self, key, name, cid):
        return next(c for c in self.brand(key, name)["checks"] if c["id"] == cid)

    def test_index(self):
        self.assertTrue(self.index["meta"]["is_sample"])
        self.assertEqual([c["key"] for c in self.index["categories"]], ["sample-password-manager", "sample-antivirus"])
        self.assertEqual(self.index["meta"]["week_start"], "2026-12-14")

    def test_brand_level_sources(self):
        kv = self.brand("sample-password-manager", "KeyVault")
        self.assertEqual(kv["source_scope"], "brand")
        look = self.check("sample-password-manager", "KeyVault", "lookalike")
        self.assertEqual(look["status"], "warn")
        self.assertEqual(
            sorted(i["domain"] for i in look["detail"]["items"]), ["keyvau1t.example", "keyvault-login.example"]
        )
        self.assertEqual(self.check("sample-password-manager", "KeyVault", "steadiness")["status"], "good")
        self.assertEqual(
            self.check("sample-password-manager", "KeyVault", "consensus")["summary"], "AI 6곳 중 6곳이 꼽음"
        )

    def test_no_website_brand(self):
        self.assertEqual(self.check("sample-password-manager", "VaultIt", "lookalike")["status"], "none")
        self.assertEqual(self.check("sample-password-manager", "VaultIt", "steadiness")["status"], "none")  # 기록 1주

    def test_website_from_entity_and_category_sources(self):
        g = self.brand("sample-antivirus", "GuardOne")
        self.assertEqual(g["website"], "https://guardone.example")
        self.assertEqual(g["source_scope"], "category")
        look = self.check("sample-antivirus", "GuardOne", "lookalike")
        self.assertEqual([i["domain"] for i in look["detail"]["items"]], ["guard0ne.example"])

    def test_short_name_and_other_tld(self):
        zen = self.check("sample-antivirus", "Zen", "lookalike")
        self.assertEqual(zen["status"], "good")  # zenith-news.example 은 닮은꼴로 보지 않는다
        cpc = self.check("sample-antivirus", "CleanPC", "lookalike")
        self.assertEqual([i["reason"] for i in cpc["detail"]["items"]], ["same_name_other_tld"])

    def test_domain_table(self):
        p = self.pages["sample-password-manager"]
        self.assertEqual(p["counts"]["lookalike"], 4)
        self.assertEqual(p["counts"]["unknown"], 1)
        first = p["domains"][0]
        self.assertEqual(first["domain"], "keyvault.example")
        self.assertEqual(first["verdict_ko"], "공식")

    def test_never_asserts_impersonation(self):
        text = (self.out / "index.json").read_text() + "".join(p.read_text() for p in (self.out / "c").glob("*.json"))
        for word in ("사칭", "피싱", "phishing", "scam"):
            self.assertNotIn(word, text)

    def test_page_id(self):
        used = set()
        self.assertEqual(page_id("Security/AntiVirus", used), "security-antivirus")
        self.assertEqual(page_id("security antivirus", used), "security-antivirus-2")
        self.assertEqual(page_id("보안", used), "category")


class MoveTest(unittest.TestCase):
    def test_rank_movement_labels(self):
        from backcheck.build import _move

        self.assertEqual(_move({"rank": 2, "previous_rank": 4}), "▲2")
        self.assertEqual(_move({"rank": 5, "previous_rank": 4}), "▼1")
        self.assertEqual(_move({"rank": 3, "previous_rank": 3}), "–")
        self.assertEqual(_move({"rank": 3, "previous_rank": None}), "")  # GenRank: 새로 들었거나 비교할 수 없음
        self.assertEqual(_move({"rank": 3}), "")

    def test_rank_movement_direction(self):
        from backcheck.build import _move_dir

        self.assertEqual(_move_dir({"rank": 2, "previous_rank": 4}), "up")
        self.assertEqual(_move_dir({"rank": 5, "previous_rank": 4}), "down")
        self.assertEqual(_move_dir({"rank": 3, "previous_rank": 3}), "same")
        self.assertEqual(_move_dir({"rank": 3, "previous_rank": None}), "")


class WatchTest(unittest.TestCase):
    """목록 첫 화면의 '이번 주 눈여겨볼 것'."""

    def brand(self, name, rank, prev=None, rates=(1.0, 1.0), looks=0):
        models = [{"name": f"AI{i}", "rate": r, "mentioned": r > 0} for i, r in enumerate(rates)]
        k = sum(r > 0 for r in rates)
        return {
            "name": name,
            "rank": rank,
            "previous_rank": prev,
            "checks": [
                {"id": "consensus", "detail": {"k": k, "n": len(rates), "models": models}},
                {"id": "lookalike", "detail": {"items": [{"domain": "x.example"}] * looks}},
            ],
        }

    def watch(self, *brands):
        from backcheck.build import _pick_watch, _watch

        return _pick_watch(_watch("cat", {"category": {"name": "카테고리"}, "brands": list(brands)}))

    def test_each_kind(self):
        got = self.watch(
            self.brand("닮은", 1, looks=2),
            self.brand("차이", 2, rates=(1.0, 0.08)),
            self.brand("오름", 3, prev=6),
            self.brand("내림", 5, prev=3),
            self.brand("소수", 9, rates=(0.3, 0, 0, 0, 0, 0)),
        )
        self.assertEqual([w["kind"] for w in got], ["lookalike", "gap", "move", "move", "split"])
        self.assertEqual(got[1]["text"], "AI1에서는 8%만 언급 (가장 많이 언급한 AI 100%)")
        self.assertEqual((got[2]["label"], got[2]["tone"], got[2]["text"]), ("▲3", "up", "순위 6위 → 3위"))
        self.assertEqual((got[3]["label"], got[3]["tone"]), ("▼2", "down"))
        self.assertEqual(got[4]["text"], "AI 6곳 중 1곳만 꼽음")
        self.assertNotIn("score", got[0])

    def test_quiet_week_and_thresholds(self):
        got = self.watch(
            self.brand("한 칸", 2, prev=3),  # 한 칸 움직임은 넣지 않는다
            self.brand("고른 편", 3, rates=(0.6, 0.2)),  # 가장 많이 언급한 AI 가 60%면 차이로 보지 않는다
            self.brand("새로 듦", 4, prev=None),  # GenRank 가 비교할 수 없다고 한 경우
        )
        self.assertEqual(got, [])

    def test_limits_keep_biggest(self):
        brands = [self.brand(f"b{i}", i + 1, rates=(1.0, 0.5 - i * 0.05)) for i in range(7)]
        got = self.watch(*brands)
        self.assertEqual([w["brand"] for w in got], ["b6", "b5", "b4", "b3"])


if __name__ == "__main__":
    unittest.main()


class OtherBrandNote(unittest.TestCase):
    def test_category_scope_notes_other_brands(self):
        with tempfile.TemporaryDirectory() as t:
            build(SAMPLES, t)
            page = json.loads((Path(t) / "c" / "sample-antivirus.json").read_text())
        g = next(b for b in page["brands"] if b["name"] == "GuardOne")
        rows = {r["domain"]: r for r in g["sources"]}
        self.assertEqual(rows["shieldlab.example"]["reason_ko"], "ShieldLab: 공식 도메인")
        self.assertEqual(rows["cleanpc.test"]["reason_ko"], "CleanPC: 이름이 닮음")
        self.assertEqual(rows["shieldlab.example"]["verdict"], "other")
