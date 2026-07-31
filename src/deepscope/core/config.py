from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

# 프로젝트 루트: config.py(core) → deepscope → src → 루트
_PROJECT_ROOT = Path(__file__).resolve().parents[3]


def _load_dotenv(path: Path = _PROJECT_ROOT / ".env") -> None:
    """의존성 없이 .env를 읽어 os.environ에 주입한다(이미 설정된 값은 유지).

    Settings의 필드 기본값이 import 시점에 os.getenv를 평가하므로,
    클래스 정의 전에 .env를 먼저 로드해야 한다.
    """
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv()


@dataclass(frozen=True)
class Settings:
    storage_path: str = os.getenv("DEEPSCOPE_STORAGE_PATH", "data/deepscope.db")
    refresh_interval_hours: int = int(os.getenv("DEEPSCOPE_REFRESH_HOURS", "6"))
    host: str = os.getenv("DEEPSCOPE_HOST", "127.0.0.1")
    port: int = int(os.getenv("DEEPSCOPE_PORT", "8000"))
    # Docker 로그에 사용자에게 바로 열 수 있는 주소를 보여주기 위한 공개 URL.
    public_url: str = os.getenv("DEEPSCOPE_PUBLIC_URL", "http://localhost:8000")
    # API 인증키는 절대 코드/문서에 하드코딩하지 않고 환경변수로만 주입한다.
    # (로컬에서는 .env 또는 셸 환경변수, 배포 시에는 시크릿 매니저 사용)
    data_go_kr_key: str = os.getenv("DEEPSCOPE_DATA_GO_KR_KEY", "")
    # K-Startup API는 공공데이터포털에서 별도 활용신청이 필요하다. 범용 키가 있어도
    # 이 서비스 권한이 없으면 403이므로 명시적으로 설정된 경우에만 어댑터를 켠다.
    kstartup_service_key: str = os.getenv("DEEPSCOPE_KSTARTUP_SERVICE_KEY", "")
    bizinfo_crtfc_key: str = os.getenv("DEEPSCOPE_BIZINFO_CRTFC_KEY", "")
    # NTIS 통합인증키. 신청 시 등록한 시스템 IP에서 호출해야 인증된다.
    ntis_key: str = os.getenv("DEEPSCOPE_NTIS_KEY", "")
    # 운영: 앱 기동 시 정기 수집 스케줄러 실행 여부(컨테이너 배포용). 기본 꺼짐.
    enable_scheduler: bool = os.getenv("DEEPSCOPE_ENABLE_SCHEDULER", "").lower() in {"1", "true", "yes", "on"}
    # 대시보드의 수동 수집은 장시간 동기 요청과 중복 실행 위험이 있어 기본 비활성화.
    enable_manual_collection: bool = os.getenv(
        "DEEPSCOPE_ENABLE_MANUAL_COLLECTION", ""
    ).lower() in {"1", "true", "yes", "on"}
    # 보존 정책: 마감일이 이 일수보다 더 지난 공고는 수집 후 정리한다(디스크·조회 성능 관리).
    # 0 이하면 정리하지 않는다. 마감 직후에도 결과 발표·참고 목적으로 잠깐 보게 되므로
    # 기본 30일의 유예를 둔다. 북마크한 공고와 마감일 없는 공고는 대상이 아니다.
    retention_days: int = int(os.getenv("DEEPSCOPE_RETENTION_DAYS", "30"))
    # 실패 알림용 Slack Incoming Webhook (선택). 미설정 시 로그만 남긴다.
    slack_webhook: str = os.getenv("DEEPSCOPE_SLACK_WEBHOOK", "")


def get_settings() -> Settings:
    return Settings()
