#!/usr/bin/env bash
# 把 Mac 上的伺服器資料（照片、資料庫、設定、目前畫面）打包，準備搬到雲端主機。
# 用法：在 elec-paper 資料夾執行  server/scripts/export-data.sh
set -euo pipefail
cd "$(dirname "$0")/.."   # server/

if [ ! -d data ]; then
  echo "找不到 server/data/，這台電腦上還沒有伺服器資料。" >&2
  exit 1
fi

out="$(pwd)/elecpaper-data-$(date +%Y%m%d).tar.gz"
tar -czf "$out" --exclude='data/cache' data
echo "已打包：$out"
echo "  $(du -h "$out" | cut -f1)，內容 $(tar -tzf "$out" | wc -l | tr -d ' ') 個檔案"
echo
echo "下一步（把 IP 換成你的主機）："
echo "  scp -i ~/.ssh/oracle-elec-paper.key \"$out\" ubuntu@主機IP:~/"
