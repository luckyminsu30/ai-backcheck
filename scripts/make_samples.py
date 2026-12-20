"""가짜 데이터를 만든다. 키 없이 화면과 빌드를 돌려 보기 위한 것이다.

- 브랜드와 도메인은 모두 지어낸 것이다. 도메인은 예시용으로 예약된 .example 만 쓴다.
- 응답 모양은 키를 받기 전에 추정한 GenRank API v2 형식을 따른다.

실행: python3 scripts/make_samples.py   →  samples/raw/ 에 저장
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backcheck.store import RawStore, item_name  # noqa: E402

WEEK = "2026-12-14"
WEEKS = ["2026-11-09", "2026-11-16", "2026-11-23", "2026-11-30", "2026-12-07", "2026-12-14"]
SURFACES = [{"model_id": f"ai-{i}", "name": f"AI {i}", "role": "assistant", "weight": 1} for i in range(1, 7)]

CATEGORIES = [
    {
        "key": "sample-password-manager",
        "name_ko": "비밀번호 관리자 (샘플)",
        "name_en": "Password managers (sample)",
        "parent_key": "sample-security",
    },
    {
        "key": "sample-antivirus",
        "name_ko": "백신 (샘플)",
        "name_en": "Antivirus (sample)",
        "parent_key": "sample-security",
    },
    {"key": "sample-coffee", "name_ko": "커피 원두 (샘플)", "name_en": "Coffee beans (sample)", "parent_key": None},
]

# (id, slug, 이름, 공식 사이트, AI별 언급 수 6개)
PASSWORD = [
    ("pm-1", "keyvault", "KeyVault", "https://www.keyvault.example", [14, 12, 15, 9, 11, 13]),
    ("pm-2", "onepass", "1Pass", "https://1pass.example", [10, 0, 8, 7, 0, 6]),
    ("pm-3", "lockbox", "LockBox", "https://lockbox.example", [6, 5, 0, 0, 4, 0]),
    ("pm-4", "secunote", "SecuNote", "https://secunote.example/ko", [3, 0, 0, 2, 0, 0]),
    ("pm-5", "vaultit", "VaultIt", None, [0, 2, 0, 0, 0, 0]),
]
ANTIVIRUS = [
    ("av-1", "guardone", "GuardOne", "https://guardone.example", [16, 15, 14, 12, 15, 11]),
    ("av-2", "shieldlab", "ShieldLab", "https://shieldlab.example", [9, 11, 0, 10, 8, 7]),
    ("av-3", "novascan", "NovaScan", "https://www.novascan.example", [5, 0, 6, 0, 4, 0]),
    ("av-4", "cleanpc", "CleanPC", "https://cleanpc.example", [0, 3, 0, 0, 2, 0]),
    ("av-5", "zen", "Zen", "https://zen.example", [2, 0, 0, 0, 0, 0]),
]

# (도메인, 유형, 답 수)
PASSWORD_DOMAINS = [
    ("keyvault.example", "official", 60),
    ("help.keyvault.example", "official", 22),
    ("1pass.example", "official", 40),
    ("lockbox.example", "official", 35),
    ("secunote.example", "official", 12),
    ("techreview.example", "review", 55),
    ("pcnews.example", "news", 41),
    ("securityweekly.example", "news", 18),
    ("forum.example", "community", 30),
    ("wikiref.example", "reference", 25),
    ("keyvau1t.example", "community", 6),
    ("keyvault-login.example", "reference", 4),
    ("1pass-deals.example", "review", 9),
    ("lockbx.example", "community", 3),
    ("vaultit-app.example", "community", 7),
]
ANTIVIRUS_DOMAINS = [
    ("guardone.example", "official", 50),
    ("shieldlab.example", "official", 30),
    ("novascan.example", "official", 20),
    ("cleanpc.example", "official", 10),
    ("av-testlab.example", "review", 45),
    ("pcnews.example", "news", 33),
    ("zenith-news.example", "news", 14),
    ("forum.example", "community", 22),
    ("guard0ne.example", "community", 5),
    ("shieldlab-support.example", "community", 8),
    ("cleanpc.test", "reference", 3),
]

# 브랜드별 출처 (비밀번호 관리자만 둔다. 백신은 카테고리 출처로 판정되는 경우를 보인다)
BRAND_SOURCES = {
    "pm-1": [
        "keyvault.example",
        "help.keyvault.example",
        "techreview.example",
        "pcnews.example",
        "keyvau1t.example",
        "keyvault-login.example",
        "forum.example",
    ],
    "pm-2": ["1pass.example", "techreview.example", "1pass-deals.example", "wikiref.example"],
    "pm-3": ["lockbox.example", "pcnews.example", "lockbx.example", "forum.example"],
    "pm-4": ["secunote.example", "securityweekly.example"],
    "pm-5": ["vaultit-app.example", "forum.example"],
}

# 브랜드별 지난 순위 (None = 그 주에는 순위에 없음)
HISTORY = {
    "pm-1": [1, 1, 2, 1, 1, 1],
    "pm-2": [None, 3, 2, None, 2, 2],
    "pm-3": [None, None, 4, 3, None, 3],
    "pm-5": [5],
}


def rankings(rows, with_website: bool):
    out = []
    for rank, (bid, slug, name, site, _) in enumerate(rows, 1):
        item = {
            "id": bid,
            "slug": slug,
            "name": name,
            "rank": rank,
            "score": round(1 - rank * 0.13, 2),
            "previous_rank": rank,
        }
        if with_website:
            item["website"] = site
        out.append(item)
    return {"week_start": WEEK, "methodology_version": "2.1", "total": len(out), "rankings": out}


def matrix(rows):
    return {
        "surfaces": SURFACES,
        "rows": [
            {
                "id": bid,
                "slug": slug,
                "name": name,
                "rank": rank,
                "cells": [
                    {"model_id": s["model_id"], "trials": 20, "mentions": m} for s, m in zip(SURFACES, ms, strict=True)
                ],
            }
            for rank, (bid, slug, name, _, ms) in enumerate(rows, 1)
        ],
    }


def citations(domains):
    by_type: dict[str, int] = {}
    for _, t, n in domains:
        by_type[t] = by_type.get(t, 0) + n
    total = sum(by_type.values())
    return {
        "week_start": WEEK,
        "answers": [{"model_id": s["model_id"], "asked": 40, "answers": 40, "cited_answers": 31} for s in SURFACES],
        "types": [{"type": t, "responses": n, "share": round(n / total, 3)} for t, n in by_type.items()],
        "domains": [
            {"domain": d, "type": t, "responses": n, "questions": max(1, n // 6), "models": 1 + n % 6}
            for d, t, n in domains
        ],
    }


def main() -> None:
    out = ROOT / "samples" / "raw"
    if out.exists():
        shutil.rmtree(out)
    st = RawStore(out)
    st.save("categories", {"total": len(CATEGORIES), "categories": CATEGORIES})

    for cat, rows, domains, with_site in [
        (CATEGORIES[0], PASSWORD, PASSWORD_DOMAINS, True),
        (CATEGORIES[1], ANTIVIRUS, ANTIVIRUS_DOMAINS, False),
    ]:
        k = cat["key"]
        st.save(
            item_name("category", k),
            {"category": {"key": k, "name_ko": cat["name_ko"], "parent_key": cat["parent_key"]}, "ancestors": []},
        )
        st.save(item_name("rankings", k), rankings(rows, with_site))
        st.save(item_name("matrix", k), matrix(rows))
        st.save(item_name("citations", k), citations(domains))
        if not with_site:  # 순위 응답에 공식 사이트가 없으면 브랜드 상세에서 읽는 경우
            for bid, slug, name, site, _ in rows:
                st.save(
                    item_name("entity", bid),
                    {
                        "entity": {
                            "id": bid,
                            "slug": slug,
                            "name": name,
                            "type": "brand",
                            "aliases": [],
                            "website": site,
                            "categories": [k],
                        }
                    },
                )

    counts = {d: n for d, _, n in PASSWORD_DOMAINS}
    types = {d: t for d, t, _ in PASSWORD_DOMAINS}
    for bid, doms in BRAND_SOURCES.items():
        st.save(
            item_name("entity_graph", bid),
            {
                "scope": "category:sample-password-manager",
                "window": {"to_week": WEEK, "weeks": 4},
                "co_mentions": [],
                "sources": [
                    {"domain": d, "type": types[d], "answers": max(1, counts[d] // 3), "questions": 2, "surfaces": 3}
                    for d in doms
                ],
            },
        )
    for bid, ranks in HISTORY.items():
        weeks = WEEKS[-len(ranks) :]
        st.save(
            item_name("entity_history", bid),
            {
                "categories": [
                    {
                        "category": "sample-password-manager",
                        "points": [
                            {"week_start": w, "methodology_version": "2.1", "rank": r, "total": 5}
                            for w, r in zip(weeks, ranks, strict=True)
                        ],
                    }
                ]
            },
        )

    st.save("selection", {"categories": [CATEGORIES[0]["key"], CATEGORIES[1]["key"]]})
    st.save("manifest", {"sample": True, "note": "지어낸 브랜드와 .example 도메인으로 만든 가짜 데이터", "requests": 0})
    print(f"가짜 데이터 {len(list(out.glob('*.json')))}개 파일 → {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
