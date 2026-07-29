"""공고 목록에 곁들일 **상세정보** 추출.

각 어댑터는 원본 API 응답을 `ProjectNotice.raw_json`에 그대로 보존한다. 목록 화면은
그중 제목·요약·기관·마감일만 쓰고 있는데, 실제로 "지원할지 말지"를 가르는 값(접수기간·
지원대상·추정가격·담당자 등)이 원본에는 이미 들어 있다. 추가 네트워크 호출 없이 그
값들을 뽑아 제목 아래 한 줄로 붙이는 것이 이 모듈의 역할이다.

소스별로 필드 이름이 완전히 다르므로 추출기를 소스마다 따로 둔다. 순수 함수라
오프라인에서 테스트할 수 있다.
"""
from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional, Tuple

from .models import ProjectNotice

#: (라벨, 값) 쌍. 값은 이미 사람이 읽을 형태로 다듬어진 문자열이다.
DetailPair = Tuple[str, str]

#: 원본 API가 "값 없음"을 표현하는 방식들.
#: 나라장터(g2b)는 JSON null이 아니라 **문자열 "None"** 을 실어 보낸다(실측:
#: `bdgtAmt`·`srvceDivNm`). 이걸 걸러내지 않으면 화면에 "예산 None"이 찍힌다.
_EMPTY = {"", "-", "none", "null", "nan", "0000-00-00"}


def _clean(value: Any) -> Optional[str]:
    """빈 값·플레이스홀더를 걸러 사람이 읽을 문자열만 남긴다."""
    if value is None:
        return None
    text = str(value).strip()
    if not text or text.lower() in _EMPTY:
        return None
    return text


def _won(value: Any) -> Optional[str]:
    """금액(원 단위 문자열/숫자) → "3,530만원" / "12.4억원" 같은 한국식 표기.

    나라장터 추정가격은 자릿수가 커서(예: 35302491) 원 단위로 찍으면 읽히지 않는다.
    """
    text = _clean(value)
    if text is None:
        return None
    try:
        amount = int(float(text.replace(",", "")))
    except (TypeError, ValueError):
        return None
    if amount <= 0:
        return None
    if amount >= 100_000_000:
        return f"{amount / 100_000_000:,.1f}억원"
    if amount >= 10_000:
        return f"{amount // 10_000:,}만원"
    return f"{amount:,}원"


def _when(value: Any) -> Optional[str]:
    """"2026-08-05 11:00:00" → "08.05 11:00" (초·연도는 목록에서 군더더기)."""
    text = _clean(value)
    if text is None:
        return None
    body = text.replace("/", "-").replace(".", "-")
    parts = body.split()
    day = parts[0].split("-")
    if len(day) < 3:
        return text
    stamp = f"{day[1].zfill(2)}.{day[2].zfill(2)}"
    if len(parts) > 1 and ":" in parts[1]:
        stamp += " " + ":".join(parts[1].split(":")[:2])
    return stamp


def _period(raw: Dict[str, Any], start_key: str, end_key: str) -> Optional[str]:
    """시작·종료 필드를 "06.17 ~ 07.30" 형태로 합친다(한쪽만 있어도 표기)."""
    start, end = _when(raw.get(start_key)), _when(raw.get(end_key))
    if start and end:
        return f"{start} ~ {end}"
    if end:
        return f"~ {end}"
    return f"{start} ~" if start else None


def _iris(raw: Dict[str, Any]) -> List[DetailPair]:
    """IRIS 전체공고 목록 응답.

    요약(`summary`)에 이미 부처·세부분야·사업명이 들어가므로 여기서는 겹치지 않는
    값만 뽑는다.
    """
    pairs: List[DetailPair] = []
    period = _period(raw, "rcveStrDtMain", "rcveEndDtMain")
    if period:
        pairs.append(("접수", period))
    # 목록 API는 세부과제가 여러 건이어도 대표 1건의 이름만 준다(나머지는 개수만).
    # 몇 건인지가 "이 공고가 얼마나 큰지"의 유일한 단서라 노출한다.
    count = _clean(raw.get("pbofrFildNmCnt"))
    if count and count != "0":
        pairs.append(("세부과제", f"{count}건"))
    for label, key in (("제출서류", "rcvePldocTpSeNm"), ("공고번호", "ancmNo")):
        value = _clean(raw.get(key))
        if value:
            pairs.append((label, value))
    return pairs


def _bizinfo(raw: Dict[str, Any]) -> List[DetailPair]:
    """기업마당 지원사업 API. 요약은 사업 개요 본문이라 아래 값과 겹치지 않는다."""
    pairs: List[DetailPair] = []
    period = _clean(raw.get("reqstBeginEndDe"))
    if period:
        pairs.append(("신청", period))
    target = _clean(raw.get("trgetNm"))
    if target:
        pairs.append(("지원대상", target))
    # 지원분야는 대분류 > 중분류 2단으로 온다("기술" > "공동기술개발").
    large = _clean(raw.get("pldirSportRealmLclasCodeNm"))
    middle = _clean(raw.get("pldirSportRealmMlsfcCodeNm"))
    realm = " > ".join(p for p in (large, middle) if p)
    if realm:
        pairs.append(("지원분야", realm))
    how = _clean(raw.get("reqstMthPapersCn"))
    if how:
        pairs.append(("신청방법", how))
    return pairs


def _narajangteo(raw: Dict[str, Any]) -> List[DetailPair]:
    """나라장터 입찰공고.

    이 소스는 어댑터가 `summary`를 채우지 않아(원본에 사업 개요 필드가 없다) 목록에서
    제목 말고는 아무 정보가 없다. 보유 공고의 대부분을 차지하므로 여기서 뽑는 값이
    사실상 유일한 판단 근거가 된다.
    """
    pairs: List[DetailPair] = []
    # 추정가격이 사업 규모의 1차 지표다. 없을 때만 배정예산으로 대체한다
    # (둘은 대개 비슷한 값이라 나란히 찍으면 줄만 길어진다).
    price = _won(raw.get("presmptPrce"))
    if price:
        pairs.append(("추정가격", price))
    else:
        budget = _won(raw.get("asignBdgtAmt")) or _won(raw.get("bdgtAmt"))
        if budget:
            pairs.append(("배정예산", budget))
    for label, key in (("입찰마감", "bidClseDt"), ("개찰", "opengDt")):
        stamp = _when(raw.get(key))
        if stamp:
            pairs.append((label, stamp))
    method = " · ".join(
        p for p in (_clean(raw.get("cntrctCnclsMthdNm")), _clean(raw.get("bidMethdNm"))) if p
    )
    if method:
        pairs.append(("계약", method))
    officer = _clean(raw.get("ntceInsttOfclNm"))
    if officer:
        tel = _clean(raw.get("ntceInsttOfclTelNo"))
        pairs.append(("담당", f"{officer} {tel}" if tel else officer))
    return pairs


#: 소스명 → 추출기. 등록되지 않은 소스(예: KHIDI는 원본에 제목·링크·게시일만 있다)는
#: 상세정보 없이 지나간다.
_EXTRACTORS: Dict[str, Callable[[Dict[str, Any]], List[DetailPair]]] = {
    "IRIS": _iris,
    "기업마당": _bizinfo,
    "나라장터": _narajangteo,
}

#: 목록 한 줄에 넣을 최대 항목 수. 넘치면 줄이 길어져 오히려 안 읽힌다.
MAX_PAIRS = 4


def notice_details(notice: ProjectNotice, *, limit: int = MAX_PAIRS) -> List[DetailPair]:
    """공고 1건의 상세정보 (라벨, 값) 목록. 원본이 없으면 빈 리스트.

    이미 수집해 둔 `raw_json`만 읽으므로 네트워크 호출이 없다(목록 렌더링 비용 0).
    """
    raw = notice.raw_json
    if not isinstance(raw, dict) or not raw:
        return []
    extractor = _EXTRACTORS.get(notice.source)
    if extractor is None:
        return []
    pairs = extractor(raw)
    # 기관명이 meta 줄에 이미 찍히므로 같은 값을 반복하지 않는다.
    agency = (notice.agency or "").strip()
    pairs = [(label, value) for label, value in pairs if value != agency]
    return pairs[:limit]
