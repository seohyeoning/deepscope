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
    # API 인증키는 절대 코드/문서에 하드코딩하지 않고 환경변수로만 주입한다.
    # (로컬에서는 .env 또는 셸 환경변수, 배포 시에는 시크릿 매니저 사용)
    data_go_kr_key: str = os.getenv("DEEPSCOPE_DATA_GO_KR_KEY", "")
    bizinfo_crtfc_key: str = os.getenv("DEEPSCOPE_BIZINFO_CRTFC_KEY", "")
    # NTIS 통합인증키. 신청 시 등록한 시스템 IP에서 호출해야 인증된다.
    ntis_key: str = os.getenv("DEEPSCOPE_NTIS_KEY", "")
    # 운영: 앱 기동 시 정기 수집 스케줄러 실행 여부(컨테이너 배포용). 기본 꺼짐.
    enable_scheduler: bool = os.getenv("DEEPSCOPE_ENABLE_SCHEDULER", "").lower() in {"1", "true", "yes", "on"}
    # 실패 알림용 Slack Incoming Webhook (선택). 미설정 시 로그만 남긴다.
    slack_webhook: str = os.getenv("DEEPSCOPE_SLACK_WEBHOOK", "")


def get_settings() -> Settings:
    return Settings()
