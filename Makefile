# 자주 쓰는 명령. 검사 도구는 `make dev` 로 .venv 에 설치한다.
PY ?= python3
VENV := .venv/bin

.PHONY: dev test lint cov eval check sample serve prerender all fetch live publish weekly weekly-install weekly-uninstall clean

dev:            ## 검사 도구 설치 (.venv)
	$(PY) -m venv .venv && $(VENV)/pip install -q "ruff==0.17.8" "mypy==2.5.0" "coverage==7.18.0"

test:           ## 테스트
	$(PY) -m unittest discover -s tests

lint:           ## 린트 · 포맷 · 타입
	$(VENV)/ruff check . && $(VENV)/ruff format --check . && $(VENV)/mypy

cov:            ## 커버리지
	$(VENV)/coverage run -m unittest discover -s tests && $(VENV)/coverage report --fail-under=90

eval:           ## 닮은꼴 판정 정확도
	$(PY) scripts/evaluate.py --check

check:          ## push 전 공개 검사
	$(PY) scripts/check_public.py

sample:         ## 가짜 데이터로 화면 데이터 만들기
	$(PY) scripts/build.py --sample

prerender:      ## 미리 그린 배포본 (dist/)
	$(PY) scripts/prerender.py

serve:          ## 미리 보기 http://localhost:8000
	$(PY) -m http.server -d dist 8000

all: test lint cov eval check sample prerender

fetch:          ## GenRank 데이터 받기 (키 필요). 안 열리는 경로는 두 번만 묻는다
	$(PY) scripts/fetch.py --brand-sources --history --max-categories 6 --budget 210 $(ARGS)

live:           ## 키 받은 날 한 번에: 확인 → 받기 → 빌드 → 미리 그림 → 검사. 문제가 나면 그 자리에서 멈춘다
	$(PY) scripts/probe.py
	$(MAKE) fetch
	$(PY) scripts/build.py
	$(PY) scripts/prerender.py
	$(MAKE) test eval check

publish:        ## 배포용 화면 데이터 (data/published/, 커밋한다). 가장 최근에 받은 원자료로 만든다
	$(PY) scripts/build.py --out data/published
	$(PY) scripts/check_public.py

weekly:         ## 주간 갱신 한 번: GenRank 새 주가 끝났으면 live → publish → data/published 커밋 · push
	$(PY) scripts/weekly.py $(ARGS)

weekly-install: ## 이 컴퓨터에 하루 한 번(09:00 KST) weekly 를 돌리는 systemd 사용자 타이머를 단다
	$(PY) scripts/weekly.py --install

weekly-uninstall:
	$(PY) scripts/weekly.py --uninstall

clean:
	rm -rf dist site/data .coverage
