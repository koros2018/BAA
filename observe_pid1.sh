#!/bin/bash
echo "=== 观察 systemd PID1 (60秒) ==="
for i in 1 2 3 4 5 6; do
  echo "t=${i}0s: $(date +%H:%M:%S) pid1_etime=$(ps -o etime= -p 1 2>/dev/null)"
  sleep 10
done
