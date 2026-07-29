from datetime import datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from src.deepscope.app import create_app
from src.deepscope.core.storage import SqliteRepository
from src.deepscope.models import ProjectNotice, utc_now
from src.deepscope.service import NoticeBoardService


def _service(tmp_path: Path) -> NoticeBoardService:
    return NoticeBoardService(SqliteRepository(tmp_path / "board.db"))


def _at(days_from_today: int) -> datetime:
    d = utc_now().date() + timedelta(days=days_from_today)
    return datetime(d.year, d.month, d.day)


def _seed(svc: NoticeBoardService) -> None:
    svc.ingest(ProjectNotice(
        id="a", title="의료 AI 원천기술 R&D 공고", source="IRIS",
        source_url="https://example.com/a", category="R&D", notice_type="R&D",
        published_at=datetime(2026, 7, 20), tags=["AI", "의료"],
        agency="한국연구재단", deadline=_at(3),
    ))
    svc.ingest(ProjectNotice(
        id="b", title="디지털 마케팅 지원사업", source="기업마당",
        source_url="https://example.com/b", category="non-R&D", notice_type="non-R&D",
        published_at=datetime(2026, 7, 22), tags=["디지털"],
        agency="KOTRA", deadline=_at(60),
    ))
    svc.ingest(ProjectNotice(
        id="c", title="마감일 없는 모집 공고", source="한국보건산업진흥원",
        source_url="https://example.com/c", category="non-R&D", notice_type="non-R&D",
        published_at=datetime(2026, 7, 25),
    ))


def test_service_filters_and_sort(tmp_path: Path) -> None:
    svc = _service(tmp_path)
    _seed(svc)

    assert len(svc.list_notices(source="IRIS")) == 1
    assert len(svc.list_notices(tag="AI")) == 1
    assert len(svc.list_notices(query="마케팅")) == 1
    assert len(svc.list_notices(query="한국연구재단")) == 1  # 기관 검색
    assert len(svc.list_notices(category="non-R&D")) == 2

    near = svc.list_notices(deadline_within_days=7)
    assert [n.id for n in near] == ["a"]  # 3일 후 마감만, 60일/무마감 제외

    ordered = svc.list_notices(sort="deadline")
    assert ordered[0].id == "a"      # 임박 순
    assert ordered[-1].id == "c"     # 마감 없는 건 맨 뒤

    facets = svc.facets()
    assert set(facets["sources"]) == {"IRIS", "기업마당", "한국보건산업진흥원"}
    assert "AI" in facets["tags"]


def test_board_renders_and_filters(tmp_path: Path) -> None:
    svc = _service(tmp_path)
    _seed(svc)
    client = TestClient(create_app(svc))

    r = client.get("/")
    assert r.status_code == 200
    assert "DeepScope" in r.text
    assert "의료 AI" in r.text
    assert 'href="https://example.com/a"' in r.text  # 정확한 원문 링크 노출
    assert 'target="_blank"' in r.text

    filtered = client.get("/", params={"category": "R&D"})
    assert "의료 AI" in filtered.text
    assert "디지털 마케팅 지원사업" not in filtered.text

    due = client.get("/", params={"due": "7"})
    assert "의료 AI" in due.text            # 3일 후 마감 포함
    assert "디지털 마케팅 지원사업" not in due.text  # 60일 후 마감 제외


def test_relevant_filter_and_deep_search(tmp_path: Path) -> None:
    svc = _service(tmp_path)
    _seed(svc)  # a(AI,의료), b(디지털) 태그 있음 / c 무태그
    rel = svc.list_notices(relevant_only=True)
    assert {n.id for n in rel} == {"a", "b"}

    # 검색이 요약까지 확장되는지
    svc.ingest(ProjectNotice(
        id="d", title="일반 지원 공고", source="기업마당",
        source_url="https://example.com/d", category="non-R&D", notice_type="non-R&D",
        published_at=datetime(2026, 7, 18), summary="빅데이터 활용 바우처 지원",
    ))
    hits = svc.list_notices(query="빅데이터")
    assert any(n.id == "d" for n in hits)  # 제목엔 없고 요약에만 있음


def test_board_relevant_toggle_and_presets(tmp_path: Path) -> None:
    svc = _service(tmp_path)
    _seed(svc)
    client = TestClient(create_app(svc))

    r = client.get("/", params={"relevant": "1"})
    assert r.status_code == 200
    assert "의료 AI" in r.text                     # 태그 있는 공고
    assert "마감일 없는 모집 공고" not in r.text     # 무태그 공고 제외
    assert "관심분야" in r.text                     # 프리셋 칩 노출
    assert "복수 선택" in r.text                    # 다중 선택 안내


def test_api_notices_supports_filters(tmp_path: Path) -> None:
    svc = _service(tmp_path)
    _seed(svc)
    client = TestClient(create_app(svc))

    payload = client.get("/api/notices", params={"source": "IRIS"}).json()
    assert payload["count"] == 1
    assert payload["notices"][0]["source"] == "IRIS"
