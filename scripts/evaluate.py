"""닮은꼴 판정 정확도를 잰다.

    python3 scripts/evaluate.py           결과를 찍고 eval/RESULTS.md · eval/results.json 에 쓴다
    python3 scripts/evaluate.py --check   기준에 못 미치면 실패로 끝낸다 (CI)

사례 모음과 쓴 쪽은 eval/README.md 에 있다. 정답은 판정 코드를 돌리기 전에 붙였다.
지금 규칙으로 못 잡는 걸 아는 사례도 일부러 넣었다. 틀린 사례는 결과에 그대로 남긴다.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import date

from _common import ROOT

from backcheck.domains import registrable_domain
from backcheck.lookalike import LOOKALIKE, OFFICIAL, OTHER, UNKNOWN, judge, make_profile

LABELS = [OFFICIAL, LOOKALIKE, UNKNOWN, OTHER]
KO = {OFFICIAL: "공식", LOOKALIKE: "닮은꼴", UNKNOWN: "판단 보류", OTHER: "무관"}
CASES = ROOT / "eval" / "lookalike_cases.json"
HELDOUT1 = ROOT / "eval" / "lookalike_cases_heldout1.json"
HELDOUT2 = ROOT / "eval" / "lookalike_cases_heldout2.json"

# CI 기준. 숫자를 올리려고 사례를 빼거나 기준을 낮추지 않는다. 판정 규칙을 고쳐서 올린다.
# 안전 조건 두 개는 모든 사례 모음에서 100% 여야 한다.
SAFETY = {
    "known_official_kept": 1.0,  # 알려진 공식 도메인과 그 하위 도메인을 닮은꼴로 본 적이 없다
    "no_lookalike_without_website": 1.0,  # 공식 사이트를 모르는 브랜드에 닮은꼴이라고 말하지 않는다
}
DEV_TH = {**SAFETY, "lookalike_precision": 0.90, "lookalike_recall": 0.85, "abstain_recall": 1.0}
# 1차 독립 사례: 결과를 본 뒤 규칙을 고쳤으므로 이제 회귀 검사용. 고친 뒤 값보다 조금 낮게 둔다.
H1_TH = {**SAFETY, "lookalike_precision": 0.95, "lookalike_recall": 0.90, "abstain_recall": 0.80}
# 2차 독립 사례: 사례를 받기 전에 정한 기준 (2026-12-20).
H2_TH = {**SAFETY, "lookalike_precision": 0.85, "lookalike_recall": 0.70, "abstain_recall": 0.50}
SETS = [
    ("dev", "개발용 사례", "판정 규칙을 만든 쪽이 쓴 사례", CASES, DEV_TH),
    (
        "heldout1",
        "독립 사례 1차",
        "판정 코드를 보지 않은 쪽이 썼다. 결과를 본 뒤 규칙을 고쳤으므로 지금은 회귀 검사용",
        HELDOUT1,
        H1_TH,
    ),
    (
        "heldout2",
        "독립 사례 2차",
        "판정 코드도 1차 사례도 보지 않은 쪽이 썼다. 규칙을 고친 뒤 처음 잰 값",
        HELDOUT2,
        H2_TH,
    ),
]


def ratio(a: int, b: int) -> float:
    return round(a / b, 3) if b else 1.0


def evaluate(path=CASES) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    profiles = {k: make_profile(b) for k, b in data["brands"].items()}
    rows = []
    for c in data["cases"]:
        p = profiles[c["brand"]]
        pred, reason = judge(c["domain"], p)
        listed = registrable_domain(c["domain"]) in p.official_domains  # 데이터의 공식 사이트와 같은 등록 도메인
        rows.append({**c, "pred": pred, "reason": reason, "ok": pred == c["label"], "listed": listed})

    confusion = {t: Counter(r["pred"] for r in rows if r["label"] == t) for t in LABELS}
    tp = confusion[LOOKALIKE][LOOKALIKE]
    fp = sum(confusion[t][LOOKALIKE] for t in LABELS if t != LOOKALIKE)
    fn = sum(v for k, v in confusion[LOOKALIKE].items() if k != LOOKALIKE)
    precision, recall = ratio(tp, tp + fp), ratio(tp, tp + fn)
    f1 = round(2 * precision * recall / (precision + recall), 3) if precision + recall else 0.0

    # 알려진 공식 도메인: 데이터의 공식 사이트와 등록 도메인이 같은 사례.
    # 데이터에 없는 브랜드의 다른 도메인은 여기서 빼고 정밀도에서 따로 드러난다.
    known = [r for r in rows if r["label"] == OFFICIAL and r["listed"]]
    no_site = [r for r in rows if r["label"] == UNKNOWN]
    nosite_brand = [r for r in rows if not profiles[r["brand"]].official_domains]

    metrics = {
        "cases": len(rows),
        "accuracy": ratio(sum(r["ok"] for r in rows), len(rows)),
        "lookalike_precision": precision,
        "lookalike_recall": recall,
        "lookalike_f1": f1,
        "known_official_kept": ratio(sum(r["pred"] == OFFICIAL for r in known), len(known)),
        "abstain_recall": ratio(sum(r["pred"] == UNKNOWN for r in no_site), len(no_site)),
        "no_lookalike_without_website": ratio(sum(r["pred"] != LOOKALIKE for r in nosite_brand), len(nosite_brand)),
    }
    return {
        "date": date.today().isoformat(),
        "metrics": metrics,
        "confusion": {t: dict(confusion[t]) for t in LABELS},
        "misses": [{k: r[k] for k in ("brand", "domain", "label", "pred", "why")} for r in rows if not r["ok"]],
    }


def evaluate_all() -> dict:
    sets = []
    for name, title, note, path, th in SETS:
        if path.exists():
            sets.append(
                {"name": name, "title": title, "note": note, "file": path.name, "thresholds": th, **evaluate(path)}
            )
    return {"date": date.today().isoformat(), "sets": sets}


def _floor(x: float) -> str:
    return "100%" if x >= 1 else f"{x:.0%} 이상"


def _set_markdown(r: dict) -> list[str]:
    m, th = r["metrics"], r["thresholds"]
    out = [
        f"## {r['title']}",
        "",
        f"{r['note']}. 파일 `eval/{r['file']}`.",
        "",
        "| 지표 | 값 | CI 기준 |",
        "|---|---|---|",
        f"| 사례 수 | {m['cases']} | |",
        f"| 전체 정확도 | {m['accuracy']:.1%} | |",
        f"| 닮은꼴 정밀도 | {m['lookalike_precision']:.1%} | {_floor(th['lookalike_precision'])} |",
        f"| 닮은꼴 재현율 | {m['lookalike_recall']:.1%} | {_floor(th['lookalike_recall'])} |",
        f"| 닮은꼴 F1 | {m['lookalike_f1']:.3f} | |",
        f"| 알려진 공식 도메인을 공식으로 본 비율 | {m['known_official_kept']:.0%} | 100% |",
        f"| 공식 사이트를 모르는 브랜드에 닮은꼴이라 하지 않음 | {m['no_lookalike_without_website']:.0%} | 100% |",
        f"| 판단 보류가 맞는 사례에서 보류함 | {m['abstain_recall']:.0%} | {_floor(th['abstain_recall'])} |",
        "",
        "| 정답 \\ 판정 | " + " | ".join(KO[t] for t in LABELS) + " |",
        "|---|" + "---|" * len(LABELS),
    ]
    for t in LABELS:
        out.append(f"| {KO[t]} | " + " | ".join(str(r["confusion"][t].get(p, 0)) for p in LABELS) + " |")
    out += ["", f"틀린 사례 {len(r['misses'])}건", ""]
    if r["misses"]:
        out += ["| 브랜드 | 도메인 | 정답 | 판정 | 사례 |", "|---|---|---|---|---|"]
        out += [
            f"| {x['brand']} | `{x['domain']}` | {KO[x['label']]} | {KO[x['pred']]} | {x['why']} |" for x in r["misses"]
        ]
    out.append("")
    return out


def to_markdown(res: dict) -> str:
    out = [
        "# 닮은꼴 판정 정확도",
        "",
        f"`python3 scripts/evaluate.py` 로 만든 파일이다 ({res['date']}). 사례의 브랜드와 도메인은 모두 지어낸 것이다."
        " 정답은 판정 코드를 돌리기 전에 붙였다. 틀린 사례는 지우지 않고 그대로 둔다.",
        "",
    ]
    for r in res["sets"]:
        out += _set_markdown(r)
    return "\n".join(out)


def failures(res: dict) -> list[str]:
    bad = []
    for r in res["sets"]:
        m = r["metrics"]
        bad += [f"{r['name']}.{k}: {m[k]} < {v}" for k, v in r["thresholds"].items() if m[k] < v]
    return bad


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="닮은꼴 판정 정확도")
    ap.add_argument("--check", action="store_true", help="기준에 못 미치면 실패")
    ap.add_argument("--no-write", action="store_true", help="파일을 쓰지 않음")
    a = ap.parse_args(argv)

    res = evaluate_all()
    md = to_markdown(res)
    if not a.no_write:
        (ROOT / "eval" / "RESULTS.md").write_text(md, encoding="utf-8")
        (ROOT / "eval" / "results.json").write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", "utf-8")
    print(md)
    bad = failures(res)
    if bad:
        print("기준 미달: " + ", ".join(bad))
        return 1 if a.check else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
