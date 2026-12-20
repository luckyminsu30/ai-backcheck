"""닮은꼴 출처 판정.

출처 도메인을 브랜드의 공식 도메인과 이름만으로 비교한다. 출처 사이트에는
접속하지 않는다. 결과는 '공식 도메인과 다름 · 이름이 닮음'까지만 말한다.
사칭이나 피싱이라는 판정이 아니다.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field

from . import config
from .domains import (
    compact,
    edit_distance,
    name_part,
    registrable_domain,
    registrable_label,
    skeleton,
)

OFFICIAL = "official"  # 공식 도메인 (하위 도메인 포함)
LOOKALIKE = "lookalike"  # 공식 도메인과 다르고 이름이 닮음
UNKNOWN = "unknown"  # 브랜드 이름이 들어 있지만 GenRank 데이터에 공식 도메인이 없어 판단 보류
OTHER = "other"  # 브랜드와 닮지 않은 출처 (GenRank 유형대로 둔다)

# 판정 이유
SAME_DOMAIN = "same_domain"  # 공식 도메인 또는 그 하위 도메인
SAME_NAME_OTHER_TLD = "same_name_other_tld"  # 이름은 같고 끝자리가 다름
NAME_IN_DOMAIN = "name_in_domain"  # 브랜드 이름이 들어 있음
SIMILAR_CHARS = "similar_chars"  # 비슷하게 보이는 글자로 바꾼 이름
TYPO = "typo"  # 철자가 조금 다름
NO_WEBSITE = "no_website"  # GenRank 데이터에 공식 도메인이 없음 (브랜드에 사이트가 없다는 뜻은 아님)

REASON_KO = {
    SAME_DOMAIN: "공식 도메인",
    SAME_NAME_OTHER_TLD: "이름은 같고 끝자리가 다름",
    NAME_IN_DOMAIN: "브랜드 이름이 들어 있음",
    SIMILAR_CHARS: "비슷하게 보이는 글자로 바꾼 이름",
    TYPO: "철자가 조금 다름",
    NO_WEBSITE: "GenRank에 공식 도메인이 없어 판단 보류",
}

# 브랜드 이름에 들어 있어도 비교에 쓰지 않는 흔한 낱말
GENERIC_WORDS = {
    "security",
    "secure",
    "antivirus",
    "virus",
    "password",
    "passwords",
    "vpn",
    "privacy",
    "mobile",
    "cloud",
    "online",
    "app",
    "pro",
    "plus",
    "free",
    "internet",
    "endpoint",
    "defender",
    "protect",
    "protection",
    "guard",
    "manager",
}


@dataclass
class BrandProfile:
    """비교에 쓰는 브랜드 정보."""

    id: str
    name: str
    slug: str = ""
    website: str | None = None
    official_domains: set[str] = field(default_factory=set)
    official_labels: set[str] = field(default_factory=set)
    raw_names: set[str] = field(default_factory=set)
    tokens: set[str] = field(default_factory=set)
    short_raw: set[str] = field(default_factory=set)  # 2~3글자 이름. 온전한 토막으로만 비교한다
    short_tokens: set[str] = field(default_factory=set)
    hangul_names: set[str] = field(default_factory=set)  # 한글 이름. 한글 도메인과 비교한다


_DIGIT_WORDS = dict(
    zip("0123456789", ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"], strict=True)
)
_PARTS = re.compile(r"[.\-]+")


def hangul(text: str) -> str:
    return re.sub(r"[^가-힣]", "", text)


_DOMAIN_ALIAS = re.compile(r"^(?:https?://)?(?:www\.)?[a-z0-9-]+(?:\.[a-z0-9-]+)+/?$", re.I)


def _name_variants(name: str) -> set[str]:
    """숫자가 든 이름의 변형: 숫자를 뺀 이름 (5글자 이상일 때만), 한 자리 숫자를 영어로 쓴 이름."""
    out = {name}
    if any(ch.isdigit() for ch in name):
        stripped = re.sub(r"\d", "", name)
        if len(stripped) >= config.TYPO_MIN_LEN:
            out.add(stripped)
        out.add("".join(_DIGIT_WORDS.get(ch, ch) for ch in name))
    return out


def make_profile(brand: dict) -> BrandProfile:
    """GenRank 브랜드 한 개(dict)에서 비교용 정보를 만든다."""
    slug = brand.get("slug") or ""
    website = brand.get("website")
    aliases = [a.strip() for a in brand.get("aliases") or [] if isinstance(a, str)]
    domains: set[str] = set()
    # 공식 도메인: website, 그리고 GenRank 별칭 가운데 도메인 모양인 것 (예: bitwarden.com)
    for d in [website, *[a for a in aliases if _DOMAIN_ALIAS.match(a)]]:
        reg = registrable_domain(d)
        if reg:
            domains.add(reg)
    for extra in config.EXTRA_OFFICIAL_DOMAINS.get(slug, []):
        r = registrable_domain(extra)
        if r:
            domains.add(r)
    labels = {registrable_label(d) for d in domains if registrable_label(d)}

    # 이름 비교는 브랜드 이름과 slug 만 쓴다. 실제 별칭에는 '보안', 'Windows' 같은 낱말이 섞여 엉뚱한 출처가 걸린다
    names = [brand.get("name") or ""]
    slug_name = re.sub(r"-\d+$", "", slug)  # GenRank 가 겹친 이름에 붙인 -2 같은 꼬리
    raw_tokens = {compact(n) for n in names} | {compact(slug_name)} | {compact(x) for x in labels}
    raw_tokens = {v for t in raw_tokens for v in _name_variants(t)}
    raw_names = {t for t in raw_tokens if len(t) >= config.NAME_MIN_LEN and t not in GENERIC_WORDS}
    tokens = {skeleton(t) for t in raw_names}
    short_raw = {t for t in raw_tokens if 2 <= len(t) < config.NAME_MIN_LEN and t not in GENERIC_WORDS}
    hangul_names = {hangul(n) for n in names if len(hangul(n)) >= 2}
    return BrandProfile(
        id=str(brand.get("id") or slug),
        name=brand.get("name") or slug,
        slug=slug,
        website=website,
        official_domains=domains,
        official_labels=labels,
        raw_names=raw_names,
        tokens=tokens,
        short_raw=short_raw,
        short_tokens={skeleton(t) for t in short_raw},
        hangul_names=hangul_names,
    )


def _name_hit(domain: str, profile: BrandProfile) -> str | None:
    """도메인이 브랜드 이름을 닮았으면 그 이유를 돌려준다."""
    label = registrable_label(domain)
    front_raw = compact(name_part(domain))
    front = skeleton(name_part(domain))

    for off in profile.official_labels:
        if label == off and len(off) >= 2:
            return SAME_NAME_OTHER_TLD

    for tok in profile.tokens:
        if tok in front:
            # 원래 글자로는 안 보이고 비슷한 글자를 맞춘 뒤에만 보이면
            if not any(raw in front_raw for raw in _raw_forms(tok, profile)):
                return SIMILAR_CHARS
            return NAME_IN_DOMAIN

    # 짧은 이름: 하이픈 · 점으로 나뉜 온전한 토막과 같을 때만 (envyquest 안의 vyq 는 보지 않는다)
    parts = [x for x in _PARTS.split(name_part(domain)) if x]
    for part in parts:
        if skeleton(part) in profile.short_tokens:
            return NAME_IN_DOMAIN if compact(part) in profile.short_raw else SIMILAR_CHARS

    # 한글 이름: 퓨니코드를 푼 한글 도메인과 비교. 두 글자 이름은 토막이 통째로 같을 때만
    ko_parts = [hangul(x) for x in parts]
    for hn in profile.hangul_names:
        if hn in ko_parts or (len(hn) >= 3 and any(hn in x for x in ko_parts)):
            return NAME_IN_DOMAIN

    sk_label = skeleton(label)
    for tok in profile.tokens:
        if len(tok) < config.TYPO_MIN_LEN:
            continue
        allowed = max(1, int(len(tok) * config.TYPO_RATIO))
        if 0 < edit_distance(sk_label, tok) <= allowed:
            return TYPO
    return None


def _raw_forms(tok: str, profile: BrandProfile) -> set[str]:
    """skeleton 으로 tok 이 되는 원래 이름들."""
    return {r for r in profile.raw_names if skeleton(r) == tok} or {tok}


def judge(domain: str, profile: BrandProfile) -> tuple[str, str | None]:
    """출처 도메인 하나를 브랜드 하나와 비교한다. (판정, 이유)"""
    reg = registrable_domain(domain)
    if not reg:
        return OTHER, None
    if reg in profile.official_domains:
        return OFFICIAL, SAME_DOMAIN
    hit = _name_hit(domain, profile)
    if hit is None:
        return OTHER, None
    if not profile.official_domains:
        return UNKNOWN, NO_WEBSITE
    return LOOKALIKE, hit


_ORDER = {OFFICIAL: 0, LOOKALIKE: 1, UNKNOWN: 2, OTHER: 3}


def judge_against(domain: str, profiles: Sequence[BrandProfile]) -> dict:
    """출처 도메인 하나를 여러 브랜드와 비교한다.

    한 브랜드의 공식 도메인이면 공식이 먼저다. 그다음 닮은꼴, 판단 보류 순.
    """
    best = OTHER
    hits: list[dict] = []
    for p in profiles:
        verdict, reason = judge(domain, p)
        if verdict == OTHER:
            continue
        if _ORDER[verdict] < _ORDER[best]:
            best, hits = verdict, []
        if verdict == best:
            hits.append({"id": p.id, "name": p.name, "reason": reason})
    return {"verdict": best, "brands": hits}
