import unittest

from backcheck.badge import (
    BrandContext,
    check_consensus,
    check_lookalike,
    check_source_types,
    check_steadiness,
    run_checks,
)
from backcheck.lookalike import make_profile

SURFACES = [{"model_id": f"m{i}", "name": f"AI {i}"} for i in range(1, 7)]


def ctx(**kw):
    brand = kw.pop("brand", {"id": "b1", "slug": "keyvault", "name": "KeyVault", "website": "https://keyvault.example"})
    base = dict(brand=brand, profile=make_profile(brand), surfaces=SURFACES, cells={})
    base.update(kw)
    return BrandContext(**base)


def cells(mentioned):
    return {f"m{i}": {"trials": 20, "mentions": 5 if i in mentioned else 0} for i in range(1, 7)}


class Consensus(unittest.TestCase):
    def test_levels(self):
        self.assertEqual(check_consensus(ctx(cells=cells({1, 2, 3})))["status"], "good")  # 3/6
        self.assertEqual(check_consensus(ctx(cells=cells({1, 2})))["status"], "mid")  # 2/6
        self.assertEqual(check_consensus(ctx(cells=cells({1})))["status"], "low")  # 1/6

    def test_summary_and_rate(self):
        r = check_consensus(ctx(cells=cells({1, 2, 3, 4})))
        self.assertEqual(r["summary"], "AI 6곳 중 4곳이 꼽음")
        self.assertEqual(r["detail"]["models"][0]["rate"], 0.25)

    def test_no_data(self):
        self.assertEqual(check_consensus(ctx())["status"], "none")
        self.assertEqual(check_consensus(ctx(surfaces=[]))["status"], "none")


SOURCES = [
    {"domain": "keyvault.example", "type": "official", "count": 30},
    {"domain": "help.keyvault.example", "type": "official", "count": 10},
    {"domain": "techreview.example", "type": "review", "count": 40},
    {"domain": "keyvau1t.example", "type": "community", "count": 5},
    {"domain": "keyvault-login.example", "type": None, "count": 15},
]


class SourceTypes(unittest.TestCase):
    def test_shares(self):
        r = check_source_types(ctx(sources=SOURCES, source_scope="brand"))
        self.assertEqual(r["status"], "info")
        self.assertEqual(r["detail"]["shares"][0]["label"], "공식")  # 40%
        self.assertTrue(r["summary"].startswith("공식 40%"))
        self.assertIn("미분류", [x["label"] for x in r["detail"]["shares"]])

    def test_unknown_type_value_is_shown_raw(self):
        r = check_source_types(ctx(sources=[{"domain": "a.example", "type": "forum_x", "count": 1}]))
        self.assertEqual(r["detail"]["shares"][0]["label"], "forum_x")


class Lookalike(unittest.TestCase):
    def test_warn_with_items(self):
        r = check_lookalike(ctx(sources=SOURCES, source_scope="brand"))
        self.assertEqual(r["status"], "warn")
        self.assertEqual(r["summary"], "공식 도메인과 다르고 이름이 닮은 출처 2곳")
        self.assertEqual(r["detail"]["official_share"], 0.4)
        self.assertNotIn("사칭", str(r))
        self.assertNotIn("피싱", str(r))

    def test_good_when_none(self):
        r = check_lookalike(ctx(sources=SOURCES[:3]))
        self.assertEqual(r["status"], "good")

    def test_no_website(self):
        brand = {"id": "b4", "slug": "keyvault", "name": "KeyVault", "website": None}
        r = check_lookalike(ctx(brand=brand, sources=SOURCES))
        self.assertEqual(r["status"], "none")
        self.assertIn("keyvault-login.example", r["detail"]["name_matches"])

    def test_no_sources(self):
        self.assertEqual(check_lookalike(ctx())["status"], "none")


class Steadiness(unittest.TestCase):
    def pts(self, ranks):
        return [{"week_start": f"2026-11-{i + 1:02d}", "rank": r} for i, r in enumerate(ranks)]

    def test_levels(self):
        r = check_steadiness(ctx(history=self.pts([1, 2, 2, 1])))
        self.assertEqual((r["status"], r["detail"]["streak"]), ("good", 4))
        self.assertEqual(check_steadiness(ctx(history=self.pts([None, 3, None, 2])))["status"], "mid")
        self.assertEqual(check_steadiness(ctx(history=self.pts([None, None, None, 5])))["status"], "low")

    def test_no_history(self):
        self.assertEqual(check_steadiness(ctx())["status"], "none")


class Runner(unittest.TestCase):
    def test_all_checks_run(self):
        out = run_checks(ctx(cells=cells({1, 2, 3}), sources=SOURCES))
        self.assertEqual([c["id"] for c in out], ["consensus", "source_types", "lookalike", "steadiness"])

    def test_a_broken_check_does_not_stop_others(self):
        def check_broken(_):
            raise KeyError("x")

        out = run_checks(ctx(), [check_broken, check_consensus])
        self.assertEqual(out[0]["status"], "none")
        self.assertEqual(out[1]["id"], "consensus")

    def test_adding_a_check_is_one_function(self):
        def check_extra(c):
            return {"id": "extra", "label": "추가", "status": "info", "summary": c.brand["name"], "detail": {}}

        out = run_checks(ctx(), [check_extra])
        self.assertEqual(out[0]["summary"], "KeyVault")


if __name__ == "__main__":
    unittest.main()
