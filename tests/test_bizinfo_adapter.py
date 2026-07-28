from datetime import datetime

from src.deepscope.adapters.bizinfo import BizinfoAdapter

# 라이브 API에서 확인한 실제 JSON 항목 구조를 축약한 샘플 (오프라인 테스트용)
SAMPLE_ITEMS = [
    {
        "pblancNm": "2026년 의료 AI 데이터 구축 지원사업 공고",
        "pblancId": "PBLN_000000000124731",
        "pblancUrl": "https://www.bizinfo.go.kr/sii/siia/selectSIIA200Detail.do?pblancId=PBLN_000000000124731",
        "jrsdInsttNm": "중소벤처기업부",
        "excInsttNm": "중소기업기술정보진흥원",
        "creatPnttm": "2026-07-24 14:49:41",
        "reqstBeginEndDe": "2026-07-24 ~ 2026-08-14",
        "hashtags": "AI,의료,데이터,2026",
        "pldirSportRealmLclasCodeNm": "기술",
        "bsnsSumryCn": "<p>의료 AI 데이터 구축 사업을 <b>시행</b>합니다.</p>",
    },
    # 링크 없는 항목 → 스킵되어야 함
    {"pblancNm": "링크 없는 공고", "pblancUrl": ""},
]


def test_parse_items_maps_fields() -> None:
    notices = BizinfoAdapter.parse_items(SAMPLE_ITEMS)
    assert len(notices) == 1  # 링크 없는 항목 제외

    n = notices[0]
    assert n.title == "2026년 의료 AI 데이터 구축 지원사업 공고"
    assert n.source == "기업마당"
    assert n.category == "non-R&D"
    assert n.source_url.endswith("pblancId=PBLN_000000000124731")
    assert n.external_id == "PBLN_000000000124731"
    assert n.agency == "중소기업기술정보진흥원"
    assert n.published_at == datetime(2026, 7, 24, 14, 49, 41)
    assert n.deadline == datetime(2026, 8, 14)  # 신청기간 종료일 = 마감일
    assert "AI" in n.tags and "의료" in n.tags
    # 인라인 태그(<b>)는 공백으로 치환됨 — 요약 미리보기 용도로 허용
    assert n.summary == "의료 AI 데이터 구축 사업을 시행 합니다."
    assert n.raw_json is not None  # 감사용 원본 보존


def test_parse_items_empty() -> None:
    assert BizinfoAdapter.parse_items([]) == []
