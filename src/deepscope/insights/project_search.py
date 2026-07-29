"""NTIS OpenAPI ① — 국가R&D 과제검색 (`public_project`).

연관 컨텐츠(⑧)가 **과제고유번호**를 입력으로 받기 때문에, 공고에서 곧바로 부를 수
없다. 이 모듈이 그 사이를 잇는다: 공고 제목 → 검색어 → 과제 → `pjtId`.

응답 XML은 필드가 매우 많지만 여기서는 연결에 필요한 최소 필드만 뽑는다.
전체 필드가 필요하면 NTIS 과제 상세페이지 링크(`detail_url`)로 유도한다.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import List, Optional

from .ntis_client import NtisApiError, NtisClient

PATH = "public_project"

#: 과제 상세페이지(로그인 필요) — 과제검색 매뉴얼 3p의 링크 생성 규칙
DETAIL_URL = "https://www.ntis.go.kr/project/pjtInfo.do?pjtId={pjt_id}"

# 공고 제목의 정형 문구는 검색 변별력이 없어 제거한다.
# (제거 후 남는 기술 용어가 실제 과제와 매칭되는 부분)
_BRACKETS = re.compile(r"[\[(（【][^\])）】]*[\])）】]")
_YEAR = re.compile(r"\d{4}\s*년도?")
_ORDINAL = re.compile(r"제?\s*\d+\s*차")
_NOISE = re.compile(
    r"(신규과제|계속과제|신규|재공고|변경공고|수정공고|공고문|공고|공모|모집|접수|안내|"
    r"시행계획|시행|지원계획|추진계획|계획|사업\s*설명회|설명회|선정|과제)"
)
_NON_WORD = re.compile(r"[^0-9A-Za-z가-힣\s]")
_WS = re.compile(r"\s+")
# 남겨도 노이즈인 짧은 조사/단위성 토큰
_STOPWORDS = frozenset({"및", "등", "위한", "관련", "대한", "년", "차", "호", "제", "R", "D"})


def notice_search_terms(title: str, *, max_terms: int = 6) -> List[str]:
    """공고 제목에서 과제검색용 핵심어를 뽑는다.

    "[정책지정] 2026년 CT기반조성사업 신규과제 접수" → ["CT기반조성사업"]
    """
    if not title:
        return []
    text = _BRACKETS.sub(" ", title)
    text = _YEAR.sub(" ", text)
    text = _ORDINAL.sub(" ", text)
    text = _NOISE.sub(" ", text)
    text = _NON_WORD.sub(" ", text)
    terms: List[str] = []
    for token in _WS.sub(" ", text).strip().split():
        if len(token) < 2 or token in _STOPWORDS:
            continue
        if token not in terms:
            terms.append(token)
    return terms[:max_terms]


@dataclass(frozen=True)
class ProjectHit:
    project_id: str
    title: str
    year: Optional[int] = None
    ministry: Optional[str] = None
    manage_agency: Optional[str] = None
    research_agency: Optional[str] = None
    business_name: Optional[str] = None
    #: 수행기관 사업자등록번호. **대외 노출 금지 항목**(과제검색 매뉴얼 3p 허용목록 밖).
    #: 기관 R&D현황(③)이 통계를 주려면 이 번호가 필요하므로 내부 연결용으로만 보관한다.
    corporate_registration_number: Optional[str] = None

    @property
    def detail_url(self) -> str:
        return DETAIL_URL.format(pjt_id=self.project_id)


@dataclass(frozen=True)
class ProjectSearchResult:
    total_hits: int = 0
    query: str = ""
    hits: List[ProjectHit] = field(default_factory=list)

    @property
    def top_project_id(self) -> Optional[str]:
        return self.hits[0].project_id if self.hits else None


_HIGHLIGHT = re.compile(r"</?span[^>]*>")


def _clean(node: Optional[ET.Element]) -> Optional[str]:
    """검색어 하이라이트를 제거하고 노드의 전체 텍스트를 얻는다.

    NTIS는 매칭 부분을 ``<span class=search_word>``로 감싸는데, 이스케이프되어
    문자열로 올 때도 있고 실제 자식 요소로 파싱될 때도 있다. 후자에서 ``node.text``만
    읽으면 하이라이트 이후 텍스트가 통째로 잘리므로 ``itertext()``로 모두 모은다.
    """
    if node is None:
        return None
    value = _HIGHLIGHT.sub("", "".join(node.itertext()))
    return _WS.sub(" ", value).strip() or None


def parse_project_search(root: ET.Element, *, query: str = "") -> ProjectSearchResult:
    """과제검색 응답 XML을 파싱한다(네트워크 없음)."""
    try:
        total = int((root.findtext("TOTALHITS") or "0").strip())
    except ValueError:
        total = 0

    hits: List[ProjectHit] = []
    for node in root.findall(".//HIT"):
        project_id = (node.findtext("ProjectNumber") or "").strip()
        title = _clean(node.find("ProjectTitle/Korean"))
        if not project_id or not title:
            continue
        year_raw = (node.findtext("ProjectYear") or "").strip()
        hits.append(
            ProjectHit(
                project_id=project_id,
                title=title,
                year=int(year_raw) if year_raw.isdigit() else None,
                ministry=_clean(node.find("Ministry/Name")),
                manage_agency=_clean(node.find("ManageAgency/Name")),
                research_agency=_clean(node.find("ResearchAgency/Name")),
                business_name=_clean(node.find("BudgetProject/Name")),
                corporate_registration_number=_clean(node.find("CorporateRegistrationNumber")),
            )
        )
    return ProjectSearchResult(total_hits=total, query=query, hits=hits)


def search_projects(
    client: NtisClient,
    query: str,
    *,
    display_count: int = 10,
    start_position: int = 1,
    # 유사 과제를 찾는 것이 목적이므로 최신순(DATE/DESC)이 아니라 **검색 랭킹**이 맞다.
    # 날짜순으로 뽑으면 검색어와 거의 무관한 최신 과제가 1위로 올라온다(실측 확인).
    sort: str = "RANK/DESC",
) -> ProjectSearchResult:
    """검색어로 과제를 조회한다. 필수 파라미터 5종을 모두 채운다."""
    if not query.strip():
        raise NtisApiError("검색어(query)가 비어 있습니다.")
    root = client.get_xml(
        PATH,
        {
            "collection": "project",
            "SRWR": query,
            "startPosition": start_position,
            "displayCnt": display_count,
            "searchRnkn": sort,
        },
    )
    return parse_project_search(root, query=query)


def find_projects_for_notice(
    client: NtisClient,
    title: str,
    *,
    display_count: int = 10,
) -> ProjectSearchResult:
    """공고 제목으로 유사 과제를 찾는다.

    핵심어 전체 AND 검색으로 시작하고, 0건이면 OR(``|``)로 완화한다.
    NTIS 검색은 띄어쓰기가 AND, ``|``가 OR이다(매뉴얼 6p).
    """
    terms = notice_search_terms(title)
    if not terms:
        return ProjectSearchResult()

    result = search_projects(client, " ".join(terms), display_count=display_count)
    if result.total_hits == 0 and len(terms) > 1:
        result = search_projects(client, "|".join(terms), display_count=display_count)
    return result
