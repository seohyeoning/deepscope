# DeepScope 아키텍처 (확정 설계 v0.1)

> 소스 조사 상세는 [sources_research.md](sources_research.md) 참고.

## 1. 목표
한국의 R&D·non-R&D 공고를 한 시스템에서 **누락 없이·정확한 링크로** 모아 보는 사내용 프로젝트 허브.
의료 AI를 중심으로 AI·의료·디지털·파운데이션 모델·AI반도체까지 확장.

## 2. 우선순위 (설계 판단 기준)
1. 정확성·누락 방지 — 결정론적 중복제거, 저장 시점 upsert, 소스별 실패 감지.
2. 정확한 링크 + 마감일 — 원문은 저장·재배포하지 않고 **링크만** 노출.
3. 탐색성 — 카테고리(R&D/non-R&D)·기관·태그·마감임박 필터.
4. 운영 안정성 — 정기 수집, 실패 알림, 로그.
5. 확장성 — 소스 추가가 쉬운 어댑터 구조, 이후 AI 추천.

## 3. 파이프라인
```
[Source Adapters]  →  [Normalizer]  →  [Collector/Orchestrator]  →  [SqliteRepository]
  API / RSS / HTML     RawNotice →         소스별 격리 실행·런 기록      upsert(dedup_key)
  (기관별 플러그인)     ProjectNotice                                    PRIMARY KEY로 중복 차단
                                                                              │
                                          [Scheduler] ──drives──┘             ▼
                                                                       [API + Web Board]
                                                                       필터/마감일/링크
```

## 4. 모듈 구성 (현재/예정)
| 모듈 | 상태 | 책임 |
|------|------|------|
| `models.py` | ✅ | `ProjectNotice`(도메인). dedup_key·마감일·기관·first/last_seen·raw_json 포함 |
| `core/storage.py` | ✅ | `SqliteRepository` — upsert(중복 차단)·조회. 커넥션은 작업 단위로 오픈(스레드 안전) |
| `core/config.py` | ✅ | 환경변수 기반 설정 (storage_path, refresh_interval_hours, host/port) |
| `core/parser.py` | ✅(골격) | 원시 텍스트 → 정규화 유틸 (수집 어댑터에서 확장 예정) |
| `service.py` | ✅ | 게시판 조회/필터/정렬. 저장은 upsert에 위임 |
| `sources.py` | ✅(메타) | 소스 등록 메타데이터. 어댑터 연결은 Phase 2~ |
| `collector.py` | ✅(골격) | 소스 → ProjectNotice 변환. 실제 fetch는 어댑터에서 |
| `scheduler.py` | ✅(골격) | 데모 시드. 실제 스케줄링은 Phase 5 |
| `app.py` | ✅ | FastAPI: `/health`, `/api/notices`, `/`. UI는 Phase 4 |

## 5. 중복 제거 규약
- **1차 키**: 원문 URL을 정규화(소문자·후행 슬래시 제거)한 뒤 `sha1` → `dedup_key`(PRIMARY KEY).
- **결정론성**: 파이썬 내장 `hash()`는 실행마다 값이 바뀌므로 금지. `hashlib.sha1` 사용.
- **저장 시점 차단**: `INSERT ... ON CONFLICT(dedup_key) DO UPDATE` — 재수집은 삽입이 아니라 갱신.
- **시간 규약**: 모든 datetime은 UTC-naive로 통일(naive/aware 혼용 정렬 오류 방지).

## 6. 수집 전략 요약 (상세는 sources_research.md)
- 방법 우선순위: **API > RSS > 스크래핑**.
- IRIS는 **전체공고 목록 + `rcveStt`(진행중·예정) 필터**로 수집한다. 접수현황 엔드포인트는 접수예정·정책지정공모를 누락하므로 쓰지 않는다(2026-07-29 실측, [phase1_source_verification.md](phase1_source_verification.md) 2-1 참고).
- API 우선 3종: 기업마당(bizinfo)·K-Startup·나라장터(g2b 입찰) — 공공데이터포털 인증키 필요(미발급 상태).
- 크롤링 대상: IRIS·NTIS 통합공고·IITP·KHIDI·HTdream·KMDF·지자체. (NTIS OpenAPI는 **시차 때문이 아니라 공고 데이터 자체가 없어서** 공고 수집에 부적합 — 2026-07-29 실측, [sources_research.md](sources_research.md) 참고. 공고는 통합공고 페이지 크롤링)
- 주기: API 6시간 / 크롤링 12시간 / 마감임박 알림 매일 1회.

## 6-1. 분석 계층 (`src/deepscope/insights/`) — 수집과 분리

NTIS OpenAPI는 공고가 아니라 **이미 선정된 과제·기관·성과 메타**를 준다. 따라서 수집
파이프라인(`runner.py`)이 아니라 **온디맨드 조회 계층**으로 붙인다. 74만 건 과제 DB를
통째로 긁을 이유가 없고, 사용자가 공고를 열었을 때 필요한 만큼만 부른다.

| 모듈 | NTIS 서비스 | 엔드포인트 | 형식 | 용도 |
|---|---|---|---|---|
| `ntis_client` | 공통 | — | — | 인증·요청·**30 TPS 레이트리밋** |
| `project_search` | ① 과제검색 | `public_project` | XML | 공고 제목 → 과제(`pjtId`) 연결 |
| `agency_status` | ③ 수행기관 R&D현황 | `orgRndInfo` | XML | 경쟁기관 추적 |
| `related_content` | ⑧ 연관 컨텐츠 | `ConnectionContent` | JSON | 유사 과제·논문·특허·보고서 |
| `notice_insights` | (조립) | — | — | 공고 1건 → 위 셋을 엮은 결과 |
| `cache` | — | — | — | SQLite TTL 캐시(기본 24h) |
| `exposure` | — | — | — | **대외용 노출 허용 항목 화이트리스트** |

체인: `공고 제목 → 핵심어 추출 → ①과제검색(RANK/DESC) → 대표 과제 → ⑧연관컨텐츠 + ③기관현황`

- 화면: 목록 각 행의 **[유사과제]** 링크 → `GET /insights/{dedup_key}` (`web.render_insights`).
- **부분 실패 허용**: NTIS 호출 하나가 죽어도 나머지는 렌더하고 사유만 `errors`에 남긴다.
- 정렬은 반드시 **`RANK/DESC`(검색 랭킹)**. `DATE/DESC`로 뽑으면 검색어와 무관한 최신 과제가 1위로 온다.
- 연관컨텐츠는 모든 과제에 대해 미리 계산돼 있지 않다 → 상위 후보 3건까지 순회하며 결과가 있는 첫 과제를 대표로 삼고, 나머지는 "다른 후보 과제"로 함께 보여 사용자가 판단하게 한다.
- 캐시 없이는 페이지당 5~7회 NTIS 호출(수 초)이 발생한다. 캐시 적중 시 1000배 이상 빠르다.

- 세 서비스 모두 **하나의 통합인증키**(`DEEPSCOPE_NTIS_KEY`)로 동작한다(2026-07-29 실측).
- ⑧은 입력이 **과제고유번호**라 공고에서 바로 못 부른다: 공고 → ①과제검색으로 `pjtId` 확보 → ⑧ 호출.
- ⑧의 제목 필드는 collection마다 다르다: `project`→`KOR_PJT_NM`, `paper`→`PAPER_NM`,
  `patent`→`IPR_INVENTION_NM`, `researchreport`→`KOR_RPT_TITLE_NM`.
- ③ 실제 응답 태그는 매뉴얼 오타 그대로 `rndKorKeword`/`rndEngKeword`(y 누락)다. 파서가 양쪽을 받는다.
- 🚨 ③의 **연구비(`rndBudget`·`govBudget`)는 대외 노출 금지 항목**이다. 게시판 렌더 전에
  `exposure.public_agency_status()`를 통과시키고, `assert_no_restricted_fields()`로 안전망을 건다.
- 🚨 ①의 **사업자등록번호**도 노출 금지다. ③이 통계를 주려면 이 번호가 필요하므로
  내부 연결용으로만 보관하고 화면에는 찍지 않는다(테스트로 고정).
- 🔒 **인증키는 전부 URL 쿼리 파라미터**(`apprvKey`·`serviceKey`·`crtfcKey`)로 들어간다.
  따라서 (1) `httpx` 로거를 WARNING으로 낮춰 요청 URL 로깅을 막고(`app.py`),
  (2) 예외 메시지는 `runner.redact_secrets()`로 마스킹한다. 둘 다 로그·Slack 유출 방지용이다.

## 7. 구현 로드맵
- **Phase 0 — 기반 정비** ✅ (완료): 결정론적 dedup, 저장 시 upsert, SQLite 전환, 마감일·기관 필드, datetime 수정, requirements 정비.
- **Phase 1 — 소스 검증** ✅ (완료): API 스키마·크롤 구조·robots 웹 조사 완료. 상세는 [phase1_source_verification.md](phase1_source_verification.md). 핵심: **IRIS는 robots 허용 + 키 불필요 → 키 없이도 첫 수집 착수 가능**. NTIS·IITP·HTdream은 robots 전면 차단(→IRIS 커버/개방셋 우회). non-R&D API 3종은 인증키 발급 대기.
- **Phase 2 — 첫 실 수집 E2E**: **IRIS 크롤러**(키 불필요) → 정규화 → upsert → 게시판 노출. 이어 KHIDI(의료). 인증키 확보 후 나라장터→K-Startup→기업마당 API 어댑터. 중복 0·마감일·링크 정확 검증.
- **Phase 3** ✅ (부분): IRIS(JSON API 어댑터)·KHIDI(HTML 크롤) 추가. 나라장터 어댑터는 활용신청(403) 대기. NTIS·IITP·HTdream·KMDF는 robots 차단으로 고도화 백로그.
- **Phase 4** ✅: 필터 게시판 UI(카테고리·출처·관심분야태그·마감임박·검색·정렬) + 관심분야 키워드 태깅 + 관심분야만 토글 + 프리셋 칩. 실행 `uvicorn src.deepscope.app:app`.
  - 개선 이터레이션1: 키워드 사전 확장, 검색 범위 확대(요약·태그), 마감 정렬 수정.
- **Phase 5**: 스케줄러 + 실패 알림 + Docker 배포. (전송 재시도 견고화·미연계 기관 연동은 고도화 백로그)
- **Phase 6(이후)**: 임베딩 유사도 기반 추천.

## 8. 배포 (미정)
사내 서버 + Docker 또는 관리형 서버리스(관리형 Postgres) 등 옵션은 열려 있음. MVP는 SQLite 단일 파일이라 배포 전환이 단순하도록 저장소 계층을 교체 가능하게 유지.
