#!/bin/bash
# Runbook: 诊断信息采集 - 收集系统诊断信息
# Usage: collect_diagnostics.sh [hostname]

HOSTNAME="${1:-$(hostname)}"
OUTPUT_DIR="/tmp/diagnostics_${HOSTNAME}_$(date +%Y%m%d_%H%M%S)"
mkdir -p "${OUTPUT_DIR}"

echo "[$(date)] Collecting diagnostics for ${HOSTNAME}"
echo "Output directory: ${OUTPUT_DIR}"

# System info
echo "=== System Info ===" > "${OUTPUT_DIR}/system_info.txt"
uname -a >> "${OUTPUT_DIR}/system_info.txt"
uptime >> "${OUTPUT_DIR}/system_info.txt"

# CPU & Memory
echo "=== CPU Usage ===" > "${OUTPUT_DIR}/cpu.txt"
top -bn1 | head -20 >> "${OUTPUT_DIR}/cpu.txt" 2>/dev/null || echo "top not available" >> "${OUTPUT_DIR}/cpu.txt"

echo "=== Memory Usage ===" > "${OUTPUT_DIR}/memory.txt"
free -h >> "${OUTPUT_DIR}/memory.txt" 2>/dev/null || cat /proc/meminfo >> "${OUTPUT_DIR}/memory.txt" 2>/dev/null

echo "=== Disk Usage ===" > "${OUTPUT_DIR}/disk.txt"
df -h >> "${OUTPUT_DIR}/disk.txt" 2>/dev/null

# Network
echo "=== Network Connections ===" > "${OUTPUT_DIR}/network.txt"
ss -tlnp >> "${OUTPUT_DIR}/network.txt" 2>/dev/null || netstat -tlnp >> "${OUTPUT_DIR}/network.txt" 2>/dev/null

# Top processes
echo "=== Top Processes ===" > "${OUTPUT_DIR}/processes.txt"
ps aux --sort=-%mem | head -20 >> "${OUTPUT_DIR}/processes.txt" 2>/dev/null

# Recent logs
echo "=== Recent System Logs ===" > "${OUTPUT_DIR}/recent_logs.txt"
journalctl --since "1 hour ago" --no-pager -n 100 >> "${OUTPUT_DIR}/recent_logs.txt" 2>/dev/null || \
    tail -100 /var/log/syslog >> "${OUTPUT_DIR}/recent_logs.txt" 2>/dev/null

# Summary
echo "=== Summary ===" > "${OUTPUT_DIR}/summary.txt"
echo "Hostname: ${HOSTNAME}" >> "${OUTPUT_DIR}/summary.txt"
echo "Collected at: $(date)" >> "${OUTPUT_DIR}/summary.txt"
echo "Files:" >> "${OUTPUT_DIR}/summary.txt"
ls -la "${OUTPUT_DIR}/" >> "${OUTPUT_DIR}/summary.txt"

echo "[$(date)] Diagnostics collected in ${OUTPUT_DIR}"
cat "${OUTPUT_DIR}/summary.txt"

exit 0
