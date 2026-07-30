"""릴리즈 노트 (사용자 안내용 단일 출처).

포맷은 사실상 표준인 **Keep a Changelog**(https://keepachangelog.com) + **유의적 버전
관리(SemVer, https://semver.org)** 를 따른다.
  - `Added` 새 기능 / `Changed` 기존 동작 변경 / `Fixed` 버그 수정 / `Removed` 제거
  - MAJOR.MINOR.PATCH — 기능 추가는 MINOR, 버그 수정만이면 PATCH

`/releases` 화면과 저장소의 `CHANGELOG.md`가 이 표를 함께 근거로 삼는다.
버전을 추가하면 여기 맨 위에 넣고 `CHANGELOG.md`에도 같은 항목을 적는다
(둘의 버전 목록이 어긋나면 테스트가 잡는다).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List


@dataclass(frozen=True)
class Release:
    version: str
    date: str                                    # YYYY-MM-DD
    summary: str                                 # 한 줄 요약
    added: List[str] = field(default_factory=list)
    changed: List[str] = field(default_factory=list)
    fixed: List[str] = field(default_factory=list)

    @property
    def sections(self) -> List[tuple[str, List[str]]]:
        """(구분 라벨, 항목들) — 비어 있는 구분은 건너뛴다."""
        return [
            (label, items)
            for label, items in (("추가", self.added), ("변경", self.changed), ("수정", self.fixed))
            if items
        ]


#: 최신 버전이 맨 앞. 사용자에게 보이는 순서와 같다.
RELEASES: List[Release] = [
    Release(
        version="0.4.0",
        date="2026-07-29",
        summary="기관(전문기관) 필터 추가",
        added=[
            "«기관» 필터를 새로 넣었습니다. 한국연구재단·중소기업기술정보진흥원·"
            "한국보건산업진흥원·과학치안진흥센터처럼 사업을 관리·주관하는 전문기관으로 "
            "공고를 걸러 볼 수 있습니다(109개 기관).",
        ],
        changed=[
            "«부처» 필터는 실제 부처(과학기술정보통신부 등)만 그대로 둡니다. 전문기관은 "
            "부처 산하 기관이라 한 목록에 섞으면 무엇을 고르는지 알기 어려워, 별도 필터로 "
            "나눴습니다. 두 필터의 설명은 각 드롭다운에 마우스를 올리면 나옵니다.",
            "나라장터 발주기관(지자체·병원·학교 등 935종)은 수가 너무 많아 기관 목록에서 "
            "제외했습니다. 검색창으로는 그대로 찾을 수 있습니다.",
        ],
    ),
    Release(
        version="0.3.0",
        date="2026-07-29",
        summary="사용 안내 페이지 신설 · 목록에 원본 상세정보 표시 · 필터 토글",
        added=[
            "«수집 범위 안내» 페이지 — 어떤 소스를 수집하고, 어떤 곳은 왜 수집하지 못하며, "
            "따라서 직접 확인해야 하는 사이트가 어디인지 정리했습니다. 상단 제목 옆 «📖 안내» 버튼.",
            "공고 제목 아래에 원본 API 상세정보를 작은 글씨로 표시 — 소스에 따라 접수기간·"
            "지원대상·지원분야·신청방법·추정가격·개찰일시·담당자가 나옵니다. "
            "요약이 없던 나라장터 공고도 이제 목록에서 내용을 알 수 있습니다.",
            "릴리즈 노트 페이지(이 화면). 화면 맨 아래 버전 번호에서 들어올 수 있습니다.",
            "「유사과제 더보기」 화면 맨 위에 분석 방식 설명과 신뢰도 주의 안내를 추가했습니다.",
        ],
        changed=[
            "원클릭 필터 칩을 다시 누르면 해제됩니다. 이전에는 켜기만 되고 끄려면 "
            "«초기화»로 다른 필터까지 함께 날려야 했습니다.",
            "상단 «DeepScope 공고 허브» 제목을 키우고, 눌러서 공고 목록으로 돌아올 수 있게 했습니다.",
            "「유사과제」 버튼을 「유사과제 더보기」로 이름을 바꾸고 공고 제목 옆으로 옮겼습니다. "
            "기존 위치(맨 끝)에서는 태그·기관명 뒤에 묻혀 잘 보이지 않았습니다.",
        ],
    ),
    Release(
        version="0.2.1",
        date="2026-07-29",
        summary="컨테이너 배포 시 수집 데이터가 유실되던 문제 수정",
        fixed=[
            "Docker로 배포할 때 SQLite 파일이 영속 볼륨 밖에 만들어져, 다시 빌드하면 "
            "수집한 공고가 모두 사라질 수 있던 문제를 고쳤습니다.",
        ],
    ),
    Release(
        version="0.2.0",
        date="2026-07-29",
        summary="IRIS 수집 누락 해소 · NTIS 유사과제 분석 · 보드 UI 개편",
        added=[
            "「유사과제」 — 공고 키워드로 NTIS 국가R&D 과제·논문·특허와 수행기관 실적을 조회합니다.",
            "헬스체크 대시보드 — 소스별 수집 성공/실패, 마지막 수집 시각, 마감일 확보율.",
            "관심 공고(★ 북마크), CSV 내보내기, 부처·신규 등록일 필터, 페이지네이션.",
        ],
        changed=[
            "공고 목록을 표에서 카드형으로 바꿨습니다. 좌측에 D-day를 큰 글씨로 두고 "
            "마감 임박 구간별로 묶어, 급한 공고가 먼저 눈에 들어옵니다.",
        ],
        fixed=[
            "IRIS 접수예정 공고가 전량 누락되던 문제 — 수집 엔드포인트를 전체공고 목록으로 "
            "교체했습니다(문체부·산업부 계열 정책지정공모도 함께 복구).",
            "한 공고에 세부과제가 여러 건 걸린 경우 1건만 남고 나머지가 사라지던 문제와, "
            "그 탓에 마감일이 틀리게 표시되던 문제를 고쳤습니다(21건 → 32건).",
            "인증키가 로그와 알림 메시지에 남을 수 있던 문제를 막았습니다.",
        ],
    ),
    Release(
        version="0.1.0",
        date="2026-07-28",
        summary="첫 내부 배포 — 공고 수집·게시판·정기 수집",
        added=[
            "IRIS·기업마당·나라장터·한국보건산업진흥원 4개 소스 자동 수집(중복 제거 포함).",
            "공고 게시판 — 유형·출처·관심분야 태그·마감임박 필터, 검색, 마감/최신 정렬.",
            "정기 수집 스케줄러와 실패 알림, Docker 배포 구성.",
        ],
    ),
]

#: 현재 버전 — 화면 하단과 FastAPI 앱 버전에 함께 쓴다.
CURRENT_VERSION = RELEASES[0].version
