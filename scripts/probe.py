"""키를 받은 직후 한 번 돌린다. 요청은 열 번 안쪽만 쓴다.

    python3 scripts/probe.py
    python3 scripts/probe.py --category <키>      살펴볼 카테고리를 직접 고름
    python3 scripts/probe.py --store samples/raw  키 없이 가짜 데이터로 보고서 모양만 봄

확인하는 것
  1. 하루 요청 한도 (응답 헤더)
  2. 한국어 보안 카테고리 수와 크기
  3. 출처 유형(type) 값
  4. 순위 응답에 공식 사이트(website)가 오는지, 빈 비율
  5. 브랜드 상세 · 출처 · 이력 경로가 열리는지
그리고 실제 응답의 모양을 찍는다. 받은 응답은 data/raw/<오늘>/ 에 저장되어 fetch 가 다시 쓴다.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from _common import today_dir

from backcheck import config
from backcheck.api import BudgetExceeded, Client, GenRankError, QuotaExceeded, load_key
from backcheck.build import build_category
from backcheck.shapes import (
    brand_id,
    category_list,
    category_name,
    citation_domains,
    citation_types,
    describe,
    entity_of,
    graph_sources,
    history_points,
    matrix_surfaces,
    ranking_items,
    select_categories,
)
from backcheck.store import RawStore, item_name


class OfflineClient:
    """--store 로 저장된 파일만 읽을 때 쓰는 자리 채움. 요청하지 않는다."""

    def __init__(self, store: RawStore):
        self.store, self.requests, self.rate_headers = store, 0, {}

    def get(self, endpoint, name, params=None, **kw):
        data = self.store.load(name)
        if data is None:
            raise GenRankError(404, "NOT_SAVED", name)
        return data

    def try_get(self, endpoint, name, params=None, **kw):
        return self.store.load(name)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="키 받은 직후 확인")
    ap.add_argument("--category", default="")
    ap.add_argument("--store", type=Path, default=None, help="이미 저장된 폴더만 읽음 (요청 안 함)")
    ap.add_argument("--budget", type=int, default=12)
    a = ap.parse_args(argv)

    lines: list[str] = []

    def say(s: str = "") -> None:
        lines.append(s)
        print(s)

    if a.store:
        st = RawStore(a.store)
        cl = OfflineClient(st)
        say(f"[요청 없이 저장된 파일만 읽음: {a.store}]")
    else:
        key = load_key()
        if not key:
            print("GENRANK_API_KEY 가 없다. .env 에 넣거나 환경 변수로 준다.")
            return 2
        st = RawStore(today_dir())
        cl = Client(key, st, budget=a.budget, verbose=False)

    failed = False
    try:
        # 2. 카테고리
        raw = cl.get("categories", "categories", {"limit": 1000})
        cats = category_list(raw)
        sec = select_categories(cats, None, config.CATEGORY_KEYWORDS, None)
        say("== 카테고리 ==")
        say(f"응답 모양: {describe(raw)}")
        say(f"전체 {len(cats)}개 · 보안 낱말에 걸린 것 {len(sec)}개")
        for c in sec[:20]:
            say(f"  - {category_name(c)}  ({c['key']})")
        if len(sec) > 20:
            say(f"  … 외 {len(sec) - 20}개")

        keys = [a.category] if a.category else None
        target = (select_categories(cats, keys, config.CATEGORY_KEYWORDS, 1) or [None])[0]
        if not target:
            say("살펴볼 카테고리가 없다. --category 로 키를 준다.")
            return 1
        k = target["key"]
        say(f"\n== 살펴본 카테고리: {category_name(target)} ({k}) ==")

        # 4. 순위와 공식 사이트
        rankings = cl.get("rankings", item_name("rankings", k), {"limit": config.TOP_N}, key=k)
        brands = ranking_items(rankings)
        say(f"순위 응답 모양: {describe(rankings)}")
        has_key = sum(1 for b in brands if "website" in b)
        filled = sum(1 for b in brands if b.get("website"))
        say(f"브랜드 {len(brands)}개 · website 칸이 있는 것 {has_key}개 · 값이 찬 것 {filled}개")

        matrix = cl.try_get("matrix", item_name("matrix", k), {"limit": config.TOP_N}, key=k)
        surf = matrix_surfaces(matrix)
        say(f"AI별 표: AI {len(surf)}곳 — {', '.join(s['name'] for s in surf) or '없음'}")
        say(f"  모양: {describe(matrix)}")

        # 3. 출처 유형
        cit = cl.try_get("citations", item_name("citations", k), {"limit": config.CITATION_LIMIT, "urls": 0}, key=k)
        say(f"인용 출처: 도메인 {len(citation_domains(cit))}개 · 유형 값 {citation_types(cit) or '없음'}")
        say(f"  모양: {describe(cit)}")
        unknown_types = [t for t in citation_types(cit) if t not in config.TYPE_LABELS_KO]
        if unknown_types:
            say(f"  config.TYPE_LABELS_KO 에 한국어 이름을 더할 값: {unknown_types}")

        # 5. 브랜드 경로
        say("\n== 브랜드 경로 ==")
        if brands:
            b = brands[0]
            bid = brand_id(b)
            for kind in ("entity", "entity_graph", "entity_history"):
                got, used = None, None
                for f in ("id", "slug"):
                    if b.get(f):
                        got = cl.try_get(kind, item_name(kind, bid), None, id=b[f])
                        if got is not None:
                            used = f
                            break
                if got is None:
                    say(f"{config.ENDPOINTS[kind]}: 열리지 않음")
                    continue
                say(f"{config.ENDPOINTS[kind]}: 열림 ({used} 로) · 모양 {describe(got)}")
                if kind == "entity":
                    say(f"  website: {entity_of(got).get('website')!r}")
                if kind == "entity_graph":
                    say(f"  브랜드 출처 {len(graph_sources(got))}개 → 브랜드별 판정 가능")
                if kind == "entity_history":
                    pts = history_points(got, k)
                    say(
                        f"  이 카테고리 지난 기록 {len(pts or [])}주 → '꾸준함' 항목 "
                        + ("켤 수 있음" if pts and len(pts) >= 2 else "아직 못 켬")
                    )

        # 닮은꼴 미리 보기
        d = build_category(st, k, target)
        if d:
            c = d["counts"]
            say(
                f"\n== 닮은꼴 미리 보기 ==\n출처 {c['domains']}개 중 공식 {c['official']} · 닮은꼴 {c['lookalike']} · "
                f"판단 안 함 {c['unknown']} · 공식 사이트 없는 브랜드 {c['website_missing']}개"
            )
            for dom in [x for x in d["domains"] if x["verdict"] == "lookalike"][:10]:
                why = ", ".join(f"{h['name']}: {h['reason_ko']}" for h in dom["brands"])
                say(f"  - {dom['domain']} ({why})")
    except BudgetExceeded as e:
        say(f"\n요청 상한에 닿아 멈춤: {e}")
    except QuotaExceeded as e:
        failed = True
        say(f"\nGenRank 하루 한도를 다 씀: {e.message}")
    except GenRankError as e:
        failed = True
        say(f"\n오류: {e.status} {e.code} — 401 이면 키를, 404 면 경로를 확인한다")

    # 1. 한도
    say("\n== 요청 ==")
    say(f"이번에 쓴 요청 {cl.requests}회")
    if cl.rate_headers:
        for hk, hv in cl.rate_headers.items():
            say(f"  {hk}: {hv}")
    elif not a.store:
        say("  한도 관련 헤더가 안 보인다. 하루 한도는 GenRank 안내를 따로 확인한다.")

    if not a.store:  # 가짜 데이터로 돌릴 때는 보고서를 남기지 않는다
        report = st.root / "probe_report.txt"
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"\n보고서 → {report}")
    return 3 if failed else 0  # make live 가 여기서 멈추게 한다


if __name__ == "__main__":
    sys.exit(main())
