#!/bin/bash
# JavSP 多站点元数据刮削
# 说明：原始镜像已有异常处理，单影片失败会跳过并继续处理下一部
DOCKER="/usr/local/bin/docker"
echo "[$(date '+%Y-%m-%d %H:%M:%S')] JavSP 刮削开始"

$DOCKER run --rm --name javsp \
  --network host \
  -v /volume3/downloads:/video \
  -v /volume3/Media:/output \
  -v /volume3/docker/media-stack/javsp/config.yml:/app/config.yml \
  -v /volume3/data/javsp_base.py:/app/javsp/web/base.py \
  --entrypoint /bin/sh \
  ghcr.io/yuukiy/javsp:master \
  -c "/app/.venv/bin/pip install curl_cffi==0.5.10 --proxy http://192.168.1.16:7890 && /app/.venv/bin/javsp"

echo "[$(date '+%Y-%m-%d %H:%M:%S')] JavSP 刮削完成"
