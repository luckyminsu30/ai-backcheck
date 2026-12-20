"""기준값을 모두 이 파일 한곳에 둔다.

숫자를 고정하지 않고 비율로 적은 값이 많다. GenRank에 AI나 브랜드가 늘어도
그대로 쓰기 위해서다.
"""

API_BASE = "https://www.genrank.com/api/v2"
LANGUAGE = "ko"

# 엔드포인트 경로. 카테고리 쪽은 공개된 형식 그대로이고, 브랜드(entity) 쪽은
# 키를 받기 전에 추정한 경로다. scripts/probe.py 가 열리는지 확인한다.
ENDPOINTS = {
    "categories": "/categories",
    "category": "/categories/{key}",
    "rankings": "/categories/{key}/rankings",
    "matrix": "/categories/{key}/matrix",
    "citations": "/categories/{key}/citations",
    "entity": "/entities/{id}",
    "entity_graph": "/entities/{id}/graph",
    "entity_history": "/entities/{id}/history",
    "runs": "/runs",
}

# 해커톤 키의 넓은 한도(분당 30 · 하루 1000)가 끝나는 날 (KST). 이 날이 지나면 기본 한도
# (하루 100)라 make fetch(약 210회)가 하루에 끝나지 않으므로 주간 자동 갱신을 멈춘다.
HACKATHON_LIMITS_UNTIL = "2027-01-19"

# 카테고리 고르기: 이름이나 키에 아래 낱말이 들어간 카테고리만 받는다.
# 비우면 전부 받는다.
CATEGORY_KEYWORDS = [
    "보안",
    "백신",
    "비밀번호",
    "패스워드",
    "vpn",
    "개인정보",
    "인증",
    "security",
    "antivirus",
    "password",
    "endpoint",
    "privacy",
]

TOP_N = 10  # 카테고리마다 볼 브랜드 수
CITATION_LIMIT = 50  # 카테고리 인용 출처를 몇 개까지 받을지 (API 최대 50)
DEFAULT_REQUEST_BUDGET = 80  # 한 번 실행에 쓰는 요청 수의 상한
REQUESTS_PER_MINUTE = 9  # 첫 응답 전 간격. 이후는 X-RateLimit-Limit 헤더의 90%로 맞춘다 (일요일 10 · 평일 30)

# ---- 닮은꼴 판정 ----
NAME_MIN_LEN = 4  # 이보다 짧은 이름은 '이름이 들어 있음' 규칙을 쓰지 않는다
TYPO_MIN_LEN = 5  # 이보다 짧은 이름은 철자 거리 규칙을 쓰지 않는다
TYPO_RATIO = 0.2  # 허용하는 철자 차이 = 이름 길이 × 비율 (최소 1)

# 브랜드가 공식으로 쓰는 다른 도메인. 키를 받은 뒤 오탐이 보이면 여기에 더한다.
# 예: {"brand-slug": ["other-official.com"]}
EXTRA_OFFICIAL_DOMAINS: dict[str, list[str]] = {}

# ---- 신뢰도 배지 ----
CONSENSUS_HIGH = 0.5  # AI의 절반 이상이 꼽으면 '많음'
CONSENSUS_LOW = 0.25  # 4분의 1 미만이면 '적음'

# ---- 이번 주 눈여겨볼 것 (목록 첫 화면) ----
WATCH_MOVE_MIN = 2  # 지난주보다 순위가 이만큼 이상 움직이면
WATCH_GAP_TOP = 0.8  # 가장 많이 언급한 AI의 언급률이 이 이상이고
WATCH_GAP_MIN = 0.5  # 가장 적게 언급한 AI와 이만큼 이상 차이 나면 'AI마다 다름'
WATCH_LIMITS = {"lookalike": 5, "gap": 4, "move": 4, "split": 2}  # 종류마다 몇 개까지 보일지
STEADY_HIGH = 0.75  # 최근 기록한 주의 4분의 3 이상 순위에 있으면 '꾸준함'

# 출처 유형(type) 값을 화면에 보일 한국어 이름. 값의 종류는 키를 받은 뒤 채운다.
# 여기에 없는 값은 받은 그대로 보인다.
TYPE_LABELS_KO: dict[str, str] = {
    "official": "공식",
    "news": "언론",
    "review": "리뷰",
    "community": "커뮤니티",
    "reference": "참고 자료",
    # GenRank API 문서의 유형 아홉 가지
    "portal": "포털",
    "social": "소셜",
    "directory": "앱 장터 · 목록",
    "shopping": "쇼핑",
    "media": "언론",
    "public": "공공",
    "other": "기타",
}
