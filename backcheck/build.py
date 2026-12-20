"""원자료 폴더를 화면용 JSON 으로 바꾼다.

    raw 폴더 (RawStore)  →  out/index.json      카테고리 목록 화면
                          →  out/c/<id>.json     카테고리 상세 화면

화면은 이 JSON 만 읽는다. API 키는 여기까지 오지 않는다.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from . import config
from .badge import BrandContext, run_checks, type_label
from .lookalike import LOOKALIKE, OFFICIAL, REASON_KO, UNKNOWN, judge, judge_against, make_profile
from .shapes import (
    brand_id,
    category_list,
    category_name,
    citation_domains,
    entity_of,
    graph_sources,
    history_points,
    matrix_cells,
    matrix_surfaces,
    ranking_items,
    week_of,
)
from .store import RawStore, item_name

# other 를 "기타"라 하면 출처 표의 유형 칸 "기타"와 헷갈린다
VERDICT_KO = {OFFICIAL: "공식", LOOKALIKE: "닮은꼴", UNKNOWN: "판단 보류", "other": "닮지 않음"}


def page_id(key: str, used: set[str]) -> str:
    """화면 주소에 쓰는 id. 영문 소문자 · 숫자 · 하이픈만."""
    base = re.sub(r"[^a-z0-9-]+", "-", key.lower()).strip("-") or "category"
    pid, n = base, 2
    while pid in used:
        pid, n = f"{base}-{n}", n + 1
    used.add(pid)
    return pid


def _with_website(st: RawStore, b: dict) -> dict:
    """순위 응답에 공식 사이트가 없으면 브랜드 상세에서 채운다."""
    if b.get("website"):
        return b
    ent = entity_of(st.load(item_name("entity", brand_id(b))))
    if not ent:
        return b
    return {
        **b,
        "website": ent.get("website") or b.get("website"),
        "aliases": ent.get("aliases") or b.get("aliases") or [],
    }


def _type_shares(sources: list[dict]) -> list[dict]:
    total = sum(s["count"] for s in sources) or 0
    by: dict[str, int] = defaultdict(int)
    for s in sources:
        by[s["type"] or ""] += s["count"]
    rows = [{"type": t, "label": type_label(t), "share": round(c / total, 3) if total else 0} for t, c in by.items()]
    return sorted(rows, key=lambda x: -x["share"])


def _other_brand_note(domain: str, others: list) -> str:
    r = judge_against(domain, others)
    names = ", ".join(h["name"] for h in r["brands"])
    if r["verdict"] == OFFICIAL:
        return f"{names}: 공식 도메인"
    if r["verdict"] == LOOKALIKE:
        return f"{names}: 이름이 닮음"
    return ""


def build_category(st: RawStore, key: str, listed: dict | None, top_n: int = config.TOP_N) -> dict | None:
    rankings = st.load(item_name("rankings", key))
    brands = [_with_website(st, b) for b in ranking_items(rankings)[:top_n]]
    if not brands:
        return None
    matrix = st.load(item_name("matrix", key))
    citations = st.load(item_name("citations", key))
    surfaces = matrix_surfaces(matrix)
    cells = matrix_cells(matrix)
    cat_sources = citation_domains(citations)
    profiles = [make_profile(b) for b in brands]

    out_brands = []
    for rank_pos, (b, p) in enumerate(zip(brands, profiles, strict=True), 1):
        bid = brand_id(b)
        bsrc = graph_sources(st.load(item_name("entity_graph", bid)))
        if bsrc:
            sources, scope = bsrc, "brand"
        elif cat_sources:
            sources, scope = cat_sources, "category"
        else:
            sources, scope = [], "none"
        ctx = BrandContext(
            brand=b,
            profile=p,
            surfaces=surfaces,
            cells=cells.get(bid) or cells.get(str(b.get("slug"))) or {},
            sources=sources,
            source_scope=scope,
            history=history_points(st.load(item_name("entity_history", bid)), key),
        )
        rows = []
        for s in sorted(sources, key=lambda x: -x["count"]):
            verdict, reason = judge(s["domain"], p)
            note = REASON_KO.get(reason, "") if reason else ""
            if verdict == "other":  # 이 브랜드와는 무관해도 다른 브랜드와 관계가 있으면 적어 둔다
                note = _other_brand_note(s["domain"], [q for q in profiles if q is not p])
            rows.append(
                {
                    "domain": s["domain"],
                    "type": s["type"],
                    "type_label": type_label(s["type"]),
                    "count": s["count"],
                    "verdict": verdict,
                    "verdict_ko": VERDICT_KO[verdict],
                    "reason_ko": note,
                }
            )
        out_brands.append(
            {
                "id": bid,
                "slug": b.get("slug"),
                "name": b.get("name") or bid,
                "rank": b.get("rank") or rank_pos,
                "previous_rank": b.get("previous_rank"),
                "move": _move(b),
                "move_dir": _move_dir(b),
                "website": b.get("website"),
                "official_domains": sorted(p.official_domains),
                "checks": run_checks(ctx),
                "source_scope": scope,
                "sources": rows,
            }
        )

    domains = []
    for s in sorted(cat_sources, key=lambda x: -x["count"]):
        r = judge_against(s["domain"], profiles)
        domains.append(
            {
                "domain": s["domain"],
                "type": s["type"],
                "type_label": type_label(s["type"]),
                "count": s["count"],
                "verdict": r["verdict"],
                "verdict_ko": VERDICT_KO[r["verdict"]],
                "brands": [{"name": h["name"], "reason_ko": REASON_KO.get(h["reason"], "")} for h in r["brands"]],
            }
        )

    count = lambda v: sum(1 for d in domains if d["verdict"] == v)  # noqa: E731
    return {
        "category": {
            "key": key,
            "name": category_name(listed) or category_name(st.load(item_name("category", key))) or key,
            "week_start": week_of(rankings, citations),
            "methodology_version": (rankings or {}).get("methodology_version") if isinstance(rankings, dict) else None,
        },
        "surfaces": surfaces,
        "brands": out_brands,
        "domains": domains,
        "type_shares": _type_shares(cat_sources),
        "counts": {
            "brands": len(out_brands),
            "surfaces": len(surfaces),
            "domains": len(domains),
            "official": count(OFFICIAL),
            "lookalike": count(LOOKALIKE),
            "unknown": count(UNKNOWN),
            "website_missing": sum(1 for p in profiles if not p.official_domains),
            "website_given": sum(1 for b in brands if b.get("website")),
        },
    }


def _move(b: dict) -> str:
    """지난 판 대비 순위 변화. GenRank 가 비교할 수 없다고 하면 (null) 비워 둔다."""
    prev, rank = b.get("previous_rank"), b.get("rank")
    if not isinstance(prev, int) or not isinstance(rank, int):
        return ""
    return f"▲{prev - rank}" if prev > rank else f"▼{rank - prev}" if prev < rank else "–"


def _move_dir(b: dict) -> str:
    """화면 색을 고르는 값: up · down · same · 빈칸."""
    m = _move(b)
    return {"▲": "up", "▼": "down", "–": "same"}.get(m[:1], "")


def _summary(pid: str, d: dict) -> dict:
    def check(b, cid):
        return next((c for c in b["checks"] if c["id"] == cid), {})

    top = []
    for b in d["brands"][:5]:
        cons, look = check(b, "consensus"), check(b, "lookalike")
        top.append(
            {
                "name": b["name"],
                "rank": b["rank"],
                "move": b.get("move", ""),
                "move_dir": b.get("move_dir", ""),
                "consensus": {
                    "status": cons.get("status"),
                    "summary": cons.get("summary"),
                    "k": cons.get("detail", {}).get("k"),
                    "n": cons.get("detail", {}).get("n"),
                },
                "lookalike": {
                    "status": look.get("status"),
                    "summary": look.get("summary"),
                    "count": len(look.get("detail", {}).get("items") or []),
                },
            }
        )
    names = [{"rank": b["rank"], "name": b["name"]} for b in d["brands"]]  # 목록의 브랜드 찾기
    return {"id": pid, **d["category"], "counts": d["counts"], "top": top, "names": names}


def _pct(x: float) -> str:
    return f"{round(x * 100)}%"


def _watch(pid: str, d: dict) -> list[dict]:
    """한 카테고리에서 이번 주 눈여겨볼 브랜드. 브랜드 담당자가 월요일에 먼저 볼 것."""
    out: list[dict] = []
    for b in d["brands"]:
        checks = {c["id"]: c for c in b["checks"]}
        base = {"category_id": pid, "category": d["category"]["name"], "brand": b["name"], "rank": b["rank"]}

        def add(kind: str, tone: str, label: str, text: str, score: float) -> None:
            out.append({**base, "kind": kind, "tone": tone, "label": label, "text": text, "score": score})  # noqa: B023 같은 회차 안에서만 부른다

        looks = checks.get("lookalike", {}).get("detail", {}).get("items") or []
        if looks:
            add("lookalike", "warn", "닮은 출처", f"공식 도메인과 다르고 이름이 닮은 출처 {len(looks)}곳", len(looks))
        cons = checks.get("consensus", {}).get("detail", {})
        rated = [m for m in cons.get("models") or [] if m.get("rate") is not None]
        if rated:
            top, low = max(m["rate"] for m in rated), min(rated, key=lambda m: m["rate"])
            if top >= config.WATCH_GAP_TOP and top - low["rate"] >= config.WATCH_GAP_MIN:
                said = f"{_pct(low['rate'])}만 언급" if low["rate"] > 0 else "언급 없음"
                text = f"{low['name']}에서는 {said} (가장 많이 언급한 AI {_pct(top)})"
                add("gap", "mid", "AI마다 다름", text, top - low["rate"])
        if cons.get("n") and cons["k"] / cons["n"] < config.CONSENSUS_LOW:
            add("split", "low", "꼽은 AI 적음", f"AI {cons['n']}곳 중 {cons['k']}곳만 꼽음", -cons["k"])
        prev = b.get("previous_rank")
        if isinstance(prev, int) and abs(prev - b["rank"]) >= config.WATCH_MOVE_MIN:
            step = abs(prev - b["rank"])
            up = prev > b["rank"]
            add("move", "up" if up else "down", f"{'▲' if up else '▼'}{step}", f"순위 {prev}위 → {b['rank']}위", step)
    return out


def _pick_watch(items: list[dict]) -> list[dict]:
    """종류마다 큰 것부터 몇 개씩. 닮은 출처 → AI마다 다름 → 순위 변화 → 꼽은 AI 적음 순서로 보인다."""
    picked = []
    for kind in ("lookalike", "gap", "move", "split"):
        same = sorted((w for w in items if w["kind"] == kind), key=lambda w: (-w["score"], w["rank"]))
        picked += [{k: v for k, v in w.items() if k != "score"} for w in same[: config.WATCH_LIMITS[kind]]]
    return picked


def _totals(items: list[dict]) -> dict:
    """판정 방법 화면의 '실제 데이터에서 알게 된 것'. 카테고리별 값을 더한다 (겹치는 브랜드 · 도메인도 따로 센다)."""
    keys = ("brands", "domains", "official", "lookalike", "unknown", "website_missing", "website_given")
    t = {k: sum(c["counts"].get(k, 0) for c in items) for k in keys}
    t["categories"] = len(items)
    t["brands_with_official"] = t["brands"] - t["website_missing"]
    return t


def build(raw_dir: str | Path, out_dir: str | Path, sample: bool | None = None, top_n: int = config.TOP_N) -> dict:
    st = RawStore(raw_dir)
    out = Path(out_dir)
    manifest = st.load("manifest") or {}
    is_sample = bool(manifest.get("sample")) if sample is None else sample
    listed = {c["key"]: c for c in category_list(st.load("categories"))}
    keys = (st.load("selection") or {}).get("categories") or st.names("rankings")

    (out / "c").mkdir(parents=True, exist_ok=True)
    for old in (out / "c").glob("*.json"):
        old.unlink()

    used: set[str] = set()
    items = []
    weeks = []
    watch: list[dict] = []
    for key in keys:
        d = build_category(st, key, listed.get(key), top_n)
        if d is None:
            continue
        pid = page_id(key, used)
        d["meta"] = {"is_sample": is_sample}
        (out / "c" / f"{pid}.json").write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        items.append(_summary(pid, d))
        watch += _watch(pid, d)
        if d["category"]["week_start"]:
            weeks.append(d["category"]["week_start"])

    index = {
        "meta": {
            "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "source": "sample" if is_sample else "genrank",
            "is_sample": is_sample,
            "language": config.LANGUAGE,
            "week_start": max(weeks) if weeks else None,
            "totals": _totals(items),
        },
        "categories": items,
        "watch": _pick_watch(watch),
    }
    (out / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
    return index
