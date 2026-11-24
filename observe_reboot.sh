#!/bin/bash
echo "=== 观察 WSL 重启周期 (180秒) ==="
for i in $(seq 1 18); do
  et=$(ps -o etime= -p 1 2>/dev/null)
  echo "$(date +%H:%M:%S) pid1_etime=$et"
  sleep 10
done
