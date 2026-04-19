#!/bin/bash
# Runbook: 日志清理 - 清理过期日志释放磁盘空间
# Usage: cleanup_logs.sh [days_to_keep]

DAYS_TO_KEEP="${1:-7}"
LOG_DIRS=("/var/log" "/tmp")

echo "[$(date)] Starting log cleanup (keeping ${DAYS_TO_KEEP} days)"

FREED_BEFORE=$(df -BM / | tail -1 | awk '{print $4}')

# Clean old log files
for dir in "${LOG_DIRS[@]}"; do
    if [ -d "$dir" ]; then
        echo "Cleaning ${dir}..."
        find "$dir" -type f -name "*.log" -mtime +${DAYS_TO_KEEP} -delete 2>/dev/null
        find "$dir" -type f -name "*.log.*" -mtime +${DAYS_TO_KEEP} -delete 2>/dev/null
        find "$dir" -type f -name "*.gz" -mtime +${DAYS_TO_KEEP} -delete 2>/dev/null
    fi
done

# Clean journal logs older than N days
if command -v journalctl &> /dev/null; then
    journalctl --vacuum-time="${DAYS_TO_KEEP}d" 2>/dev/null
fi

# Clean docker logs (truncate, not delete)
if command -v docker &> /dev/null; then
    for cid in $(docker ps -q 2>/dev/null); do
        log_path=$(docker inspect --format='{{.LogPath}}' "$cid" 2>/dev/null)
        if [ -n "$log_path" ] && [ -f "$log_path" ]; then
            truncate -s 0 "$log_path" 2>/dev/null
        fi
    done
fi

FREED_AFTER=$(df -BM / | tail -1 | awk '{print $4}')

echo "[$(date)] Cleanup completed"
echo "Disk before: ${FREED_BEFORE}, after: ${FREED_AFTER}"

exit 0
