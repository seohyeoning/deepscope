from datetime import datetime

from src.deepscope.normalize import (
    deadline_from_period,
    extract_keyword_tags,
    parse_kdate,
    strip_html,
)


def test_parse_kdate_variants() -> None:
    assert parse_kdate("2026-08-14") == datetime(2026, 8, 14)
    assert parse_kdate("2026-07-24 14:49:41") == datetime(2026, 7, 24, 14, 49, 41)
    assert parse_kdate("2026.07.24") == datetime(2026, 7, 24)
    assert parse_kdate("2026/8/14") == datetime(2026, 8, 14)
    assert parse_kdate("상시모집") is None
    assert parse_kdate(None) is None


def test_deadline_from_period() -> None:
    # 기업마당 reqstBeginEndDe 형식: 종료일이 마감일
    assert deadline_from_period("2026-07-24 ~ 2026-08-14") == datetime(2026, 8, 14)
    assert deadline_from_period("2026.07.24 ~ 2026.08.14") == datetime(2026, 8, 14)
    assert deadline_from_period("예산 소진시까지") is None
    assert deadline_from_period(None) is None


def test_extract_keyword_tags() -> None:
    tags = extract_keyword_tags("의료 AI 기반 진단 솔루션 R&D")
    assert "AI" in tags and "의료" in tags
    # 정의 순서 유지 + 중복 없음
    assert tags == list(dict.fromkeys(tags))
    assert extract_keyword_tags("일반 경영 컨설팅 지원") == []
    assert "AI반도체" in extract_keyword_tags("NPU 기반 AI반도체 실증")


def test_extract_keyword_tags_expanded() -> None:
    # 도메인 용어 확장으로 재현율↑
    assert "의료" in extract_keyword_tags("의료기기 SaMD 임상 실증 지원")
    assert "의료" in extract_keyword_tags("디지털치료제 개발 사업")
    assert "AI" in extract_keyword_tags("컴퓨터비전 기반 검사 자동화")
    assert "파운데이션모델" in extract_keyword_tags("멀티모달 파운데이션 모델 구축")
    # 정밀도: 단독 "반도체"는 AI반도체로 오태깅하지 않음
    assert "AI반도체" not in extract_keyword_tags("반도체 소자 공정 장비 개발")


def test_strip_html() -> None:
    assert strip_html("<p>사업 &amp; 개요</p>") == "사업 & 개요"
    assert strip_html(None) is None
    assert strip_html("   ") is None
