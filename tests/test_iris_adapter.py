from datetime import datetime

from src.deepscope.adapters.iris import IrisAdapter

# 라이브 JSON(listBsnsAncmBtinSitu) 항목 구조를 반영한 오프라인 샘플
SAMPLE_ITEMS = [
    {
        "ancmId": "017999",
        "sorgnId": "10001",
        "rcveStrDe": "2026.07.10",
        "rcveEndDe": "2026.08.20",
        "dDay": 27,
        "sorgnNm": "한국연구재단",
        "ancmTl": "2026년 의료 AI 원천기술 개발사업 신규과제 공고",
        "ancmNo": "2026-100",
        "blngGovdSeNm": "과학기술정보통신부",
        "ancmDe": "2026-07-24",
        "pbofrTpSeNmLst": "자유공모",
        "rcveStt": "진행중",
    },
    {  # IRIS 자체 테스트 공고 → 제외되어야 함
        "ancmId": "017852",
        "ancmTl": "(TEST) KISTEP 통합공고 테스트 입니다.",
        "rcveEndDe": "2027.12.31",
        "ancmDe": "2026-07-27",
        "sorgnNm": "한국과학기술기획평가원",
        "blngGovdSeNm": "과학기술정보통신부",
    },
]


def test_iris_parse_items() -> None:
    notices = IrisAdapter.parse_items(SAMPLE_ITEMS)
    assert len(notices) == 1  # (TEST) 공고 제외

    n = notices[0]
    assert n.source == "IRIS"
    assert n.category == "R&D"
    assert n.source_url == "https://www.iris.go.kr/contents/retrieveBsnsAncmView.do?ancmId=017999"
    assert n.external_id == "017999"
    assert n.agency == "한국연구재단"
    assert n.published_at == datetime(2026, 7, 24)
    assert n.deadline == datetime(2026, 8, 20)  # 접수종료일 = 마감일
    assert "AI" in n.tags and "의료" in n.tags
    assert n.summary == "과학기술정보통신부 · 자유공모"


def test_iris_stable_url_for_dedup() -> None:
    # 상태가 달라도 상세 URL(=dedup_key)은 ancmId만으로 안정적이어야 한다
    a = IrisAdapter.parse_items([{**SAMPLE_ITEMS[0], "rcveStt": "진행중"}])[0]
    b = IrisAdapter.parse_items([{**SAMPLE_ITEMS[0], "rcveStt": "공고마감"}])[0]
    assert a.dedup_key == b.dedup_key


# --- 전체공고 목록(retrieveBsnsAncmList.do) 응답 구조 --------------------------
# 접수현황 엔드포인트와 필드명·타입이 다르다: ancmDe가 epoch 밀리초,
# 마감일은 rcveEndDtMain, 공고유형은 코드(pbofrTpSe)만 온다.
FULL_LIST_ITEMS = [
    {   # 정책지정공모 — 구 엔드포인트가 통째로 누락하던 유형
        "ancmId": "023177",
        "ancmTl": "[정책지정] 2026년 CT기반조성사업 신규과제 접수",
        "ancmDe": 1784991600000,  # 2026-07-26 00:00 KST
        "rcveStrDtMain": "2026.07.27",
        "rcveEndDtMain": "2026.07.31",
        "rcveStt": "진행중",
        "sorgnNm": "한국콘텐츠진흥원",
        "blngGovdSeNm": "문화체육관광부",
        "sorgnBsnsNm": "CT기반조성사업",
        "pbofrTpSe": "AB1202",
        "dDay": 2,
    },
    {   # 접수예정 — 구 엔드포인트가 구조적으로 못 잡던 상태
        "ancmId": "023157",
        "ancmTl": "2026년도 임무수요기반 성층권 드론 실증 플랫폼 개발 사업 2단계 신규",
        "ancmDe": 1784991600000,
        "rcveStrDtMain": "2026.08.03",
        "rcveEndDtMain": "2026.08.31",
        "rcveStt": "예정",
        "sorgnNm": "우주항공청",
        "blngGovdSeNm": "우주항공청",
        "sorgnBsnsNm": "성층권 드론 실증 플랫폼 개발",
        "pbofrTpSe": "AB1101",
    },
]


def test_iris_parses_full_list_shape() -> None:
    """전체목록 응답(epoch 밀리초 · rcveEndDtMain)도 파싱돼야 한다."""
    policy, upcoming = IrisAdapter.parse_items(FULL_LIST_ITEMS)

    assert policy.external_id == "023177"
    assert policy.agency == "한국콘텐츠진흥원"
    assert policy.published_at == datetime(2026, 7, 26)  # KST 자정 (UTC로 읽으면 하루 밀림)
    assert policy.deadline == datetime(2026, 7, 31)
    assert policy.summary == "문화체육관광부 · CT기반조성사업"

    assert upcoming.external_id == "023157"
    assert upcoming.deadline == datetime(2026, 8, 31)


def test_iris_marks_upcoming_notices() -> None:
    """접수예정 공고는 요약에 접수 시작일이 드러나야 한다(게시판 식별용)."""
    upcoming = IrisAdapter.parse_items([FULL_LIST_ITEMS[1]])[0]
    assert "접수예정(2026.08.03 시작)" in upcoming.summary

    # 진행중은 기본 상태이므로 요약에 상태 문구를 넣지 않는다
    ongoing = IrisAdapter.parse_items([FULL_LIST_ITEMS[0]])[0]
    assert "접수예정" not in ongoing.summary


def test_iris_requests_both_statuses() -> None:
    """기본 수집 대상에 진행중과 예정이 모두 포함돼야 한다."""
    assert set(IrisAdapter().statuses) == {"진행중", "예정"}


def test_iris_items_accepts_both_payload_keys() -> None:
    """전체목록/접수현황 두 응답 키를 모두 인식해야 한다."""
    assert IrisAdapter._items({"listBsnsAncm": [{"a": 1}]}) == [{"a": 1}]
    assert IrisAdapter._items({"listBsnsAncmBtinSitu": [{"b": 2}]}) == [{"b": 2}]
    assert IrisAdapter._items({"other": [{"c": 3}]}) == []
