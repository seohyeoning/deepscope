"""NTIS OpenAPI ③ — 국가R&D 수행기관 R&D현황조회 (`orgRndInfo`).

용도: 경쟁기관 추적. 사업자등록번호 또는 기관명으로 그 기관이 수행한
국가R&D 과제·논문·특허·보고서 건수를 연도별로 받는다.

⚠️ 연구비(`rnd_budget`/`gov_budget`)는 응답에 오지만 **대외용 노출 허용 항목이
아니다**(매뉴얼 3p). 화면에 뿌릴 때는 `exposure.public_agency_status()`를 쓴다.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import List, Optional, Union

from .ntis_client import NtisApiError, NtisClient

PATH = "orgRndInfo"

#: resultCode → 사람이 읽을 메시지 (매뉴얼 7p)
RESULT_CODES = {
    "00": "요청작업이 성공하였습니다",
    "01": "사업자등록번호 또는 기관명이 입력되지 않았습니다",
    "02": "사업자등록번호 형식이 맞지 않습니다(숫자 10자리 또는 xxx-xx-xxxxx)",
    "03": "요청하신 기관정보가 NTIS에 없습니다",
    "04": "요청하신 사업자등록번호가 수행한 R&D과제정보가 없습니다",
}


@dataclass(frozen=True)
class AgencyYearStat:
    """기관의 특정 연도 R&D 실적."""

    year: int
    project_count: int = 0
    paper_count: int = 0
    patent_count: int = 0
    report_count: int = 0
    # 아래 둘은 내부 분석 전용 — 대외 화면 노출 금지
    rnd_budget: Optional[int] = None
    gov_budget: Optional[int] = None


@dataclass(frozen=True)
class AgencyRndStatus:
    """사업자등록번호 조회 결과 — 특정 기관 1곳의 R&D 현황."""

    org_name: str
    org_page_url: Optional[str] = None
    kor_keywords: List[str] = field(default_factory=list)
    eng_keywords: List[str] = field(default_factory=list)
    categories: List[str] = field(default_factory=list)
    yearly: List[AgencyYearStat] = field(default_factory=list)
    num_of_list: int = 0

    @property
    def total_projects(self) -> int:
        return sum(y.project_count for y in self.yearly)

    @property
    def latest_year(self) -> Optional[int]:
        return max((y.year for y in self.yearly), default=None)


@dataclass(frozen=True)
class AgencyMatches:
    """기관명 검색 결과 — 이름이 매칭된 기관 목록."""

    names: List[str] = field(default_factory=list)
    num_of_list: int = 0


def _text(node: Optional[ET.Element]) -> Optional[str]:
    if node is None or node.text is None:
        return None
    value = node.text.strip()
    return value or None


def _int(node: Optional[ET.Element], default: Optional[int] = None) -> Optional[int]:
    raw = _text(node)
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _collect(body: ET.Element, *tags: str) -> List[str]:
    """태그 이름이 매뉴얼과 실제 응답에서 다를 수 있어 여러 후보를 모은다.

    매뉴얼 명세는 `rndKorKeyword`인데 실제 응답은 `rndKorKeword`(y 누락)로 온다.
    NTIS가 오타를 고치면 양쪽 다 잡히도록 두 이름을 모두 훑는다.
    """
    out: List[str] = []
    for tag in tags:
        for node in body.findall(tag):
            value = _text(node)
            if value and value not in out:
                out.append(value)
    return out


def parse_agency_response(root: ET.Element) -> Union[AgencyRndStatus, AgencyMatches]:
    """orgRndInfo 응답 XML을 파싱한다(네트워크 없음 — 오프라인 테스트 가능).

    사업자등록번호로 조회하면 기관 1곳의 상세(`AgencyRndStatus`),
    기관명으로 조회하면 매칭 목록(`AgencyMatches`)이 온다.
    """
    code = _text(root.find("header/resultCode"))
    if code != "00":
        message = _text(root.find("header/resultMsg")) or RESULT_CODES.get(code or "", "알 수 없는 오류")
        raise NtisApiError(f"NTIS orgRndInfo 오류({code}): {message}", result_code=code)

    body = root.find("body")
    if body is None:
        raise NtisApiError("NTIS orgRndInfo 응답에 body가 없습니다.", result_code=code)

    names = _collect(body, "orgName")
    num_of_list = _int(body.find("numOfList"), 0) or 0

    # 기관명 검색 결과에는 rndStatusList가 없다. 사업자등록번호 조회는 실적이
    # 없으면 resultCode 04로 실패하므로, 성공 응답에 rndStatusList가 없다는 것은
    # 곧 이름 검색이라는 뜻이다(매칭이 1건뿐이어도 마찬가지).
    status_nodes = body.findall("rndStatusList")
    if not status_nodes:
        return AgencyMatches(names=names, num_of_list=num_of_list)

    yearly: List[AgencyYearStat] = []
    for node in status_nodes:
        year = _int(node.find("year"))
        if year is None:
            continue
        yearly.append(
            AgencyYearStat(
                year=year,
                project_count=_int(node.find("pjtCnt"), 0) or 0,
                paper_count=_int(node.find("paperCnt"), 0) or 0,
                patent_count=_int(node.find("patentCnt"), 0) or 0,
                # 매뉴얼은 reportcnt, 실제 응답은 reportCnt — 둘 다 받는다.
                report_count=_int(node.find("reportCnt"), None)
                or _int(node.find("reportcnt"), 0)
                or 0,
                rnd_budget=_int(node.find("rndBudget")),
                gov_budget=_int(node.find("govBudget")),
            )
        )
    yearly.sort(key=lambda y: y.year)

    return AgencyRndStatus(
        org_name=names[0] if names else "",
        org_page_url=_text(body.find("orgPageInfo")),
        kor_keywords=_collect(body, "rndKorKeyword", "rndKorKeword"),
        eng_keywords=_collect(body, "rndEngKeyword", "rndEngKeword"),
        categories=_collect(body, "rndCategory"),
        yearly=yearly,
        num_of_list=num_of_list,
    )


def fetch_agency_status(
    client: NtisClient,
    *,
    business_no: Optional[str] = None,
    org_name: Optional[str] = None,
) -> Union[AgencyRndStatus, AgencyMatches]:
    """기관 R&D 현황을 조회한다. 사업자등록번호 또는 기관명 중 하나는 필수."""
    if not business_no and not org_name:
        raise NtisApiError("사업자등록번호(business_no) 또는 기관명(org_name)이 필요합니다.",
                           result_code="01")
    root = client.get_xml(PATH, {"reqOrgBno": business_no, "reqOrgNm": org_name})
    return parse_agency_response(root)
