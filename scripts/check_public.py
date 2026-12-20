"""push 전 공개 검사. 커밋될 파일에 키 · 개인 정보 · 비공개 내용이 없는지 본다.

    python3 scripts/check_public.py

- git 저장소면 커밋될 파일(추적 중이거나 무시되지 않은 새 파일)만 본다.
- 저장소 밖으로 나가면 안 되는 낱말은 .publiccheck.local 에 한 줄에 하나씩 정규식으로 적는다.
  이 파일은 .gitignore 에 있어 공개되지 않는다.
- 하나라도 걸리면 0 이 아닌 값으로 끝난다.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOCAL = ROOT / ".publiccheck.local"

BAD_NAMES = [
    (re.compile(r"(^|/)\.env($|\.(?!example$))"), ".env 파일"),
    (re.compile(r"\.(pem|key|p12|pfx)$"), "키 파일"),
    (re.compile(r"(^|/)id_(rsa|ed25519|ecdsa)"), "SSH 키"),
    (re.compile(r"\.(db|sqlite3?)$"), "DB 파일"),
    (re.compile(r"(^|/)data/raw/"), "API 원자료"),
]

RULES = [
    (re.compile(r"GENRANK_API_KEY\s*[=:]\s*['\"]?[A-Za-z0-9_\-.]{8,}"), "API 키 값"),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "개인 키"),
    (re.compile(r"Bearer\s+(?![{$])[A-Za-z0-9._\-]{20,}"), "Bearer 토큰"),
    (re.compile(r"(?:sk|pk|ghp|gho|github_pat|grk)_[A-Za-z0-9_]{16,}"), "토큰 모양 문자열"),
    (re.compile(r"/home/[a-z_][a-z0-9_-]*/|/Users/[A-Za-z0-9_-]+/|C:\\\\Users\\\\"), "내 컴퓨터 경로"),
]

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
EMAIL_OK = re.compile(r"(@users\.noreply\.github\.com|@example\.(com|org|net)|\.example)$|^git@github\.com$")


def files() -> list[str]:
    if (ROOT / ".git").exists():
        out = subprocess.run(
            ["git", "ls-files", "-co", "--exclude-standard", "-z"], cwd=ROOT, capture_output=True, check=True
        ).stdout.decode("utf-8")
        return sorted(f for f in out.split("\0") if f)
    skip = {".git", "__pycache__", "node_modules"}
    return sorted(
        str(p.relative_to(ROOT)) for p in ROOT.rglob("*") if p.is_file() and not skip & set(p.relative_to(ROOT).parts)
    )


def local_rules() -> list[tuple[re.Pattern, str]]:
    if not LOCAL.exists():
        return []
    rules = []
    for line in LOCAL.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            rules.append((re.compile(line, re.IGNORECASE), "비공개 낱말"))
    return rules


def mask(s: str) -> str:
    s = s.strip()
    return s if len(s) <= 6 else s[:3] + "…" + s[-2:]


def main() -> int:
    extra = local_rules()
    found: list[str] = []
    names = files()
    for f in names:
        for rx, why in BAD_NAMES:
            if rx.search(f):
                found.append(f"{f}: {why}")
        for rx, why in extra:
            if rx.search(f):
                found.append(f"{f}: 파일 이름에 {why}")
        p = ROOT / f
        if f == ".publiccheck.local" or not p.is_file():
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue  # 그림 같은 이진 파일
        for n, line in enumerate(text.splitlines(), 1):
            for rx, why in RULES + extra:
                m = rx.search(line)
                if m:
                    found.append(f"{f}:{n}: {why} ({mask(m.group(0))})")
            for m in EMAIL.finditer(line):
                if not EMAIL_OK.search(m.group(0)):
                    found.append(f"{f}:{n}: 메일 주소 ({mask(m.group(0))})")

    print(
        f"검사한 파일 {len(names)}개 · 비공개 낱말 규칙 {len(extra)}개"
        + ("" if LOCAL.exists() else " (.publiccheck.local 없음)")
    )
    if found:
        print("걸린 것:")
        for x in found:
            print("  " + x)
        return 1
    print("걸린 것 없음")
    return 0


if __name__ == "__main__":
    sys.exit(main())
