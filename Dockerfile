# DeepScope 컨테이너 — 게시판(uvicorn) + 정기 수집 스케줄러(in-process)
FROM python:3.13-slim

WORKDIR /app

# 의존성 먼저 설치(레이어 캐시)
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# 애플리케이션 코드
COPY src ./src

# 저장소(SQLite)는 볼륨에 두어 재배포 시에도 유지
ENV DEEPSCOPE_STORAGE_PATH=/data/deepscope.db \
    DEEPSCOPE_ENABLE_SCHEDULER=1 \
    DEEPSCOPE_HOST=0.0.0.0 \
    DEEPSCOPE_PORT=8000 \
    DEEPSCOPE_PUBLIC_URL=http://localhost:8000
VOLUME ["/data"]
EXPOSE 8000

# 인증키(DEEPSCOPE_BIZINFO_CRTFC_KEY 등)는 런타임에 -e 또는 --env-file 로 주입
CMD ["uvicorn", "src.deepscope.app:app", "--host", "0.0.0.0", "--port", "8000"]
