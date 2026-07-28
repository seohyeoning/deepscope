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
