#!/bin/bash
echo "=== WSL IP 稳定性 ==="
for i in 1 2 3; do
  echo "$(date +%H:%M:%S) IP=$(hostname -I | awk '{print $1}')"
  sleep 5
done
