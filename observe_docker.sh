#!/bin/bash
echo "=== 观察 dockerd 稳定性 (180秒) ==="
for i in $(seq 1 18); do
  et=$(ps -o etime= -p $(pgrep -x dockerd | head -1) 2>/dev/null)
  echo "$(date +%H:%M:%S) dockerd_etime=$et"
  sleep 10
done
