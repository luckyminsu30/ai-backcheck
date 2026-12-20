# AI 백체크

[![ci](https://github.com/luckyminsu30/ai-backcheck/actions/workflows/ci.yml/badge.svg)](https://github.com/luckyminsu30/ai-backcheck/actions/workflows/ci.yml)

보안 제품 회사의 브랜드 담당자가 매주 월요일 GenRank 새 주 순위가 나오면 AI가 우리 제품을 추천하며 인용한 출처에 공식 도메인과 이름만 닮은 도메인이 섞였는지 확인하는 웹 앱입니다.

지금은 GenRank에서 우리 브랜드를 찾은 뒤 AI 답이 인용한 출처 수십 곳을 공식 도메인과 하나씩 눈으로 대조해야 합니다. AI 백체크는 이 대조를 매주 미리 해 둡니다. 그리고 AI 몇 곳이 꼽았는지, 지난주보다 순위가 어떻게 바뀌었는지, 근거 출처가 어디인지를 브랜드마다 한곳에 모아 보여 줍니다. 대조하는 일이 줄어듭니다. 공식이 아닌 주소가 AI 답에 섞이기 시작하면 그 주에 알 수 있습니다.

GenRank API v2의 한국어 데이터를 씁니다. GenRank 개발·영상 공모전 2027 개발 부문 출품작입니다.

- 데모: https://luckyminsu30.github.io/ai-backcheck/
- 판정 방법과 GenRank API 사용: 데모의 [판정 방법](https://luckyminsu30.github.io/ai-backcheck/about.html) 쪽
- 설계와 이유: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- 판정 정확도: [eval/RESULTS.md](eval/RESULTS.md)

![카테고리 목록 화면. 맨 위에 이번 주 데이터에서 본 것(공식 사이트가 적힌 브랜드 수, 공식 도메인을 아는 브랜드 수, 닮은꼴 출처 수)이 있다. 그 아래에 보안 카테고리 여섯 개마다 상위 브랜드와 순위 변화, AI 합의 결과가 있다](docs/screenshot.png)

<sub>GenRank.com 데이터(기준 주 2026-12-20)로 그린 화면입니다.</sub>

## 왜 만들었나

AI가 알려 준 주소가 언제나 브랜드의 것은 아닙니다.

- Netcraft는 GPT-4.1 계열 모델에게 50개 브랜드의 로그인 주소를 물었습니다. 돌아온 호스트 131개 중 34%가 그 브랜드의 것이 아니었습니다. 그중 하나는 실제 피싱 사이트였습니다. ([Netcraft](https://netcraft.com/blog/large-language-models-are-falling-for-phishing-scams))
- 코드 생성 모델이 없는 패키지 이름을 지어내는 비율은 상용 모델이 5.2% 이상, 공개 모델이 21.7%였습니다. (Spracklen 외, USENIX Security 2025)

GenRank는 AI가 어떤 브랜드를 추천하는지, 그 답이 어떤 출처를 인용하는지 주마다 측정합니다. AI 백체크는 그 측정값으로 "AI가 이 제품을 추천한 근거가 어디서 왔는가"를 보여 줍니다.

## 실제 데이터에서 알게 된 것

2026-12-21에 받은 GenRank.com 데이터(기준 주 2026-12-20) 기준입니다. 숫자는 판정 방법 화면에 빌드할 때마다 새로 나옵니다.

- 보안 카테고리 6개, 카테고리별 상위 브랜드 60개 가운데 공식 사이트(`website`)가 적힌 브랜드는 0개입니다. 별칭에 적힌 도메인(bitwarden.com 등)까지 더해도 공식 도메인을 아는 브랜드는 6개입니다.
- AI 답이 인용한 출처 도메인 294곳(카테고리별 합계) 가운데 공식 도메인 5곳, 닮은꼴 0곳, 판단 보류 10곳입니다. 판단 보류는 대부분 okta.com처럼 브랜드 이름과 같은 도메인입니다. 공식인지 알 근거가 데이터에 없어 단정하지 않았습니다.
- 닮은꼴 0곳은 가짜 사이트가 없다는 증명이 아닙니다. 이름 비교로는 찾지 못했다는 뜻입니다. GenRank 데이터에 공식 사이트가 채워지면 같은 코드로 판정 범위가 넓어집니다.

## 보여 주는 것

카테고리 목록 화면과 카테고리 상세 화면입니다. 브랜드마다 신뢰도 배지를 붙입니다. 점수 하나로 합치지 않고 네 항목을 따로 보여 줍니다.

| 항목 | 보는 것 | GenRank 데이터 |
|---|---|---|
| AI 합의 | AI 몇 곳이 이 브랜드를 꼽았는지. 절반 이상이면 기준을 넘은 색으로 표시 | `/categories/{key}/matrix` |
| 출처 유형 | 근거 출처가 공식 · 언론 · 리뷰 · 커뮤니티 중 어디에 몰렸는지 | `/categories/{key}/citations`, `/entities/{id}/graph` |
| 닮은꼴 출처 | 공식 도메인과 다르면서 이름이 닮은 출처가 섞였는지 | 인용 출처 + 브랜드 공식 사이트 (`/entities/{id}`의 `website`, 비었으면 `aliases` 가운데 도메인 모양인 것) |
| 꾸준함 | 최근 몇 주 동안 계속 순위에 있었는지 | `/entities/{id}/history` |

모든 요청에 `language=ko`를 붙입니다. 한 번 실행에 쓰는 요청 수에 상한을 둡니다. 같은 날 받은 응답은 다시 요청하지 않습니다. 요청 사이는 응답 헤더 `X-RateLimit-Limit`가 알려 주는 분당 한도의 90%로 띄웁니다. 429 · 503 응답은 `Retry-After`만큼 기다렸다가 한 번만 다시 시도합니다. 하루 한도에 닿으면 받은 데까지 저장하고 멈춥니다.

## 닮은꼴 출처 판정

출처 도메인과 브랜드 공식 도메인을 이름만으로 비교합니다. 출처 사이트에는 접속하지 않습니다.

1. 출처 도메인을 등록 도메인으로 자릅니다. `help.brand.co.kr` → `brand.co.kr`. 퓨니코드는 풀어서 봅니다.
2. 공식 도메인과 같으면 **공식**입니다. 하위 도메인도 공식입니다.
3. 브랜드의 공식 사이트 정보가 비어 있으면 **판단 보류**입니다.
4. 다르면서 아래 중 하나면 **닮은꼴**입니다.
   - 이름은 같고 끝자리만 다름: `brand.net`
   - 브랜드 이름이 들어 있음: `brand-login.example`, 다른 도메인의 하위 도메인에 넣은 경우 포함
   - 비슷하게 보이는 글자로 바꿈: `0`↔`o`, `1`↔`l`, `rn`↔`m`, 키릴 · 그리스 문자
   - 철자가 조금 다름: 이름 길이의 20%까지, 최소 한 글자
   - 2~3글자 이름은 하이픈 · 점으로 나뉜 온전한 토막일 때만 봅니다. 한글 이름은 한글 도메인과 비교합니다. 숫자가 든 이름은 숫자를 뺀 이름, 숫자를 영어로 쓴 이름과도 비교합니다.

닮은꼴은 "공식 도메인과 다르고 이름이 닮았다"는 뜻일 뿐입니다. 사칭이나 피싱이라는 판정이 아닙니다. 화면에서도 그렇게만 씁니다. 도메인은 링크로 걸지 않습니다.

### 정확도

정답을 붙인 사례 세 모음으로 잽니다. 사례의 브랜드와 도메인은 모두 지어냈습니다. 정답은 AI가 붙였습니다. 개발용은 판정 규칙을 만든 쪽이 썼습니다. 독립 사례는 판정 코드를 보지 않은 별도 AI 에이전트가 썼습니다.

| 사례 모음 | 사례 | 닮은꼴 정밀도 | 닮은꼴 재현율 | 비고 |
|---|---|---|---|---|
| 개발용 | 84 | 97.3% | 97.3% | |
| 독립 1차 | 70 | 100% | 96.7% | 고치기 전 재현율은 73.3%. 결과를 본 뒤 규칙을 고쳤으므로 지금은 회귀 검사용 |
| 독립 2차 | 76 | 100% | 93.3% | 규칙을 고친 뒤 처음 잰 값. 판정 코드와 1차 사례를 보지 않은 쪽이 썼다 |

세 모음 모두에서 아래 두 안전 조건은 100%입니다. CI가 push마다 다시 잽니다.

- 알려진 공식 도메인과 그 하위 도메인을 닮은꼴로 보지 않습니다.
- 공식 사이트를 모르는 브랜드에 닮은꼴이라고 말하지 않습니다.

독립 사례의 기준은 사례를 받기 전에 정했습니다. 과정과 기록은 [eval/README.md](eval/README.md)에 있습니다.

### 한계

- 데이터에 없는 브랜드의 다른 공식 도메인은 닮은꼴로 잡힙니다. 확인되면 `config.EXTRA_OFFICIAL_DOMAINS`에 더합니다.
- 로마자 표기가 다른 이름(nuri/noori, sup/soop), 흔한 낱말을 뗀 이름(Lumen VPN → lumen), q↔g 같은 모양 바꾸기, 긴 이름 속 오타는 놓칩니다.
- 공식 사이트 칸이 비어 있다고 브랜드에 사이트가 없다는 뜻은 아닙니다.
- 등록 도메인을 자를 때 자주 나오는 접미사만 씁니다. 전체 Public Suffix List는 쓰지 않습니다.

## 지키는 것

- API 키는 환경 변수나 커밋되지 않는 `.env`에만 둡니다. 화면은 빌드 때 만든 JSON만 읽으므로 브라우저에 키가 가지 않습니다.
- 출처 사이트에는 접속하지 않습니다. 출처 도메인을 링크로 걸지도 않습니다.
- 데이터로 들어온 글자는 HTML로 해석하지 않습니다. 페이지마다 CSP를 둡니다.
- 바깥에서 받는 것은 글꼴(Pretendard, jsDelivr) 하나입니다. 파일 해시(SRI)를 적어 두어 내용이 바뀌면 브라우저가 쓰지 않습니다.
- push 전에 키 · 개인 키 · 메일 · 비공개 낱말을 검사합니다.

## 실행

파이썬 3.10 이상이면 됩니다. 실행에는 바깥 패키지를 쓰지 않습니다.

키 없이 가짜 데이터로 보려면 아래를 실행하고 `http://localhost:8000`을 엽니다.

```
python3 scripts/build.py --sample
python3 -m http.server -d site 8000
```

GenRank 데이터로 만들 때는 아래 순서입니다.

```
cp .env.example .env              # GENRANK_API_KEY= 뒤에 키를 넣는다
make live                         # 확인 → 받기 → 빌드 → 미리 그림 → 검사
```

`make live`는 아래를 차례로 돌리고 문제가 나면 그 자리에서 멈춥니다.

1. `scripts/probe.py`: 요청 12회 안쪽으로 응답 모양과 한도를 확인합니다. 키가 틀리면 여기서 멈춥니다.
2. `make fetch`: 보안 관련 카테고리 여섯을 `data/raw/<날짜>/`에 받습니다. 상위 카테고리는 하위와 브랜드가 겹쳐서 뺍니다. 브랜드별 출처와 지난 순위도 받습니다. 열리지 않는 경로는 두 번만 묻고 그만둡니다. 최대 199회이고 상한은 210회입니다. 분당 한도의 90%로 띄워 보내므로 평일 8분쯤 걸립니다.
3. `scripts/build.py`: `site/data/`에 화면용 JSON을 만듭니다. 만들어진 카테고리가 없으면 멈춥니다.
4. `scripts/prerender.py`: `dist/`에 미리 그린 배포본을 만듭니다(크롬이나 크로미움 필요).
5. 테스트, 정확도 측정, 공개 전 검사.

`make fetch ARGS="--dry-run"`은 요청 수만 어림합니다.

### 주간 갱신

GenRank 한국어 지수는 매주 일요일 새벽(KST)에 새 주 측정을 끝냅니다. `make weekly`는 `/runs`를 한 번 물어 새 주가 끝났는지 봅니다. 새 주면 `make live`와 `make publish`를 돌린 뒤 `data/published/`만 커밋해서 push합니다. 그러면 GitHub Pages가 다시 배포합니다.

- 새 주가 없으면 요청 1회로 끝납니다.
- 일요일에는 쉽니다. 해커톤 키도 일요일은 하루 100회라 받기(약 210회)가 끝나지 않습니다. 그래서 새 주는 월요일에 반영됩니다.
- 검사가 하나라도 실패하면 push하지 않습니다. 배포 화면은 지난주 데이터로 남습니다.
- 해커톤 한도가 끝나는 2027-01-19 뒤에는 멈춥니다.

`make weekly-install`은 이 일을 매일 09:00(KST)에 돌리는 systemd 사용자 타이머를 답니다. 컴퓨터가 꺼져 있던 날은 다음에 켜고 로그인할 때 돌립니다. 기록은 `data/raw/weekly.log`에 남습니다.

## 품질

`make dev`로 검사 도구를 설치한 뒤 `make all`을 실행하면 CI와 같은 검사가 돕니다.

| 검사 | 명령 |
|---|---|
| 테스트 (단위, 가짜 GenRank 서버 통합, 빌드) | `python3 -m unittest discover -s tests` |
| 린트 · 포맷 · 타입 | `ruff check .` · `ruff format --check .` · `mypy` |
| 커버리지 90% 이상 | `coverage run -m unittest discover -s tests` |
| 닮은꼴 판정 정확도 | `python3 scripts/evaluate.py --check` |
| 공개 전 검사 | `python3 scripts/check_public.py` |
| 미리 그린 배포본 | `python3 scripts/prerender.py --require` |

CI는 테스트를 Python 3.10 · 3.12 · 3.13에서 돌립니다.

## 구조

```
backcheck/      계산: config · api · store · shapes · domains · lookalike · badge · build
scripts/        probe · fetch · build · prerender · evaluate · make_samples · check_public
site/           화면: index.html 목록 · category.html 상세 · about.html 판정 방법 · app.js
eval/           판정 정확도 사례와 결과
samples/raw/    가짜 데이터
tests/          테스트
docs/           설계 · 아이디어 도식 · 개발 계획 · 화면 자리 목록
```

결정마다의 이유와 버린 대안, 보안 위협과 대응, 실패할 때의 동작은 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)에 있습니다.

## GenRank 데이터가 늘면

- 카테고리와 AI 목록은 API에서 읽습니다. 늘어나면 코드를 고치지 않아도 화면에 나옵니다.
- 기준값은 "AI의 절반 이상"처럼 비율이라 AI 수가 바뀌어도 그대로 씁니다.
- 검사 항목은 `badge.py`에 함수 하나를 쓰고 `CHECKS`에 넣으면 늘어납니다.
- 받은 원자료를 날짜별로 남깁니다. 쌓이면 이력 API 없이도 주별 변화를 볼 수 있습니다.
- `.github/workflows/pages.yml`의 schedule을 켜면 매주 새로 받아 배포합니다.

## AI 코딩 도구 사용 내역

| 도구 | 쓴 곳 |
|---|---|
| Claude Code (Anthropic) | 아이디어 도식(`docs/idea.html`), 개발 계획(`docs/plan.html`), `backcheck/` · `scripts/` · `tests/` 전체, 화면 코드(`site/`), 가짜 데이터, 개발용 판정 사례, 설계 문서, 이 README |
| Variant | 목록 · 상세 · 판정 방법 화면 장면 세 개. 색과 배치만 가져와 `site/style.css`로 다시 그렸다. 장면 안의 글과 숫자는 쓰지 않았다 |
| Claude Code의 하위 에이전트 | 독립 판정 사례 두 모음(`eval/lookalike_cases_heldout1.json` · `eval/lookalike_cases_heldout2.json`). 판정 코드를 보지 않고 썼다 |

## 데이터 출처

Source: [GenRank.com](https://www.genrank.com/ko-kr) API v2. 화면에 나오는 순위 · AI별 기록 · 인용 출처는 GenRank.com의 측정값입니다. 신뢰도 배지와 닮은꼴 판정은 이 앱이 그 값으로 계산했습니다. GenRank.com의 평가가 아닙니다.

GenRank.com 이용 규칙(이용약관 3조)을 따릅니다. 화면마다 출처를 밝히고 GenRank.com으로 링크합니다. 카테고리마다 상위 10개만 보여 줍니다. 받은 원자료(`data/raw/`)는 저장소에 올리지 않습니다. 지수를 통째로 다시 내놓는 일은 따로 허락이 필요하기 때문입니다.

배포 화면은 `data/published/`로 만듭니다. 키를 가진 컴퓨터에서 `make live`와 `make publish`로 만든 화면용 결과(카테고리마다 상위 10개와 판정)입니다. 매주 `make weekly`가 새로 만들어 커밋합니다. 키는 GitHub에 두지 않습니다.
