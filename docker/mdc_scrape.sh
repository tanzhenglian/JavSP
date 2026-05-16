#!/bin/bash
# MDC 元数据刮削
# 扫描 /volume3/downloads，成功的移到 /volume3/Media
DOCKER="/usr/local/bin/docker"
LOG="/volume3/data/mdc_scrape.log"

echo "[$(date '+%Y-%m-%d %H:%M:%S')] MDC 刮削开始" >> "$LOG"

$DOCKER run --rm --name mdc \
  -v /volume3/downloads:/data \
  -v /volume3/Media:/output \
  -v /volume3/docker/media-stack/mdc/config:/config \
  -e UID=1026 -e GID=100 -e TZ=Asia/Shanghai \
  docker.1ms.run/vergilgao/mdc:latest >> "$LOG" 2>&1

echo "[$(date '+%Y-%m-%d %H:%M:%S')] MDC 刮削完成" >> "$LOG"
