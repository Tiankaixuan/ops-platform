#!/bin/bash
# Runbook: 服务重启 - 重启异常服务进程
# Usage: restart_service.sh <service_name>

SERVICE_NAME="${1:-node-exporter}"
echo "[$(date)] Restarting service: ${SERVICE_NAME}"

if command -v systemctl &> /dev/null; then
    systemctl restart "${SERVICE_NAME}" 2>&1
    EXIT_CODE=$?
elif command -v service &> /dev/null; then
    service "${SERVICE_NAME}" restart 2>&1
    EXIT_CODE=$?
else
    # Docker-based restart
    docker restart "${SERVICE_NAME}" 2>&1
    EXIT_CODE=$?
fi

if [ $EXIT_CODE -eq 0 ]; then
    echo "[$(date)] Service ${SERVICE_NAME} restarted successfully"
else
    echo "[$(date)] Failed to restart ${SERVICE_NAME} (exit code: ${EXIT_CODE})"
fi

exit $EXIT_CODE
