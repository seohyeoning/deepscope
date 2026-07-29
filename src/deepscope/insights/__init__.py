"""NTIS 기반 분석 모듈.

공고 수집(`adapters/` → `runner.py`)과 분리된 **온디맨드 조회** 계층이다.
NTIS OpenAPI는 공고가 아니라 이미 선정된 과제·기관·성과 메타를 제공하므로
수집 파이프라인에 넣지 않고, 사용자가 공고를 열었을 때 필요한 만큼만 조회한다.

- `ntis_client` : 공통 인증·요청·레이트리밋(30 TPS)
- `agency_status` : 수행기관 R&D현황 조회 (NTIS OpenAPI ③)
- `related_content` : 연관 컨텐츠 추천 (NTIS OpenAPI ⑧)
- `exposure` : 대외용 노출 허용 항목 화이트리스트 (이용조건 준수)
"""
from .agency_status import AgencyMatches, AgencyRndStatus, AgencyYearStat, fetch_agency_status
from .exposure import public_agency_status, public_year_stat
from .ntis_client import NtisApiError, NtisClient
from .related_content import COLLECTIONS, RelatedContent, RelatedItem, fetch_related

__all__ = [
    "AgencyMatches",
    "AgencyRndStatus",
    "AgencyYearStat",
    "COLLECTIONS",
    "NtisApiError",
    "NtisClient",
    "RelatedContent",
    "RelatedItem",
    "fetch_agency_status",
    "fetch_related",
    "public_agency_status",
    "public_year_stat",
]
