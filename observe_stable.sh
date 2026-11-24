#!/bin/bash
echo "=== 观察 dockerd + PID1 稳定性 (120秒) ==="
for i in $(seq 1 12); do
  d=$(ps -o etime= -p $(pgrep -x dockerd | head -1) 2>/dev/null)
  p=$(ps -o etime= -p 1 2>/dev/null)
  echo "$(date +%H:%M:%S) dockerd=$d pid1=$p"
  sleep 10
done
