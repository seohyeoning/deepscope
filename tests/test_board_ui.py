"""다중 태그 필터 · 페이지네이션 · 푸터 · 헬스체크 대시보드."""
from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from src.deepscope.app import create_app
from src.deepscope.core.storage import SqliteRepository
from src.deepscope.models import ProjectNotice, utc_now
from src.deepscope.service import NoticeBoardService, normalize_tags
from src.deepscope.web import PAGE_SIZES


def _svc(tmp_path: Path, count: int = 60) -> NoticeBoardService:
    svc = NoticeBoardService(SqliteRepository(tmp_path / "ui.db"))
    for i in range(count):
        tags = ["AI"] if i % 3 == 0 else (["의료"] if i % 3 == 1 else [])
        svc.ingest(ProjectNotice(
            id=f"n{i}", title=f"공고 {i:03d} " + ("AI 과제" if tags == ["AI"] else "의료 과제"),
            source="IRIS", source_url=f"https://example.com/{i}",
            category="R&D", notice_type="R&D",
            published_at=datetime(2026, 7, 1) + timedelta(days=i % 20),
            tags=tags, deadline=utc_now() + timedelta(days=i + 1),
        ))
    return svc


# --- 다중 태그 -------------------------------------------------------------
def test_normalize_tags_accepts_all_shapes() -> None:
    assert normalize_tags(None) == set()
    assert normalize_tags("AI") == {"ai"}
    assert normalize_tags(["AI", "의료"]) == {"ai", "의료"}
    assert normalize_tags("AI,의료") == {"ai", "의료"}
    assert normalize_tags([" AI ", "", "의료"]) == {"ai", "의료"}


def test_multiple_tags_are_ored(tmp_path: Path) -> None:
    """관심분야는 배타적이지 않으므로 여러 개면 OR로 묶어야 한다."""
    svc = _svc(tmp_path)
    only_ai = svc.list_notices(tag=["AI"])
    only_med = svc.list_notices(tag=["의료"])
    both = svc.list_notices(tag=["AI", "의료"])
    assert len(both) == len(only_ai) + len(only_med)
    assert len(both) > len(only_ai)


def test_board_accepts_repeated_tag_params(tmp_path: Path) -> None:
    client = TestClient(create_app(_svc(tmp_path)))
    r = client.get("/?tag=AI&tag=의료")
    assert r.status_code == 200
    # 선택된 태그는 폼 제출에도 유지되도록 hidden으로 실려야 한다
    assert r.text.count('type="hidden" name="tag"') == 2


def test_api_notices_accepts_multiple_tags(tmp_path: Path) -> None:
    client = TestClient(create_app(_svc(tmp_path)))
    n_ai = client.get("/api/notices?tag=AI").json()["count"]
    n_both = client.get("/api/notices?tag=AI&tag=의료").json()["count"]
    assert n_both > n_ai


# --- 페이지네이션 ----------------------------------------------------------
def test_default_page_size_limits_rows(tmp_path: Path) -> None:
    client = TestClient(create_app(_svc(tmp_path, count=60)))
    body = client.get("/").text
    assert body.count('class="title"') == 25
    assert "1–25 / 60건" in body


def test_second_page_shows_remainder(tmp_path: Path) -> None:
    client = TestClient(create_app(_svc(tmp_path, count=60)))
    body = client.get("/?page=3&per=25").text
    assert body.count('class="title"') == 10   # 60건 = 25+25+10
    assert "51–60 / 60건" in body


def test_page_size_50(tmp_path: Path) -> None:
    client = TestClient(create_app(_svc(tmp_path, count=60)))
    assert client.get("/?per=50").text.count('class="title"') == 50


def test_invalid_page_size_falls_back(tmp_path: Path) -> None:
    """임의의 per로 전체를 한 번에 긁어가지 못하게 막는다."""
    client = TestClient(create_app(_svc(tmp_path, count=60)))
    assert client.get("/?per=10000").text.count('class="title"') == 25


def test_out_of_range_page_clamps(tmp_path: Path) -> None:
    client = TestClient(create_app(_svc(tmp_path, count=60)))
    assert client.get("/?page=999").status_code == 200
    assert client.get("/?page=0").status_code == 200


def test_pager_preserves_filters(tmp_path: Path) -> None:
    client = TestClient(create_app(_svc(tmp_path)))
    body = client.get("/?tag=AI&sort=published&per=25").text
    assert "tag=AI" in body and "sort=published" in body


# --- 푸터 / 헤더 -----------------------------------------------------------
def test_footer_has_required_notices(tmp_path: Path) -> None:
    body = TestClient(create_app(_svc(tmp_path))).get("/").text
    assert "Deepnoid R&amp;D Team" in body
    assert "sh_park@deepnoid.com" in body
    assert "https://github.com/seohyeoning/deepscope" in body
    assert "유사과제" in body and "수집 출처" in body and "수집 주기" in body
    assert "상시" in body  # 마감일 미표시 사유 안내


def test_header_links_to_dashboard(tmp_path: Path) -> None:
    body = TestClient(create_app(_svc(tmp_path))).get("/").text
    assert 'href="/status"' in body and "헬스체크 대시보드" in body
    assert 'href="/releases"' in body and "릴리즈 정보" in body
    nav = body[body.index("<nav>"):body.index("</nav>")]
    assert nav.index('href="/status"') < nav.index('href="/releases"')


def test_header_shows_version_and_guide_below_title(tmp_path: Path) -> None:
    from src.deepscope.release_notes import CURRENT_VERSION

    body = TestClient(create_app(_svc(tmp_path))).get("/").text
    title_start = body.index("<h1>")
    title_end = body.index("</h1>", title_start)
    version = (
        f'<a class="header-version" href="/releases" '
        f'title="현재 운영 버전과 릴리즈 정보">v{CURRENT_VERSION}</a>'
    )
    guide = '<div class="header-actions"><a class="guide" href="/guide"'

    assert version in body[title_start:title_end]
    assert body.index(guide) > title_end


# --- 헬스체크 대시보드 ------------------------------------------------------
def test_status_page_without_history(tmp_path: Path) -> None:
    """수집 이력이 없어도 500 없이 안내가 떠야 한다."""
    r = TestClient(create_app(_svc(tmp_path))).get("/status")
    assert r.status_code == 200
    assert "수집 이력이 없습니다" in r.text
    # 실행 이력이 없어도 지원하는 신규 소스 전체가 헬스체크에 보여야 한다.
    for source in ("SMTECH", "중소기업기술정보진흥원", "과학기술사업화진흥원",
                   "한국에너지기술평가원", "식품의약품안전처", "K-Startup"):
        assert source in r.text


def test_status_page_reflects_recorded_runs(tmp_path: Path) -> None:
    svc = _svc(tmp_path, count=5)
    repo = svc.repository
    repo.record_runs([
        {"source": "IRIS", "ok": 1, "fetched": 21, "new_count": 6, "updated": 15, "error": None},
        {"source": "나라장터", "ok": 0, "fetched": 0, "new_count": 0, "updated": 0,
         "error": "HTTPStatusError: 403"},
    ], utc_now().isoformat())

    r = TestClient(create_app(svc)).get("/status")
    assert r.status_code == 200
    assert "IRIS" in r.text and "나라장터" in r.text
    assert "1개 소스 실패" in r.text
    assert "403" in r.text


def test_status_api_shape(tmp_path: Path) -> None:
    svc = _svc(tmp_path, count=5)
    svc.repository.record_runs(
        [{"source": "IRIS", "ok": 1, "fetched": 5, "new_count": 5, "updated": 0, "error": None}],
        utc_now().isoformat(),
    )
    payload = TestClient(create_app(svc)).get("/api/status").json()
    assert payload["healthy"] is True
    assert payload["sources"][0]["source"] == "IRIS"
    assert payload["coverage"][0]["total"] == 5


def test_source_status_tracks_failure_streak(tmp_path: Path) -> None:
    svc = _svc(tmp_path, count=1)
    repo = svc.repository
    for i, ok in enumerate([1, 0, 0]):  # 오래된 → 최신
        repo.record_runs(
            [{"source": "X", "ok": ok, "fetched": 0, "new_count": 0, "updated": 0, "error": None}],
            f"2026-07-2{i + 1}T00:00:00",
        )
    status = repo.source_status()[0]
    assert status["ok"] is False
    assert status["fail_streak"] == 2
    assert status["history"] == [True, False, False]
    assert status["success_rate"] == 33
