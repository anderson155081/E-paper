#!/usr/bin/env bash
# 在全新的 Oracle Cloud Ubuntu 24.04（ARM）主機上安裝電子紙伺服器。可以重複執行。
# 用法（在主機上）：
#   curl -fsSL https://raw.githubusercontent.com/anderson155081/E-paper/main/deploy/setup.sh | bash
set -euo pipefail

REPO_URL="${REPO_URL:-https://github.com/anderson155081/E-paper.git}"
APP_DIR=/opt/elec-paper
ENV_FILE="$APP_DIR/server/.env"
UV="$HOME/.local/bin/uv"
SKIP_SYSTEM="${SKIP_SYSTEM:-0}"   # 1 = 不碰 iptables／systemd／Caddy（只給測試用）

say()  { printf '\n\033[1m▶ %s\033[0m\n' "$*"; }
# ask PROMPT NAME：環境變數 SETUP_<NAME> 有設定（可以是空字串）就直接用，不然從鍵盤讀
ask()  {
  local prompt="$1" preset="SETUP_$2" var
  if [ -n "${!preset+x}" ]; then printf '%s' "${!preset}"; return; fi
  read -r -p "$prompt" var < /dev/tty; printf '%s' "$var"
}
get_env() { [ -f "$ENV_FILE" ] && grep -E "^$1=" "$ENV_FILE" | tail -1 | cut -d= -f2- || true; }
set_env() {
  local key="$1" value="$2"
  touch "$ENV_FILE"; chmod 600 "$ENV_FILE"
  if grep -qE "^$key=" "$ENV_FILE"; then
    python3 - "$ENV_FILE" "$key" "$value" <<'PY'
import sys
path, key, value = sys.argv[1:]
lines = open(path).read().splitlines()
lines = [f"{key}={value}" if l.startswith(f"{key}=") else l for l in lines]
open(path, "w").write("\n".join(lines) + "\n")
PY
  else
    printf '%s=%s\n' "$key" "$value" >> "$ENV_FILE"
  fi
}

say "1/7 安裝系統套件"
export DEBIAN_FRONTEND=noninteractive
echo iptables-persistent iptables-persistent/autosave_v4 boolean true | sudo debconf-set-selections
echo iptables-persistent iptables-persistent/autosave_v6 boolean true | sudo debconf-set-selections
sudo apt-get update -qq
sudo apt-get install -y -qq git curl python3 libatomic1 debian-keyring debian-archive-keyring apt-transport-https gnupg iptables-persistent > /dev/null
if ! command -v caddy > /dev/null; then
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' \
    | sudo gpg --batch --yes --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' \
    | sudo tee /etc/apt/sources.list.d/caddy-stable.list > /dev/null
  sudo apt-get update -qq
  sudo apt-get install -y -qq caddy > /dev/null
fi

say "2/7 開放網頁連接埠 80、443"
if [ "$SKIP_SYSTEM" != 1 ]; then
  for port in 80 443; do
    if ! sudo iptables -C INPUT -p tcp -m state --state NEW --dport "$port" -j ACCEPT 2> /dev/null; then
      sudo iptables -I INPUT 1 -p tcp -m state --state NEW --dport "$port" -j ACCEPT
    fi
  done
  sudo netfilter-persistent save > /dev/null
fi

say "3/7 下載程式"
[ -x "$UV" ] || curl -LsSf https://astral.sh/uv/install.sh | sh > /dev/null
if [ -d "$APP_DIR/.git" ]; then
  git -C "$APP_DIR" pull --ff-only
else
  sudo mkdir -p "$APP_DIR" && sudo chown "$USER" "$APP_DIR"
  git clone -q "$REPO_URL" "$APP_DIR"
fi

say "4/7 安裝 Python 套件與排版用的 Chromium（第一次約 3–5 分鐘）"
cd "$APP_DIR/server"
"$UV" sync -q
sudo "$APP_DIR/server/.venv/bin/playwright" install-deps chromium > /dev/null
"$UV" run playwright install chromium > /dev/null

say "5/7 設定（已經設定過的項目不會再問）"
[ -n "$(get_env CWA_API_KEY)" ] || set_env CWA_API_KEY "$(ask '氣象署授權碼 CWA-...：' CWA_API_KEY)"
[ -n "$(get_env DUCKDNS_DOMAIN)" ] || set_env DUCKDNS_DOMAIN "$(ask 'DuckDNS 子網域（只填名字，例如 anderson-wall）：' DUCKDNS_DOMAIN | sed 's/\.duckdns\.org$//')"
[ -n "$(get_env DUCKDNS_TOKEN)" ] || set_env DUCKDNS_TOKEN "$(ask 'DuckDNS token：' DUCKDNS_TOKEN)"
[ -n "$(get_env DATA_DIR)" ] || set_env DATA_DIR ./data
if [ -z "$(get_env APP_PASSWORD)" ]; then
  v="$(ask '要沿用 Mac 上的 APP_PASSWORD 嗎？貼上，或直接按 Enter 產生新的：' APP_PASSWORD)"
  [ -z "$v" ] || set_env APP_PASSWORD "$v"
fi
if [ -z "$(get_env DEVICE_TOKEN)" ]; then
  v="$(ask '要沿用 Mac 上的 DEVICE_TOKEN 嗎？貼上，或直接按 Enter 產生新的：' DEVICE_TOKEN)"
  [ -z "$v" ] || set_env DEVICE_TOKEN "$v"
fi
"$UV" run python -m elecpaper.secrets_init "$ENV_FILE" > /dev/null
DOMAIN="$(get_env DUCKDNS_DOMAIN).duckdns.org"

say "6/7 設定自動啟動、HTTPS、DuckDNS 自動更新"
if [ "$SKIP_SYSTEM" != 1 ]; then
  sudo cp "$APP_DIR/deploy/elec-paper.service" "$APP_DIR/deploy/duckdns.service" "$APP_DIR/deploy/duckdns.timer" /etc/systemd/system/
  # Let's Encrypt only: the board trusts just the ISRG roots (firmware/include/ca_certs.h)
  printf '%s {\n\ttls {\n\t\tissuer acme\n\t}\n\trequest_body {\n\t\tmax_size 200MB\n\t}\n\treverse_proxy 127.0.0.1:8000\n}\n' "$DOMAIN" \
    | sudo tee /etc/caddy/Caddyfile > /dev/null
  sudo systemctl daemon-reload
  sudo systemctl start duckdns.service || echo "  ⚠️ DuckDNS 更新失敗，請確認 token 是否正確（之後每 5 分鐘會自動再試）"
  sudo systemctl enable --now duckdns.timer elec-paper.service > /dev/null 2>&1
  sudo systemctl restart elec-paper.service
  sudo systemctl reload caddy || sudo systemctl restart caddy
fi

say "7/7 檢查（HTTPS 憑證第一次申請可能要等 1–2 分鐘）"
ok=0
if [ "$SKIP_SYSTEM" != 1 ]; then
  for _ in $(seq 1 18); do
    if curl -fsS -o /dev/null "https://$DOMAIN/"; then ok=1; break; fi
    sleep 10
  done
fi
if [ "$ok" = 1 ]; then
  code="$(curl -s -o /dev/null -w '%{http_code}' "https://$DOMAIN/api/app/status")"
  echo "  ✅ https://$DOMAIN/ 可以連線（未登入的 API 回 $code，應該是 401）"
else
  cat <<MSG
  ⚠️ 還連不到 https://$DOMAIN/ 。安裝已完成，常見原因：
     1. DuckDNS 還沒指到這台主機： dig +short $DOMAIN  （應該是這台的公開 IP）
     2. Oracle 的 Security List 沒有開 TCP 80、443（見教學 07 第 3 節）
     3. 憑證還在申請： sudo journalctl -u caddy -n 50
     4. 伺服器狀態： sudo journalctl -u elec-paper -n 50
  修好後不用重裝，等一兩分鐘再用手機打開網址即可。
MSG
fi

cat <<MSG

────────────────────────────────────────
 完成！請記下這些資訊（也存在 $ENV_FILE）

 手機 app 網址： https://$DOMAIN
 手機 app 密碼： $(get_env APP_PASSWORD)
 板子裝置金鑰： $(get_env DEVICE_TOKEN)
   （填進 firmware/include/secrets.h 的 DEVICE_TOKEN，
     SERVER_URL 填 "https://$DOMAIN"）

 日後更新程式： $APP_DIR/deploy/update.sh
────────────────────────────────────────
MSG
