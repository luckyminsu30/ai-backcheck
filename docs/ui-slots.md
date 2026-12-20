# 화면에 장면 HTML 끼우기

`site/index.html`(카테고리 목록)과 `site/category.html`(상세)은 기본 화면이다. 디자인한 장면 HTML로 바꿀 때는 아래 규칙만 지키면 `site/app.js`를 고치지 않아도 데이터가 들어간다.

## 규칙 넷

| 속성 | 하는 일 | 예 |
|---|---|---|
| `data-field="경로"` | 그 요소의 글자를 값으로 바꾼다 | `<b data-field="counts.lookalike">3</b>` |
| `data-status-of="경로"` | 값을 `data-status` 속성으로 붙인다. CSS에서 색을 고를 때 쓴다 | `<span data-status-of="status">` → `data-status="warn"` |
| `data-width-of="경로"` | 0~1 값을 너비 %로 바꾼다 | 막대그래프 |
| `data-href-of="경로"` | 링크 주소를 넣는다 | 카테고리 카드 → 상세 |

- 반복되는 덩어리는 `<template data-tpl="이름">` 안에 둔다. 템플릿 안에는 맨 바깥 요소가 하나여야 한다.
- 목록이 들어갈 자리에는 `data-list="이름"`을 붙인다.
- 페이지에 하나뿐인 자리는 `data-slot="이름"`이다.
- 값은 모두 글자(textContent)로 들어간다. HTML로 해석되지 않는다.
- 장면에 적힌 가짜 글자는 그대로 둬도 된다. 데이터가 오면 덮어쓴다.

## 상태 값 (`data-status`)

| 값 | 뜻 | 기본 화면 색 |
|---|---|---|
| `good` | 기준을 넘음 | 초록 |
| `mid` | 중간 | 노랑 |
| `low` | 기준에 못 미침 | 빨강 |
| `warn` | 살펴볼 것이 있음 (닮은꼴 출처) | 노랑 |
| `info` | 판정 없이 보여만 줌 (출처 유형) | 회색 |
| `none` | 데이터가 없어 판단 보류 | 점선 |
| `official` · `lookalike` · `unknown` · `other` | 출처 도메인 판정 | 초록 · 노랑 · 점선 회색 · 흰 바탕 |

## 화면 1: `index.html`

| 자리 | 종류 | 들어가는 것 |
|---|---|---|
| `data-slot="sample"` | 한 곳 | 가짜 데이터일 때만 보임 (`hidden`이 풀림) |
| `data-slot="meta"` | 한 곳 | `기준 주 … · 만든 시각 …` |
| `data-slot="categories"` | 한 곳 | `category` 템플릿이 카테고리 수만큼 |
| `data-tpl="category"` | 템플릿 | `name` · `href` · `counts.brands` · `counts.surfaces` · `counts.domains` · `counts.lookalike` · `counts.unknown` · `counts.official` · `week_start`, 그리고 `data-list="top"` |
| `data-tpl="top-brand"` | 템플릿 | `rank` · `move`(지난 판 대비 ▲2 · ▼1 · –, 비교 못 하면 빈칸) · `name` · `consensus.summary` · `consensus.status` · `consensus.k` · `consensus.n` · `lookalike.summary` · `lookalike.status` · `lookalike.count` |
| `data-tpl="empty"` · `data-tpl="error"` | 템플릿 | 데이터가 없을 때 · 못 읽었을 때 (`message`) |

## 화면 2: `category.html#<카테고리 id>`

| 자리 | 종류 | 들어가는 것 |
|---|---|---|
| `data-slot="category"` | 한 곳 | `category-head` 템플릿 하나 |
| `data-tpl="category-head"` | 템플릿 | `category.name` · `category.week_start` · `counts.brands` · `counts.surfaces` · `counts.domains` · `counts.official` · `counts.lookalike` · `counts.unknown` · `counts.website_missing` |
| `data-slot="brands"` | 한 곳 | `brand` 템플릿이 브랜드 수만큼. 첫 브랜드는 펼쳐 둠 (`<details>`일 때) |
| `data-tpl="brand"` | 템플릿 | `rank` · `move` · `name` · `official`(공식 도메인 또는 'GenRank 데이터에 공식 도메인이 없음') · `scope_note`, 그리고 목록 `chips` · `checks` · `models` · `sources` |
| `data-tpl="chip"` · `data-tpl="check"` | 템플릿 | 검사 항목 하나: `label` · `summary` · `status` |
| `data-tpl="model"` | 템플릿 | AI 하나: `name` · `rate_text` · `state`(꼽았으면 good) |
| `data-tpl="source-row"` | 템플릿 | 브랜드 출처 한 줄: `domain` · `type_label` · `count` · `verdict` · `verdict_ko` · `reason_ko` |
| `data-list="type_shares"` + `data-tpl="type-bar"` | 목록 | 출처 유형 한 줄: `label` · `share`(0~1) · `pct` |
| `data-list="domains"` + `data-tpl="domain-row"` | 목록 | 카테고리 출처 한 줄: `domain` · `type_label` · `count` · `verdict` · `verdict_ko` · `who` |

검사 항목(`checks`)은 차례대로 `consensus`(AI 합의) · `source_types`(출처 유형) · `lookalike`(닮은꼴 출처) · `steadiness`(꾸준함)이다. 항목이 늘어도 템플릿은 그대로 쓴다.

## 지킬 것

- 출처 도메인을 링크로 걸지 않는다. 닮은꼴 도메인을 누르게 만들면 안 된다.
- '사칭' · '피싱' 같은 단정하는 낱말을 장면 글에 넣지 않는다. '공식 도메인과 다름 · 이름이 닮음'까지만 쓴다.
- 바깥 스크립트를 들이지 않는다. 글꼴은 jsDelivr의 Pretendard 하나만 SRI 해시를 붙여 받는다. 바꾸면 세 HTML의 CSP도 같이 고친다.

## 미리 보기

```
python3 scripts/build.py --sample
python3 -m http.server -d site 8000
```

`http://localhost:8000`을 연다. 파일을 더블클릭해 열면 데이터를 읽지 못한다.

## 판정 방법 (about.html)

| 자리 | 종류 | 들어가는 값 |
|---|---|---|
| `data-slot="findings"` + `data-tpl="findings"` | 템플릿 | `source_note` · `categories` · `brands` · `website_given` · `brands_with_official` · `domains` · `official` · `lookalike` · `unknown` |

## 2026-12-21 Variant 장면을 끼운 뒤 더한 자리

| 자리 | 종류 | 들어가는 값 |
|---|---|---|
| `data-id-of` | 속성 | 요소의 `id` 를 값으로 채운다 (목록 카드 `c-<id>`) |
| `data-slot="side"` + `data-tpl="side-link"` | 목록 | 왼쪽 카테고리 바로 가기: `name` · `anchor` · `counts.brands` |
| `data-slot="week"` + `data-tpl="week"` | 목록 | 이번 주 점검 결과: `meta.totals`의 `domains` · `lookalike` · `brands_with_official` · `brands` · `website_given`, 화면이 정하는 `verdict` · `verdict_tone`(`good` 이상 없음 · `warn` 닮은꼴 있음), 그리고 `data-list="watch"` |
| `data-tpl="watch-item"` | 목록 | 이번 주 눈여겨볼 것 한 줄: `index.json` 의 `watch[]` (`label` · `tone` · `brand` · `category` · `text`), 화면이 붙이는 `href`(`카테고리 쪽?b=순위` 상대 주소) |
| `data-slot="find"` · `data-slot="brand-list"` · `data-slot="find-msg"` | 목록 | 브랜드 찾기 폼, 후보 `datalist`(`이름 · 카테고리`, `data-href`), 못 찾았을 때 안내 |
| 카테고리 카드의 `known` | 목록 | 공식 도메인을 아는 브랜드 수 (`counts.brands - counts.website_missing`). 판단하지 않은 닮은꼴 칩은 목록에서 빼고 이 숫자로 한 번만 보인다 |
| `data-slot="tiles"` + `data-tpl="tiles"` | 상세 | 숫자 타일 여섯: `counts.*` |
| `data-list="type_legend"` + `data-tpl="type-legend"` | 상세 | 출처 유형 막대의 범례: `type`(색) · `label` · `pct` |
| `move_dir` | 값 | `up` · `down` · `same` · 빈칸. `.move` 의 색 |
