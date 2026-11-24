#!/bin/bash
echo "=== 容器名称和镜像 ==="
for d in $(sudo ls /var/lib/docker/containers/); do
  cfg="/var/lib/docker/containers/$d/config.v2.json"
  name=$(sudo grep -o '"Name":"[^"]*"' "$cfg" 2>/dev/null | head -1)
  img=$(sudo grep -o '"Image":"[^"]*"' "$cfg" 2>/dev/null | head -1)
  echo "$d -> $name $img"
done
