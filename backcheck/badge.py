"""신뢰도 배지.

점수 하나로 합치지 않고 검사 항목을 따로 보여 준다. 항목을 더하려면 함수를 하나
쓰고 CHECKS 목록에 넣으면 된다. 각 함수는 BrandContext 를 받아 dict 하나를 돌려준다.

    {"id": ..., "label": ..., "status": ..., "summary": ..., "detail": {...}}

status 값
    good  기준을 넘음        mid   중간
    low   기준에 못 미침      warn  살펴볼 것이 있음
    info  판정 없이 보여만 줌  none  데이터가 없어 판단 보류
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field

from . import config
from .lookalike import LOOKALIKE, OFFICIAL, REASON_KO, UNKNOWN, BrandProfile, judge


@dataclass
class BrandContext:
    brand: dict
    profile: BrandProfile
    surfaces: list[dict]  # [{"model_id", "name"}]
    cells: dict[str, dict]  # model_id → {"trials", "mentions"}
    sources: list[dict] = field(default_factory=list)  # [{"domain", "type", "count"}]
    source_scope: str = "none"  # "brand" | "category" | "none"
    history: list[dict] | None = None  # [{"week_start", "rank"}] 오래된 것부터


def type_label(value: str | None) -> str:
    if not value:
        return "미분류"
    return config.TYPE_LABELS_KO.get(value, value)


def _pct(x: float) -> int:
    return round(x * 100)


def check_consensus(ctx: BrandContext) -> dict:
    """AI 여러 곳이 같은 브랜드를 꼽았는지."""
    n = len(ctx.surfaces)
    base = {"id": "consensus", "label": "AI 합의"}
    if n == 0 or not ctx.cells:
        return {**base, "status": "none", "summary": "AI별 기록이 없음", "detail": {}}
    models = []
    for s in ctx.surfaces:
        cell = ctx.cells.get(s["model_id"]) or {}
        trials = cell.get("trials") or 0
        mentions = cell.get("mentions") or 0
        models.append(
            {
                "model_id": s["model_id"],
                "name": s.get("name") or s["model_id"],
                "mentioned": mentions > 0,
                "rate": round(mentions / trials, 3) if trials else None,
            }
        )
    k = sum(m["mentioned"] for m in models)
    ratio = k / n
    status = "good" if ratio >= config.CONSENSUS_HIGH else "mid" if ratio >= config.CONSENSUS_LOW else "low"
    return {
        **base,
        "status": status,
        "summary": f"AI {n}곳 중 {k}곳이 꼽음",
        "detail": {"k": k, "n": n, "ratio": round(ratio, 3), "models": models},
    }


def _scope_note(ctx: BrandContext) -> str:
    return "카테고리 전체 출처 기준" if ctx.source_scope == "category" else "이 브랜드가 나온 답의 출처 기준"


def check_source_types(ctx: BrandContext) -> dict:
    """근거 출처가 어떤 유형인지. 판정 없이 비율만 보인다."""
    base = {"id": "source_types", "label": "출처 유형"}
    total = sum(s.get("count") or 0 for s in ctx.sources)
    if not total:
        return {**base, "status": "none", "summary": "출처 정보가 없음", "detail": {}}
    by_type: dict[str, int] = defaultdict(int)
    for s in ctx.sources:
        by_type[s.get("type") or ""] += s.get("count") or 0
    shares = sorted(
        ({"type": t, "label": type_label(t), "share": round(c / total, 3)} for t, c in by_type.items()),
        key=lambda x: -x["share"],
    )
    top = " · ".join(f"{x['label']} {_pct(x['share'])}%" for x in shares[:3])
    return {
        **base,
        "status": "info",
        "summary": top,
        "detail": {"shares": shares, "scope": ctx.source_scope, "note": _scope_note(ctx)},
    }


def check_lookalike(ctx: BrandContext) -> dict:
    """공식 도메인과 다르고 이름이 닮은 출처가 있는지. 접속하지 않고 이름만 비교한다."""
    base = {"id": "lookalike", "label": "닮은꼴 출처"}
    if not ctx.sources:
        return {**base, "status": "none", "summary": "출처 정보가 없음", "detail": {}}
    if not ctx.profile.official_domains:
        found = [s["domain"] for s in ctx.sources if judge(s["domain"], ctx.profile)[0] == UNKNOWN]
        return {
            **base,
            "status": "none",
            "summary": "GenRank에 공식 도메인이 없어 판단 보류",
            "detail": {"name_matches": found, "note": _scope_note(ctx)},
        }
    looks, official_count, total = [], 0, 0
    for s in ctx.sources:
        count = s.get("count") or 0
        total += count
        verdict, reason = judge(s["domain"], ctx.profile)
        if verdict == OFFICIAL:
            official_count += count
        elif verdict == LOOKALIKE:
            looks.append(
                {
                    "domain": s["domain"],
                    "type": s.get("type"),
                    "count": count,
                    "reason": reason,
                    "reason_ko": REASON_KO.get(reason or "", ""),
                }
            )
    official_share = round(official_count / total, 3) if total else 0.0
    detail = {
        "items": looks,
        "official_share": official_share,
        "official_domains": sorted(ctx.profile.official_domains),
        "note": _scope_note(ctx),
    }
    if looks:
        return {
            **base,
            "status": "warn",
            "summary": f"공식 도메인과 다르고 이름이 닮은 출처 {len(looks)}곳",
            "detail": detail,
        }
    return {**base, "status": "good", "summary": "이름이 닮은 출처 없음", "detail": detail}


def check_steadiness(ctx: BrandContext) -> dict:
    """최근 몇 주 동안 계속 순위에 있었는지."""
    base = {"id": "steadiness", "label": "꾸준함"}
    pts = ctx.history or []
    if len(pts) < 2:
        return {**base, "status": "none", "summary": "지난 기록이 아직 없음", "detail": {}}
    ranked = [p for p in pts if p.get("rank") is not None]
    ratio = len(ranked) / len(pts)
    streak = 0
    for p in reversed(pts):
        if p.get("rank") is None:
            break
        streak += 1
    status = "good" if ratio >= config.STEADY_HIGH else "mid" if ratio >= 0.5 else "low"
    return {
        **base,
        "status": status,
        "summary": f"최근 {len(pts)}주 중 {len(ranked)}주 순위에 있음",
        "detail": {
            "weeks": len(pts),
            "ranked": len(ranked),
            "streak": streak,
            "points": [{"week_start": p.get("week_start"), "rank": p.get("rank")} for p in pts],
        },
    }


CHECKS: list[Callable[[BrandContext], dict]] = [
    check_consensus,
    check_source_types,
    check_lookalike,
    check_steadiness,
]


def run_checks(ctx: BrandContext, checks: list[Callable[[BrandContext], dict]] | None = None) -> list[dict]:
    """검사 항목을 차례로 돌린다. 한 항목이 실패해도 나머지는 돈다."""
    out = []
    for fn in checks or CHECKS:
        try:
            out.append(fn(ctx))
        except Exception as e:  # 데이터 모양이 예상과 다를 때 화면 전체가 멈추지 않게
            name = getattr(fn, "__name__", "check")
            out.append(
                {
                    "id": name.removeprefix("check_"),
                    "label": name,
                    "status": "none",
                    "summary": "계산하지 못함",
                    "detail": {"error": type(e).__name__},
                }
            )
    return out
