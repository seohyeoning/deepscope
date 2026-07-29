"""/insights 라우트와 렌더러 — 네트워크 없이 검증."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from fastapi.testclient import TestClient

from src.deepscope.app import create_app
from src.deepscope.core.storage import SqliteRepository
from src.deepscope.insights.notice_insights import NoticeInsights
from src.deepscope.insights.project_search import ProjectHit
from src.deepscope.insights.related_content import RelatedItem
from src.deepscope.models import ProjectNotice
from src.deepscope.service import NoticeBoardService
from src.deepscope.web import render_insights

NOTICE = ProjectNotice(
    id="023157", title="2026년도 성층권 드론 실증 플랫폼 개발 사업 신규과제 공고",
    source="IRIS", source_url="https://www.iris.go.kr/contents/x.do?ancmId=023157",
    category="R&D", notice_type="R&D", published_at=datetime(2026, 7, 26),
    agency="우주항공청", deadline=datetime(2026, 8, 31),
)


def _client(tmp_path: Path) -> TestClient:
    svc = NoticeBoardService(SqliteRepository(tmp_path / "t.db"))
    svc.ingest(NOTICE)
    return TestClient(create_app(svc))


def test_board_links_to_insights(tmp_path: Path) -> None:
    body = _client(tmp_path).get("/").text
    assert f'/insights/{NOTICE.dedup_key}' in body
    assert "유사과제" in body


def test_unknown_notice_returns_404(tmp_path: Path) -> None:
    assert _client(tmp_path).get("/insights/does-not-exist").status_code == 404


def test_repository_get_roundtrip(tmp_path: Path) -> None:
    repo = SqliteRepository(tmp_path / "t.db")
    repo.upsert(NOTICE)
    assert repo.get(NOTICE.dedup_key).title == NOTICE.title
    assert repo.get("nope") is None
    assert repo.get("") is None


# --- 렌더러 (NTIS 호출 없이 조립된 결과만 넣는다) ---------------------------
def _insights() -> NoticeInsights:
    return NoticeInsights(
        notice_title=NOTICE.title,
        search_terms=["성층권", "드론", "실증"],
        total_hits=1,
        matched=ProjectHit(
            project_id="2800000998", title="성층권 드론 실증 플랫폼 개발(1단계)",
            year=2026, ministry="우주항공청", research_agency="(재)한국항공우주연구원",
            business_name="성층권드론실용화(R&D)",
            corporate_registration_number="314-82-04857",  # 노출되면 안 됨
        ),
        candidates=[
            ProjectHit(project_id="2800000998", title="성층권 드론 실증 플랫폼 개발(1단계)"),
            ProjectHit(project_id="999", title="다른 후보 과제", year=2024),
        ],
        related={"paper": [RelatedItem("paper", "R1", "성층권 통신 중계 연구", 0.91, 1)]},
        agency={
            "org_name": "한국항공우주연구원", "org_page_url": "https://www.ntis.go.kr/x",
            "kor_keywords": ["위성", "발사체"], "eng_keywords": [], "categories": [],
            "yearly": [{"year": 2026, "project_count": 37, "paper_count": 0,
                        "patent_count": 5, "report_count": 1}],
            "num_of_list": 1,
        },
    )


def test_render_hides_business_registration_number() -> None:
    """사업자등록번호는 내부 연결용이며 대외 노출 허용 항목이 아니다."""
    html = render_insights(NOTICE, _insights())
    assert "314-82-04857" not in html


def test_render_shows_matched_related_and_agency() -> None:
    html = render_insights(NOTICE, _insights())
    assert "성층권 드론 실증 플랫폼 개발(1단계)" in html
    assert "pjtId=2800000998" in html          # NTIS 상세 링크 규칙
    assert "관련 논문" in html and "성층권 통신 중계 연구" in html
    assert "한국항공우주연구원" in html and "37" in html
    assert "연구비 정보는 표시하지 않습니다" in html


def test_render_lists_other_candidates_only() -> None:
    """대표로 뽑힌 과제는 '다른 후보'에서 빠져야 중복이 없다."""
    html = render_insights(NOTICE, _insights())
    assert "다른 후보 과제" in html
    assert html.count("성층권 드론 실증 플랫폼 개발(1단계)") == 1


def test_render_handles_empty_result() -> None:
    empty = NoticeInsights(notice_title=NOTICE.title, search_terms=["x"],
                           errors=["유사한 국가R&D 과제를 찾지 못했습니다."])
    html = render_insights(NOTICE, empty)
    assert "찾지 못했습니다" in html
