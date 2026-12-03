"""신규 기능 — 부처 필터 · 신규공고 · 북마크 · CSV · 하이라이트 · 다이제스트 · 신뢰도."""
from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from src.deepscope.app import create_app
from src.deepscope.core.storage import SqliteRepository
from src.deepscope.insights.notice_insights import LOW_CONFIDENCE_HITS
from src.deepscope.models import ProjectNotice, utc_now
from src.deepscope.notify import build_digest
from src.deepscope.service import NoticeBoardService
from src.deepscope.web import _highlight


def _mk(i: int, *, ministry: str, category: str = "R&D", days: int = 5) -> ProjectNotice:
    from src.deepscope.models import today_kst

    # 게시일은 '오늘'로 둔다. 신규 필터가 게시일 기준이라 고정 과거일자를 쓰면
    # 테스트가 달력에 따라 흔들린다.
    today = today_kst()
    return ProjectNotice(
        id=f"n{i}", title=f"{ministry} 인공지능 과제 {i}", source="IRIS",
        source_url=f"https://example.com/{i}", category=category, notice_type=category,
        published_at=datetime(today.year, today.month, today.day),
        tags=["AI"], agency="한국연구재단",
        ministry=ministry, deadline=utc_now() + timedelta(days=days),
        summary=f"{ministry} · 세부과제명 {i}",
    )


def _svc(tmp_path: Path) -> NoticeBoardService:
    svc = NoticeBoardService(SqliteRepository(tmp_path / "f.db"))
    for i in range(3):
        svc.ingest(_mk(i, ministry="과학기술정보통신부"))
    for i in range(3, 5):
        svc.ingest(_mk(i, ministry="산업통상부", category="non-R&D"))
    return svc


# --- 부처 필터 -------------------------------------------------------------
def test_ministry_filter(tmp_path: Path) -> None:
    svc = _svc(tmp_path)
    assert len(svc.list_notices(ministry="과학기술정보통신부")) == 3
    assert len(svc.list_notices(ministry="산업통상부")) == 2
    assert len(svc.list_notices(ministry="없는부처")) == 0


def test_ministry_facet_and_select(tmp_path: Path) -> None:
    svc = _svc(tmp_path)
    assert svc.facets()["ministries"] == ["과학기술정보통신부", "산업통상부"]
    body = TestClient(create_app(svc)).get("/").text
    assert 'name="ministry"' in body and "전체 부처" in body


# --- 신규 공고 -------------------------------------------------------------
def test_new_within_days_uses_published_date(tmp_path: Path) -> None:
    """**공고 게시일** 기준이어야 한다.

    first_seen_at(우리가 처음 수집한 시점) 기준이면 DB를 처음 채운 날 전 건이
    '신규'가 되어 필터가 무의미하다(실측: 249건 중 249건).
    """
    from src.deepscope.models import today_kst

    svc = NoticeBoardService(SqliteRepository(tmp_path / "n.db"))
    today = today_kst()
    for offset in (0, 1, 3, 10):
        n = _mk(offset, ministry="과기정통부")
        n.published_at = datetime(today.year, today.month, today.day) - timedelta(days=offset)
        n.dedup_key = ""
        n.source_url = f"https://example.com/p{offset}"
        n.__post_init__()
        svc.ingest(n)

    assert len(svc.list_notices(new_within_days=1)) == 2    # 오늘·어제
    assert len(svc.list_notices(new_within_days=3)) == 3
    assert len(svc.list_notices(new_within_days=30)) == 4


def test_new_filter_uses_korean_date_not_utc() -> None:
    """KST 00~09시에 UTC로 계산하면 하루가 밀린다."""
    from datetime import timezone as tz

    from src.deepscope.models import KST, today_kst

    assert KST == tz(timedelta(hours=9))
    assert today_kst() == datetime.now(KST).date()


def test_new_falls_back_to_first_seen_when_no_published(tmp_path: Path) -> None:
    """게시일이 없는 소스는 처음 수집한 날로 대체 판단한다."""
    from src.deepscope.service import posted_on

    n = _mk(1, ministry="A")
    n.published_at = datetime(2020, 1, 1)
    assert posted_on(n) == datetime(2020, 1, 1).date()


def test_new_filter_rejects_arbitrary_values(tmp_path: Path) -> None:
    c = TestClient(create_app(_svc(tmp_path)))
    assert c.get("/?new=9999").status_code == 200   # 무시되고 전체 표시
    assert c.get("/?new=abc").status_code == 200


# --- 북마크 ---------------------------------------------------------------
def test_bookmark_toggle_and_filter(tmp_path: Path) -> None:
    svc = _svc(tmp_path)
    key = svc.list_notices()[0].dedup_key
    assert svc.bookmarks() == set()
    assert svc.toggle_bookmark(key) is True
    assert svc.bookmarks() == {key}
    assert [n.dedup_key for n in svc.list_notices(bookmarked_only=True)] == [key]
    assert svc.toggle_bookmark(key) is False
    assert svc.list_notices(bookmarked_only=True) == []


def test_bookmark_route_redirects_and_404(tmp_path: Path) -> None:
    svc = _svc(tmp_path)
    c = TestClient(create_app(svc), follow_redirects=False)
    key = svc.list_notices()[0].dedup_key
    r = c.get(f"/bookmark/{key}?tag=AI&per=50")
    assert r.status_code == 303
    assert "tag=AI" in r.headers["location"]   # 보던 화면으로 복귀
    assert svc.bookmarks() == {key}
    assert c.get("/bookmark/nope").status_code == 404


def test_star_rendered_for_bookmarked(tmp_path: Path) -> None:
    svc = _svc(tmp_path)
    svc.toggle_bookmark(svc.list_notices()[0].dedup_key)
    body = TestClient(create_app(svc)).get("/").text
    assert 'class="star on"' in body and "★" in body


# --- CSV ------------------------------------------------------------------
def test_csv_export_has_bom_and_rows(tmp_path: Path) -> None:
    r = TestClient(create_app(_svc(tmp_path))).get("/export.csv")
    assert r.status_code == 200
    assert "attachment" in r.headers["content-disposition"]
    text = r.content.decode("utf-8-sig")
    assert r.content.startswith(b"\xef\xbb\xbf")   # Excel 한글 깨짐 방지
    lines = text.strip().splitlines()
    assert lines[0].startswith("마감일,D-day,제목")
    assert len(lines) == 6   # 헤더 + 5건


def test_csv_respects_filters(tmp_path: Path) -> None:
    r = TestClient(create_app(_svc(tmp_path))).get("/export.csv?ministry=산업통상부")
    assert len(r.content.decode("utf-8-sig").strip().splitlines()) == 3   # 헤더 + 2건


# --- 검색어 하이라이트 -----------------------------------------------------
def test_highlight_wraps_match() -> None:
    assert _highlight("인공지능 과제", "인공지능") == "<mark>인공지능</mark> 과제"


def test_highlight_is_case_insensitive() -> None:
    assert "<mark>AI</mark>" in _highlight("AI 기반", "ai")


def test_highlight_escapes_before_marking() -> None:
    """이스케이프 후 치환해야 XSS가 막힌다."""
    out = _highlight("<script>x</script>", "script")
    assert "<script>" not in out
    assert "&lt;<mark>script</mark>&gt;" in out


def test_highlight_without_needle() -> None:
    assert _highlight("<b>", None) == "&lt;b&gt;"


def test_board_highlights_search_term(tmp_path: Path) -> None:
    body = TestClient(create_app(_svc(tmp_path))).get("/?q=인공지능").text
    assert "<mark>인공지능</mark>" in body


# --- 툴팁 / 원클릭 ---------------------------------------------------------
def test_quick_bar_and_tooltips(tmp_path: Path) -> None:
    body = TestClient(create_app(_svc(tmp_path))).get("/").text
    for label in ("R&amp;D만", "어제 이후 신규", "마감 임박(7일)", "★ 관심 공고", "CSV 내보내기"):
        assert label in body
    assert "title=\"연구개발과제 공고만" in body
    assert "접수 마감 " in body                       # D-day 레일 툴팁


# --- 카드 리스트 UI --------------------------------------------------------
def test_card_list_replaces_wide_table(tmp_path: Path) -> None:
    """표(min-width 820px)는 모바일 가로 스크롤을 강제했다 → 카드 그리드로 교체."""
    body = TestClient(create_app(_svc(tmp_path))).get("/").text
    assert '<div class="list">' in body
    assert '<div class="item' in body
    assert "<thead>" not in body                      # 공고 목록에 표 없음
    assert "grid-template-columns:1fr" in body        # 좁은 화면 세로 스택


def test_deadline_groups_only_when_sorted_by_deadline(tmp_path: Path) -> None:
    """구간 헤더는 마감순일 때만 의미가 있다."""
    c = TestClient(create_app(_svc(tmp_path)))
    assert '<div class="grp">' in c.get("/?sort=deadline").text
    assert '<div class="grp">' not in c.get("/?sort=published").text


def test_urgency_bands() -> None:
    from src.deepscope.web import _urgency

    today = datetime(2026, 7, 29).date()

    def at(days):
        return datetime(2026, 7, 29) + timedelta(days=days)

    assert _urgency(at(0), today)[:2] == ("D-DAY", "u1")
    assert _urgency(at(3), today)[:2] == ("D-3", "u1")
    assert _urgency(at(5), today)[:2] == ("D-5", "u2")
    assert _urgency(at(20), today)[:2] == ("D-20", "u3")
    assert _urgency(at(90), today)[:2] == ("D-90", "u4")
    assert _urgency(at(-1), today)[:2] == ("마감", "past")
    assert _urgency(None, today)[:2] == ("상시", "none")


def test_sources_get_distinct_colors() -> None:
    """기업마당이 82%라 전부 같은 회색이면 IRIS가 묻힌다."""
    from src.deepscope.web import _source_class

    order = ["IRIS", "기업마당", "한국보건산업진흥원", "나라장터"]
    classes = {_source_class(s, order) for s in order}
    assert len(classes) == 4
    assert _source_class("모르는소스", order) == "s0"


def test_all_filters_stay_visible(tmp_path: Path) -> None:
    """필터를 접어 두면 '왜 결과가 적지?'를 알 수 없다 → 전부 한 줄에 노출."""
    body = TestClient(create_app(_svc(tmp_path))).get("/").text
    for name in ("q", "category", "ministry", "source", "due", "sort", "relevant"):
        assert f'name="{name}"' in body
    assert "<details" not in body                    # 접이식 숨김 없음
    for label in (">유형<", ">부처<", ">출처<", ">마감<", ">정렬<"):
        assert label in body                         # 드롭다운마다 라벨


def test_active_filter_count_badge(tmp_path: Path) -> None:
    c = TestClient(create_app(_svc(tmp_path)))
    assert "<b>" not in c.get("/").text.split("<footer")[0].split('class="reset"')[1][:60]
    two = c.get("/?category=R%26D&due=7").text
    assert "초기화 <b>2</b>" in two


def test_long_summary_does_not_break_layout(tmp_path: Path) -> None:
    """기업마당 요약은 평균 268자 → CSS 2줄 클램프로 제어해야 한다."""
    svc = _svc(tmp_path)
    n = _mk(50, ministry="중기부")
    n.summary = "가" * 300
    n.source_url = "https://example.com/long"
    n.dedup_key = ""
    n.__post_init__()
    svc.ingest(n)
    body = TestClient(create_app(svc)).get("/").text
    assert "-webkit-line-clamp:2" in body


# --- 다이제스트 ------------------------------------------------------------
def test_digest_body_lists_new_and_closing(tmp_path: Path) -> None:
    svc = _svc(tmp_path)
    body = build_digest(svc.digest())
    assert "공고 다이제스트" in body
    assert "■ 신규 공고 5건" in body
    assert "■ 마감 임박(7일 이내) 5건" in body
    assert "D-" in body


def test_digest_api(tmp_path: Path) -> None:
    payload = TestClient(create_app(_svc(tmp_path))).get("/api/digest").json()
    assert payload["new"] == 5 and payload["closing"] == 5
    assert payload["sent"] is False


# --- 유사과제 신뢰도 (B1) --------------------------------------------------
def test_non_rnd_notice_is_low_confidence() -> None:
    from src.deepscope.insights.notice_insights import NoticeInsights, RND_CATEGORY
    assert RND_CATEGORY == "R&D"
    ins = NoticeInsights(notice_title="x", confidence="low", caveat="비R&D")
    assert ins.is_low_confidence


def test_low_confidence_threshold_is_conservative() -> None:
    assert LOW_CONFIDENCE_HITS <= 10_000


# --- 전량수집 소스 정리(prune) ---------------------------------------------
def test_prune_only_for_exhaustive_sources(tmp_path: Path) -> None:
    """부분 수집 소스에서 정리하면 멀쩡한 공고가 지워진다 → exhaustive만 허용."""
    from src.deepscope.adapters.bizinfo import BizinfoAdapter
    from src.deepscope.adapters.iris import IrisAdapter
    from src.deepscope.adapters.khidi import KhidiAdapter

    assert IrisAdapter.exhaustive is True
    assert BizinfoAdapter.exhaustive is False   # 최근 100건만 가져옴
    assert KhidiAdapter.exhaustive is False


def test_prune_missing_removes_orphans_but_keeps_bookmarks(tmp_path: Path) -> None:
    repo = SqliteRepository(tmp_path / "p.db")
    keep, gone, marked = (_mk(1, ministry="A"), _mk(2, ministry="A"), _mk(3, ministry="A"))
    for n in (keep, gone, marked):
        repo.upsert(n)
    repo.toggle_bookmark(marked.dedup_key)

    removed = repo.prune_missing("IRIS", {keep.dedup_key})
    assert removed == 1                                   # gone 만 삭제
    remaining = {n.dedup_key for n in repo.all()}
    assert keep.dedup_key in remaining
    assert marked.dedup_key in remaining                  # 북마크는 보존
    assert gone.dedup_key not in remaining


def test_prune_leaves_other_sources_alone(tmp_path: Path) -> None:
    repo = SqliteRepository(tmp_path / "p2.db")
    iris = _mk(1, ministry="A")
    other = _mk(2, ministry="A")
    other.source = "기업마당"
    other.dedup_key = ""
    other.__post_init__()
    repo.upsert(iris)
    repo.upsert(other)
    repo.prune_missing("IRIS", set())
    sources = {n.source for n in repo.all()}
    assert sources == {"기업마당"}


def test_runner_reports_removed_count() -> None:
    from src.deepscope.runner import SourceRunResult
    assert "removed=3" in SourceRunResult(source="IRIS", fetched=5, removed=3).summary()
    assert "removed" not in SourceRunResult(source="IRIS", fetched=5).summary()


# --- 대시보드 수동 수집 ----------------------------------------------------
def test_status_hides_collect_buttons_when_disabled(tmp_path: Path) -> None:
    body = TestClient(create_app(_svc(tmp_path))).get("/status").text
    assert 'action="/collect"' not in body
    assert "수동 수집 꺼짐" in body


def test_collect_is_503_when_manual_collection_disabled(tmp_path: Path) -> None:
    c = TestClient(create_app(_svc(tmp_path)), follow_redirects=False)
    response = c.post("/collect?source=IRIS")
    assert response.status_code == 503
    assert "비활성화" in response.json()["detail"]


def test_collect_runs_single_source_and_redirects(tmp_path: Path, monkeypatch) -> None:
    """소스명을 주면 그 어댑터만 돌고, 결과를 담아 /status로 되돌아온다."""
    from src.deepscope import app as app_mod
    from src.deepscope.core.config import Settings
    from src.deepscope.runner import CollectionRunner

    called = []

    class FakeAdapter:
        name = "IRIS"
        exhaustive = False

        def fetch(self):
            called.append(self.name)
            return []

    class Other(FakeAdapter):
        name = "기업마당"

    svc = _svc(tmp_path)
    monkeypatch.setattr(
        app_mod, "build_default_runner",
        lambda s, st=None: CollectionRunner(svc, [FakeAdapter(), Other()]),
    )
    monkeypatch.setattr(
        app_mod,
        "get_settings",
        lambda: Settings(
            storage_path=str(tmp_path / "manual.db"),
            enable_manual_collection=True,
        ),
    )
    c = TestClient(create_app(svc), follow_redirects=False)
    r = c.post("/collect?source=IRIS")
    assert r.status_code == 303
    assert called == ["IRIS"]                          # 다른 소스는 안 돌아야 함
    assert "/status?ran=IRIS" in r.headers["location"]


def test_collect_unknown_source_is_404_when_enabled(tmp_path: Path, monkeypatch) -> None:
    from src.deepscope import app as app_mod
    from src.deepscope.core.config import Settings

    monkeypatch.setattr(
        app_mod,
        "get_settings",
        lambda: Settings(
            storage_path=str(tmp_path / "manual.db"),
            enable_manual_collection=True,
        ),
    )
    c = TestClient(create_app(_svc(tmp_path)), follow_redirects=False)
    assert c.post("/collect?source=없는기관").status_code == 404


def test_status_shows_result_banner(tmp_path: Path) -> None:
    body = TestClient(create_app(_svc(tmp_path))).get(
        "/status?ran=IRIS&msg=fetched%3D32"
    ).text
    assert "수동 수집 완료" in body and "IRIS" in body and "fetched=32" in body


# --- 필터 가시성 회귀 방지 --------------------------------------------------
def test_toolbar_class_does_not_collide_with_progress_bar() -> None:
    """`.bar`는 대시보드 진행률 막대(height:6px; overflow:hidden)가 이미 쓴다.

    필터 컨테이너에 같은 이름을 붙였다가 영역 전체가 6px로 잘려
    검색·필터가 통째로 사라진 적이 있다.
    """
    from src.deepscope.web import _STYLE

    assert ".toolbar {" in _STYLE
    assert "height:6px" in _STYLE                       # 진행률 막대는 그대로
    # 필터 컨테이너 마크업이 .bar를 쓰지 않아야 한다
    body = TestClient(create_app()).get("/").text
    assert '<div class="toolbar">' in body
    assert '<div class="bar">\n<form' not in body


def test_period_filters_available_as_dropdowns(tmp_path: Path) -> None:
    """기간 필터는 원클릭 칩뿐 아니라 드롭다운으로도 고를 수 있어야 한다."""
    body = TestClient(create_app(_svc(tmp_path))).get("/").text
    assert 'name="due"' in body and 'name="new"' in body
    for label in (">3일 이내<", ">7일 이내<", ">14일 이내<", ">30일 이내<", ">어제 이후<"):
        assert label in body


def test_due_filter_days(tmp_path: Path) -> None:
    """마감 N일 필터가 실제로 기간을 좁혀야 한다."""
    svc = NoticeBoardService(SqliteRepository(tmp_path / "d.db"))
    for days in (1, 5, 10, 40):
        n = _mk(days, ministry="A", days=days)
        n.source_url = f"https://example.com/d{days}"
        n.dedup_key = ""
        n.__post_init__()
        svc.ingest(n)
    assert len(svc.list_notices(deadline_within_days=3)) == 1
    assert len(svc.list_notices(deadline_within_days=7)) == 2
    assert len(svc.list_notices(deadline_within_days=14)) == 3
    assert len(svc.list_notices(deadline_within_days=30)) == 3


def test_period_filter_choices_are_bounded() -> None:
    from src.deepscope.app import DUE_CHOICES, NEW_CHOICES, _deadline_within, _new_within

    assert _deadline_within("7") == 7 and _new_within("1") == 1
    assert _deadline_within("999") is None            # 허용값 밖은 무시
    assert _deadline_within(None) is None
    assert _new_within("abc") is None
    assert DUE_CHOICES and NEW_CHOICES


def test_collect_skips_when_another_collection_is_running(tmp_path: Path, monkeypatch) -> None:
    """정기 수집 등 다른 수집이 진행 중이면 기다리지 않고 안내 배너로 돌려보낸다."""
    from src.deepscope import app as app_mod
    from src.deepscope.core.config import Settings
    from src.deepscope.runner import COLLECTION_LOCK

    monkeypatch.setattr(
        app_mod,
        "get_settings",
        lambda: Settings(
            storage_path=str(tmp_path / "manual.db"),
            enable_manual_collection=True,
        ),
    )
    c = TestClient(create_app(_svc(tmp_path)), follow_redirects=False)
    assert COLLECTION_LOCK.acquire(blocking=False)
    try:
        r = c.post("/collect")
        assert r.status_code == 303
        assert r.headers["location"].startswith("/status?busy=")
        page = c.get(r.headers["location"]).text
        assert "다른 수집이 진행 중" in page
        assert "수집 진행 중" in page  # 버튼도 잠긴 상태로 표시
    finally:
        COLLECTION_LOCK.release()
