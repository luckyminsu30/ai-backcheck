"""응답 모양이 추정과 조금 달라도 값을 꺼내는지 본다."""

import tempfile
import unittest
from pathlib import Path

from backcheck import shapes
from backcheck.store import RawStore, safe_name


class Categories(unittest.TestCase):
    def test_list_or_wrapped(self):
        raw = [{"key": "a", "name": "A"}, {"name": "키 없음"}, "문자열"]
        self.assertEqual([c["key"] for c in shapes.category_list(raw)], ["a"])
        self.assertEqual(len(shapes.category_list({"data": raw})), 1)
        self.assertEqual(shapes.category_list(None), [])

    def test_name_fallbacks(self):
        self.assertEqual(shapes.category_name({"key": "k", "name_en": "En"}), "En")
        self.assertEqual(shapes.category_name({"category": {"key": "k", "name_ko": "한"}}), "한")
        self.assertEqual(shapes.category_name(None), "")

    def test_keywords(self):
        c = {"key": "x", "name_en": "Password Managers"}
        self.assertTrue(shapes.matches_keywords(c, ["password"]))
        self.assertTrue(shapes.matches_keywords(c, []))
        self.assertFalse(shapes.matches_keywords(c, ["coffee"]))

    def test_select_by_keys_keeps_unknown(self):
        cats = [{"key": "a"}, {"key": "b"}]
        self.assertEqual(shapes.select_categories(cats, ["b", "z"], [], None), [{"key": "b"}, {"key": "z"}])
        self.assertEqual(len(shapes.select_categories(cats, None, [], 1)), 1)


class Rankings(unittest.TestCase):
    def test_alternate_keys(self):
        self.assertEqual(len(shapes.ranking_items({"items": [{"id": 1}, {"x": 1}]})), 1)
        self.assertEqual(len(shapes.ranking_items({"brands": [{"slug": "s"}]})), 1)
        self.assertEqual(shapes.brand_id({"slug": "s"}), "s")

    def test_matrix(self):
        m = {
            "models": [{"model_id": "m1"}, {"name": "no id"}],
            "rows": [
                {"id": "b1", "slug": "s1", "cells": [{"model_id": "m1", "trials": 4, "mentions": None}, "bad"]},
                "bad",
            ],
        }
        self.assertEqual(shapes.matrix_surfaces(m), [{"model_id": "m1", "name": "m1"}])
        cells = shapes.matrix_cells(m)
        self.assertEqual(cells["s1"]["m1"], {"trials": 4, "mentions": 0})  # slug 로도 찾는다
        self.assertIs(cells["b1"], cells["s1"])


class Sources(unittest.TestCase):
    def test_citation_count_keys(self):
        data = {"sources": [{"domain": "a.example", "answers": 3}, {"domain": "b.example", "count": 2}, {"type": "x"}]}
        self.assertEqual([d["count"] for d in shapes.citation_domains(data)], [3, 2])

    def test_types_from_both_places(self):
        data = {"types": [{"type": "news"}, {"type": "news"}], "domains": [{"domain": "a.example", "type": "blog"}]}
        self.assertEqual(shapes.citation_types(data), ["news", "blog"])

    def test_graph_sources(self):
        data = {"domains": [{"domain": "a.example", "responses": 5, "type": "news"}]}
        self.assertEqual(shapes.graph_sources(data), [{"domain": "a.example", "type": "news", "count": 5}])


class Entities(unittest.TestCase):
    def test_entity_of(self):
        self.assertEqual(shapes.entity_of({"entity": {"id": 1}}), {"id": 1})
        self.assertEqual(shapes.entity_of({"id": 2}), {"id": 2})
        self.assertEqual(shapes.entity_of(None), {})

    def test_history(self):
        data = {
            "categories": [{"category": "c", "points": [{"week_start": "2026-12-07"}, {"week_start": "2026-11-30"}]}]
        }
        self.assertEqual([p["week_start"] for p in shapes.history_points(data, "c")], ["2026-11-30", "2026-12-07"])
        self.assertIsNone(shapes.history_points(data, "other"))

    def test_week(self):
        self.assertEqual(shapes.week_of(None, {"window": {"to_week": "2026-12-14"}}), "2026-12-14")
        self.assertIsNone(shapes.week_of({}, []))


class Describe(unittest.TestCase):
    def test_shape_line(self):
        self.assertEqual(shapes.describe({"a": [1, 2], "b": None}), "{a: [2 × int], b: null}")
        self.assertEqual(shapes.describe([]), "[]")
        self.assertTrue(shapes.describe({str(i): i for i in range(13)}).endswith(", …}"))
        self.assertEqual(shapes.describe({"a": {"b": {"c": 1}}}), "{a: {b: {…}}}")


class Store(unittest.TestCase):
    def test_names_and_bad_json(self):
        with tempfile.TemporaryDirectory() as t:
            st = RawStore(Path(t) / "raw")
            self.assertEqual(st.names("rankings"), [])
            st.save("rankings__a/b", {"x": 1})
            self.assertEqual(st.names("rankings"), [safe_name("a/b")])
            st.path("broken").write_text("{", encoding="utf-8")
            self.assertIsNone(st.load("broken"))
            self.assertIsNone(st.load("missing"))


class DocumentedShapeTest(unittest.TestCase):
    """GenRank API 문서 (api/v2/docs.md) 에 적힌 모양."""

    def test_parent_categories_are_skipped(self):
        cats = [
            {"key": "sec", "name_ko": "보안"},
            {"key": "sec-vpn", "name_ko": "VPN 보안", "parent_key": "sec"},
            {"key": "sec-pw", "name_ko": "비밀번호 보안", "parent_key": "sec"},
        ]
        got = shapes.select_categories(cats, None, ["보안"], 5)
        self.assertEqual([c["key"] for c in got], ["sec-vpn", "sec-pw"])
        self.assertEqual([c["key"] for c in shapes.select_categories(cats, ["sec"], [], 5)], ["sec"])

    def test_history_category_is_an_object(self):
        data = {
            "categories": [
                {"category": {"key": "other"}, "points": [{"week_start": "2026-12-13", "rank": 9}]},
                {
                    "category": {"key": "vpn", "name_ko": "VPN"},
                    "points": [{"week_start": "2026-12-13", "rank": 2}, {"week_start": "2026-12-06", "rank": 3}],
                },
            ]
        }
        pts = shapes.history_points(data, "vpn")
        self.assertEqual([p["rank"] for p in pts or []], [3, 2])
        self.assertIsNone(shapes.history_points(data, "missing"))


class RunsTest(unittest.TestCase):
    def test_latest_completed_week_skips_running(self):
        data = {
            "runs": [
                {"week_start": "2026-12-27", "status": "running"},
                {"week_start": "2026-12-20", "status": "completed"},
                {"week_start": "2026-12-13", "status": "completed"},
            ]
        }
        self.assertEqual(shapes.latest_completed_week(data), "2026-12-20")
        self.assertIsNone(shapes.latest_completed_week({"runs": [{"week_start": "2026-12-27", "status": "running"}]}))
        self.assertIsNone(shapes.latest_completed_week({}))


if __name__ == "__main__":
    unittest.main()
