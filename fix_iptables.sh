#!/bin/bash
echo "=== 备份并修改 daemon.json ==="
sudo cp /etc/docker/daemon.json /etc/docker/daemon.json.bak
sudo tee /etc/docker/daemon.json > /dev/null <<'EOF'
{
  "registry-mirrors": [
    "https://docker.m.daocloud.io",
    "https://huecker.io",
    "https://dockerhub.timeweb.cloud",
    "https://noohub.ru"
  ],
  "iptables": true,
  "ip6tables": true,
  "storage-driver": "vfs"
}
EOF
echo "=== 修改后内容 ==="
cat /etc/docker/daemon.json
echo "=== 重启 dockerd ==="
sudo systemctl restart docker
sleep 5
echo "=== dockerd 状态 ==="
systemctl is-active docker
