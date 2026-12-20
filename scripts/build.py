"""원자료를 화면용 JSON 으로 바꾼다.

    python3 scripts/build.py --sample            가짜 데이터로 (samples/raw)
    python3 scripts/build.py                     가장 최근에 받은 data/raw/<날짜>
    python3 scripts/build.py --raw data/raw/2026-12-21

결과는 site/data/ 에 쓴다. 화면은 이 파일만 읽는다.
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from _common import ROOT, SAMPLE_RAW, SITE_DATA, latest_raw_dir

from backcheck.build import build


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="화면용 JSON 만들기")
    ap.add_argument("--raw", type=Path, default=None)
    ap.add_argument("--sample", action="store_true")
    ap.add_argument("--out", type=Path, default=SITE_DATA)
    a = ap.parse_args(argv)

    raw = SAMPLE_RAW if a.sample else (a.raw or latest_raw_dir())
    if not raw or not Path(raw).exists():
        print("원자료 폴더가 없다. scripts/fetch.py 로 받거나 --sample 로 가짜 데이터를 쓴다.")
        return 1
    index = build(raw, a.out, sample=True if a.sample else None)
    results = ROOT / "eval" / "results.json"
    if results.exists():  # 판정 방법 화면에 정확도를 싣는다
        shutil.copyfile(results, Path(a.out) / "eval.json")
    m = index["meta"]
    print(f"{raw} → {a.out}  ({'가짜 데이터' if m['is_sample'] else 'GenRank 데이터'}, 기준 주 {m['week_start']})")
    for c in index["categories"]:
        n = c["counts"]
        counts = f"브랜드 {n['brands']} · 출처 {n['domains']} · 닮은꼴 {n['lookalike']} · 판단 안 함 {n['unknown']}"
        print(f"  {c['name']}: {counts}")
    if not index["categories"]:
        print("  만들어진 카테고리가 없다. 원자료에 rankings 파일이 있는지 본다.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
