"""스크립트끼리 같이 쓰는 것."""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

RAW_ROOT = ROOT / "data" / "raw"
SAMPLE_RAW = ROOT / "samples" / "raw"
SITE_DATA = ROOT / "site" / "data"


def today_dir() -> Path:
    """오늘(이 컴퓨터 기준 날짜) 원자료 폴더."""
    return RAW_ROOT / date.today().isoformat()


def latest_raw_dir() -> Path | None:
    if not RAW_ROOT.exists():
        return None
    dirs = sorted(p for p in RAW_ROOT.iterdir() if p.is_dir())
    return dirs[-1] if dirs else None
