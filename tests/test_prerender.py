import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import prerender  # noqa: E402


class LlmsTxtTest(unittest.TestCase):
    def index(self, watch):
        counts = {"brands": 10, "surfaces": 6, "domains": 50, "official": 1, "lookalike": 0, "unknown": 1}
        cat = {"id": "vpn", "name": "VPN", "page": "category-vpn.html", "counts": counts}
        totals = {
            "categories": 1,
            "brands": 10,
            "website_given": 0,
            "brands_with_official": 2,
            "domains": 50,
            "official": 1,
            "lookalike": 0,
            "unknown": 1,
        }
        meta = {"is_sample": False, "week_start": "2026-12-20", "totals": totals}
        return {"meta": meta, "categories": [cat], "watch": watch}

    def test_lists_watch_items(self):
        w = {"label": "AI마다 다름", "brand": "NordVPN", "category": "VPN", "rank": 1, "text": "GPT에서는 40%만 언급"}
        text = prerender.llms_txt(self.index([w]), "https://example.org/")
        self.assertIn("## 이번 주 눈여겨볼 것", text)
        self.assertIn("- AI마다 다름 · NordVPN (VPN 1위): GPT에서는 40%만 언급", text)
        self.assertIn("(https://example.org/category-vpn.html)", text)

    def test_zero_lookalike_is_a_result_with_scope(self):
        text = prerender.llms_txt(self.index([]), "")
        self.assertIn("- 이번 주 결과: 닮은꼴 출처 0곳.", text)
        self.assertIn("공식 도메인을 아는 브랜드 2곳에만", text)

    def test_quiet_week_has_no_watch_section(self):
        self.assertNotIn("눈여겨볼 것", prerender.llms_txt(self.index([]), ""))


if __name__ == "__main__":
    unittest.main()
