from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SourceConfig:
    name: str
    category: str
    url: str
    notes: str


INITIAL_SOURCES = [
    SourceConfig(
        name="IRIS",
        category="R&D",
        url="https://www.iris.go.kr",
        notes="R&D 과제 공고의 핵심 출처로 우선 모니터링합니다.",
    ),
    SourceConfig(
        name="NIPA",
        category="non-R&D",
        url="https://www.nipa.kr",
        notes="비R&D 공고의 주요 출처입니다.",
    ),
    SourceConfig(
        name="보건복지부",
        category="R&D",
        url="https://www.mohw.go.kr",
        notes="보건의료 관련 공고가 자주 올라오는 기관입니다.",
    ),
    SourceConfig(
        name="한국보건산업진흥원",
        category="non-R&D",
        url="https://www.khidi.or.kr",
        notes="보건산업 관련 사업 공고를 확인합니다.",
    ),
    SourceConfig(
        name="한국연구재단",
        category="R&D",
        url="https://www.nrf.re.kr",
        notes="연구사업 및 과제 공고를 확인합니다.",
    ),
    SourceConfig(
        name="중소벤처기업부",
        category="non-R&D",
        url="https://www.mss.go.kr",
        notes="기술개발/사업화 공고를 보조적으로 확인합니다.",
    ),
]
