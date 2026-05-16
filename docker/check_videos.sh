#!/bin/bash
# 检测 /volume3/Media 下的视频文件是否可播放，无法播放的删除整个文件夹
# 用法: bash check_videos.sh [--dry-run]

MEDIA_DIR="/volume3/Media"
DRY_RUN=false
LOG_FILE="/tmp/check_videos.log"

if [ "$1" = "--dry-run" ]; then
    DRY_RUN=true
    echo "[试运行模式] 只检测不删除"
fi

echo "开始检测: $MEDIA_DIR" | tee "$LOG_FILE"
echo "时间: $(date)" | tee -a "$LOG_FILE"
echo "---" | tee -a "$LOG_FILE"

TOTAL=0
GOOD=0
BAD=0

# 查找所有视频文件
find "$MEDIA_DIR" -type f \( \
    -iname "*.mp4" -o -iname "*.mkv" -o -iname "*.avi" \
    -o -iname "*.wmv" -o -iname "*.flv" -o -iname "*.ts" \
    -o -iname "*.m4v" -o -iname "*.rmvb" -o -iname "*.rm" \
    -o -iname "*.mov" -o -iname "*.m2ts" -o -iname "*.vob" \
    -o -iname "*.webm" -o -iname "*.mpeg" -o -iname "*.mpg" \
    -o -iname "*.3gp" -o -iname "*.f4v" -o -iname "*.iso" \
    \) | while read -r FILE; do
    TOTAL=$((TOTAL + 1))
    FOLDER=$(dirname "$FILE")
    FILENAME=$(basename "$FILE")
    FILESIZE=$(ls -lh "$FILE" 2>/dev/null | awk '{print $5}')

    # 用 ffmpeg 尝试读取前 10 秒，检测是否能解码
    RESULT=$(ffmpeg -v error -i "$FILE" -t 10 -f null - 2>&1)
    EXIT_CODE=$?

    if [ $EXIT_CODE -ne 0 ] || echo "$RESULT" | grep -qiE "invalid|error|corrupt|no such|moov atom not found|could not find codec"; then
        BAD=$((BAD + 1))
        echo "[损坏] $FILENAME ($FILESIZE) -> $FOLDER" | tee -a "$LOG_FILE"
        if [ "$DRY_RUN" = false ]; then
            echo "  -> 删除文件夹: $FOLDER" | tee -a "$LOG_FILE"
            rm -rf "$FOLDER"
        else
            echo "  -> [试运行] 将删除: $FOLDER" | tee -a "$LOG_FILE"
        fi
    else
        GOOD=$((GOOD + 1))
        echo "[正常] $FILENAME ($FILESIZE)" | tee -a "$LOG_FILE"
    fi
done

echo "---" | tee -a "$LOG_FILE"
echo "检测完成: 正常=$GOOD, 损坏=$BAD" | tee -a "$LOG_FILE"
echo "日志已保存: $LOG_FILE"
