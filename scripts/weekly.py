"""주간 자동 갱신. 하루 한 번 돌린다 (make weekly-install 이 systemd 사용자 타이머를 단다).

GenRank 한국어 지수는 일요일 0시(KST)에 새 주를 재기 시작해 새벽 두세 시쯤 끝낸다.
그 회차가 /runs 에서 completed 가 되면 그 주 숫자가 확정이다 (API 문서).

  1. 일요일(KST)이면 쉰다. 해커톤 키도 일요일은 하루 100회라 받기(약 210회)가 끝나지 않는다.
  2. 해커톤 한도가 끝난 뒤면 멈춘다 (config.HACKATHON_LIMITS_UNTIL).
  3. /runs 를 한 번 물어 끝난 주를 본다. 배포한 data/published 보다 새 주가 없으면 끝.
  4. 새 주면 make live → make publish. 배포 데이터의 주가 새 주인지 확인한다.
  5. data/published 만 커밋하고 push 한다. GitHub Pages 가 배포한다.

어느 단계든 실패하면 push 하지 않고 멈춘다. 배포된 화면은 지난주 데이터로 남고
다음 날 다시 해 본다.

    python3 scripts/weekly.py              확인 → 새 주면 받기 · 검사 · 커밋 · push
    python3 scripts/weekly.py --check      새 주가 있는지만 본다 (요청 1회)
    python3 scripts/weekly.py --no-push    받기 · 검사 · publish 까지만 (커밋 안 함)
    python3 scripts/weekly.py --force      새 주가 아니어도 다시 만든다
    python3 scripts/weekly.py --install    이 컴퓨터에 타이머를 단다 (매일 09:00 KST)
    python3 scripts/weekly.py --uninstall  타이머를 뗀다
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path

from _common import RAW_ROOT, ROOT, today_dir

from backcheck import config
from backcheck.api import Client, GenRankError, load_key
from backcheck.shapes import latest_completed_week
from backcheck.store import RawStore

KST = timezone(timedelta(hours=9))
PUBLISHED = ROOT / "data" / "published" / "index.json"
UNIT = "ai-backcheck-weekly"
UNIT_DIR = Path.home() / ".config" / "systemd" / "user"
LOG = RAW_ROOT / "weekly.log"


def say(msg: str) -> None:
    print(f"[{datetime.now(KST):%Y-%m-%d %H:%M} KST] {msg}", flush=True)


def rest_reason(now: datetime) -> str | None:
    """요청하기 전에 쉬어야 하는 이유. 없으면 None."""
    if now.date().isoformat() > config.HACKATHON_LIMITS_UNTIL:
        return (
            f"해커톤 한도가 {config.HACKATHON_LIMITS_UNTIL}에 끝나 멈춤. 기본 한도(하루 100회)로는 "
            "받기가 하루에 끝나지 않는다. 타이머 떼기: make weekly-uninstall"
        )
    if now.weekday() == 6:
        return "일요일(KST)은 한도가 하루 100회라 쉼"
    return None


def is_new(published: str | None, latest: str | None) -> bool:
    return bool(latest) and (published is None or str(latest) > published)


def published_week() -> str | None:
    try:
        return json.loads(PUBLISHED.read_text(encoding="utf-8"))["meta"].get("week_start")
    except (OSError, ValueError, KeyError):
        return None


def latest_week(key: str, tries: int = 3) -> str | None:
    """끝난 회차 가운데 가장 최근 주. 컴퓨터를 막 켜서 네트워크가 없으면 1분 간격으로 다시 묻는다."""
    client = Client(key, RawStore(today_dir()), budget=tries, verbose=False)
    for i in range(tries):
        try:
            return latest_completed_week(client.get_fresh("runs"))
        except (urllib.error.URLError, TimeoutError):
            if i == tries - 1:
                raise
            time.sleep(60)
    return None


def run(*cmd: str) -> bool:
    say("$ " + " ".join(cmd))
    return subprocess.run(cmd, cwd=ROOT).returncode == 0


def git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=ROOT, text=True, capture_output=True)


def refresh(latest: str | None, push: bool) -> int:
    if push and git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip() != "main":
        say("main 브랜치가 아니라 멈춤 (배포는 main 에서만)")
        return 1
    if not (run("make", "live") and run("make", "publish")):
        say("실패해서 멈춤. push 하지 않았다")
        return 1
    got = published_week()
    if latest and got != latest:
        say(
            f"배포 데이터의 주({got})가 새 주({latest})와 다름. 오늘 원자료 폴더 "
            f"data/raw/{today_dir().name} 가 새 주 전에 받은 것이면 치우고 다시 돌린다"
        )
        return 1
    if not push:
        say(f"publish 까지 끝 (주 {got}). 커밋하지 않음")
        return 0
    if not git("status", "--porcelain", "--", "data/published").stdout.strip():
        say("바뀐 것 없음")
        return 0
    steps = [
        ("add", "--", "data/published"),
        ("commit", "-q", "-m", f"주간 갱신: GenRank {got} 주", "--", "data/published"),
        ("push", "-q", "origin", "main"),
    ]
    for step in steps:
        r = git(*step)
        if r.returncode != 0:
            say(f"git {step[0]} 실패: {(r.stderr or r.stdout).strip()[:300]}")
            return 1
    say(f"push 함: GenRank {got} 주. GitHub Pages 가 배포한다")
    return 0


def install() -> int:
    if sys.platform != "linux":
        print("systemd 타이머는 리눅스에서만 단다. 다른 곳에서는 하루 한 번 python3 scripts/weekly.py 를 돌리면 된다")
        return 1
    root, py = str(ROOT).replace("%", "%%"), sys.executable.replace("%", "%%")
    log = str(LOG).replace("%", "%%")
    RAW_ROOT.mkdir(parents=True, exist_ok=True)
    UNIT_DIR.mkdir(parents=True, exist_ok=True)
    (UNIT_DIR / f"{UNIT}.service").write_text(
        "[Unit]\nDescription=AI 백체크 주간 갱신 (GenRank 새 주 → 받기 · 검사 · push)\n\n"
        f'[Service]\nType=oneshot\nWorkingDirectory={root}\nExecStart="{py}" -u "{root}/scripts/weekly.py"\n'
        f"StandardOutput=append:{log}\nStandardError=append:{log}\nTimeoutStartSec=45min\n",
        encoding="utf-8",
    )
    (UNIT_DIR / f"{UNIT}.timer").write_text(
        "[Unit]\nDescription=AI 백체크 주간 갱신을 하루 한 번 확인\n\n"
        "[Timer]\nOnCalendar=*-*-* 09:00:00 Asia/Seoul\nPersistent=true\nRandomizedDelaySec=10min\n\n"
        "[Install]\nWantedBy=timers.target\n",
        encoding="utf-8",
    )
    for cmd in (["daemon-reload"], ["enable", "--now", f"{UNIT}.timer"]):
        if subprocess.run(["systemctl", "--user", *cmd]).returncode != 0:
            return 1
    print(f"타이머를 달았다. 매일 09:00 KST에 확인하고, 꺼져 있던 날은 다음에 켤 때 한다. 기록: {LOG}")
    return 0


def uninstall() -> int:
    subprocess.run(["systemctl", "--user", "disable", "--now", f"{UNIT}.timer"])
    for ext in ("service", "timer"):
        (UNIT_DIR / f"{UNIT}.{ext}").unlink(missing_ok=True)
    subprocess.run(["systemctl", "--user", "daemon-reload"])
    print("타이머를 뗐다")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="GenRank 새 주가 나오면 받아서 배포한다")
    ap.add_argument("--check", action="store_true", help="새 주가 있는지만 본다")
    ap.add_argument("--no-push", action="store_true", help="publish 까지만 하고 커밋하지 않는다")
    ap.add_argument("--force", action="store_true", help="새 주가 아니어도 다시 만든다")
    ap.add_argument("--install", action="store_true", help="systemd 사용자 타이머를 단다")
    ap.add_argument("--uninstall", action="store_true", help="타이머를 뗀다")
    a = ap.parse_args(argv)
    if a.install:
        return install()
    if a.uninstall:
        return uninstall()

    reason = rest_reason(datetime.now(KST))
    if reason and not a.force:
        say(reason)
        return 0
    key = load_key()
    if not key:
        say("GENRANK_API_KEY 가 없다 (.env)")
        return 1
    try:
        latest = latest_week(key)
    except (GenRankError, urllib.error.URLError, TimeoutError) as e:
        say(f"/runs 를 못 읽음: {e}")
        return 3
    have = published_week()
    new = is_new(have, latest)
    say(f"배포한 주 {have} · GenRank 끝난 주 {latest} → {'새 주' if new else '새 주 없음'}")
    if a.check or not (new or a.force):
        return 0
    return refresh(latest, push=not a.no_push)


if __name__ == "__main__":
    sys.exit(main())
