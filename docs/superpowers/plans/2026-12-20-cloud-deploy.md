# 雲端部署 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 伺服器加上登入與裝置金鑰、韌體改走 HTTPS，並提供在 Oracle Cloud A1（Ubuntu 24.04 arm64）上一鍵部署的腳本與中文教學。

**Architecture:** FastAPI 新增 `auth.py`：手機 app 用 HMAC 簽章 cookie，板子用 Bearer 金鑰，兩者以 FastAPI dependency 套在各自 router 上。雲端由 Caddy 終結 TLS 並反向代理到 `127.0.0.1:8000`；systemd 管理服務與 DuckDNS 更新 timer。韌體依 `SERVER_URL` 的 scheme 選 `WiFiClientSecure`（內建 CA bundle）或一般 `WiFiClient`。

**Tech Stack:** 既有（Python 3.12+ / FastAPI / uv / Playwright；PlatformIO arduino-esp32 3.x）＋ Caddy 2、systemd、bash、DuckDNS。

**Spec:** `docs/superpowers/specs/2026-12-20-cloud-deploy-design.md`

## Global Constraints

- `.env` 鍵名：`APP_PASSWORD`、`DEVICE_TOKEN`、`SESSION_SECRET`、`CWA_API_KEY`、`DATA_DIR`；雲端另有 `DUCKDNS_DOMAIN`（只填子網域名稱，不含 `.duckdns.org`）、`DUCKDNS_TOKEN`。全部不進 git。
- 自動產生的密碼／金鑰：`secrets.token_urlsafe(18)`（24 字元）；`SESSION_SECRET` 用 `token_urlsafe(32)`。
- Cookie：名稱 `ep_session`，`HttpOnly; SameSite=Lax; Path=/; Max-Age=7776000`（90 天），`Secure` 僅在請求 scheme 為 https 時加上。
- 防爆破：同一 IP 10 分鐘內錯 5 次 → 之後 10 分鐘回 429，訊息「嘗試太多次，請 10 分鐘後再試」。
- 錯誤訊息（繁中）：密碼錯「密碼不對」；未登入 401 `{"detail":"請先登入"}`；裝置金鑰錯 401 `{"detail":"裝置金鑰錯誤"}`。
- 雲端 uvicorn 綁 `127.0.0.1:8000`，參數 `--proxy-headers --forwarded-allow-ips 127.0.0.1`；Mac 開發維持 `0.0.0.0`。
- 部署路徑 `/opt/elec-paper`，服務名 `elec-paper.service`，執行使用者 `ubuntu`。
- Caddy 單次請求上限 200MB。
- 韌體 `secrets.h`：`WIFI_SSID`、`WIFI_PASS`、`SERVER_URL`、`DEVICE_TOKEN`（移除 `SERVER_HOST`／`SERVER_PORT`）。
- 教學全部繁體中文，順序 06 → 10，08（DuckDNS）一定在 09（部署）之前。
- 第一批所有既有行為（30 秒輪詢、只在完整 960,000 bytes 時刷屏、Asia/Taipei、刷新規則）不變。

## Review Focus

1. **舊的手機 app 分頁在升級後仍開著**：所有 API 回 401 → 必須跳到登入畫面，而不是一直顯示錯誤 toast → Task 3 驗證步驟。
2. **竄改或過期的 cookie、空字串 cookie、錯誤格式**：一律 401、不可 500 → Task 2 測試。
3. **`.env` 缺任何一個祕密時啟動**：`run.sh`／`setup.sh` 會補齊；但若有人直接跑 `python -m elecpaper.main` 且缺祕密 → 啟動失敗並說明，而不是「無密碼」模式 → Task 2 測試。
4. **板子金鑰錯誤**：不可每 30 秒狂打伺服器，要退避到 5 分鐘並在序列埠說明 → Task 5 驗證。
5. **setup.sh 重跑**（第二次執行、或更新後再執行）：不覆蓋既有 `.env` 與資料、不重複加 iptables 規則 → Task 6 測試（`bash -n`、shellcheck、在乾淨的 docker ubuntu:24.04 arm64 跑兩次若可行）。

---

## 檔案結構

```
server/elecpaper/auth.py            # 簽章 cookie、限流、FastAPI dependencies、login/logout 路由
server/elecpaper/secrets_init.py    # 補齊 .env 祕密：python -m elecpaper.secrets_init .env [--reuse-from-prompt]
server/elecpaper/config.py          # +app_password, device_token, session_secret
server/elecpaper/main.py            # 套用 dependency；缺祕密時拒絕啟動；--host 參數
server/web/app.js, style.css        # 登入畫面、登出、401 處理
server/run.sh                       # 呼叫 secrets_init
server/scripts/export-data.sh
deploy/setup.sh, deploy/update.sh
deploy/Caddyfile.tmpl, deploy/elec-paper.service, deploy/duckdns.service, deploy/duckdns.timer
firmware/include/secrets.example.h, firmware/src/netclient.cpp
docs/guides/06-註冊Oracle雲端.md … 10-搬家與重新燒錄.md
```

---

### Task 1: 教學 06–08（使用者可以先開始註冊）

**Files:** Create `docs/guides/06-註冊Oracle雲端.md`, `07-建立雲端主機.md`, `08-DuckDNS網址.md`

- [ ] **Step 1:** 06：註冊（Email、信用卡驗證不扣款）、**家目錄區選大阪或東京（之後不能改）**、**升級 Pay As You Go（必做，避免閒置回收；Always Free 資源仍免費）**、預算警示「超過 1 美元寄信」。
- [ ] **Step 2:** 07：建立 Instance（Image: Canonical Ubuntu 24.04；Shape: VM.Standard.A1.Flex，2 OCPU／12GB；下載 SSH 私鑰；Boot volume 50GB）；VCN Security List 加 Ingress 80、443（0.0.0.0/0, TCP）；「Out of capacity」時的處理：換 Availability Domain、換時段、改 1 OCPU／6GB。記下公開 IP；Mac 上 `chmod 600 金鑰` 與 `ssh -i 金鑰 ubuntu@IP` 測試。
- [ ] **Step 3:** 08：DuckDNS 用 GitHub 或 Google 登入、建立子網域、把 current ip 改成主機公開 IP、記下 token；用 `dig +short 名稱.duckdns.org` 或 `ping` 確認。
- [ ] **Step 4:** Commit `docs: guides for Oracle signup, VM creation, DuckDNS`。

---

### Task 2: 伺服器驗證

**Files:**
- Create: `server/elecpaper/auth.py`, `server/elecpaper/secrets_init.py`
- Modify: `server/elecpaper/config.py`, `server/elecpaper/main.py`, `server/elecpaper/api_app.py`, `server/elecpaper/api_device.py`, `server/tests/conftest.py`, `server/.env.example`, `server/run.sh`
- Test: `server/tests/test_auth.py`, `server/tests/test_secrets_init.py`

**Interfaces:**
- Produces:
  - `Settings`: `app_password: str = ""`, `device_token: str = ""`, `session_secret: str = ""`
  - `auth.sign_session(secret: str, expires: int) -> str`（格式 `"<expires>.<hex hmac>"`）
  - `auth.verify_session(secret: str, token: str | None, now: int) -> bool`
  - `class auth.LoginLimiter(max_fail=5, window=600)`: `blocked(ip: str, now: float) -> bool`, `fail(ip, now)`, `reset(ip)`
  - `auth.require_app(request) -> None`（dependency；401 `請先登入`）
  - `auth.require_device(request) -> None`（dependency；401 `裝置金鑰錯誤`；用 `hmac.compare_digest`）
  - `auth.router`：`POST /api/app/login {"password": str}` → 204 + cookie，錯 401 `密碼不對`，被鎖 429；`POST /api/app/logout` → 204 清 cookie
  - `main.create_app` 在三個祕密任一為空時 `raise SystemExit("…請執行 ./run.sh 產生 .env …")`
  - `main.app_from_env() -> FastAPI`：uvicorn `--factory` 用；讀 `Settings()` 後呼叫 `create_app`（測試：設好三個祕密的環境變數後回傳 FastAPI 實例）
  - `secrets_init.ensure(env_path: Path, reuse: dict[str, str] | None = None) -> dict[str, str]`：補齊缺少的 `APP_PASSWORD`、`DEVICE_TOKEN`、`SESSION_SECRET`，保留既有值與其他行，回傳「這次新產生或沿用」的鍵值；CLI `python -m elecpaper.secrets_init .env` 印出新值

- [ ] **Step 1: 寫失敗測試**（`test_auth.py`，用未帶 cookie／header 的 `TestClient`）

```python
def test_app_api_requires_login(anon): assert anon.get("/api/app/status").status_code == 401
def test_static_app_needs_no_login(anon): assert anon.get("/").status_code == 200
def test_wrong_password(anon): assert anon.post("/api/app/login", json={"password": "x"}).json()["detail"] == "密碼不對"
def test_login_then_access(anon):
    assert anon.post("/api/app/login", json={"password": "pw"}).status_code == 204
    assert "ep_session" in anon.cookies and anon.get("/api/app/status").status_code == 200
def test_logout(anon): ...                      # login → logout → 401
def test_tampered_cookie(anon): ...             # 改簽章最後一字 → 401；"" → 401；"abc" → 401；"1.2.3" → 401
def test_expired_session(): assert not verify_session("s", sign_session("s", 100), now=101)
def test_lockout_after_five_failures(anon):     # 5 次錯 → 第 6 次（即使密碼對）429，訊息符合
def test_device_requires_token(anon):
    assert anon.get("/api/device/frame").status_code == 401
    assert anon.get("/api/device/frame", headers={"Authorization": "Bearer nope"}).status_code == 401
    assert anon.get("/api/device/frame", headers={"Authorization": "Bearer tok"}).status_code in (200, 204)
def test_cookie_not_secure_on_http(anon): ...   # Set-Cookie 不含 Secure
def test_missing_secrets_refuse_start(tmp_path):
    with pytest.raises(SystemExit): create_app(Settings(data_dir=tmp_path), start_background=False)
```
`test_secrets_init.py`：空檔 → 三個鍵都產生且長度 ≥ 24；已有 `APP_PASSWORD=abc` → 保留；`reuse={"DEVICE_TOKEN": "x"*24}` → 用它；其他行（`CWA_API_KEY=…`）原樣保留；跑兩次第二次回傳空 dict。

- [ ] **Step 2:** `uv run pytest tests/test_auth.py tests/test_secrets_init.py -q` → FAIL。
- [ ] **Step 3:** 實作；`conftest.py` 的 `settings` 改帶 `app_password="pw", device_token="tok", session_secret="s"*32`，`client`／`app_client` fixture 先登入並設 `Authorization: Bearer tok`，讓既有測試照常通過；另加 `anon` fixture。`run.sh` 在 `uv sync` 後執行 `uv run python -m elecpaper.secrets_init .env`。
- [ ] **Step 4:** 全部測試通過。
- [ ] **Step 5:** Commit `feat(server): app login and device token`。

---

### Task 3: 手機 app 登入畫面

**Files:** Modify `server/web/app.js`, `server/web/style.css`

- [ ] **Step 1:** `api()` 收到 401 且路徑不是 `/login` → 呼叫 `showLogin()`；記住目前分頁，登入成功後 `go(那個分頁)`。
- [ ] **Step 2:** `showLogin()`：隱藏 tab bar，畫面顯示 app 圖示、「牆面」、密碼欄（`type=password`, `autocomplete=current-password`）、「登入」按鈕；Enter 送出；錯誤訊息顯示在欄位下方（用伺服器回的 detail）。
- [ ] **Step 3:** 設定頁最下方加「登出」（`btn danger wide`），按下 → `POST /logout` → `showLogin()`。
- [ ] **Step 4: 驗證（Playwright，iPhone 15，淺色＋深色）**：未登入開 `/` → 看到登入畫面；錯密碼 → 「密碼不對」；對的密碼 → 牆面頁；設定 → 登出 → 回登入畫面；無橫向捲動、無 pageerror。截圖目視檢查。
- [ ] **Step 5:** Commit `feat(web): login screen and logout`。

---

### Task 4: 搬資料腳本

**Files:** Create `server/scripts/export-data.sh`

- [ ] **Step 1:** `tar -czf elecpaper-data-$(date +%Y%m%d).tar.gz --exclude=cache -C server data`，印出檔案位置與下一步 `scp` 指令範本；`data/` 不存在時說明並結束 1。
- [ ] **Step 2:** 驗證：在 repo 根目錄跑一次，`tar -tzf` 列出含 `data/elecpaper.db`、`data/photos/`，不含 `data/cache/`。`shellcheck`。
- [ ] **Step 3:** Commit `feat: data export script`。

---

### Task 5: 韌體 SERVER_URL、裝置金鑰、HTTPS

**Files:** Modify `firmware/include/secrets.example.h`, `firmware/src/netclient.cpp`；使用者的 `firmware/include/secrets.h`（本機，不進 git）

- [ ] **Step 1:** `secrets.example.h` 改為 `SERVER_URL`、`DEVICE_TOKEN`；把使用者現有 `secrets.h` 轉成新格式（`SERVER_URL "http://<mac>.local:8000"` 對應原本的 host/port，`DEVICE_TOKEN` 取自 Mac 的 `server/.env`）——只改這兩個鍵，WiFi 兩行不動。
- [ ] **Step 2:** `netclient.cpp`：
  - `static bool tls = String(SERVER_URL).startsWith("https://")`；tls 時用 `WiFiClientSecure` 並 `setCACertBundle`（arduino-esp32 3.x 內建 bundle），否則 `WiFiClient`；`http.begin(client, url)`。
  - http 且主機名以 `.local` 結尾時才做 mDNS 解析（沿用既有邏輯）。
  - 每個請求加 `Authorization: Bearer DEVICE_TOKEN`。
  - `fetch_frame` 收到 401 → 印「裝置金鑰錯誤（401），5 分鐘後重試」並回傳新的 `FetchResult::Unauthorized`；`main.cpp` 對它直接用 300 秒等待。
- [ ] **Step 3:** `pio run` 編譯成功。
- [ ] **Step 4: 驗證（Mac http 模式）**：燒錄 → 序列埠 `frame: 200 …`／`304`；把 Mac `.env` 的 `DEVICE_TOKEN` 暫改錯並重啟伺服器 → 序列埠出現 401 訊息，下一次請求在約 300 秒後；改回後恢復。
- [ ] **Step 5:** Commit `feat(firmware): server URL, device token, HTTPS support`。（https 實測在 Task 8。）

---

### Task 6: 部署腳本

**Files:** Create `deploy/setup.sh`, `deploy/update.sh`, `deploy/Caddyfile.tmpl`, `deploy/elec-paper.service`, `deploy/duckdns.service`, `deploy/duckdns.timer`

- [ ] **Step 1:** `elec-paper.service`：`User=ubuntu`、`WorkingDirectory=/opt/elec-paper/server`、`ExecStart=/home/ubuntu/.local/bin/uv run uvicorn elecpaper.main:app_from_env --host 127.0.0.1 --port 8000 --proxy-headers --forwarded-allow-ips 127.0.0.1`、`Restart=always`、`RestartSec=5`、`Environment=TZ=Asia/Taipei`。（`ExecStart` 加上 `--factory`，使用 Task 2 的 `main.app_from_env`。）
- [ ] **Step 2:** `Caddyfile.tmpl`：`{$DOMAIN}.duckdns.org { request_body { max_size 200MB }  reverse_proxy 127.0.0.1:8000 }`，setup 時以 `envsubst` 產生 `/etc/caddy/Caddyfile`。
- [ ] **Step 3:** `duckdns.service`（oneshot，`curl -fsS "https://www.duckdns.org/update?domains=$DUCKDNS_DOMAIN&token=$DUCKDNS_TOKEN&ip="`，`EnvironmentFile=/opt/elec-paper/server/.env`）＋ `duckdns.timer`（`OnBootSec=1min`、`OnUnitActiveSec=5min`）。
- [ ] **Step 4:** `setup.sh`（`set -euo pipefail`，可重跑）：
  1. `sudo apt-get update && sudo apt-get install -y git curl debian-keyring debian-archive-keyring apt-transport-https iptables-persistent`；照 Caddy 官方 apt 來源安裝 caddy。
  2. iptables：只有在規則不存在時才插入 `INPUT -p tcp --dport 80/443 -j ACCEPT`（放在 REJECT 之前），`netfilter-persistent save`。
  3. 安裝 uv（若無）；`/opt/elec-paper` 不存在則 `sudo git clone https://github.com/anderson155081/E-paper.git /opt/elec-paper && chown -R ubuntu`，存在則 `git pull`。
  4. `cd server && uv sync && uv run playwright install --with-deps chromium`。
  5. `.env` 不存在或缺鍵：互動式詢問 `CWA_API_KEY`、`DUCKDNS_DOMAIN`、`DUCKDNS_TOKEN`、「沿用 Mac 的 APP_PASSWORD（直接 Enter 產生新的）」、「沿用 Mac 的 DEVICE_TOKEN」→ 呼叫 `secrets_init.ensure(reuse=…)`；已有的值不再問。
  6. 安裝三個 systemd unit 與 Caddyfile，`daemon-reload`，`enable --now` 服務與 timer，`systemctl reload caddy`。
  7. 自我檢查：每 10 秒重試、最多 3 分鐘 `curl -fsS https://$DUCKDNS_DOMAIN.duckdns.org/`；成功再確認 `/api/app/status` 回 401。失敗時不 exit 1，印出原因清單與檢查指令（`dig +short …`、`sudo journalctl -u caddy -n 50`、Oracle Security List）。
  8. 最後印出：app 網址、APP_PASSWORD、DEVICE_TOKEN（提示記下）。
- [ ] **Step 5:** `update.sh`：`cd /opt/elec-paper && git pull && cd server && uv sync && sudo systemctl restart elec-paper && systemctl --no-pager status elec-paper | head -5`。
- [ ] **Step 6: 驗證**：`bash -n deploy/*.sh`、`shellcheck deploy/*.sh server/scripts/*.sh` 無 error；`systemd-analyze verify`（若 Mac 上無則跳過並記錄）。
- [ ] **Step 7:** Commit `feat(deploy): Oracle VM setup and update scripts`。

---

### Task 7: 教學 09–10 與 README

**Files:** Create `docs/guides/09-部署與更新.md`, `10-搬家與重新燒錄.md`；Modify `README.md`, `docs/guides/02-啟動伺服器.md`（提到登入密碼）

- [ ] **Step 1:** 09：SSH 連線 → `curl -fsSL https://raw.githubusercontent.com/anderson155081/E-paper/main/deploy/setup.sh | bash` → 回答問題（附上「沿用 Mac 密碼」怎麼從 Mac 的 `server/.env` 複製）→ 記下輸出 → 手機開網址登入；日後更新：`/opt/elec-paper/deploy/update.sh`；看紀錄：`journalctl -u elec-paper -f`。
- [ ] **Step 2:** 10：Mac 上 `server/scripts/export-data.sh` → `scp` 上傳 → 主機 `sudo systemctl stop elec-paper && tar -xzf … -C /opt/elec-paper/server && sudo systemctl start elec-paper` → 改 `secrets.h` 的 `SERVER_URL` 為 `https://名稱.duckdns.org` → 燒錄 → 手機刪掉舊的「牆面」、用新網址重新加入主畫面 → 停掉 Mac 上的伺服器。
- [ ] **Step 3:** README 快速開始加入 06–10。02 補「第一次執行會產生登入密碼，印在終端機，也存在 `server/.env`」。
- [ ] **Step 4:** Commit `docs: deployment, migration guides`。

---

### Task 8: 實際上線（需要使用者）

- [ ] **Step 1:** 使用者完成 06–08，提供：主機 IP、DuckDNS 子網域（不需要提供私鑰或 token 給我；指令由使用者在自己的終端機執行，或使用者同意後由我透過 SSH 代為執行）。
- [ ] **Step 2:** 依 09 部署；確認自我檢查通過。
- [ ] **Step 3:** 依 10 搬資料、燒錄板子；序列埠看到 https 下的 `frame: 200` 與之後的 `304`。
- [ ] **Step 4:** 手機在**行動網路**（關掉 WiFi）下登入 app、推送頁面，牆面約 30 秒內刷新。
- [ ] **Step 5:** 停掉 Mac 伺服器；`git push`。
