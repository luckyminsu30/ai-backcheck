"""가짜 GenRank 서버로 받기 코드를 확인한다. 바깥으로는 나가지 않는다."""

import io
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import ClassVar
from unittest import mock
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import fetch  # noqa: E402
import probe  # noqa: E402

from backcheck import config  # noqa: E402
from backcheck.api import BudgetExceeded, Client, QuotaExceeded  # noqa: E402
from backcheck.store import RawStore  # noqa: E402

SAMPLES = RawStore(ROOT / "samples" / "raw")
KEY = "test-key-should-never-be-saved"


class FakeGenRank(BaseHTTPRequestHandler):
    seen: ClassVar[list] = []
    script: ClassVar[dict] = {}  # 경로 → [(상태, 본문, 헤더), ...] 차례로

    def log_message(self, *a):
        pass

    def do_GET(self):
        u = urlparse(self.path)
        FakeGenRank.seen.append({"path": u.path, "q": parse_qs(u.query), "auth": self.headers.get("Authorization")})
        if FakeGenRank.script.get(u.path):
            status, body, headers = FakeGenRank.script[u.path].pop(0)
            return self._send(status, body, headers)
        p = u.path.removeprefix("/api/v2")
        parts = [x for x in p.split("/") if x]
        name = None
        if parts == ["categories"]:
            name = "categories"
        elif len(parts) == 3 and parts[0] == "categories":
            name = f"{parts[2]}__{parts[1]}"
        elif len(parts) == 2 and parts[0] == "entities":
            name = f"entity__{parts[1]}"
        data = SAMPLES.load(name) if name else None
        if data is None:
            return self._send(404, {"error": "not found", "code": "NOT_FOUND"})
        return self._send(200, data, {"X-RateLimit-Remaining": "990"})

    def _send(self, status, body, headers=None):
        raw = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(raw)


class ApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = HTTPServer(("127.0.0.1", 0), FakeGenRank)
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}/api/v2"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        pacing = mock.patch.object(config, "REQUESTS_PER_MINUTE", 0)  # 테스트에서는 띄우지 않는다
        pacing.start()
        self.addCleanup(pacing.stop)
        FakeGenRank.seen.clear()
        FakeGenRank.script.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def run_fetch(self, *args):
        with (
            mock.patch.object(config, "API_BASE", self.base),
            mock.patch.dict(os.environ, {"GENRANK_API_KEY": KEY}),
            redirect_stdout(io.StringIO()),
        ):
            return fetch.main(["--out", str(self.out), *args])

    def test_fetch_saves_and_reuses(self):
        rc = self.run_fetch("--categories", "sample-antivirus")
        self.assertEqual(rc, 0)
        # 목록 1 + 순위 · 표 · 출처 3 + 순위에 공식 사이트가 없어 브랜드 상세 5
        self.assertEqual(len(FakeGenRank.seen), 9)
        self.assertTrue(all(r["auth"] == f"Bearer {KEY}" for r in FakeGenRank.seen))
        self.assertTrue(all(r["q"].get("language") == ["ko"] for r in FakeGenRank.seen))
        self.assertTrue((self.out / "entity__av-1.json").exists())
        manifest = json.loads((self.out / "manifest.json").read_text())
        self.assertEqual(manifest["requests"], 9)
        self.assertEqual(manifest["rate_headers"].get("X-RateLimit-Remaining"), "990")

        FakeGenRank.seen.clear()
        self.assertEqual(self.run_fetch("--categories", "sample-antivirus"), 0)
        self.assertEqual(FakeGenRank.seen, [], "같은 폴더에 있으면 다시 요청하지 않는다")

    def test_key_is_not_written_anywhere(self):
        self.run_fetch("--categories", "sample-antivirus")
        for p in self.out.rglob("*"):
            if p.is_file():
                self.assertNotIn(KEY, p.read_text(encoding="utf-8"), p.name)

    def test_keyword_selection_skips_unrelated(self):
        self.run_fetch("--max-categories", "5", "--no-entity")
        sel = json.loads((self.out / "selection.json").read_text())["categories"]
        self.assertEqual(sel, ["sample-password-manager", "sample-antivirus"])

    def test_budget_stops_and_keeps_what_was_saved(self):
        rc = self.run_fetch("--categories", "sample-antivirus", "--budget", "3")
        self.assertEqual(rc, 3)
        self.assertEqual(len(FakeGenRank.seen), 3)
        manifest = json.loads((self.out / "manifest.json").read_text())
        self.assertIn("상한", manifest["stopped"])

    def test_missing_entity_route_is_skipped_quickly(self):
        # 브랜드 상세가 전부 404 면 브랜드 둘째에서 그만 받는다 (id · slug 로 두 번씩 = 4회)
        for bid in [f"av-{i}" for i in range(1, 6)] + ["guardone", "shieldlab", "novascan", "cleanpc", "zen"]:
            FakeGenRank.script[f"/api/v2/entities/{bid}"] = [(404, {"code": "NOT_FOUND"}, {})]
        self.run_fetch("--categories", "sample-antivirus")
        entity_calls = [r for r in FakeGenRank.seen if r["path"].startswith("/api/v2/entities/")]
        self.assertEqual(len(entity_calls), 4)

    def test_unopened_brand_routes_cost_two_requests_each(self):
        # 가짜 서버는 브랜드 상세만 열고 출처 · 이력 경로는 404. 두 번 묻고 다음 카테고리에서도 묻지 않는다
        cats = "sample-antivirus,sample-password-manager"
        rc = self.run_fetch("--categories", cats, "--brand-sources", "--history")
        self.assertEqual(rc, 0)
        for tail in ("/graph", "/history"):
            calls = [r for r in FakeGenRank.seen if r["path"].endswith(tail)]
            self.assertEqual(len(calls), 2, tail)

    def test_probe_fails_on_bad_key(self):
        FakeGenRank.script["/api/v2/categories"] = [(401, {"code": "UNAUTHORIZED", "error": "bad key"}, {})]
        with (
            mock.patch.object(config, "API_BASE", self.base),
            mock.patch.dict(os.environ, {"GENRANK_API_KEY": KEY}),
            mock.patch.object(probe, "today_dir", lambda: self.out),
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(probe.main([]), 3)
        self.assertIn("401", (self.out / "probe_report.txt").read_text())

    def test_requests_are_spaced_by_rate_limit(self):
        cl = Client(KEY, RawStore(self.out), base=self.base, verbose=False, per_minute=600)  # 0.1초 간격
        t0 = time.monotonic()
        cl.get("categories", "categories")
        cl.get("rankings", "rankings__x", key="sample-antivirus")
        self.assertGreaterEqual(time.monotonic() - t0, 0.1)

    def test_interval_follows_rate_limit_header(self):
        cl = Client(KEY, RawStore(self.out), base=self.base, verbose=False, per_minute=9)
        cl._follow_limit({"X-RateLimit-Limit": "30"})
        self.assertAlmostEqual(cl.interval, 60 / 27)
        cl._follow_limit({"X-RateLimit-Limit": "nope"})
        self.assertAlmostEqual(cl.interval, 60 / 27)

    def test_429_is_retried_once(self):
        st = RawStore(self.out)
        FakeGenRank.script["/api/v2/categories"] = [(429, {"code": "RATE_LIMITED"}, {"Retry-After": "0"})]
        cl = Client(KEY, st, base=self.base, verbose=False)
        data = cl.get("categories", "categories")
        self.assertEqual(len(data["categories"]), 3)
        self.assertEqual(cl.requests, 2)

    def test_quota_exceeded_stops(self):
        st = RawStore(self.out)
        FakeGenRank.script["/api/v2/categories"] = [(429, {"code": "QUOTA_EXCEEDED", "error": "daily"}, {})]
        cl = Client(KEY, st, base=self.base, verbose=False)
        with self.assertRaises(QuotaExceeded):
            cl.get("categories", "categories")

    def test_budget_guard_in_client(self):
        cl = Client(KEY, RawStore(self.out), budget=0, base=self.base, verbose=False)
        with self.assertRaises(BudgetExceeded):
            cl.get("categories", "categories")
        self.assertEqual(FakeGenRank.seen, [])

    def test_401_stops_with_message(self):
        FakeGenRank.script["/api/v2/categories"] = [(401, {"code": "UNAUTHORIZED", "error": "bad key"}, {})]
        self.assertEqual(self.run_fetch(), 3)
        manifest = json.loads((self.out / "manifest.json").read_text())
        self.assertIn("401", manifest["stopped"])


if __name__ == "__main__":
    unittest.main()
