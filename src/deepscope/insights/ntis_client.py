"""NTIS OpenAPI 공통 클라이언트.

모든 NTIS 서비스가 같은 인증키(통합인증키, `apprvKey`)와 같은 상한(30 TPS)을
공유하므로 요청 경로를 한 곳으로 모은다.

주의: 인증키는 **활용신청 시 등록한 시스템 IP에서 호출할 때만** 유효하다.
다른 네트워크에서 부르면 인증 오류가 난다(코드 문제가 아님).
"""
from __future__ import annotations

import json
import threading
import time
import xml.etree.ElementTree as ET
from typing import Any, Dict, Optional

import httpx


class NtisApiError(RuntimeError):
    """NTIS API 호출/응답 오류. `result_code`는 서비스가 준 경우에만 채워진다."""

    def __init__(self, message: str, *, result_code: Optional[str] = None) -> None:
        super().__init__(message)
        self.result_code = result_code


class _RateLimiter:
    """호출 간 최소 간격을 강제하는 단순 리미터(스레드 안전).

    게시판에서 공고 N건을 동시에 조회하면 초당 상한을 쉽게 넘기므로,
    클라이언트 레벨에서 막아 둔다.
    """

    def __init__(self, max_per_second: int) -> None:
        self._min_interval = 1.0 / max_per_second if max_per_second > 0 else 0.0
        self._lock = threading.Lock()
        self._next_at = 0.0

    def acquire(self) -> None:
        if self._min_interval <= 0:
            return
        with self._lock:
            now = time.monotonic()
            wait = self._next_at - now
            if wait > 0:
                time.sleep(wait)
                now = time.monotonic()
            self._next_at = now + self._min_interval


class NtisClient:
    """NTIS OpenAPI 호출기.

    응답 Content-Type이 서비스와 무관하게 ``text/plain``으로 오므로,
    파싱은 호출자가 기대하는 형식(`get_xml`/`get_json`)으로 명시한다.
    """

    BASE_URL = "https://www.ntis.go.kr/rndopen/openApi"
    MAX_TPS = 30
    USER_AGENT = "DeepScope/0.1 (R&D insight)"

    def __init__(
        self,
        api_key: str,
        *,
        timeout: float = 20.0,
        max_tps: int = MAX_TPS,
        client: Optional[httpx.Client] = None,
    ) -> None:
        if not api_key:
            raise NtisApiError("NTIS 인증키가 비어 있습니다. .env의 DEEPSCOPE_NTIS_KEY를 확인하세요.")
        self.api_key = api_key
        self.timeout = timeout
        self._limiter = _RateLimiter(max_tps)
        self._client = client
        self._owned = client is None

    # --- 저수준 ---------------------------------------------------------
    def _get_text(self, path: str, params: Dict[str, Any]) -> str:
        query = {"apprvKey": self.api_key}
        query.update({k: v for k, v in params.items() if v is not None})
        client = self._client or httpx.Client(timeout=self.timeout,
                                              headers={"User-Agent": self.USER_AGENT})
        try:
            self._limiter.acquire()
            resp = client.get(f"{self.BASE_URL}/{path}", params=query)
            if resp.status_code != 200:
                # 인증키가 URL 쿼리에 들어가므로 예외 메시지에 URL을 넣지 않는다.
                raise NtisApiError(
                    f"NTIS {path} 호출 실패: HTTP {resp.status_code} "
                    f"(등록 IP 불일치 또는 활용신청 미승인 가능성)"
                )
            return resp.text
        finally:
            if self._owned:
                client.close()

    def get_xml(self, path: str, params: Dict[str, Any]) -> ET.Element:
        text = self._get_text(path, params)
        try:
            return ET.fromstring(text)
        except ET.ParseError as exc:
            raise NtisApiError(f"NTIS {path} XML 파싱 실패: {exc}") from exc

    def get_json(self, path: str, params: Dict[str, Any]) -> Dict[str, Any]:
        text = self._get_text(path, params)
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise NtisApiError(f"NTIS {path} JSON 파싱 실패: {exc}") from exc
        if not isinstance(data, dict):
            raise NtisApiError(f"NTIS {path} 응답이 객체가 아닙니다: {type(data).__name__}")
        return data

    def close(self) -> None:
        if self._client is not None and not self._owned:
            return
        if self._client is not None:
            self._client.close()
