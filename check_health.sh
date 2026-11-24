#!/bin/bash
echo "=== 端口监听 ==="
ss -tlnp 2>&1 | grep -E '8000|5432'
echo
echo "=== 容器内 health ==="
docker exec baa-baa-1 python3 -c "import urllib.request; r=urllib.request.urlopen('http://localhost:8000/health'); print('HTTP', r.status, r.read()[:200])" 2>&1
echo
echo "=== 本机 health ==="
curl -s -o /dev/null -w 'HTTP %{http_code}\n' http://localhost:8000/health 2>&1
