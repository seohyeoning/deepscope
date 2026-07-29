"""NTIS 대외용 노출 허용 항목 화이트리스트.

NTIS 활용신청 시 용도를 **웹페이지·모바일 등 대외용**으로 낸 경우, 매뉴얼이 정한
항목만 화면에 노출할 수 있고 나머지는 NTIS 상세페이지 링크로 유도해야 한다.
DeepScope 게시판은 웹 노출이므로 여기 해당한다.

렌더링 직전에 이 모듈을 통과시켜, 필드를 추가하다 실수로 금지 항목이
새어나가는 것을 막는다. (허용 목록 방식 — 새 필드는 기본이 '노출 안 함')

근거:
- 과제검색 매뉴얼 3p — 15개 항목
- 수행기관 조회 매뉴얼 3p — 기관명·링크·키워드·연구분야·연도별 건수
  → **연구비(rndBudget)·정부투자연구비(govBudget)는 목록에 없다 = 노출 금지**
- 연관컨텐츠 매뉴얼 — 제한 조항 없음
"""
from __future__ import annotations

from typing import Any, Dict, List

from .agency_status import AgencyRndStatus, AgencyYearStat

#: 과제검색(①) 대외 노출 허용 항목 — 매뉴얼 3p
PROJECT_SEARCH_PUBLIC_FIELDS: frozenset = frozenset({
    "과제명", "과제고유번호", "기준년도", "예산사업명", "연구책임자",
    "과제수행기관", "부처명", "총연구기간", "당해연도 연구기간",
    "정부투자연구비(당해년도)", "총연구비", "연구내용", "한글키워드", "영문키워드",
})

#: 수행기관 조회(③) 대외 노출 허용 — 연도별 실적에서 허용되는 항목
AGENCY_YEAR_PUBLIC_FIELDS: frozenset = frozenset({
    "year", "project_count", "paper_count", "patent_count", "report_count",
})

#: 수행기관 조회(③)에서 **노출 금지**인 항목(응답엔 오지만 화면 금지)
AGENCY_RESTRICTED_FIELDS: frozenset = frozenset({"rnd_budget", "gov_budget"})

#: 연관컨텐츠(⑧)는 제한 조항이 없다.
RELATED_CONTENT_UNRESTRICTED = True


def public_year_stat(stat: AgencyYearStat) -> Dict[str, Any]:
    """연도별 실적에서 대외 노출 허용 항목만 남긴다(연구비 제거)."""
    return {
        "year": stat.year,
        "project_count": stat.project_count,
        "paper_count": stat.paper_count,
        "patent_count": stat.patent_count,
        "report_count": stat.report_count,
    }


def public_agency_status(status: AgencyRndStatus) -> Dict[str, Any]:
    """기관 R&D 현황을 대외 노출 가능한 형태로 변환한다.

    연구비 계열은 제거하고, 상세 정보는 NTIS 기관 페이지 링크로 유도한다.
    """
    return {
        "org_name": status.org_name,
        "org_page_url": status.org_page_url,
        "kor_keywords": list(status.kor_keywords),
        "eng_keywords": list(status.eng_keywords),
        "categories": list(status.categories),
        "yearly": [public_year_stat(y) for y in status.yearly],
        "num_of_list": status.num_of_list,
    }


def assert_no_restricted_fields(payload: Dict[str, Any]) -> None:
    """렌더 직전 안전망: 금지 항목이 섞였으면 즉시 실패시킨다."""
    leaked: List[str] = _find_restricted(payload)
    if leaked:
        raise ValueError(
            "NTIS 대외용 노출 금지 항목이 포함되었습니다: "
            + ", ".join(sorted(set(leaked)))
        )


def _find_restricted(node: Any, found: List[str] | None = None) -> List[str]:
    found = [] if found is None else found
    if isinstance(node, dict):
        for key, value in node.items():
            if key in AGENCY_RESTRICTED_FIELDS:
                found.append(key)
            _find_restricted(value, found)
    elif isinstance(node, (list, tuple)):
        for value in node:
            _find_restricted(value, found)
    return found
