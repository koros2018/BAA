#!/bin/bash
echo "=== 观察 WSL 重启频率 (300秒) ==="
prev=""
count=0
for i in $(seq 1 30); do
  et=$(ps -o etime= -p $(pgrep -x dockerd | head -1) 2>/dev/null)
  echo "$(date +%H:%M:%S) dockerd_etime=$et"
  sleep 10
done
