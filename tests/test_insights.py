"""NTIS 분석 모듈 오프라인 테스트.

실제 라이브 응답(2026-07-29 채집)을 샘플로 굳혀, 네트워크 없이 파싱을 검증한다.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import datetime

import pytest

from src.deepscope.insights import (
    AgencyMatches,
    AgencyRndStatus,
    NtisApiError,
    fetch_related,
    public_agency_status,
)
from src.deepscope.insights.agency_status import parse_agency_response
from src.deepscope.insights.exposure import assert_no_restricted_fields
from src.deepscope.insights.related_content import parse_related

# --- ③ 수행기관 R&D현황 --------------------------------------------------
# 주의: 실제 응답 태그는 매뉴얼 명세(rndKorKeyword)와 달리 rndKorKeword(y 누락)다.
AGENCY_XML = """<?xml version='1.0' encoding='utf-8'?>
<response>
  <header><resultCode>00</resultCode><resultMsg>요청작업이 성공하였습니다.</resultMsg></header>
  <body>
    <orgName>한국과학기술정보연구원</orgName>
    <orgPageInfo>https://www.ntis.go.kr/orginfo/profile/profileMain.do?orgCd=0014235</orgPageInfo>
    <rndKorKeword>인공지능</rndKorKeword>
    <rndKorKeword>빅데이터</rndKorKeword>
    <rndEngKeword>ARTIFICIAL INTELLIGENCE</rndEngKeword>
    <rndCategory>정보/통신 &gt; 소프트웨어</rndCategory>
    <rndStatusList>
      <year>2021</year><pjtCnt>29</pjtCnt><rndBudget>38688741000</rndBudget>
      <govBudget>38089692000</govBudget><paperCnt>2</paperCnt>
      <patentCnt>0</patentCnt><reportCnt>0</reportCnt>
    </rndStatusList>
    <rndStatusList>
      <year>2010</year><pjtCnt>46</pjtCnt><rndBudget>103086477000</rndBudget>
      <govBudget>102321997000</govBudget><paperCnt>313</paperCnt>
      <patentCnt>71</patentCnt><reportCnt>30</reportCnt>
    </rndStatusList>
    <numOfList>12</numOfList>
  </body>
</response>"""

AGENCY_MATCHES_XML = """<?xml version='1.0' encoding='utf-8'?>
<response>
  <header><resultCode>00</resultCode><resultMsg>성공</resultMsg></header>
  <body>
    <orgName>한국과학기술원</orgName>
    <orgName>한국과학기술연구원</orgName>
    <orgName>한국과학기술정보연구원</orgName>
    <numOfList>3</numOfList>
  </body>
</response>"""


def test_agency_status_parses_typo_tags_and_sorts_years() -> None:
    result = parse_agency_response(ET.fromstring(AGENCY_XML))
    assert isinstance(result, AgencyRndStatus)
    assert result.org_name == "한국과학기술정보연구원"
    # 실제 응답의 오타 태그(rndKorKeword)를 잡아야 한다
    assert result.kor_keywords == ["인공지능", "빅데이터"]
    assert result.eng_keywords == ["ARTIFICIAL INTELLIGENCE"]
    assert [y.year for y in result.yearly] == [2010, 2021]  # 연도 오름차순
    assert result.total_projects == 75
    assert result.latest_year == 2021


def test_agency_name_search_returns_matches() -> None:
    result = parse_agency_response(ET.fromstring(AGENCY_MATCHES_XML))
    assert isinstance(result, AgencyMatches)
    assert len(result.names) == 3
    assert result.num_of_list == 3


def test_single_name_match_is_still_matches_not_status() -> None:
    """이름 검색이 1건만 맞아도 AgencyMatches여야 한다(호출부 타입 안정성)."""
    xml = (
        "<response><header><resultCode>00</resultCode><resultMsg>성공</resultMsg></header>"
        "<body><orgName>한국보건산업진흥원</orgName><numOfList>1</numOfList></body></response>"
    )
    result = parse_agency_response(ET.fromstring(xml))
    assert isinstance(result, AgencyMatches)
    assert result.names == ["한국보건산업진흥원"]


@pytest.mark.parametrize("code,fragment", [("01", "입력되지"), ("03", "없습니다"), ("04", "없습니다")])
def test_agency_error_codes_raise(code: str, fragment: str) -> None:
    xml = (
        f"<response><header><resultCode>{code}</resultCode>"
        f"<resultMsg>{fragment} 테스트</resultMsg></header></response>"
    )
    with pytest.raises(NtisApiError) as exc:
        parse_agency_response(ET.fromstring(xml))
    assert exc.value.result_code == code


# --- 대외용 노출 제한 -----------------------------------------------------
def test_public_view_strips_budget_fields() -> None:
    """연구비는 NTIS 대외용 허용 항목이 아니므로 반드시 제거돼야 한다."""
    status = parse_agency_response(ET.fromstring(AGENCY_XML))
    assert status.yearly[0].rnd_budget is not None  # 내부적으로는 보유

    public = public_agency_status(status)
    assert_no_restricted_fields(public)  # 통과해야 함
    for year in public["yearly"]:
        assert "rnd_budget" not in year and "gov_budget" not in year
    assert "38688741000" not in str(public)


def test_restricted_field_guard_detects_leak() -> None:
    with pytest.raises(ValueError, match="노출 금지"):
        assert_no_restricted_fields({"yearly": [{"year": 2021, "gov_budget": 1}]})


# --- ⑧ 연관 컨텐츠 --------------------------------------------------------
RELATED_JSON = {
    "PJT_ID": "1425118980",
    "KOR_PJT_NM": "안내 서비스를 위한 클라우드 IoT 인공지능 로봇 시나리오 저작 환경 구현",
    "exist": True,
    "items": [
        {"PJT_ID": "1711193762", "similarity_score": 0.7222, "rank": 2,
         "creat_dt": "2023-03-21 11:39:35", "KOR_PJT_NM": "클라우드 로봇 지능 증강"},
        {"PJT_ID": "1711193709", "similarity_score": 0.7264, "rank": 1,
         "creat_dt": "2023-03-21 11:39:34", "KOR_PJT_NM": "동남권 제조 IT 기술 혁신"},
        {"PJT_ID": "", "similarity_score": 0.1, "rank": 3, "KOR_PJT_NM": "제목만 있고 ID 없음"},
    ],
    "count": 3,
}


def test_related_parses_and_sorts_by_rank() -> None:
    result = parse_related(RELATED_JSON, "project")
    assert result.project_id == "1425118980"
    assert result.exists is True
    assert result.count == 2  # ID 없는 항목은 버린다
    assert [i.rank for i in result.items] == [1, 2]
    assert result.items[0].title == "동남권 제조 IT 기술 혁신"
    assert result.items[0].created_at == datetime(2023, 3, 21, 11, 39, 34)


@pytest.mark.parametrize("collection,title_field,title", [
    ("paper", "PAPER_NM", "AI 음성 챗봇 시스템"),
    ("patent", "IPR_INVENTION_NM", "나노 멤브레인 제조 방법"),
    ("researchreport", "KOR_RPT_TITLE_NM", "클라우드 로보틱스 최종보고서"),
])
def test_related_uses_per_collection_title_field(collection, title_field, title) -> None:
    """collection마다 제목 필드명이 다르다(실측 확인)."""
    payload = {"PJT_ID": "1", "KOR_PJT_NM": "x", "exist": True,
               "items": [{"RST_ID": "R1", "rank": 1, "similarity_score": 0.9, title_field: title}]}
    result = parse_related(payload, collection)
    assert result.items[0].title == title
    assert result.items[0].collection == collection


def test_related_rejects_unknown_collection() -> None:
    with pytest.raises(NtisApiError, match="지원하지 않는 collection"):
        parse_related({"items": []}, "nope")


def test_fetch_related_validates_inputs() -> None:
    with pytest.raises(NtisApiError, match="과제고유번호"):
        fetch_related(None, "", collection="project")
    with pytest.raises(NtisApiError, match="top_n"):
        fetch_related(None, "1425118980", collection="project", top_n=0)
    with pytest.raises(NtisApiError, match="top_n"):
        fetch_related(None, "1425118980", collection="project", top_n=101)


def test_empty_result_is_not_an_error() -> None:
    result = parse_related({"PJT_ID": "9", "KOR_PJT_NM": "x", "exist": False, "items": []}, "project")
    assert result.exists is False and result.count == 0


# --- ① 과제검색 & 공고 연결 ------------------------------------------------
from src.deepscope.insights.project_search import (  # noqa: E402
    notice_search_terms,
    parse_project_search,
)

PROJECT_SEARCH_XML = """<?xml version="1.0" encoding="UTF-8"?>
<RESULT>
  <TOTALHITS>439</TOTALHITS>
  <RESULTSET>
    <HIT NO="1">
      <ProjectNumber>1711041912</ProjectNumber>
      <ProjectTitle>
        <Korean>스마트 센서용 <span class="search_word">나노</span> 멤브레인 공정 개발</Korean>
      </ProjectTitle>
      <ProjectYear>2026</ProjectYear>
      <Ministry><Name>과학기술정보통신부</Name></Ministry>
      <ManageAgency><Name>한국연구재단</Name></ManageAgency>
      <ResearchAgency><Name>한국나노기술원</Name></ResearchAgency>
      <BudgetProject><Name>나노·소재기술개발</Name></BudgetProject>
      <CorporateRegistrationNumber>135-82-10611</CorporateRegistrationNumber>
    </HIT>
    <HIT NO="2">
      <ProjectNumber></ProjectNumber>
      <ProjectTitle><Korean>ID 없는 과제</Korean></ProjectTitle>
    </HIT>
  </RESULTSET>
</RESULT>"""


def test_project_search_strips_highlight_tags() -> None:
    result = parse_project_search(ET.fromstring(PROJECT_SEARCH_XML), query="나노")
    assert result.total_hits == 439
    assert len(result.hits) == 1  # ProjectNumber 없는 항목 제외
    hit = result.hits[0]
    assert hit.title == "스마트 센서용 나노 멤브레인 공정 개발"  # <span> 제거
    assert hit.year == 2026
    assert hit.research_agency == "한국나노기술원"
    assert hit.corporate_registration_number == "135-82-10611"
    assert result.top_project_id == "1711041912"


def test_project_detail_url_follows_manual_rule() -> None:
    hit = parse_project_search(ET.fromstring(PROJECT_SEARCH_XML)).hits[0]
    assert hit.detail_url == "https://www.ntis.go.kr/project/pjtInfo.do?pjtId=1711041912"


@pytest.mark.parametrize("title,expected", [
    ("[정책지정] 2026년 CT기반조성사업 신규과제 접수", ["CT기반조성사업"]),
    ("2026년 NCP활동지원사업 신규과제 2차 공모", ["NCP활동지원사업"]),
    ("(공고-국-제29호) 2026년 국토교통연구기획 사업 제2차 시행 공고", ["국토교통연구기획", "사업"]),
])
def test_notice_search_terms_strips_boilerplate(title: str, expected: list) -> None:
    assert notice_search_terms(title) == expected


def test_notice_search_terms_handles_empty() -> None:
    assert notice_search_terms("") == []
    assert notice_search_terms("2026년 신규과제 공고") == []  # 정형 문구만 있으면 빈 결과


def test_notice_search_terms_caps_length() -> None:
    terms = notice_search_terms("가가 나나 다다 라라 마마 바바 사사 아아", max_terms=3)
    assert len(terms) == 3
