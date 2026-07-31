from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any, List, Optional

# 한국 공공 시스템이 내려주는 epoch 값은 KST 자정 기준인 경우가 많다.
_KST = timezone(timedelta(hours=9))

# 관심분야 → 매칭 키워드(소문자 비교). 단일 "의료 AI"로 좁히지 않고 다중 태그를 붙여
# 카테고리/기관과 조합 필터가 가능하도록 한다. (docs/sources_research.md 5절 설계원칙)
# 정밀도 유지를 위해 제목 기준으로만 매칭하며, 오탐이 큰 단독 광의어(예: 단독 "암", 단독
# "반도체")는 제외하고 공고 제목에서 의미가 분명한 도메인 용어 위주로 확장한다.
INTEREST_KEYWORDS: dict[str, List[str]] = {
    "AI": [
        "ai", "인공지능", "artificial intelligence", "머신러닝", "딥러닝", "기계학습",
        "지능형", "자연어", "컴퓨터비전", "자율주행", "예측모델", "nlp", "챗봇",
    ],
    "의료": [
        "의료", "보건", "헬스", "health", "병원", "임상", "진단", "바이오", "제약", "신약",
        "의약", "헬스케어", "의료기기", "디지털치료", "유전체", "게놈", "정밀의료", "재활",
        "돌봄", "백신", "항체", "항암", "종양", "폐암", "유방암", "위암", "방사선", "병리",
        "영상의학", "원격의료", "비대면진료", "치매", "간호", "진료", "줄기세포", "면역",
        "감염병", "의생명", "재생의료", "뇌질환", "뇌과학",
    ],
    "디지털": ["디지털", "digital", "ict", "정보통신", "소프트웨어", "sw융합", "dx", "전산화"],
    "파운데이션모델": [
        "파운데이션", "foundation model", "거대언어", "llm", "sllm", "생성형", "생성 ai",
        "초거대", "generative", "멀티모달",
    ],
    "AI반도체": ["ai반도체", "ai 반도체", "npu", "뉴로모픽", "pim", "신경망처리", "온디바이스ai"],
    "데이터": ["빅데이터", "학습데이터", "데이터셋", "데이터 구축", "데이터바우처", "마이데이터"],
}

_HTML_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")
_DATE = re.compile(r"(\d{4})[.\-/](\d{1,2})[.\-/](\d{1,2})")


def strip_html(text: Optional[str]) -> Optional[str]:
    """간단한 HTML 태그 제거 + 공백 정리. (bs4 의존성 없이 요약 정제용)"""
    if not text:
        return None
    cleaned = _HTML_TAG.sub(" ", text)
    cleaned = (
        cleaned.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&nbsp;", " ")
    )
    cleaned = _WS.sub(" ", cleaned).strip()
    return cleaned or None


def parse_kdate(raw: Optional[str]) -> Optional[datetime]:
    """한국 공고에서 흔한 날짜 표기를 datetime(naive)으로 파싱. 실패 시 None.

    지원 예: "2026-07-24", "2026-07-24 14:49:41", "2026.07.24", "2026/8/14".
    naive UTC 규약과 동일하게 tz 없는 datetime을 반환(공고 날짜는 로컬 날짜 수준으로만 사용).
    """
    if not raw:
        return None
    raw = raw.strip()
    if not raw:
        return None
    # 기관 게시판은 "2026. 07. 24"처럼 구분자 뒤에 공백을 넣기도 한다.
    raw = re.sub(r"\s*([./-])\s*", r"\1", raw)
    try:
        return datetime.fromisoformat(raw)
    except ValueError:
        pass
    m = _DATE.search(raw)
    if not m:
        return None
    year, month, day = (int(g) for g in m.groups())
    try:
        return datetime(year, month, day)
    except ValueError:
        return None


def parse_epoch_millis(raw: Any) -> Optional[datetime]:
    """epoch 밀리초를 KST 벽시계 기준 naive datetime으로. 실패 시 None.

    IRIS 전체공고 목록(`retrieveBsnsAncmList.do`)의 ``ancmDe``가 이 형식이다
    (예: 1784991600000 → 2026-07-26 00:00 KST). UTC로 읽으면 하루 전 15:00이
    되어 공고일이 하루 밀리므로 KST로 환산한 뒤 tz를 떼어낸다.
    """
    if raw is None or isinstance(raw, bool):
        return None
    try:
        millis = int(raw)
    except (TypeError, ValueError):
        return None
    # 초 단위 값이나 비정상적으로 작은/큰 값은 날짜로 보지 않는다(1990~2100 범위).
    if not (631_152_000_000 <= millis <= 4_102_444_800_000):
        return None
    try:
        return datetime.fromtimestamp(millis / 1000, _KST).replace(tzinfo=None)
    except (OverflowError, OSError, ValueError):
        return None


def parse_kdate_or_millis(raw: Any) -> Optional[datetime]:
    """문자열 날짜와 epoch 밀리초를 모두 받아 파싱한다.

    IRIS는 엔드포인트마다 ``ancmDe``를 "2026-07-24"(문자열) 또는
    1784991600000(밀리초)으로 내려주므로 양쪽을 함께 처리한다.
    """
    if isinstance(raw, str):
        return parse_kdate(raw)
    return parse_epoch_millis(raw)


def deadline_from_period(period: Optional[str]) -> Optional[datetime]:
    """"시작 ~ 종료" 결합 문자열에서 종료(마감)일을 뽑는다.

    기업마당 `reqstBeginEndDe`(예: "2026-07-24 ~ 2026-08-14")용.
    "상시", "예산 소진시" 등 파싱 불가 문자열은 None.
    """
    if not period:
        return None
    parts = re.split(r"~|∼|～|-{2,}|—", period)
    # 마지막 조각을 마감일 후보로 (양쪽에 날짜가 있으면 종료가 마감)
    for candidate in reversed(parts):
        dt = parse_kdate(candidate)
        if dt is not None:
            return dt
    return None


def extract_keyword_tags(text: Optional[str]) -> List[str]:
    """제목/해시태그 등에서 관심분야 태그를 추출(중복 제거, 정의 순서 유지)."""
    if not text:
        return []
    haystack = text.lower()
    tags: List[str] = []
    for tag, keywords in INTEREST_KEYWORDS.items():
        if any(kw in haystack for kw in keywords):
            tags.append(tag)
    return tags
