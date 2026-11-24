#!/bin/bash
echo "=== 测试容器内网络 ==="
docker run --rm alpine:latest sh -c 'echo "--- DNS ---"; cat /etc/resolv.conf; echo "--- ping 8.8.8.8 ---"; ping -c 2 -W 3 8.8.8.8 2>&1 | tail -3; echo "--- wget deb.debian.org ---"; wget -q -O /dev/null --timeout=5 http://deb.debian.org/debian/dists/trixie/InRelease && echo OK || echo FAIL' 2>&1 | head -20
