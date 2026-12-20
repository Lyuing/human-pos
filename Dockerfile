FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 DATA_DIR=/data

# ffmpeg：重新编码为浏览器可播放的 H.264；libgl1/libglib2.0-0：OpenCV 运行依赖；fonts-noto-cjk：视频和图表里的中文
RUN apt-get update && apt-get install -y --no-install-recommends \
      ffmpeg libgl1 libglib2.0-0 fonts-noto-cjk \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /srv
COPY requirements.txt .
ARG PIP_INDEX_URL=https://mirrors.cloud.tencent.com/pypi/simple
RUN python -m pip install --index-url "$PIP_INDEX_URL" --timeout 120 --retries 5 -r requirements.txt

COPY app/ ./app/
WORKDIR /srv/app
EXPOSE 8000
VOLUME ["/data"]

# 任务状态保存在进程内存里，所以只能单进程运行（并发由 WORKERS 控制）
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
