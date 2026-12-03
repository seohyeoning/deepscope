"""필터 토글 · 헤더 홈링크 · 유사과제 더보기 위치 · 상세정보 · 안내/릴리즈 페이지."""
from __future__ import annotations

import re
from datetime import timedelta
from html import escape
from pathlib import Path

from fastapi.testclient import TestClient

from src.deepscope.app import create_app
from src.deepscope.core.storage import SqliteRepository
from src.deepscope.models import ProjectNotice, utc_now
from src.deepscope.notice_detail import notice_details
from src.deepscope.release_notes import CURRENT_VERSION, PUBLIC_RELEASES, RELEASES
from src.deepscope.service import NoticeBoardService
from src.deepscope.sources_catalog import COLLECTED, MISSING


def _svc(tmp_path: Path, notices: list[ProjectNotice] | None = None) -> NoticeBoardService:
    svc = NoticeBoardService(SqliteRepository(tmp_path / "ui2.db"))
    for n in notices or [
        ProjectNotice(
            id="a1", title="AI 기반 의료영상 진단 기술개발", source="IRIS",
            source_url="https://example.com/a1", category="R&D", notice_type="R&D",
            published_at=utc_now(), tags=["AI"], deadline=utc_now() + timedelta(days=5),
        ),
    ]:
        svc.ingest(n)
    return svc


# --- 개선1: 필터 토글 -------------------------------------------------------
def test_quick_chip_toggles_off_when_already_active(tmp_path: Path) -> None:
    """켜져 있는 원클릭 칩을 다시 누르면 그 필터가 빠진 링크여야 한다."""
    client = TestClient(create_app(_svc(tmp_path)))
    body = client.get("/?category=R%26D").text
    # 활성 칩(class="on")의 href에는 category가 남아 있으면 안 된다.
    active = re.findall(r'<a class="on" href="([^"]+)"', body)
    assert active, "활성화된 원클릭 칩이 있어야 한다"
    assert all("category=" not in href for href in active), active
    assert "다시 누르면 해제" in body


def test_quick_chip_turns_on_when_inactive(tmp_path: Path) -> None:
    """꺼져 있는 칩은 그 필터를 켜는 링크여야 한다(기존 동작 유지)."""
    body = TestClient(create_app(_svc(tmp_path))).get("/").text
    assert "category=R%26D" in body
    assert '<a class="on"' not in body   # 아무 필터도 안 걸린 상태


def test_toggle_off_keeps_other_filters(tmp_path: Path) -> None:
    """한 필터를 해제해도 나머지 필터는 유지돼야 한다(초기화와 다른 점)."""
    client = TestClient(create_app(_svc(tmp_path)))
    body = client.get("/?category=R%26D&due=7").text
    active = re.findall(r'<a class="on" href="([^"]+)"', body)
    # category 칩을 끄는 링크에도 due=7은 남아 있어야 한다.
    cat_off = [h for h in active if "category=" not in h]
    assert cat_off and any("due=7" in h for h in cat_off), active


# --- 개선2: 헤더 -----------------------------------------------------------
def test_header_title_links_home(tmp_path: Path) -> None:
    body = TestClient(create_app(_svc(tmp_path))).get("/").text
    assert '<a class="home" href="/"' in body
    assert "공고 허브" in body


def test_header_title_is_larger() -> None:
    """제목 글꼴을 키운 것이 스타일에 반영돼야 한다."""
    from src.deepscope.web import _STYLE
    match = re.search(r"h1 \{[^}]*font-size:(\d+(?:\.\d+)?)px", _STYLE)
    assert match, "h1 font-size 규칙을 찾지 못했다"
    assert float(match.group(1)) >= 22, f"제목이 아직 작다: {match.group(1)}px"


def test_header_links_guide_on_every_page(tmp_path: Path) -> None:
    """제목 옆 안내 링크는 목록·대시보드·릴리즈 모두에 있어야 한다."""
    client = TestClient(create_app(_svc(tmp_path)))
    for path in ("/", "/status", "/guide", "/releases"):
        assert 'class="guide" href="/guide"' in client.get(path).text, path


# --- 개선3: 유사과제 더보기 위치/이름 ----------------------------------------
def test_insight_button_renamed_and_next_to_title(tmp_path: Path) -> None:
    body = TestClient(create_app(_svc(tmp_path))).get("/").text
    assert "유사과제 더보기" in body
    # 제목 링크(</a>) 직후에 버튼이 오고, 그 뒤에 헤더 div가 닫혀야 한다
    # = 버튼이 meta 줄이 아니라 제목 줄(.hd) 안에 있다.
    assert re.search(r'class="title".*?</a><a class="insight".*?</a></div>', body, re.S)
    # meta 줄에는 더 이상 없어야 한다
    assert not re.search(r'<div class="meta">(?:(?!</div>).)*class="insight"', body, re.S)


# --- 개선4: 유사과제 설명문 --------------------------------------------------
def test_insights_page_explains_method_and_caveat(tmp_path: Path) -> None:
    """NTIS 키가 없어도 설명 자체는 렌더 함수 단위로 검증한다."""
    from types import SimpleNamespace

    from src.deepscope.web import render_insights

    notice = ProjectNotice(
        id="x", title="테스트 공고", source="IRIS", source_url="https://example.com/x",
        category="R&D", notice_type="R&D", published_at=utc_now(),
    )
    insights = SimpleNamespace(
        search_terms=["의료"], matched=None, other_candidates=[], related={},
        agency=None, has_any=False, errors=[], is_low_confidence=False, caveat="",
        total_hits=0,
    )
    html_out = render_insights(notice, insights)
    assert "이 결과는 어떻게 만들어졌나요?" in html_out
    assert "참고용으로만 활용하세요" in html_out
    assert "자동 매칭" in html_out
    # 설명이 결과 패널보다 앞에 나와야 의미가 있다.
    # (제목은 <title>에도 들어가므로 제목 위치와 비교하면 안 된다.)
    assert html_out.index("어떻게 만들어졌나요") < html_out.index('<div class="panel">')


# --- 개선5: 안내 페이지 -----------------------------------------------------
def test_guide_lists_every_catalog_source(tmp_path: Path) -> None:
    body = TestClient(create_app(_svc(tmp_path))).get("/guide").text
    # 기관명에 &가 들어가므로(«NTIS 국가R&D통합공고») 화면 값은 이스케이프된 형태다.
    for source in COLLECTED:
        assert escape(source.name) in body, source.name
    for source in MISSING:
        assert escape(source.name) in body and source.site in body, source.name
        assert escape(source.reason[:20]) in body, source.name


def test_guide_states_coverage_is_incomplete(tmp_path: Path) -> None:
    """'없으면 없는 것'이라는 오해를 막는 문장이 반드시 있어야 한다."""
    body = TestClient(create_app(_svc(tmp_path))).get("/guide").text
    assert "모든 공고를 담지" in body
    assert "공고가 없는 것은 아닙니다" in body


def test_footer_source_list_stays_in_sync_with_catalog(tmp_path: Path) -> None:
    """푸터 출처 목록이 카탈로그와 어긋나면 안 된다.

    예전에 이 목록을 따로 적어 두어, 나라장터가 실제로는 수집되고 있는데도 푸터에는
    «활용신청 대기»로 남아 사용자에게 잘못 알려주고 있었다.
    """
    from src.deepscope.web import SOURCE_GUIDE

    assert [row[0] for row in SOURCE_GUIDE] == [s.name for s in COLLECTED]
    body = TestClient(create_app(_svc(tmp_path))).get("/").text
    assert "활용신청 대기" not in body
    for source in COLLECTED:
        assert escape(source.method) in body, source.name


def test_user_readme_covers_the_same_sources() -> None:
    """배포용 문서와 화면이 어긋나지 않도록 소스 목록을 상호 검증한다."""
    doc = Path("README_USER.md").read_text(encoding="utf-8")
    for source in COLLECTED:
        assert source.name in doc, source.name
    for source in MISSING:
        assert source.name in doc and source.site in doc, source.name


# --- 개선6: 상세정보 --------------------------------------------------------
def test_iris_detail_extracts_period_and_docs() -> None:
    notice = ProjectNotice(
        id="i", title="한-체코 공동연구", source="IRIS",
        source_url="https://example.com/i", category="R&D", notice_type="R&D",
        published_at=utc_now(),
        raw_json={
            "rcveStrDtMain": "2026.06.17", "rcveEndDtMain": "2026.07.30",
            "pbofrFildNmCnt": "3", "rcvePldocTpSeNm": "신청용 연구개발계획서",
            "ancmNo": "과학기술정보통신부 공고 제2026-0692호",
        },
    )
    pairs = dict(notice_details(notice))
    assert pairs["접수"] == "06.17 ~ 07.30"
    assert pairs["세부과제"] == "3건"
    assert pairs["제출서류"] == "신청용 연구개발계획서"


def test_bizinfo_detail_extracts_target_and_realm() -> None:
    notice = ProjectNotice(
        id="b", title="대학-기업 공동 기술개발", source="기업마당",
        source_url="https://example.com/b", category="non-R&D", notice_type="non-R&D",
        published_at=utc_now(),
        raw_json={
            "reqstBeginEndDe": "2026-07-22 ~ 2026-08-18", "trgetNm": "중소기업",
            "pldirSportRealmLclasCodeNm": "기술",
            "pldirSportRealmMlsfcCodeNm": "공동기술개발",
        },
    )
    pairs = dict(notice_details(notice))
    assert pairs["신청"] == "2026-07-22 ~ 2026-08-18"
    assert pairs["지원대상"] == "중소기업"
    assert pairs["지원분야"] == "기술 > 공동기술개발"


def test_narajangteo_detail_formats_money_and_ignores_none_string() -> None:
    """g2b는 빈 값을 JSON null이 아니라 **문자열 "None"** 으로 준다(실측)."""
    notice = ProjectNotice(
        id="g", title="유지보수용 자재 연간단가계약", source="나라장터",
        source_url="https://example.com/g", category="non-R&D", notice_type="non-R&D",
        published_at=utc_now(), agency="전남대학교병원",
        raw_json={
            "presmptPrce": "35302491", "bdgtAmt": "None", "srvceDivNm": "None",
            "bidClseDt": "", "opengDt": "2026-08-05 11:00:00",
            "cntrctCnclsMthdNm": "제한경쟁", "bidMethdNm": "직찰",
            "ntceInsttOfclNm": "임가현", "ntceInsttOfclTelNo": "062-220-5077",
        },
    )
    pairs = notice_details(notice)
    text = " ".join(f"{k}{v}" for k, v in pairs)
    assert "None" not in text, pairs
    values = dict(pairs)
    assert values["추정가격"] == "3,530만원"
    assert values["개찰"] == "08.05 11:00"
    assert "입찰마감" not in values          # 빈 문자열은 표시하지 않는다
    assert values["담당"] == "임가현 062-220-5077"


def test_detail_handles_missing_or_unknown_source() -> None:
    """raw_json이 없거나 추출기가 없는 소스는 조용히 빈 결과여야 한다."""
    base = dict(
        id="k", title="공고", source="한국보건산업진흥원",
        source_url="https://example.com/k", category="R&D", notice_type="R&D",
        published_at=utc_now(),
    )
    assert notice_details(ProjectNotice(**base)) == []
    assert notice_details(ProjectNotice(**base, raw_json={"title": "x"})) == []
    assert notice_details(ProjectNotice(**{**base, "source": "IRIS"}, raw_json={})) == []


def test_detail_line_renders_on_board_and_escapes(tmp_path: Path) -> None:
    """상세정보가 목록에 실제로 찍히고, 원본 값은 이스케이프돼야 한다."""
    notice = ProjectNotice(
        id="b2", title="지원사업 공고", source="기업마당",
        source_url="https://example.com/b2", category="non-R&D", notice_type="non-R&D",
        published_at=utc_now(), deadline=utc_now() + timedelta(days=3),
        raw_json={"trgetNm": "<script>alert(1)</script>", "reqstBeginEndDe": "2026-07-01 ~ 2026-08-01"},
    )
    body = TestClient(create_app(_svc(tmp_path, [notice]))).get("/").text
    assert 'class="dtl"' in body
    assert "2026-07-01 ~ 2026-08-01" in body
    assert "<script>alert(1)</script>" not in body
    assert "&lt;script&gt;" in body


def test_detail_limits_pair_count() -> None:
    """줄이 길어지지 않도록 항목 수를 제한한다."""
    notice = ProjectNotice(
        id="i2", title="공고", source="IRIS", source_url="https://example.com/i2",
        category="R&D", notice_type="R&D", published_at=utc_now(),
        raw_json={
            "rcveStrDtMain": "2026.01.01", "rcveEndDtMain": "2026.02.02",
            "pbofrFildNmCnt": "5", "rcvePldocTpSeNm": "계획서", "ancmNo": "공고 제1호",
        },
    )
    assert len(notice_details(notice)) <= 4
    assert len(notice_details(notice, limit=2)) == 2


# --- 기관(전문기관) 필터 ----------------------------------------------------
def _agency_svc(tmp_path: Path) -> NoticeBoardService:
    """실제 데이터 구조를 모사: IRIS는 전문기관, 나라장터는 발주(수요)기관."""
    svc = NoticeBoardService(SqliteRepository(tmp_path / "agc.db"))
    rows = [
        ("한국연구재단", "과학기술정보통신부", "IRIS"),
        ("중소기업기술정보진흥원", "중소벤처기업부", "IRIS"),
        ("과학치안진흥센터", "경찰청", "IRIS"),
        ("한국보건산업진흥원", None, "한국보건산업진흥원"),
        ("청양군산림조합", None, "나라장터"),
        ("서울주택도시개발공사", None, "나라장터"),
    ]
    for i, (agency, ministry, source) in enumerate(rows):
        svc.ingest(ProjectNotice(
            id=f"g{i}", title=f"{agency} 공고 {i}", source=source,
            source_url=f"https://example.com/g{i}", category="R&D", notice_type="R&D",
            published_at=utc_now(), agency=agency, ministry=ministry,
            deadline=utc_now() + timedelta(days=i + 1),
        ))
    return svc


def test_agency_facet_includes_managing_agencies(tmp_path: Path) -> None:
    """사용자가 지목한 전문기관들이 기관 필터 목록에 있어야 한다."""
    agencies = _agency_svc(tmp_path).facets()["agencies"]
    for name in ("한국연구재단", "중소기업기술정보진흥원", "과학치안진흥센터",
                 "한국보건산업진흥원"):
        assert name in agencies, (name, agencies)


def test_agency_facet_excludes_narajangteo_demand_side(tmp_path: Path) -> None:
    """나라장터 발주기관은 935종에 달해 드롭다운에서 뺀다(검색으로는 찾을 수 있다)."""
    agencies = _agency_svc(tmp_path).facets()["agencies"]
    assert "청양군산림조합" not in agencies
    assert "서울주택도시개발공사" not in agencies


def test_agency_filter_narrows_results(tmp_path: Path) -> None:
    svc = _agency_svc(tmp_path)
    got = svc.list_notices(agency="한국연구재단")
    assert [n.agency for n in got] == ["한국연구재단"]
    # 대소문자·공백 차이는 흡수한다
    assert len(svc.list_notices(agency="  한국연구재단  ")) == 1


def test_agency_filter_still_accepts_excluded_names(tmp_path: Path) -> None:
    """드롭다운에서 뺐을 뿐, URL로 넘긴 발주기관도 조회는 돼야 한다."""
    svc = _agency_svc(tmp_path)
    assert len(svc.list_notices(agency="청양군산림조합")) == 1


def test_board_renders_agency_dropdown(tmp_path: Path) -> None:
    client = TestClient(create_app(_agency_svc(tmp_path)))
    body = client.get("/").text
    assert 'name="agency"' in body
    assert "전체 기관" in body
    for name in ("한국연구재단", "과학치안진흥센터"):
        assert f'<option value="{name}"' in body, name


def test_board_agency_filter_end_to_end(tmp_path: Path) -> None:
    client = TestClient(create_app(_agency_svc(tmp_path)))
    body = client.get("/?agency=한국연구재단").text
    assert body.count('class="title"') == 1
    assert "한국연구재단 공고 0" in body
    # 초기화 배지에 필터 1개가 잡혀야 한다
    assert "초기화 <b>1</b>" in body


def test_agency_filter_survives_csv_and_api(tmp_path: Path) -> None:
    client = TestClient(create_app(_agency_svc(tmp_path)))
    csv_body = client.get("/export.csv?agency=한국연구재단").text
    assert csv_body.count("한국연구재단") >= 1
    assert "청양군산림조합" not in csv_body
    assert client.get("/api/notices?agency=과학치안진흥센터").json()["count"] == 1


def test_ministry_dropdown_keeps_only_real_ministries(tmp_path: Path) -> None:
    """전문기관을 부처 목록에 섞지 않는다(두 층위가 뒤섞이면 뭘 고르는지 알 수 없다)."""
    facets = _agency_svc(tmp_path).facets()
    assert "한국연구재단" not in facets["ministries"]
    assert set(facets["ministries"]) == {"과학기술정보통신부", "중소벤처기업부", "경찰청"}


# --- 릴리즈 노트 -----------------------------------------------------------
def test_releases_page_lists_only_public_versions(tmp_path: Path) -> None:
    body = TestClient(create_app(_svc(tmp_path))).get("/releases").text
    for rel in PUBLIC_RELEASES:
        assert f"v{rel.version}" in body, rel.version
        assert rel.date in body, rel.version
    assert "v1.0.0" in body
    assert "v0.5.0" not in body
    assert "v0.1.0" not in body
    assert "최신 노트" in body
    assert f"현재 운영 중인 버전은 <b>v{CURRENT_VERSION}</b>" in body
    # 작은 패치는 노트 없이 배포될 수 있다 — 노트가 있을 때만 카드로 보인다.
    has_note = CURRENT_VERSION in {r.version for r in PUBLIC_RELEASES}
    assert (f'<span class="v">v{CURRENT_VERSION}</span>' in body) == has_note


def test_footer_shows_current_version_linking_releases(tmp_path: Path) -> None:
    """버전 배지는 관례대로 화면 맨 아래(푸터)에 둔다."""
    body = TestClient(create_app(_svc(tmp_path))).get("/").text
    assert f'href="/releases" title="버전별 변경 내역 보기">v{CURRENT_VERSION}' in body
    assert body.index('class="ver"') > body.index("<footer>")


def test_changelog_matches_release_notes() -> None:
    """CHANGELOG.md와 코드의 버전 목록이 어긋나지 않아야 한다."""
    doc = Path("CHANGELOG.md").read_text(encoding="utf-8")
    in_doc = re.findall(r"^## \[([0-9]+\.[0-9]+\.[0-9]+)\]", doc, re.M)
    assert in_doc == [r.version for r in RELEASES], (in_doc, [r.version for r in RELEASES])


def test_release_notes_carry_no_markdown_markup() -> None:
    """화면은 텍스트를 이스케이프하므로 마크다운 표기가 그대로 노출된다(실제로 겪음).

    강조가 필요하면 `CHANGELOG.md`에만 쓰고, 여기서는 평문으로 적는다.
    """
    for rel in RELEASES:
        for label, items in rel.sections:
            for item in items:
                assert "**" not in item, f"v{rel.version} {label}: {item}"
                assert "`" not in item, f"v{rel.version} {label}: {item}"


def test_releases_are_ordered_newest_first() -> None:
    versions = [tuple(int(p) for p in r.version.split(".")) for r in RELEASES]
    assert versions == sorted(versions, reverse=True), versions
    current = tuple(int(part) for part in CURRENT_VERSION.split("."))
    assert versions[0] <= current
