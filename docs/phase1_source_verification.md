# DeepScope — Phase 1 소스 검증 결과 (웹 리서치)

> 조사일: 2026-07-24. 방식: 각 소스의 공식/준공식 페이지·`robots.txt`를 직접 fetch + 교차검색.
> 표기 규약: **✅ 확인됨(출처 있음)** / **❓ 추정·미확인** / **⚠️ 리스크·주의**.
> ⚠️ 방법론 한계: 사용한 fetch 도구는 **JavaScript를 실행하지 않음**. 따라서 실데이터가 보이면 "서버 렌더 정적 HTML"로 확정 가능하고, 빈 껍데기만 보이면 "JS 비동기 로드"로 확정 가능. "추정" 표기 항목(페이지네이션 POST 파라미터, JS SPA의 실제 endpoint 등)은 **구현 착수 전 브라우저 DevTools로 실검증** 필요.

---

## 0. 핵심 결론 — 수집 소스 우선순위 (개정)

가장 중요한 발견: **robots.txt가 소스마다 크게 다르고, IRIS는 크롤 허용 + 키 불필요**라는 점.
→ **API 인증키가 나오기 전에도 IRIS 크롤러로 첫 실 수집(Phase 2)을 시작할 수 있다.**

| Tier | 소스 | 수집 방식 | 키/차단 상태 | 마감일 | Phase 2 우선순위 |
|------|------|-----------|--------------|--------|------------------|
| **A** | 나라장터(g2b) | data.go.kr API | 🔑 serviceKey 필요 | ✅ `bidClseDt` (분 단위) | 키 확보 후 1순위(구조 최상) |
| **A** | K-Startup | data.go.kr API | 🔑 serviceKey 필요 | ✅ `pbanc_rcpt_end_dt` | 키 확보 후 |
| **A** | 기업마당(bizinfo) | bizinfo 자체 API | 🔑 `crtfcKey`(bizinfo 발급) | △ 결합필드 파싱 | 키 확보 후 |
| **B** | **IRIS** | 크롤링(정적 HTML) | ✅ **robots 허용, 키 불필요** | ✅ 상세에 마감일시 | **지금 시작 가능 — 1순위** |
| **B** | KHIDI | 크롤링(정적 HTML) | ✅ robots 허용(`/board`) | △ 제목 문자열 파싱 | IRIS 다음(의료 핵심) |
| **C** | NTIS | — | ❌ robots `Disallow: /` | (IRIS로 대체) | 크롤 지양 → IRIS 커버 |
| **C** | HTdream | — | ❌ robots `Disallow: /` | (대안 필요) | 직접 크롤 지양 → data.go.kr 개방셋 검증 |
| **C** | IITP | (headless) | ❌ robots `Disallow: /` + JS SPA | ⚠️ endpoint 미확인 | IRIS 미러로 대체 |
| **D** | KMDF | 크롤링(정적 HTML) | △ 커스텀 UA 차단 + `Crawl-delay:60` | ✅ 마감일시 명확 | 저빈도·예절 준수 시 |

**설계 함의**
- IRIS는 범부처 통합이라 IITP·연구재단 등 전문기관 R&D 공고를 이미 포함 → **NTIS·IITP는 IRIS 커버로 대체** 가능.
- 의료 라인: **KHIDI(허용)** 를 크롤, **HTdream(차단)** 은 공공데이터포털 개방셋(`15093936`, 미검증)으로 우회 검토, **KMDF(조건부)** 는 IRIS 미게재 자체 공고가 있어 가치 있음(저빈도 수집).
- non-R&D: 전부 Tier A(API) → **키 발급이 선행 조건**.

---

## 1. API 소스 (공공데이터포털 계열)

### 1-1. 나라장터(조달청) 입찰공고정보서비스 — data.go.kr `15129394`
- ✅ 상세: https://www.data.go.kr/data/15129394/openapi.do · REST, JSON+XML, 무료, 개발계정 1,000회/일.
- ✅ Base URL: `http://apis.data.go.kr/1230000/ad/BidPublicInfoService/`
- ✅ 업무구분별 오퍼레이션(**전체 취합하려면 모두 호출 필요**): `getBidPblancListInfoThng`(물품)·`...Servc`(용역)·`...Cnstwk`(공사) + 외자(❓ 접미사 미확정).
- ✅ 파라미터: `serviceKey`, `type`(json/xml), `pageNo`, `numOfRows`(최대 999), `inqryDiv`(조회구분), `inqryBgnDt`/`inqryEndDt`(**YYYYMMDDhhmm — 분 단위, 증분수집 유리**).
- ✅ 응답 필드: `bidNtceNo`(고유ID)·`bidNtceNm`(제목)·`ntceInsttNm`(공고기관)·`bidNtceDt`(게시일시)·**`bidClseDt`(입찰마감일시)**. ❓ 상세URL 필드명(`bidNtceUrl` 추정)·수요기관·등록일 미확정.

### 1-2. K-Startup(창업진흥원) — data.go.kr `15125364`
- ✅ 상세: https://www.data.go.kr/data/15125364/openapi.do · REST, JSON+XML, 개발계정 10,000회/일.
- ✅ 테스트 뷰어(파라미터 확인): https://nidview.k-startup.go.kr/view/public/kisedKstartupService/announcementInformation
- ❓ Base URL `https://apis.data.go.kr/B552735/kisedKstartupService01`(커뮤니티 문서 기준, 버전 경로 재확인 필요). 오퍼레이션 `getAnnouncementInformation01`(사업공고) 등.
- ✅ 필터: 페이지네이션 `page`/`perPage`, 공고접수시작/종료일시(YYYYMMDD), 모집진행여부(Y/N), 통합공고여부, 지원분류 등.
- ❓ 응답 필드(커뮤니티 문서 기준, 공식 재확인): `biz_pbanc_nm`(제목)·`pbanc_ntrp_nm`(주관기관)·`pbanc_rcpt_bgng_dt`(시작)·**`pbanc_rcpt_end_dt`(마감)**·`detl_pg_url`(상세). ❓ 공고 고유ID·등록일 필드명 미확인.
- ⚠️ 구 K-Startup API 폐기 공지 정황 → 반드시 현행 `15125364` 사용. ⚠️ 갱신주기(실시간 vs 일1회) 실측 필요.

### 1-3. 기업마당(bizinfo) — ⚠️ data.go.kr 아님, bizinfo 자체 API
- ✅ 명세: https://www.bizinfo.go.kr/apiDetail.do?id=bizinfoApi
- ⚠️ **인증키가 data.go.kr serviceKey가 아니라 기업마당 발급 `crtfcKey`**. (별개로 data.go.kr `15113297` 중기부_사업공고 존재 — 데이터 중복/차이 비교 필요)
- ✅ Base URL: `https://www.bizinfo.go.kr/uss/rss/bizinfoApi.do` (GET). 응답 RSS(기본)/JSON(`dataType=json`).
- ✅ 파라미터: `crtfcKey`, `dataType`, `searchCnt`, `searchLclasId`(분야 01~09), `hashtags`, `pageUnit`, `pageIndex`.
- ✅ 응답 필드: `title`·`link`(상세)·`pblancId`(고유ID)·`jrsdInsttNm`(소관)·`excInsttNm`(수행)·`creatPnttm`/`pubDate`(등록일)·**`reqstBeginEndDe`(신청기간 — 시작~종료 결합)**.
- ⚠️ **마감일이 독립 필드가 아니라 결합 문자열** → 파싱 규칙 필요.

---

## 2. 크롤 대상 (R&D)

### 2-1. IRIS — https://www.iris.go.kr  ✅ **1순위 크롤 소스 (허용·키 불필요·풍부)**
- ✅ 목록: `https://www.iris.go.kr/contents/retrieveBsnsAncmListView.do` (실데이터 확인), 접수중 목록: `.../retrieveBsnsAncmBtinSituListView.do`.
- ✅ 렌더링: 서버 렌더 정적 HTML(eGovFrame). 행마다 `부처 > 전문기관`, 제목, 접수기간 노출.
- ✅ 상세: `.../contents/retrieveBsnsAncmView.do?ancmId=<6자리 zero-pad>` — 제목·부처·전문기관·공고번호·접수기간·**마감일시(예 15:00)**·공고일 전부 확보.
- ✅ robots.txt: `/wklounge/…`·`/sysadmn/…`만 차단, **`/contents/` 공고 경로는 허용**.
- ❓/⚠️ 2페이지 이후 페이지네이션은 `href="#"` → JS/POST(`pageIndex`) 추정. 행→`ancmId` onclick 매핑도 원본 JS 확인 필요. (상세 GET 직접접근은 확인됨) → **Phase 2 첫 작업: 페이지네이션 POST 파라미터 spike 검증.**
- 🚨 **[2026-07-29 실측] 접수현황 엔드포인트는 공고를 구조적으로 누락한다.** 어댑터가 쓰던
  `retrieveBsnsAncmBtinSituList.do`는 (1) `ancmPrg` 기본값이 `ancmIng`(진행중)이라 **접수예정 공고가 전량 누락**되고,
  (2) **정책지정공모**(`pbofrTpSe=AB1202`)는 `ancmPrg` 값을 무엇으로 줘도 수록 범위에 없다(문체부·산업부 계열이 통째로 빠짐).
  → **전체목록 `retrieveBsnsAncmList.do` + `rcveStt` 필터로 전환**(진행중 33건·예정 4건·완료 12,438건, 요청 5회).
  수집 결과 15건 → **21건**(정책지정 2건·예정 4건 회복), 부처 5종 → **8종**(문체부·국토부·우주항공청·경찰청 추가).
  - 참고: `ancmPrg` 유효값은 `ancmIng`(16) / `ancmPre`(5,534) / `ancmEnd`(19,030), 미인식 값은 전체(24,572).
    `ancmPre`에는 2024년 공고까지 섞여 있어 그대로 쓰면 죽은 공고가 유입된다 → `rcveStt` 필터가 더 정확.
  - 전체목록은 **오래된 순 정렬**이고 `pageUnit`이 10으로 고정, `ancmDe`는 **epoch 밀리초(KST 자정 기준)**,
    마감일 필드명이 `rcveEndDe`가 아니라 `rcveEndDtMain`이다.
- 🚨 **[2026-07-29] 묶음 공고 — 하나의 `ancmId`가 여러 행으로 온다.** 목록 API의 1행 = **(공고 × 사업 × 세부과제)**
  단위이며, 같은 `ancmId`라도 `bsnsAncmSn`마다 **사업명·접수기간·마감일이 다르다.**
  `ancmId`만으로 dedup하면 세부과제가 통째로 사라지고 남은 것의 마감일도 틀릴 수 있다.
  - 실측: `019508`(투·융자 연계) = **9개 세부과제**(DCP-22 AI 에이전트 / DCP-16 디지털트윈 / DCP-10 고형암 …),
    `021940`(규제자유특구) = 2건(경북 전기차 무선충전 / 충북 수소충전소),
    `023178`(과학기술분야 연구기획) = 사업 2개(국책 13건 · 국제 2건).
  - → `dedup_key`를 **`{VIEW_URL}?ancmId=…#bsns={bsnsAncmSn}`** 기준으로 바꿔 분리 수집. 21건 → **32건**.
  - 세부과제명은 `pbofrFildNmCntNm`("대표명 외( N건)")에 온다. **13건 중 이름은 1개만** 주므로
    나머지는 공고 상세 링크로 유도한다(목록 API에 없음).
  - 태깅 개선: 제목엔 사업명만 있어 분야를 못 잡는다. **사업명·세부과제명을 태깅 대상에 추가**해 R&D 태깅 9%→31%.
    단 **부처명은 넣지 말 것** — "과학기술정보통신부"의 '정보통신'이 걸려 전건 '디지털' 오분류(실측).
- ✅ IRIS는 진행중·예정 전량을 가져오므로 `SourceAdapter.exhaustive = True`. 수집 때 목록에서 사라진 공고를
  정리한다(`prune_missing`). 기업마당(최근 100건)·KHIDI는 부분 수집이라 **정리 대상에서 제외**해야 한다.

### 2-2. NTIS — https://www.ntis.go.kr  ❌ **직접 크롤 지양**
- ✅ 목록 `.../rndgate/eg/un/ra/mng.do` 서버 렌더(제목·부처·접수일·**마감일·D-day**), 페이지네이션 GET `pageIndex`, 상세 `view.do?roRndUid=`.
- ❌ **robots.txt `Disallow: /` 전면 차단**, 공고 전용 OpenAPI 없음(과제/성과 API만 존재). → IRIS로 커버.
- ✅ **[2026-07-29 검증] 과제검색 OpenAPI 인증키 발급·호출 성공** — `https://www.ntis.go.kr/rndopen/openApi/public_project`, 필수 파라미터 5개(`apprvKey`·`collection`·`SRWR`·`startPosition`·`displayCnt`), 응답 XML. **시차 없음(2026년 과제 등재 완료)**이나 공고 필드 부재 → 공고용 아닌 **분석용** 소스로 분류.

### 2-3. IITP — https://www.iitp.kr  ❌ **IRIS 미러로 대체**
- ❌ JS SPA(Angular) — 목록·상세 모두 빈 껍데기(`{{ item.title }}`). 실 endpoint 미확인(추정 금지).
- ❌ robots.txt `Disallow: /`. 공개 API 미발견.
- ✅ IITP 공고 상당수가 IRIS에 등재(`…/iris/view.do?id=PBD…`) → **IRIS 수집으로 대체 커버**. 고유 공고만 필요 시 headless로 endpoint 캡처 후 최소 범위.

---

## 3. 크롤 대상 (보건·의료)

### 3-1. KHIDI — https://www.khidi.or.kr  ✅ **의료 라인 1순위 크롤(허용)**
- ✅ 목록 `https://www.khidi.or.kr/board?menuId=MENU01108` (정적 HTML, 966건/97p), 상세 `.../board/view?linkId=<id>&menuId=MENU01108`, 페이지네이션 `pageNum`/`rowCnt`.
- ⚠️ **마감일이 구조화 필드로 없음** — 제목 문자열의 `"(~M/D HH시까지)"` 정규식 파싱이 1차 전략.
- ✅ robots: `Allow: /`, 단 **`/fileDownload*` 차단** → 첨부 PDF 자동 다운로드는 지양(제목 파싱 우선).
- ⚠️ URL에 `jsessionid` 붙는 경우 → dedup 키 만들 때 세션ID/불필요 쿼리 정규화 필요.

### 3-2. HTdream — https://www.htdream.kr  ❌ **직접 크롤 지양(대안 검증)**
- ✅ 필드 구조 최상(공고번호·사업명·공고시작/종료일 구조화, 목록에 접수기간 컬럼). 목록 `.../main/pubAmt/PubAmtList.do`, 상세 `.../addPubAmtView2.do?pbanId=<n>`.
- ❌ **robots.txt `Disallow: /` 전면 차단**.
- ❓ 대안: 공공데이터포털 "한국보건산업진흥원_보건의료R&D 사업공고 정보" 파일데이터 `https://www.data.go.kr/data/15093936/fileData.do` (robots 우회 가능성, **갱신주기·필드 별도 검증 필요**). 또는 KHIDI/bizinfo 재게시분으로 커버.

### 3-3. KMDF — https://www.kmdf.org  △ **조건부 수집(가치 높음)**
- ✅ 정적 HTML 커스텀 CMS. 목록 `/official`(36건/4p) + 공지 `/notice`(자체 공고), 상세 `/official/view/id/<n>`, 페이지네이션 `/official/index/page/<n>`.
- ✅ 목록·상세 모두 접수기간·**마감일(시각 포함)**·공고번호 명확 — 마감일 신뢰도 최고. IRIS 미게재 자체 공고 존재 → 고유 가치.
- △ robots: 지정 검색봇(Googlebot·Yeti·Daumoa·bingbot)만 `/official`·`/notice` 허용, **`*`(우리 봇)은 `Disallow: /` + `Crawl-delay:60`**. → 수집 시 **저빈도(하루 1~2회)·60초 이상 간격 준수**, 이용약관 별도 확인 권장.

---

## 4. robots.txt 준수 매트릭스 (수집 정책은 코드가 아닌 설정으로 분리 권장)

| 소스 | robots 판정 | 수집 정책 |
|------|-------------|-----------|
| IRIS | ✅ `/contents/` 허용 | 정상 수집(예절 준수) |
| KHIDI | ✅ `/board` 허용, `/fileDownload*` 차단 | 목록/상세만, PDF 다운로드 금지 |
| KMDF | △ 커스텀 UA 차단 + `Crawl-delay:60` | 저빈도·60초 지연 준수, 약관 확인 |
| NTIS | ❌ `Disallow: /` | 직접 크롤 배제 → IRIS 커버 |
| HTdream | ❌ `Disallow: /` | 직접 크롤 배제 → data.go.kr 개방셋 검증 |
| IITP | ❌ `Disallow: /` | 직접 크롤 배제 → IRIS 미러 커버 |

---

## 5. 마감일(deadline) 확보 전략 — 소스별

| 소스 | 마감일 취득 방법 |
|------|------------------|
| 나라장터 | `bidClseDt` 필드 직접 (분 단위) |
| K-Startup | `pbanc_rcpt_end_dt` 필드 직접 |
| 기업마당 | `reqstBeginEndDe` 결합 문자열 → 분리 파싱 |
| IRIS | 상세 페이지 "접수기간/마감일시" 정형 추출 |
| KHIDI | 제목 문자열 `"(~M/D HH시까지)"` 정규식 (첨부 PDF는 robots 차단) |
| KMDF | 상세 "접수기간/마감일" 정형 추출 |

→ 날짜 형식이 소스별로 상이(`YYYY-MM-DD`, `YYYY.M.D.(요일) HH:MM까지`, 제목 내 `~M/D`) → **공통 날짜 정규화 유틸을 중앙화**(기존 `core/parser.py` 확장).

---

## 6. Phase 2 착수 권고

1. **IRIS 크롤러 E2E (키 불필요, 지금 시작)** — 첫 실 수집 소스로 IRIS 채택. 선행 spike: 목록 페이지네이션 POST 파라미터 + 행→`ancmId` 매핑을 DevTools로 확정 → 목록/상세 파서 → 정규화 → `SqliteRepository.upsert` → 게시판 노출. 검증: 중복 0, 마감일·링크 정확.
2. **KHIDI 크롤러 추가** — 의료 라인. 제목 마감일 파싱 포함.
3. **(키 확보 후) 나라장터 → K-Startup → 기업마당 API 어댑터** — non-R&D. 나라장터가 구조 최상이라 1순위.
4. KMDF는 저빈도 정책으로 별도 수집기.

## 7. 키 발급 후 확인 항목 (요약)
- **나라장터**: 상세URL 필드명(`bidNtceUrl`?), 외자 오퍼레이션명, `inqryDiv` 값별 날짜기준, 업무구분 전체 목록.
- **K-Startup**: 공식 Base URL/버전, 공고 고유ID·등록일 필드명, `perPage` 실제 최대값, 갱신주기.
- **기업마당**: `dataType=json` 실제 필드명, `reqstBeginEndDe` 포맷/구분자, 날짜 필터 파라미터, `crtfcKey` 발급 절차, `15113297`과 중복 비교.

## 8. 미검증·후속 확인 항목 (❓)
- IRIS 2페이지 이후 페이지네이션 POST 파라미터, 행→`ancmId` onclick 함수 (DevTools).
- IITP 실제 JSON endpoint (headless 캡처) — 추정 URL로 구현 금지.
- HTdream `pbanId` 전달 onclick 함수, `businessParticipateNotice/...` 경로 현행성.
- 공공데이터포털 HTdream/KHIDI 개방 데이터셋(`15093936` 등) 갱신주기·필드 — 대체 수집원 적합성.
- 각 사이트 **이용약관/저작권** 레벨의 크롤링 제약(robots 외) — 별도 확인 권장.
