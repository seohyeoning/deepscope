"""수집 대상·미수집 소스 카탈로그 (사용자 안내용 단일 출처).

이 표가 존재하는 이유: DeepScope는 **모든 공고를 담지 못한다.** 어떤 기관은 robots.txt가
전면 차단이고, 어떤 기관은 공고용 API가 아예 없다. 그걸 사용자에게 알리지 않으면
"여기 없으면 없는 것"으로 오해해 실제 공고를 놓친다 — 수집 누락보다 나쁜 실패다.

`/guide` 화면과 배포용 문서(`README_USER.md`)가 이 표를 함께 근거로 삼는다.
소스를 추가·제거하면 여기만 고치면 되고, 문서와의 동기화는 테스트가 검증한다.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional


@dataclass(frozen=True)
class CollectedSource:
    """자동 수집 중인 소스."""

    name: str
    org: str
    method: str          # 수집 방식(API / 웹 목록)
    scope: str           # 실제로 담는 범위
    site: str            # 원본 사이트
    caveat: str = ""     # 이 소스에서도 놓칠 수 있는 부분


@dataclass(frozen=True)
class MissingSource:
    """수집하지 못하는(또는 하지 않는) 소스 — 사용자가 직접 봐야 하는 곳."""

    name: str
    org: str
    site: str
    reason: str          # 왜 수집하지 못하는지
    matters: str         # 왜 그래도 챙겨봐야 하는지


#: 자동 수집 중 — `runner.build_default_runner`가 조립하는 어댑터와 1:1로 맞춘다.
COLLECTED: List[CollectedSource] = [
    CollectedSource(
        name="IRIS",
        org="범부처통합연구지원시스템 (과기부 등 다수 부처)",
        method="공식 목록 API",
        scope="접수중·접수예정 R&D 신규과제 공고 전량",
        site="https://www.iris.go.kr",
        caveat="한 공고에 세부과제가 여러 건 걸려 있으면 목록 API가 대표 1건의 이름만 "
               "주고 나머지는 개수로만 알려 준다. 세부과제명 전체는 원문 링크에서 확인해야 한다.",
    ),
    CollectedSource(
        name="기업마당",
        org="중소벤처기업부 (bizinfo)",
        method="기업마당 공개 API",
        scope="중앙·지자체·공공기관 비R&D 지원사업",
        site="https://www.bizinfo.go.kr",
        caveat="현재 최근 등록분 위주로 가져온다(전체 페이지 순회 미적용). "
               "기업마당 자체가 중기부 관할 위주라 과기부·산업부·복지부 사업은 여기서 잘 안 뜬다.",
    ),
    CollectedSource(
        name="나라장터",
        org="조달청 (g2b)",
        method="공공데이터포털 입찰공고정보 API",
        scope="물품·용역·공사·외자 입찰공고 (실증·데이터구축·시스템 구축형 과제 포착)",
        site="https://www.g2b.go.kr",
        caveat="실행 시점 기준 최근 등록분을 받아온다. 오래된 공고는 담기지 않는다.",
    ),
    CollectedSource(
        name="한국보건산업진흥원",
        org="KHIDI (보건복지부 계열)",
        method="웹 목록 수집 (robots 허용 범위)",
        scope="보건·의료 사업공고",
        site="https://www.khidi.or.kr",
        caveat="원본이 마감일을 구조화해 제공하지 않아, 제목에서 날짜를 읽어낼 수 있을 때만 "
               "마감일이 채워진다. 마감일이 «—» 인 건은 원문을 직접 확인해야 한다.",
    ),
    CollectedSource(
        name="SMTECH",
        org="중소기업기술개발사업 종합관리시스템 (중소벤처기업부)",
        method="웹 목록 수집 (robots 허용 범위)",
        scope="중소기업 R&D 사업공고",
        site="https://www.smtech.go.kr",
    ),
    CollectedSource(
        name="중소기업기술정보진흥원",
        org="TIPA (중소벤처기업부)",
        method="웹 목록 수집 (robots 허용 범위)",
        scope="TIPA 자체 모집·지원 공지",
        site="https://www.tipa.or.kr",
        caveat="R&D 지원사업 원문은 SMTECH에서 별도로 수집한다.",
    ),
    CollectedSource(
        name="과학기술사업화진흥원",
        org="COMPA (과학기술정보통신부)",
        method="웹 목록 수집 (robots 허용 범위)",
        scope="과학기술 사업화 사업공고",
        site="https://www.compa.re.kr",
    ),
    CollectedSource(
        name="한국에너지기술평가원",
        org="KETEP (산업통상자원부)",
        method="웹 목록 수집",
        scope="에너지 R&D 사업공고·수요조사",
        site="https://www.ketep.re.kr",
    ),
    CollectedSource(
        name="식품의약품안전처",
        org="MFDS",
        method="웹 목록 수집 (robots 허용 범위)",
        scope="식약처 공고 게시판",
        site="https://www.mfds.go.kr",
        caveat="행정 공고도 포함되므로 관심분야 태그와 검색 필터를 함께 사용해야 한다.",
    ),
    CollectedSource(
        name="K-Startup",
        org="창업진흥원 (중소벤처기업부)",
        method="공공데이터포털 공식 API",
        scope="창업·사업화 지원사업 공고",
        site="https://www.k-startup.go.kr",
        caveat="해당 API 활용신청 후 K-Startup 전용 인증키가 설정된 환경에서만 수집한다.",
    ),
]

#: 수집하지 못하는 소스 — **사용자가 직접 봐야 하는 사이트**.
#: robots.txt가 전면 차단(`Disallow: /`)인 곳은 사용자 결정에 따라 크롤링하지 않는다.
MISSING: List[MissingSource] = [
    MissingSource(
        name="NTIS 국가R&D통합공고",
        org="국가과학기술지식정보서비스",
        site="https://www.ntis.go.kr",
        reason="robots.txt가 전면 차단(Disallow: /)이라 크롤링하지 않는다. NTIS가 제공하는 "
               "OpenAPI는 **선정이 끝난 과제** 정보만 담고 있어 접수마감일·신청링크가 없다 "
               "(그래서 공고 수집엔 쓸 수 없고, 「유사과제 더보기」 분석에만 쓴다).",
        matters="IRIS와 게시 시점이 달라, IRIS에 아직 안 뜬 공고가 여기 먼저 올라올 수 있다.",
    ),
    MissingSource(
        name="HTdream",
        org="보건의료기술종합정보시스템 (보건복지부 R&D)",
        site="https://www.htdream.kr",
        reason="robots.txt 전면 차단으로 크롤링하지 않는다. 공고용 공개 API도 없다.",
        matters="복지부 R&D 통합공고의 실질 게시처다. 의료 AI 과제가 여기서 먼저 뜨는 경우가 있다.",
    ),
    MissingSource(
        name="KMDF",
        org="범부처전주기의료기기연구개발사업단",
        site="https://www.kmdf.org",
        reason="robots.txt 전면 차단으로 크롤링하지 않는다.",
        matters="소프트웨어 의료기기(SaMD)·AI 의료기기·의료로봇 R&D. "
                "IRIS에 올라오지 않는 자체 공고가 존재한다.",
    ),
    MissingSource(
        name="IITP",
        org="정보통신기획평가원 (과기부 ICT R&D 전담)",
        site="https://www.iitp.kr",
        reason="robots.txt 전면 차단으로 크롤링하지 않는다.",
        matters="AI·엣지AI·AI반도체(K-클라우드·뉴로모픽·PIM)·양자·6G R&D의 주 게시처다. "
                "다만 대부분은 IRIS에도 함께 올라온다.",
    ),
    MissingSource(
        name="NIPA · NIA / AI Hub",
        org="정보통신산업진흥원 · 한국지능정보사회진흥원",
        site="https://www.nipa.kr",
        reason="개별 연동 미구현(백로그).",
        matters="AI 바우처(지원대상에 의료기관 포함)·AI 학습용 데이터 구축 사업. "
                "R&D가 아니어서 IRIS에 뜨지 않는다.",
    ),
    MissingSource(
        name="AICA",
        org="인공지능산업융합사업단 (광주)",
        site="https://www.aica-gj.kr",
        reason="개별 연동 미구현(백로그). 일부 공고는 기업마당에 함께 올라와 잡히지만, "
               "사업단 자체 공고는 여기 사이트가 원본이다.",
        matters="AI 특화 사업단이라 의료 AI와 겹치는 공고가 많다. 광주 AI 창업캠프 입주기업 모집, "
                "AI 데이터센터 컴퓨팅 자원 이용자 모집 등 자체 공고가 상시로 올라온다.",
    ),
    MissingSource(
        name="지자체·지역 진흥원",
        org="경기도경제과학진흥원(GBSA)·서울경제진흥원(SBA)·지역 TP 등",
        site="https://www.gbsa.or.kr",
        reason="기관마다 사이트 구조가 달라 개별 연동 미구현(백로그). "
               "일부는 기업마당에 함께 올라온다.",
        matters="«2026 경기도 의료AI산업 협력지원» 같은 지역 특화 사업은 지자체 공고가 원본이다. "
                "누락 위험이 가장 큰 구간이다.",
    ),
]


def find_missing(name: str) -> Optional[MissingSource]:
    """이름으로 미수집 소스를 찾는다(문서·화면 상호 검증용)."""
    for source in MISSING:
        if source.name == name:
            return source
    return None
