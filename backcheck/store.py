"""API 원자료를 날짜별 폴더에 JSON 파일로 둔다.

받기(fetch · probe)와 가짜 데이터가 같은 모양으로 저장하므로 빌드는 둘을 가리지 않는다.
파일 이름: categories.json, rankings__<key>.json, entity__<id>.json ...
"""

from __future__ import annotations

import json
import re
from pathlib import Path

_SAFE = re.compile(r"[^A-Za-z0-9_.-]")


def safe_name(name: str) -> str:
    return _SAFE.sub("_", name)


def item_name(kind: str, ident: str | None = None) -> str:
    return kind if ident is None else f"{kind}__{ident}"


class RawStore:
    def __init__(self, root: str | Path):
        self.root = Path(root)

    def path(self, name: str) -> Path:
        return self.root / f"{safe_name(name)}.json"

    def has(self, name: str) -> bool:
        return self.path(name).exists()

    def load(self, name: str):
        p = self.path(name)
        if not p.exists():
            return None
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return None

    def save(self, name: str, data) -> Path:
        self.root.mkdir(parents=True, exist_ok=True)
        p = self.path(name)
        p.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        return p

    def names(self, kind: str) -> list[str]:
        """kind__ 로 시작하는 파일의 ident 목록 (파일 이름 기준)."""
        if not self.root.exists():
            return []
        pre = f"{kind}__"
        return sorted(p.stem[len(pre) :] for p in self.root.glob(f"{pre}*.json"))
