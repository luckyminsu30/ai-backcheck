"""GenRank 응답에서 필요한 값을 꺼내는 곳.

응답 모양은 키를 받기 전에 추정한 것이다. 실제 모양이 다르면 이 파일만 고친다.
받기 · probe · 빌드가 모두 여기를 거친다. 값이 없으면 빈 목록이나 None 을 돌려준다.
"""

from __future__ import annotations


def _first_list(data, *keys) -> list:
    if isinstance(data, list):
        return data
    if not isinstance(data, dict):
        return []
    for k in keys:
        v = data.get(k)
        if isinstance(v, list):
            return v
    return []


# ---- 카테고리 ----
def category_list(data) -> list[dict]:
    return [c for c in _first_list(data, "categories", "items", "data") if isinstance(c, dict) and c.get("key")]


def category_name(c: dict | None) -> str:
    if not c:
        return ""
    if isinstance(c.get("category"), dict):  # 카테고리 상세 응답
        c = c["category"]
    return c.get("name_ko") or c.get("name") or c.get("name_en") or c.get("key") or ""


def matches_keywords(c: dict, keywords: list[str]) -> bool:
    if not keywords:
        return True
    hay = " ".join(str(c.get(k) or "") for k in ("key", "name_ko", "name", "name_en", "parent_key")).lower()
    return any(w.lower() in hay for w in keywords)


# ---- 순위 · AI별 표 ----
def ranking_items(data) -> list[dict]:
    items = _first_list(data, "rankings", "items", "brands", "entities")
    return [x for x in items if isinstance(x, dict) and (x.get("id") or x.get("slug"))]


def brand_id(b: dict) -> str:
    return str(b.get("id") or b.get("slug") or "")


def matrix_surfaces(data) -> list[dict]:
    out = []
    for s in _first_list(data, "surfaces", "models"):
        if isinstance(s, dict) and s.get("model_id"):
            out.append({"model_id": s["model_id"], "name": s.get("name") or s["model_id"]})
    return out


def matrix_cells(data) -> dict[str, dict[str, dict]]:
    """브랜드 id → (model_id → {trials, mentions})"""
    out: dict[str, dict[str, dict]] = {}
    for row in _first_list(data, "rows", "items"):
        if not isinstance(row, dict):
            continue
        cells = {}
        for c in row.get("cells") or []:
            if isinstance(c, dict) and c.get("model_id"):
                cells[c["model_id"]] = {"trials": c.get("trials") or 0, "mentions": c.get("mentions") or 0}
        for ident in (row.get("id"), row.get("slug")):
            if ident:
                out[str(ident)] = cells
    return out


# ---- 출처 ----
def citation_domains(data) -> list[dict]:
    """카테고리 인용 출처 → [{domain, type, count}]"""
    out = []
    for d in _first_list(data, "domains", "sources", "items"):
        if isinstance(d, dict) and d.get("domain"):
            count = d.get("responses") or d.get("answers") or d.get("count") or 0
            out.append({"domain": d["domain"], "type": d.get("type"), "count": count})
    return out


def citation_types(data) -> list[str]:
    seen = []
    for t in _first_list(data, "types"):
        if isinstance(t, dict) and t.get("type") and t["type"] not in seen:
            seen.append(t["type"])
    for d in citation_domains(data):
        if d["type"] and d["type"] not in seen:
            seen.append(d["type"])
    return seen


def graph_sources(data) -> list[dict]:
    """브랜드 출처(entity graph) → [{domain, type, count}]"""
    out = []
    for d in _first_list(data, "sources", "domains"):
        if isinstance(d, dict) and d.get("domain"):
            count = d.get("answers") or d.get("responses") or d.get("count") or 0
            out.append({"domain": d["domain"], "type": d.get("type"), "count": count})
    return out


# ---- 브랜드 ----
def entity_of(data) -> dict:
    if isinstance(data, dict) and isinstance(data.get("entity"), dict):
        return data["entity"]
    return data if isinstance(data, dict) else {}


def history_points(data, category_key: str) -> list[dict] | None:
    """브랜드 이력에서 이 카테고리의 주별 순위. 오래된 것부터."""
    for c in _first_list(data, "categories", "items"):
        cat = c.get("category") if isinstance(c, dict) else None
        if (cat.get("key") if isinstance(cat, dict) else cat) == category_key:  # 문서: category 는 {key, ...}
            pts = [p for p in c.get("points") or [] if isinstance(p, dict)]
            return sorted(pts, key=lambda p: str(p.get("week_start") or ""))
    return None


def week_of(*datas) -> str | None:
    for d in datas:
        if isinstance(d, dict):
            w = d.get("week_start") or (d.get("window") or {}).get("to_week")
            if w:
                return str(w)
    return None


def latest_completed_week(data) -> str | None:
    """/runs 응답에서 끝난 회차 가운데 가장 최근 주. 문서: 회차가 completed 면 그 주 숫자가 확정이다."""
    weeks = [
        r.get("week_start")
        for r in _first_list(data, "runs", "items", "data")
        if isinstance(r, dict) and r.get("status") == "completed"
    ]
    return max((w for w in weeks if isinstance(w, str)), default=None)


def describe(data, depth: int = 0) -> str:
    """응답 모양을 한 줄로. probe 가 실제 모양을 보여 줄 때 쓴다."""
    if isinstance(data, dict):
        if depth >= 2:
            return "{…}"
        inner = ", ".join(f"{k}: {describe(v, depth + 1)}" for k, v in list(data.items())[:12])
        return "{" + inner + ("" if len(data) <= 12 else ", …") + "}"
    if isinstance(data, list):
        if not data:
            return "[]"
        return f"[{len(data)} × {describe(data[0], depth + 1)}]"
    if data is None:
        return "null"
    return type(data).__name__


def select_categories(cats: list[dict], keys: list[str] | None, keywords: list[str], limit: int | None) -> list[dict]:
    """고를 카테고리. keys 를 주면 그 순서대로, 아니면 낱말로 거른다."""
    if keys:
        by_key = {c["key"]: c for c in cats}
        chosen = [by_key.get(k) or {"key": k} for k in keys]
    else:
        # 하위 카테고리가 있는 상위 카테고리는 뺀다. 상위는 하위를 섞어 놓은 것이라 브랜드가 겹친다
        parents = {c.get("parent_key") for c in cats}
        chosen = [c for c in cats if matches_keywords(c, keywords) and c["key"] not in parents]
    return chosen[:limit] if limit else chosen
