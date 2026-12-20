"""도메인 이름 정리.

출처 사이트에는 접속하지 않는다. 여기서 하는 일은 문자열 다루기뿐이다.
"""

from __future__ import annotations

import re

# 두 칸짜리 공개 접미사. 이 목록에 있으면 등록 도메인을 세 칸으로 자른다.
# 전체 Public Suffix List 대신 자주 나오는 것만 둔다. 빠진 접미사는 키를 받은 뒤 더한다.
MULTI_PART_SUFFIXES = {
    # 한국
    "co.kr",
    "or.kr",
    "go.kr",
    "ac.kr",
    "ne.kr",
    "re.kr",
    "pe.kr",
    "ms.kr",
    "hs.kr",
    "es.kr",
    "sc.kr",
    "kg.kr",
    "mil.kr",
    # 그 밖에 자주 나오는 곳
    "co.uk",
    "org.uk",
    "ac.uk",
    "gov.uk",
    "me.uk",
    "ltd.uk",
    "plc.uk",
    "co.jp",
    "ne.jp",
    "or.jp",
    "ac.jp",
    "go.jp",
    "com.au",
    "net.au",
    "org.au",
    "edu.au",
    "gov.au",
    "com.br",
    "com.cn",
    "com.tw",
    "com.hk",
    "com.sg",
    "com.mx",
    "com.tr",
    "com.ar",
    "co.nz",
    "co.in",
    "co.za",
    "co.il",
    "co.id",
    # 하위 도메인마다 주인이 다른 호스팅
    "github.io",
    "blogspot.com",
    "pages.dev",
    "vercel.app",
    "netlify.app",
    "herokuapp.com",
    "web.app",
    "firebaseapp.com",
    "notion.site",
    "wordpress.com",
}

# 비슷하게 보이는 글자를 같은 글자로 본다. 양쪽 이름에 똑같이 적용한다.
_CONFUSABLE = str.maketrans(
    {
        "0": "o",
        "1": "l",
        "3": "e",
        "5": "s",
        "7": "t",
        # 키릴 문자
        "а": "a",
        "е": "e",
        "о": "o",
        "р": "p",
        "с": "c",
        "у": "y",
        "х": "x",
        "і": "i",
        "ј": "j",
        "ѕ": "s",
        "ԁ": "d",
        "ӏ": "l",
        "ո": "n",
        # 그리스 문자
        "ο": "o",
        "α": "a",
        "ν": "v",
        "ι": "i",
        "κ": "k",
        "τ": "t",
        "ρ": "p",
    }
)

_IPV4 = re.compile(r"^\d{1,3}(\.\d{1,3}){3}$")


def _decode_label(label: str) -> str:
    if label.startswith("xn--"):
        try:
            return label.encode("ascii").decode("idna")
        except (UnicodeError, ValueError):
            return label
    return label


def normalize_host(value: str | None) -> str | None:
    """주소나 도메인을 소문자 호스트 이름으로 바꾼다. www. 는 뗀다."""
    if not value:
        return None
    s = value.strip().lower()
    if "://" in s:
        s = s.split("://", 1)[1]
    for sep in "/?#":
        s = s.split(sep, 1)[0]
    if "@" in s:
        s = s.rsplit("@", 1)[1]
    if s.startswith("["):  # IPv6
        return s.split("]", 1)[0] + "]"
    s = s.split(":", 1)[0].strip(".")
    labels = [_decode_label(x) for x in s.split(".") if x]
    if len(labels) > 2 and labels[0] == "www":
        labels = labels[1:]
    return ".".join(labels) or None


def suffix_size(labels: list[str]) -> int:
    """호스트의 끝에서 몇 칸이 공개 접미사인지."""
    if len(labels) >= 3 and ".".join(labels[-2:]) in MULTI_PART_SUFFIXES:
        return 2
    return 1


def registrable_domain(value: str | None) -> str | None:
    """등록 도메인. help.brand.co.kr → brand.co.kr"""
    host = normalize_host(value)
    if not host:
        return None
    if _IPV4.match(host) or host.startswith("["):
        return host
    labels = host.split(".")
    keep = suffix_size(labels) + 1
    if len(labels) <= keep:
        return host
    return ".".join(labels[-keep:])


def name_part(value: str | None) -> str:
    """접미사를 뺀 호스트 앞부분. login.brand.co.kr → login.brand"""
    host = normalize_host(value)
    if not host:
        return ""
    labels = host.split(".")
    if len(labels) == 1:
        return host
    return ".".join(labels[: -suffix_size(labels)])


def registrable_label(value: str | None) -> str:
    """등록 도메인의 이름 칸. brand.co.kr → brand"""
    reg = registrable_domain(value)
    if not reg:
        return ""
    return reg.split(".")[0]


def compact(text: str) -> str:
    """소문자 영문과 숫자만 남긴다."""
    return re.sub(r"[^a-z0-9]", "", text.lower())


def skeleton(text: str) -> str:
    """비슷하게 보이는 글자를 맞춘 뒤 영문과 숫자만 남긴다."""
    s = text.lower().translate(_CONFUSABLE).replace("rn", "m").replace("vv", "w")
    return re.sub(r"[^a-z0-9]", "", s)


def edit_distance(a: str, b: str) -> int:
    """철자 거리. 바꾸기 · 넣기 · 빼기 · 이웃 두 글자 뒤바꾸기를 한 번으로 센다."""
    if a == b:
        return 0
    la, lb = len(a), len(b)
    prev2: list[int] = []
    prev = list(range(lb + 1))
    for i in range(1, la + 1):
        cur = [i] + [0] * lb
        for j in range(1, lb + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                cur[j] = min(cur[j], prev2[j - 2] + 1)
        prev2, prev = prev, cur
    return prev[lb]
