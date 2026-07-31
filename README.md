# DeepScope

대한민국의 **R&D / non-R&D 공고를 한 곳에서 모아보는** 사내 프로젝트 허브.
의료 AI를 중심으로 AI·의료·디지털·파운데이션 모델·AI반도체 분야의 공고를 취합한다.

> ## ⚠️ 이 페이지만 믿지 마세요
> DeepScope는 **모든 기관의 공고를 담지 못합니다.** 아래 기관은 robots.txt 차단 등으로
> 자동 수집이 불가능하니 **반드시 직접 방문해 확인**하세요.
> 자세한 사유는 [수집하지 못하는 기관](#수집하지-못하는-기관-직접-확인-필요)에 있습니다.
>
> | 반드시 직접 볼 기관 | 사이트 |
> |---|---|
> | **한국연구재단(NRF)** | <https://www.nrf.re.kr> |
> | **정보통신기획평가원(IITP)** | <https://www.iitp.kr> |
> | **한국산업기술진흥원(KIAT)** | <https://www.kiat.or.kr> |
> | **한국산업기술기획평가원(KEIT)** | <https://www.keit.re.kr> |
> | **NTIS 국가R&D통합공고** | <https://www.ntis.go.kr/rndgate/eg/un/ra/mng.do> |
> | **범부처전주기의료기기연구개발사업단(KMDF)** | <https://www.kmdf.org> |
> | **보건의료기술연구개발사업(HTdream)** | <https://www.htdream.kr> |
> | **식품의약품안전평가원(NIFDS)** | <https://nifds.go.kr> |

## 특징
- **다중 소스 수집** — 어댑터(플러그인) 구조로 API/크롤 소스를 쉽게 추가
- **저장 시점 중복 제거** — 원문 URL 기반 `dedup_key`(sha1) UNIQUE, 재수집해도 중복 누적 없음
- **묶음 공고 분해** — IRIS 한 공고에 묶인 세부과제를 개별 항목으로 펼쳐 수집
- **마감일 우선 보드** — D-day 레일, 마감 구간별 그룹, 반응형 카드 리스트
- **실무 도구** — ★북마크 · 신규/마감 기간 필터 · 검색어 하이라이트 · CSV 내보내기
- **유사과제 분석** — 공고별 NTIS 국가R&D 유사 과제·논문·특허 + 수행기관 실적
- **헬스체크 대시보드** — 소스별 수집 성공/실패·마지막 수집 시각·기관별 수동 수집 버튼

---

## 수집하는 기관 (자동)

| 출처 | 기관 | 방식 | 담는 범위 |
|---|---|---|---|
| **IRIS** | 범부처통합연구지원시스템 | 공식 목록 API (`retrieveBsnsAncmList.do` + `rcveStt` 필터) | 범부처 R&D 공고 **접수중 + 접수예정**, 묶음 공고의 세부과제까지 |
| **기업마당** | 중소벤처기업부 bizinfo | 공공데이터포털 API | 비R&D 지원사업 (사업화·수출·인력) |
| **KHIDI** | 한국보건산업진흥원 | 웹 목록 수집 (robots `/board` 허용) | 보건·의료 사업공고 |
| **나라장터** | 조달청 g2b | 공공데이터포털 API | 용역·구축 입찰 — ⏳ **인증키 활성화 대기(401)** |

IRIS가 커버하는 부처(실측): 과학기술정보통신부 · 중소벤처기업부 · 산업통상부 ·
문화체육관광부 · 국토교통부 · 우주항공청 · 경찰청 · 기후에너지환경부

### 분석 전용 (공고 아님)
| 출처 | 용도 |
|---|---|
| **NTIS OpenAPI** | 과제검색 · 수행기관 R&D현황 · 연관컨텐츠 → 유사과제 분석에만 사용 |

> NTIS OpenAPI 8종을 전수 확인한 결과 **공고 데이터를 제공하는 서비스는 없다.**
> 응답 필드에 접수마감일·신청링크가 없고 전부 *이미 선정된* 과제·성과 메타다.

---

## 수집하지 못하는 기관 (직접 확인 필요)

아래는 **2026-07-29 robots.txt 실측** 결과다. 차단 의사가 명확한 사이트는 우회하지 않는다.

| 기관 | 부처 | 사유 |
|---|---|---|
| **NTIS 국가R&D통합공고** | 범부처 | robots.txt `Disallow: /` **전면 차단** + 공고용 OpenAPI 없음 |
| **한국연구재단(NRF)** | 과기정통부 | robots.txt `Disallow: /` **전면 차단** |
| **정보통신기획평가원(IITP)** | 과기정통부 | robots.txt `Disallow: /` + JS SPA(본문이 비어 있음) |
| **한국산업기술진흥원(KIAT)** | 산업통상부 | robots.txt `Disallow: /` **전면 차단** |
| **한국산업기술기획평가원(KEIT)** | 산업통상부 | robots.txt가 **`/board` 차단** — 공고 게시판 경로가 여기에 해당 |
| **식품의약품안전평가원(NIFDS)** | 식약처 | robots.txt `Disallow: /` **전면 차단** |
| **HTdream** | 보건복지부 | robots.txt `Disallow: /` **전면 차단** |
| **KMDF** | 범부처 의료기기 | 지정 검색봇만 허용, 일반 봇은 `Disallow: /` + `Crawl-delay:60` |

**결론: 과학기술정보통신부·산업통상부 R&D의 상당수가 NRF·IITP·KIAT·KEIT를 통해
공고되며 이들은 모두 자동 수집이 불가능하다.** IRIS에 재게시되는 분만 잡히므로,
**해당 부처 공고는 각 기관 사이트를 직접 확인해야 누락이 없다.**

### 연동 검토 중 (robots 허용 확인됨, 미구현)
| 기관 | 부처 | robots |
|---|---|---|
| SMTECH 중소기업기술개발 | 중기부 | 부분제한 — 신청·평가 경로만 차단 |
| TIPA 중소기업기술정보진흥원 | 중기부 | 부분제한 — `/webroot`만 차단 |
| COMPA 과학기술사업화진흥원 | 과기정통부 | **제한 없음** |
| KETEP 에너지기술평가원 | 산업통상부 | robots.txt 없음 |
| 식품의약품안전처(MFDS) | 식약처 | 부분제한 |
| K-Startup | 중기부 | 공공데이터포털 API 후보 |

---

## 화면
| 경로 | 설명 |
|---|---|
| `/` | 공고 보드 — 검색·유형·부처·출처·마감·신규·정렬 필터, 관심분야 다중 선택, 북마크, 25/50건 페이지네이션 |
| `/insights/{key}` | 공고별 NTIS 유사과제 분석 (신뢰도 낮으면 경고 표시) |
| `/status` | 헬스체크 대시보드 — 소스별 성공/실패·수집 시각·마감일 확보율·**기관별 수동 수집** |
| `/export.csv` | 현재 필터 결과 CSV (Excel BOM 포함) |
| `/api/notices` · `/api/status` · `/api/digest` | JSON |
| `/health` | 단순 상태 확인 |

### 필터 기준
- **신규** — *공고 게시일* 기준(한국 날짜). 수집 시점이 아니므로 언제 돌려도 같은 답이 나온다.
- **마감** — 3·7·14·30일 이내 선택.
- **D-day / 마감 구간** — 전부 KST 기준. UTC로 계산하면 한국시간 00~09시에 하루가 밀린다.

---

## 빠른 시작
```powershell
# 1) 가상환경 (최초 1회)
python -m venv deepscope2026
.\deepscope2026\Scripts\Activate.ps1
pip install -r requirements.txt

# 2) 인증키 설정 — .env.example 복사 후 값 입력 (.env는 git 제외)
copy .env.example .env

# 3) 공고 수집
.\deepscope2026\Scripts\python.exe -m src.deepscope.runner

# 4) 보드 실행 → http://127.0.0.1:8000
.\deepscope2026\Scripts\python.exe -m uvicorn src.deepscope.app:app --host 127.0.0.1 --port 8000

# 테스트
.\deepscope2026\Scripts\python.exe -m pytest -q
```

## 마감일이 비어 있는 공고
마감일이 `상시` 로 뜨는 건 버그가 아니라 원본 데이터의 성격이다.
- **애초에 마감이 없음** — 기업마당의 "모집 완료시"·"예산 소진시까지"·"선착순 접수" 등
- **원본이 구조화해 주지 않음** — KHIDI는 마감일 필드가 없어 제목의 `(~M/D HH시까지)` 패턴에서만 추출
- IRIS는 `rcveEndDtMain` 구조화 필드가 있어 확보율 100%

소스별 확보율은 [`/status`](http://127.0.0.1:8000/status)에서 확인한다.

## 배포
Docker 단일 컨테이너(보드 + 스케줄러). 자세한 내용은 [docs/deploy.md](docs/deploy.md).
```bash
docker compose up -d --build
```

Windows에서 내부망 접속 주소를 자동 감지해 시작 로그에 표시하려면:
```bat
scripts\start_docker.cmd
```
직접 `docker compose up -d --build`를 실행하면 접속 주소는 `http://localhost:8000`으로
표시됩니다.

## 문서
- 아키텍처: [docs/architecture.md](docs/architecture.md)
- 소스 조사: [docs/sources_research.md](docs/sources_research.md)
- 소스 검증(API/robots): [docs/phase1_source_verification.md](docs/phase1_source_verification.md)
- 배포/운영: [docs/deploy.md](docs/deploy.md)

## 보안
API 인증키는 **환경변수/`.env`로만** 주입하며 저장소에 커밋하지 않는다.
모든 인증키가 URL 쿼리 파라미터로 들어가므로 (1) `httpx` 로거를 WARNING으로 낮춰
요청 URL 로깅을 막고, (2) 예외 메시지는 `runner.redact_secrets()`로 마스킹한다.

## 피드백
개선 의견·버그 제보: **Seohyeon Park** <sh_park@deepnoid.com>
저장소: <https://github.com/seohyeoning/deepscope>

---
© Deepnoid R&D Team
