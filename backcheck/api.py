"""GenRank API v2 읽기 전용 클라이언트.

- 키는 환경 변수 GENRANK_API_KEY 또는 저장소 밖으로 나가지 않는 .env 에서만 읽는다.
  키를 화면이나 파일에 찍지 않는다.
- 한 번 실행에 쓰는 요청 수에 상한을 둔다. 하루 요청 한도를 아끼기 위해서다.
- 분당 한도를 넘지 않게 요청 사이를 띄운다.
- 받은 응답은 RawStore 에 저장하고, 같은 폴더에 이미 있으면 다시 요청하지 않는다.
- 표준 라이브러리만 쓴다.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import config
from .store import RawStore

ROOT = Path(__file__).resolve().parent.parent
USER_AGENT = "ai-backcheck/0.1"
_RATE_HEADER_HINTS = ("ratelimit", "rate-limit", "quota", "retry-after", "x-request")


class GenRankError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(f"{status} {code}: {message}")
        self.status, self.code, self.message = status, code, message


class BudgetExceeded(Exception):
    """이번 실행의 요청 수 상한에 닿았다."""


class QuotaExceeded(GenRankError):
    """GenRank 쪽 하루 한도를 다 썼다."""


def load_key() -> str | None:
    key = os.environ.get("GENRANK_API_KEY", "").strip()
    if key:
        return key
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("GENRANK_API_KEY="):
                return line.split("=", 1)[1].strip().strip('"').strip("'") or None
    return None


class Client:
    def __init__(
        self,
        key: str,
        store: RawStore,
        budget: int = config.DEFAULT_REQUEST_BUDGET,
        base: str | None = None,
        language: str | None = None,
        verbose: bool = True,
        per_minute: int | None = None,
    ):
        if not key:
            raise ValueError("GENRANK_API_KEY 가 없다")
        self._key = key
        self.store = store
        self.budget = budget
        self.base = (base or config.API_BASE).rstrip("/")
        self.language = language or config.LANGUAGE
        self.verbose = verbose
        self.requests = 0
        self.log: list[dict] = []  # 요청마다 경로 · 상태 · 걸린 시간
        self.rate_headers: dict[str, str] = {}
        rpm = config.REQUESTS_PER_MINUTE if per_minute is None else per_minute
        self.interval = 60 / rpm if rpm > 0 else 0.0
        self._last = float("-inf")

    # ---- 낮은 단계 ----
    def _url(self, path: str, params: dict) -> str:
        q = {"language": self.language, **{k: v for k, v in params.items() if v is not None}}
        return f"{self.base}{path}?{urllib.parse.urlencode(q)}"

    def _request(self, path: str, params: dict, retry: bool = True):
        if self.requests >= self.budget:
            raise BudgetExceeded(f"요청 수 상한 {self.budget}회에 닿음")
        url = self._url(path, params)
        req = urllib.request.Request(
            url,
            headers={"Authorization": f"Bearer {self._key}", "Accept": "application/json", "User-Agent": USER_AGENT},
        )
        self.requests += 1
        gap = self._last + self.interval - time.monotonic()
        if gap > 0:
            time.sleep(gap)
        self._last = t0 = time.monotonic()
        try:
            with urllib.request.urlopen(req, timeout=30) as res:
                self._keep_rate_headers(res.headers)
                self._follow_limit(res.headers)
                body = res.read().decode("utf-8")
                self._log(path, params, res.status, t0)
                return json.loads(body)
        except urllib.error.HTTPError as e:
            self._keep_rate_headers(e.headers)
            self._log(path, params, e.code, t0)
            code, msg = "UNKNOWN", e.reason or ""
            try:
                data = json.loads(e.read().decode("utf-8"))
                code = data.get("code") or code
                msg = data.get("error") or data.get("message") or msg
            except (ValueError, AttributeError):
                pass
            if code == "QUOTA_EXCEEDED":
                raise QuotaExceeded(e.code, code, msg) from None
            if e.code in (429, 503) and retry:  # 문서: Retry-After 만큼 기다리면 된다
                try:
                    wait = min(int(e.headers.get("Retry-After", "20")), 60)
                except (TypeError, ValueError):
                    wait = 20
                self._say(f"  잠시 기다림 {wait}초 ({e.code})")
                time.sleep(wait)
                return self._request(path, params, retry=False)
            raise GenRankError(e.code, code, msg) from None

    def _follow_limit(self, headers) -> None:
        """분당 한도 헤더를 보고 요청 간격을 맞춘다. 한도의 90%만 쓴다."""
        try:
            limit = int(headers.get("X-RateLimit-Limit") or 0)
        except (TypeError, ValueError):
            return
        if limit > 0 and self.interval > 0:
            self.interval = 60 / (limit * 0.9)

    def _keep_rate_headers(self, headers) -> None:
        if not headers:
            return
        for k, v in headers.items():
            if any(h in k.lower() for h in _RATE_HEADER_HINTS):
                self.rate_headers[k] = v

    def _log(self, path: str, params: dict, status: int, t0: float) -> None:
        self.log.append({"path": path, "params": params, "status": status, "ms": round((time.monotonic() - t0) * 1000)})
        self._say(f"  {status} {path}")

    def _say(self, msg: str) -> None:
        if self.verbose:
            print(msg)

    # ---- 저장을 거치는 요청 ----
    def get(self, endpoint: str, name: str, params: dict | None = None, **path_args):
        """endpoint 이름(config.ENDPOINTS)으로 요청하고 name 으로 저장한다.

        이미 저장돼 있으면 요청하지 않는다. 실패하면 GenRankError 를 그대로 올린다.
        """
        cached = self.store.load(name)
        if cached is not None:
            return cached
        path = config.ENDPOINTS[endpoint].format(
            **{k: urllib.parse.quote(str(v), safe="") for k, v in path_args.items()}
        )
        data = self._request(path, params or {})
        self.store.save(name, data)
        return data

    def get_fresh(self, endpoint: str, params: dict | None = None):
        """저장된 것을 쓰지도 남기지도 않는 요청. 매번 새로 봐야 하는 /runs 에 쓴다."""
        return self._request(config.ENDPOINTS[endpoint], params or {})

    def try_get(self, endpoint: str, name: str, params: dict | None = None, **path_args):
        """실패해도 None 을 돌려주는 get. 한도 초과는 그대로 올린다."""
        try:
            return self.get(endpoint, name, params, **path_args)
        except (BudgetExceeded, QuotaExceeded):
            raise
        except GenRankError as e:
            self._say(f"  건너뜀: {endpoint} {path_args} → {e.status} {e.code}")
            return None
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            self._say(f"  건너뜀: {endpoint} {path_args} → {type(e).__name__}")
            return None

    def summary(self) -> dict:
        return {"requests": self.requests, "budget": self.budget, "rate_headers": self.rate_headers, "log": self.log}
