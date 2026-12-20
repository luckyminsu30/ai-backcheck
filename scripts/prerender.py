"""빌드한 화면을 미리 그려 dist/ 에 둔다.

자바스크립트를 돌리지 않는 사람이나 AI가 주소를 읽어도 내용이 보이게 하려는 것이다.
site/ 를 dist/ 로 복사하고, 로컬 서버와 헤드리스 크롬으로 페이지마다 그린 DOM 을 HTML 파일로 저장한다.
화면 코드(app.js)를 그대로 쓰므로 장면 HTML 을 바꿔도 이 스크립트는 고칠 것이 없다.

    python3 scripts/build.py --sample
    python3 scripts/prerender.py              → dist/index.html, dist/category-<id>.html, dist/llms.txt
    python3 scripts/prerender.py --require    크롬이 없으면 실패로 끝낸다 (CI)
"""

from __future__ import annotations

import argparse
import functools
import json
import os
import re
import shutil
import subprocess
import sys
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from _common import ROOT

BROWSERS = ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome"]
_TEMPLATE = re.compile(r"<template\b.*?</template>", re.S)


def find_browser() -> str | None:
    env = os.environ.get("CHROME")
    if env and shutil.which(env):
        return shutil.which(env)
    for name in BROWSERS:
        path = shutil.which(name)
        if path:
            return path
    return None


class _Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def dump_dom(browser: str, url: str) -> str:
    cmd = [
        browser,
        "--headless=new",
        "--disable-gpu",
        "--no-sandbox",
        "--no-first-run",
        "--disable-extensions",
        "--virtual-time-budget=8000",
        "--dump-dom",
        url,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=90, check=False)
    if res.returncode != 0:
        raise RuntimeError(f"브라우저가 실패함 ({res.returncode}): {res.stderr[-300:]}")
    return res.stdout


def visible_text(html: str) -> str:
    """템플릿과 스크립트를 뺀 글자. 미리 그린 결과를 확인할 때 쓴다."""
    s = _TEMPLATE.sub("", html)
    s = re.sub(r"<(script|style)\b.*?</\1>", "", s, flags=re.S)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s))


def _totals_line(t: dict | None) -> list[str]:
    if not t:
        return []
    return [
        f"- 합계: 카테고리 {t['categories']} · 브랜드 {t['brands']} (공식 사이트가 적힌 브랜드 {t['website_given']},"
        f" 공식 도메인을 아는 브랜드 {t['brands_with_official']}) · 출처 도메인 {t['domains']}"
        f" (공식 {t['official']} · 닮은꼴 {t['lookalike']} · 판단 보류 {t['unknown']})",
        f"- 이번 주 결과: 닮은꼴 출처 {t['lookalike']}곳. 검사 범위는 카테고리마다 인용 상위 50곳,"
        f" 브랜드마다 상위 30곳이고 닮은꼴 검사는 공식 도메인을 아는 브랜드 {t['brands_with_official']}곳에만 한다.",
    ]


def llms_txt(index: dict, base: str) -> str:
    m = index["meta"]
    lines = [
        "# AI 백체크",
        "",
        "> 보안 제품 브랜드 담당자가 매주 월요일 GenRank 새 주가 나오면 여는 점검표. "
        "AI가 우리 제품을 추천하며 인용한 출처에 공식 도메인과 이름만 닮은 도메인이 섞였는지, "
        "AI 서비스마다 언급률이 어떻게 다른지, 순위가 어떻게 움직였는지 본다. "
        "GenRank API v2 의 한국어 데이터(순위 · AI별 기록 · 인용 출처)를 쓴다.",
        "",
        f"- 데이터: {'가짜 데이터 (지어낸 브랜드와 .example 도메인)' if m.get('is_sample') else 'GenRank API v2'}",
        f"- 기준 주: {m.get('week_start') or '없음'} · 만든 시각: {m.get('generated_at')}",
        "- 닮은꼴 출처는 '공식 도메인과 다르고 이름이 닮았다'는 뜻이다. 사칭이나 피싱이라는 판정이 아니다.",
        "- 출처 사이트에는 접속하지 않고 도메인 이름만 비교한다.",
        *_totals_line(m.get("totals")),
        "",
        "## 페이지",
        "",
        f"- [카테고리 목록]({base}index.html)",
        f"- [판정 방법과 GenRank API 사용]({base}about.html)",
    ]
    for c in index["categories"]:
        n = c["counts"]
        lines.append(
            f"- [{c['name']}]({base}{c['page']}): 브랜드 {n['brands']} · AI {n['surfaces']}"
            f" · 출처 도메인 {n['domains']} (공식 {n['official']} · 닮은꼴 {n['lookalike']}"
            f" · 판단 보류 {n['unknown']})"
        )
    if index.get("watch"):
        lines += ["", "## 이번 주 눈여겨볼 것", ""]
        lines += [f"- {w['label']} · {w['brand']} ({w['category']} {w['rank']}위): {w['text']}" for w in index["watch"]]
    lines += [
        "",
        "## 데이터 파일",
        "",
        f"- [목록 JSON]({base}data/index.json)",
        *[f"- [{c['name']} JSON]({base}data/c/{c['id']}.json)" for c in index["categories"]],
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="화면 미리 그리기")
    ap.add_argument("--site", type=Path, default=ROOT / "site")
    ap.add_argument("--out", type=Path, default=ROOT / "dist")
    ap.add_argument("--base-url", default="", help="llms.txt 링크 앞에 붙일 주소 (끝에 /)")
    ap.add_argument("--require", action="store_true", help="브라우저가 없으면 실패")
    a = ap.parse_args(argv)

    if not (a.site / "data" / "index.json").exists():
        print("site/data 가 없다. 먼저 scripts/build.py 를 돌린다.")
        return 1
    browser = find_browser()
    if a.out.exists():
        shutil.rmtree(a.out)
    shutil.copytree(a.site, a.out)

    idx_path = a.out / "data" / "index.json"
    index = json.loads(idx_path.read_text(encoding="utf-8"))
    for c in index["categories"]:
        c["page"] = f"category-{c['id']}.html"
    index["meta"]["prerendered"] = bool(browser)
    idx_path.write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
    (a.out / "llms.txt").write_text(llms_txt(index, a.base_url), encoding="utf-8")

    if not browser:
        msg = "크롬/크로미움이 없어 미리 그리지 못했다. 화면은 자바스크립트로 그대로 돈다."
        print(msg)
        return 1 if a.require else 0

    handler = functools.partial(_Quiet, directory=str(a.out))
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}/"
    jobs = [("index.html", "index.html", None), ("about.html", "about.html", "판정 방법")]
    jobs += [(f"category.html#{c['id']}", c["page"], c["name"]) for c in index["categories"]]
    try:
        for src, dst, must in jobs:
            html = dump_dom(browser, base + src)
            if 'data-rendered="1"' not in html:
                raise RuntimeError(f"{src}: 화면이 다 그려지지 않았다")
            if must and must not in visible_text(html):
                raise RuntimeError(f"{src}: '{must}' 가 보이지 않는다")
            (a.out / dst).write_text("<!DOCTYPE html>\n" + html, encoding="utf-8")
            print(f"  {dst}  ({len(visible_text(html))}자)")
    except (RuntimeError, subprocess.TimeoutExpired) as e:
        print(f"미리 그리기 실패: {e}")
        return 1
    finally:
        srv.shutdown()
    print(f"{len(jobs)}쪽 미리 그림 → {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
