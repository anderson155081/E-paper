#!/usr/bin/env bash
# 更新雲端主機上的程式：在主機上執行  /opt/elec-paper/deploy/update.sh
set -euo pipefail
cd /opt/elec-paper
git pull --ff-only
cd server
"$HOME/.local/bin/uv" sync -q
sudo systemctl restart elec-paper
sleep 3
systemctl --no-pager --lines=0 status elec-paper | head -3
echo "更新完成。"
