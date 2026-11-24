#!/bin/bash
echo "=== Docker 卷 ==="
sudo ls -la /var/lib/docker/volumes/ 2>&1
echo
echo "=== baa-baa-1 容器挂载 ==="
sudo grep -o '"Mounts":\[[^]]*\]' /var/lib/docker/containers/7dfc73a5485b1974c1edc0d0e363f726444928c6bb9f47ffac94e4f990ccb77b/config.v2.json 2>/dev/null | head -c 1000
echo
echo "=== baa-postgres-1 容器挂载 ==="
sudo grep -o '"Mounts":\[[^]]*\]' /var/lib/docker/containers/a5482811232f4a263bb232840bb56fb6ce01e91e866fa692a0d2f1fef91fd91e/config.v2.json 2>/dev/null | head -c 1000
