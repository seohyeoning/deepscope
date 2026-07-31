# DeepScope 배포·운영 가이드 (Phase 5)

## 구성
단일 컨테이너에서 **게시판(uvicorn)** 과 **정기 수집 스케줄러(APScheduler, in-process)** 가 함께 동작한다.
SQLite DB는 볼륨(`/data`)에 두어 재배포에도 유지된다.

```
[컨테이너] uvicorn(app) ──serve──▶ 게시판/API (:8000)
             └ lifespan startup ─▶ CollectionScheduler ──interval──▶ CollectionRunner
                                                                        └ 실패 시 알림(로그/Slack)
```

## 로컬 실행 (컨테이너 없이)
```powershell
# 1회 수집
deepscope2026\Scripts\python.exe -m src.deepscope.runner
# 게시판 서버 (스케줄러 포함하려면 아래 환경변수 설정)
$env:DEEPSCOPE_ENABLE_SCHEDULER = "1"
deepscope2026\Scripts\python.exe -m uvicorn src.deepscope.app:app --host 127.0.0.1 --port 8000
```

## Docker
`.env` 파일(git 제외)에 인증키를 넣고:
```
DEEPSCOPE_DATA_GO_KR_KEY=...
DEEPSCOPE_BIZINFO_CRTFC_KEY=...
DEEPSCOPE_SLACK_WEBHOOK=          # 선택: 실패 알림
```
빌드·실행(Windows 권장):
```bat
scripts\start_docker.cmd
```
활성 기본 게이트웨이가 있는 네트워크 어댑터의 내부망 IPv4를 감지하고,
`DEEPSCOPE_PUBLIC_URL`로 컨테이너에 전달합니다. 다른 포트를 쓰려면
`scripts\start_docker.cmd -Port 8080`처럼 실행합니다.

직접 실행:
```bash
docker compose up -d --build          # http://localhost:8000
docker compose logs -f deepscope      # 수집 로그 확인
```
직접 실행하면 내부망 주소를 자동 감지하지 않고 `localhost`를 사용합니다.

## 환경변수
| 변수 | 기본값 | 설명 |
|------|--------|------|
| `DEEPSCOPE_STORAGE_PATH` | `data/deepscope.db` | SQLite 경로(컨테이너: `/data/deepscope.db`) |
| `DEEPSCOPE_REFRESH_HOURS` | `6` | 수집 주기(시간) |
| `DEEPSCOPE_ENABLE_SCHEDULER` | (꺼짐) | `1`이면 앱 기동 시 정기 수집 시작 |
| `DEEPSCOPE_RETENTION_DAYS` | `30` | 마감 후 이 일수가 지난 공고를 수집 직후 삭제(0 이하면 미삭제) |
| `DEEPSCOPE_DATA_GO_KR_KEY` | — | 공공데이터포털 인증키(나라장터 등) |
| `DEEPSCOPE_BIZINFO_CRTFC_KEY` | — | 기업마당 인증키 |
| `DEEPSCOPE_SLACK_WEBHOOK` | — | 선택: 수집 실패 알림 |

## 운영 메모
- 스케줄러는 기동 즉시 1회 수집 후 `REFRESH_HOURS` 간격으로 반복한다.
- **보존 정책**: 수집이 끝나면 마감일이 `RETENTION_DAYS`보다 더 지난 공고를 삭제하고 `VACUUM`으로
  파일 크기를 반납한다(SQLite는 DELETE만으로는 파일이 줄지 않는다). 삭제 대상에서 제외되는 것:
  **북마크(★)한 공고**와 **마감일이 없는 공고**(상시·수시 모집이거나 원본이 마감일 미제공).
  정리 실패는 경고만 남기고 수집 결과에 영향을 주지 않는다.
  주 증가 요인은 나라장터(전체의 87%)이며, 마감이 지나면서 이 정책으로 회수된다.
- 소스별 실패는 격리되어 나머지 수집을 막지 않으며, 실패 요약이 로그(및 Slack)로 남는다.
- 인증키는 **절대 이미지/저장소에 포함하지 않는다**(`.dockerignore`/`.gitignore`로 `.env`·`api_key.txt` 제외).
- 고도화 백로그: 전송 재시도 견고화, NTIS 등 미연계 기관 연동, 관리형 Postgres 전환.
