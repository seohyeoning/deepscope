# DeepScope

대한민국의 **R&D / non-R&D 공고를 한 곳에서 모아보는** 사내 프로젝트 허브.
의료 AI를 중심으로 AI·의료·디지털·파운데이션 모델·AI반도체 분야의 공고를 **누락 없이·정확한 링크로** 취합한다.

## 특징
- **다중 소스 수집** — 어댑터(플러그인) 구조로 API/크롤 소스를 쉽게 추가
- **저장 시점 중복 제거** — 원문 URL 기반 `dedup_key`(sha1) UNIQUE, 재수집해도 중복 누적 없음
- **마감일 우선 게시판** — D-day 배지, 관심분야 태그·기관·마감임박 필터, 원문 링크 직행
- **정기 수집 스케줄러 + 실패 알림** — APScheduler 주기 수집, 소스별 실패 격리·알림

## 연동 소스 현황
| 소스 | 방식 | 상태 |
|------|------|------|
| IRIS(범부처 R&D) | JSON API | ✅ |
| 기업마당(bizinfo) | API | ✅ |
| KHIDI(보건산업진흥원) | HTML 크롤 | ✅ (간헐적 네트워크 오류) |
| 나라장터(g2b) | API | ⏳ 활용신청 승인 대기(403) |
| NTIS·IITP·HTdream·KMDF | — | robots 차단 → 고도화 백로그 |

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

# 4) 게시판 실행 → http://127.0.0.1:8000
.\deepscope2026\Scripts\python.exe -m uvicorn src.deepscope.app:app --host 127.0.0.1 --port 8000

# 테스트
.\deepscope2026\Scripts\python.exe -m pytest -q
```

## 배포
Docker 단일 컨테이너(게시판 + 스케줄러). 자세한 내용은 [docs/deploy.md](docs/deploy.md).
```bash
docker compose up -d --build
```

## 문서
- 아키텍처: [docs/architecture.md](docs/architecture.md)
- 소스 조사: [docs/sources_research.md](docs/sources_research.md)
- 소스 검증(API/robots): [docs/phase1_source_verification.md](docs/phase1_source_verification.md)
- 배포/운영: [docs/deploy.md](docs/deploy.md)

## 보안
API 인증키는 **환경변수/`.env`로만** 주입하며 저장소에 커밋하지 않는다(`.env`·`API_KEY.txt`는 `.gitignore` 대상).
