"""GenRank 데이터를 받아 data/raw/<오늘 날짜>/ 에 저장한다.

    python3 scripts/fetch.py                       보안 관련 카테고리 (config 의 낱말) 최대 5개
    python3 scripts/fetch.py --categories a,b      카테고리 키를 직접 고름
    python3 scripts/fetch.py --brand-sources --history   브랜드별 출처와 지난 순위도 받음 (요청이 늘어남)
    python3 scripts/fetch.py --dry-run             요청 수만 어림하고 끝냄

같은 날 이미 받은 응답은 다시 요청하지 않는다. 출처 사이트에는 접속하지 않는다.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from _common import today_dir

from backcheck import config
from backcheck.api import BudgetExceeded, Client, GenRankError, QuotaExceeded, load_key
from backcheck.shapes import brand_id, category_list, category_name, ranking_items, select_categories
from backcheck.store import RawStore, item_name


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="GenRank 데이터 받기")
    ap.add_argument("--out", type=Path, default=None, help="저장 폴더 (기본: data/raw/오늘)")
    ap.add_argument("--budget", type=int, default=config.DEFAULT_REQUEST_BUDGET, help="이번 실행의 요청 수 상한")
    ap.add_argument("--categories", default="", help="카테고리 키, 쉼표로 구분")
    ap.add_argument("--all", action="store_true", help="낱말로 거르지 않고 전부")
    ap.add_argument("--max-categories", type=int, default=5)
    ap.add_argument("--top", type=int, default=config.TOP_N, help="카테고리마다 볼 브랜드 수")
    ap.add_argument("--brand-sources", action="store_true", help="브랜드별 출처 받기 (브랜드마다 1회)")
    ap.add_argument("--history", action="store_true", help="브랜드별 지난 순위 받기 (브랜드마다 1회)")
    ap.add_argument("--no-entity", action="store_true", help="공식 사이트를 브랜드 상세에서 채우지 않음")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)

    per_cat = 3 + a.top * (int(not a.no_entity) + int(a.brand_sources) + int(a.history))
    most = min(1 + per_cat * a.max_categories, a.budget)
    print(
        f"어림: 카테고리 목록 1회 + 카테고리마다 최대 {per_cat}회 × {a.max_categories}개 "
        f"= 최대 {1 + per_cat * a.max_categories}회 (상한 {a.budget}회, 공식 사이트가 순위에 있으면 줄어듦). "
        f"요청 사이를 분당 한도의 90%로 띄우므로 평일 최대 {-(-most // 27)}분쯤"
    )
    if a.dry_run:
        return 0

    key = load_key()
    if not key:
        print("GENRANK_API_KEY 가 없다. .env.example 을 .env 로 복사해 키를 넣거나 환경 변수로 준다.")
        return 2

    out = a.out or today_dir()
    st = RawStore(out)
    cl = Client(key, st, budget=a.budget)
    started = datetime.now().astimezone().isoformat(timespec="seconds")
    chosen: list[dict] = []
    stopped = None
    try:
        cats = category_list(cl.get("categories", "categories", {"limit": 1000}))
        keys = [k.strip() for k in a.categories.split(",") if k.strip()] or None
        chosen = select_categories(cats, keys, [] if a.all else config.CATEGORY_KEYWORDS, a.max_categories)
        if not chosen:
            print(
                f"고른 카테고리가 없다. 전체 {len(cats)}개. --categories 로 키를 직접 주거나 config 의 낱말을 고친다."
            )
            return 1
        print("카테고리:", ", ".join(f"{category_name(c)} ({c['key']})" for c in chosen))

        entity_field: str | None = None  # 브랜드 상세 경로에 id 와 slug 중 무엇이 맞는지
        dead: set[str] = set()  # 열리지 않는 경로. 다른 카테고리에서도 다시 묻지 않는다
        for c in chosen:
            k = c["key"]
            print(f"\n[{category_name(c)}]")
            rankings = cl.get("rankings", item_name("rankings", k), {"limit": a.top}, key=k)
            cl.try_get("matrix", item_name("matrix", k), {"limit": a.top}, key=k)
            cl.try_get("citations", item_name("citations", k), {"limit": config.CITATION_LIMIT, "urls": 0}, key=k)
            brands = ranking_items(rankings)[: a.top]

            kinds = []
            if not a.no_entity and any(not b.get("website") for b in brands):
                kinds.append(("entity", lambda b: not b.get("website")))
            if a.brand_sources:
                kinds.append(("entity_graph", lambda b: True))
            if a.history:
                kinds.append(("entity_history", lambda b: True))
            for kind, wanted in kinds:
                if kind in dead:
                    continue
                tried = opened = 0
                for b in brands:
                    if not wanted(b):
                        continue
                    name = item_name(kind, brand_id(b))
                    if st.has(name):
                        opened += 1
                        continue
                    tried += 1
                    for f in [entity_field] if entity_field else ["id", "slug"]:
                        if b.get(f) and cl.try_get(kind, name, None, id=b[f]) is not None:
                            entity_field, opened = f, opened + 1
                            break
                    if tried >= 2 and not opened:  # 두 브랜드 모두 안 열리면 경로가 없다고 본다
                        print(f"  {config.ENDPOINTS[kind]} 경로가 열리지 않아 더 묻지 않는다")
                        dead.add(kind)
                        break
    except BudgetExceeded as e:
        stopped = str(e)
    except QuotaExceeded as e:
        stopped = f"GenRank 하루 한도: {e.message}"
    except GenRankError as e:
        hint = {401: "키를 확인한다", 403: "키 권한을 확인한다", 404: "경로를 확인한다 (config.ENDPOINTS)"}
        stopped = f"{e.status} {e.code} — {hint.get(e.status, e.message)}"
    finally:
        st.save("selection", {"categories": [c["key"] for c in chosen]})
        st.save(
            "manifest",
            {
                "sample": False,
                "started_at": started,
                "finished_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                "args": {k: (str(v) if isinstance(v, Path) else v) for k, v in vars(a).items()},
                "stopped": stopped,
                **cl.summary(),
            },
        )

    print(f"\n요청 {cl.requests}회 / 상한 {a.budget}회 → {out}")
    if cl.rate_headers:
        print("한도 관련 헤더:", json.dumps(cl.rate_headers, ensure_ascii=False))
    if stopped:
        print("중간에 멈춤:", stopped, f"— 받은 것까지는 저장됐다. --out {out} 을 붙여 다시 돌리면 이어서 받는다.")
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
