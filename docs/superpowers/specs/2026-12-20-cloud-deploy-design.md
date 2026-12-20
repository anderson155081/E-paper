# 雲端部署（Oracle Cloud 永久免費）設計

日期：2026-12-20
前置：`2026-12-20-epaper-wall-display-design.md`（第一批，已完成並在使用中）

## 1. 目的

把伺服器從使用者的 MacBook 搬到 Oracle Cloud 的永久免費主機，24 小時運作。
- MacBook 可以自由帶走、闔上，牆上照樣依排程更新。
- 出門在外也能用手機 app 傳照片、推頁面（第一批只能在家用）。
- 取代原本「買樹莓派」的計畫。

使用者是初學者：Oracle 註冊、DuckDNS、建立主機、SSH、燒錄都要有一步一步的中文教學。

## 2. 範圍

### 要做
1. **伺服器加上驗證**：手機 app 用密碼登入；板子用裝置金鑰。
2. **HTTPS**：主機上的 Caddy 負責 TLS 與反向代理；網址用免費 DuckDNS 子網域。
3. **韌體改走 HTTPS**，並帶裝置金鑰。
4. **部署腳本**：在全新的 Ubuntu ARM 主機上一次裝好所有東西，並設成開機自動啟動；另有一行指令的更新流程。
5. **搬資料**：把 Mac 上的 `server/data/`（照片、資料庫、設定、快取）搬到主機。
6. **教學文件**：Oracle 註冊與升級隨用隨付、預算警示、建立主機與開防火牆、DuckDNS、部署、搬資料、重新燒錄板子。

### 不做
- 多使用者帳號、雙重驗證、忘記密碼流程（密碼存在主機 `.env`，可以直接改）。
- 自動備份（之後再加）。
- 容器化（Docker）。
- 讓 Mac 與雲端同時當正式伺服器；Mac 只留給開發測試。

### 反目標
- 伺服器上網後不需登入就能讀寫任何資料。
- 密碼或金鑰以明碼經網路傳送（必須 HTTPS）。
- 密碼、裝置金鑰、DuckDNS token 進入 git。
- 主機被 Oracle 判定閒置而回收，牆上永久停擺。
- 部署步驟需要使用者自己判斷或修改設定檔才能完成。

## 3. 限制與已知事實

- Oracle Always Free：Ampere A1 ARM，總額度 4 OCPU / 24GB；本案建議開滿 **4 OCPU / 24GB**（使用者之後可能在同一台放其他 app；額滿時先開小再調大）、Ubuntu 24.04（aarch64）、開機磁碟 100GB。
- 目前 `setup.sh` 會覆寫 `/etc/caddy/Caddyfile`，假設主機只放電子紙；同一台要加其他網站時，需改成各站獨立設定檔（`import sites/*`）。
- **閒置回收**：Always Free 帳號的主機若 7 天內 CPU、網路、記憶體使用率皆很低，會被回收。**決策：使用者把帳號升級為 Pay As You Go**（Always Free 資源仍免費、不會被回收），並設定預算警示（超過 1 美元寄信）。
- 主機的家目錄區（home region）註冊後不能改；建議大阪或東京，熱門地區 A1 常常額滿，要換時段或換地區重試。
- Oracle 的 Ubuntu 映像預設有 iptables 規則擋掉 80/443，除了在 VCN Security List 開放，主機內也要開。
- Playwright 支援 Linux arm64 的 Chromium（`playwright install --with-deps chromium`）。
- 板子（ESP32-S3，arduino-esp32 3.x）的 `WiFiClientSecure` 支援內建 CA bundle（含 Let's Encrypt 的 ISRG Root X1）。下載 960KB 走 TLS 可以接受。
- 所有時間仍固定用 `Asia/Taipei`，與主機所在時區無關（第一批已如此）。

## 4. 做法比較

| 做法 | 取捨 |
|---|---|
| **A. Oracle A1 + Caddy + DuckDNS（採用）** | 規格足夠跑 Chromium；Caddy 自動 HTTPS；DuckDNS 免費。需要信用卡註冊、升級 PAYG。 |
| B. Google Cloud e2-micro | 只有 1GB 記憶體，Chromium 很勉強；只能選美國地區。 |
| C. Render／Railway 等免費 PaaS | 會休眠，而且磁碟不持久，照片會遺失。 |
| D. Cloudflare Tunnel 從家中 Mac 對外 | 還是要 Mac 一直開著，沒有解決核心問題。 |

使用者選 A。

## 5. 設計

### 5.1 驗證（伺服器）
- `.env` 新增 `APP_PASSWORD`、`DEVICE_TOKEN`、`SESSION_SECRET`（雲端另有 `DUCKDNS_DOMAIN`、`DUCKDNS_TOKEN`）。`run.sh` 和部署腳本在缺少時自動產生（隨機 24 字元以上），並在終端機印出密碼與金鑰**一次**，提示使用者記下。
- **手機 app**
  - `POST /api/app/login {password}` → 正確時設定 cookie `ep_session`：內容為「到期時間」加 HMAC-SHA256 簽章（用 `SESSION_SECRET`），`HttpOnly; Secure（HTTPS 時）; SameSite=Lax; Max-Age=90 天`。
  - `POST /api/app/logout` 清除 cookie。
  - 除了 `login`，所有 `/api/app/*` 都要有效 cookie，否則回 401。
  - 前端靜態檔（HTML/CSS/JS/manifest/icon）不需登入；app 收到 401 時顯示登入畫面。
  - 防暴力破解：同一 IP 10 分鐘內錯 5 次 → 之後 10 分鐘回 429「嘗試太多次，請 10 分鐘後再試」。比較密碼用常數時間比較。
  - 改密碼：編輯主機 `.env` 再重啟；改 `SESSION_SECRET` 會讓所有裝置登出。
- **板子**：所有 `/api/device/*` 需要 `Authorization: Bearer <DEVICE_TOKEN>`，否則 401。
- 反向代理後的來源 IP：uvicorn 以 `--proxy-headers --forwarded-allow-ips 127.0.0.1` 取得真實 IP（給防爆破用）。
- 開發模式（Mac、HTTP）同樣要登入；cookie 的 `Secure` 只在請求是 HTTPS 時加上。

### 5.2 HTTPS 與網址
- 使用者在 DuckDNS 取得 `<name>.duckdns.org` 與 token，把子網域指到主機的公開 IP。
- Caddy 監聽 80/443，自動申請、續期 Let's Encrypt 憑證，反向代理到 `127.0.0.1:8000`。
- uvicorn 在雲端只綁 `127.0.0.1`，不直接對外。
- 上傳大小：Caddy 允許單次請求 200MB（多張 HEIC）。

### 5.3 韌體
- `secrets.h` 改為 `SERVER_URL`（例如 `"https://name.duckdns.org"` 或 `"http://192.168.0.30:8000"`）與 `DEVICE_TOKEN`；舊的 `SERVER_HOST`／`SERVER_PORT` 移除。
- `https://` 開頭時用 `WiFiClientSecure` 加內建 CA bundle 驗證憑證；`http://` 開頭時沿用原本做法（開發用）。`.local` 的 mDNS 解析只在 http 模式需要。
- 所有請求帶 `Authorization` header。
- 收到 401 時，序列埠印出「裝置金鑰錯誤」，並以最長退避（5 分鐘）重試，不刷屏。
- 其他行為不變：30 秒輪詢、只有收到完整 960,000 bytes 才刷屏、指數退避。

### 5.4 部署
- `deploy/setup.sh`（在主機上以 ubuntu 使用者執行，需要 sudo）：
  1. apt 更新；安裝 git、caddy；開放主機 iptables 的 80/443 並保存規則。
  2. 安裝 uv；clone 公開 repo 到 `/opt/elec-paper`（或更新）。
  3. `uv sync`、`playwright install --with-deps chromium`。
  4. 產生 `.env`（若不存在）：詢問 CWA 授權碼、DuckDNS 子網域與 DuckDNS token；再詢問「要沿用 Mac 上的 `APP_PASSWORD` 和 `DEVICE_TOKEN` 嗎？」——貼上就沿用，直接按 Enter 就自動產生新的。最後印出 app 密碼與裝置金鑰。*（建造者決定：沿用可以讓板子在 Mac 開發機與雲端之間切換時不必換金鑰）*
  4b. 安裝 DuckDNS 更新器：systemd timer 每 5 分鐘用 `.env` 裡的 token 把子網域指向主機目前的公開 IP，所以主機 IP 改變時會自動跟上。*（建造者決定）*
  5. 寫入 Caddyfile、systemd 服務 `elec-paper.service`（開機啟動、當掉 5 秒後自動重啟），然後啟動。
  6. 最後自我檢查：`curl https://<網址>/` 回 200、`/api/app/status` 未登入回 401。憑證可能要等一下才申請好，所以每 10 秒重試、最多 3 分鐘；仍失敗時不中斷安裝，印出可能原因（DuckDNS 還沒指到這台、Oracle 防火牆沒開 80/443）和檢查指令。
  - 教學順序固定為：先 08（DuckDNS），再 09（部署）。
- `deploy/update.sh`：`git pull`、`uv sync`、重啟服務。
- 資料夾 `server/data/` 在主機上位於 `/opt/elec-paper/server/data`。

### 5.5 搬資料
- `server/scripts/export-data.sh`：在 Mac 上把 `server/data/` 打包成 `elecpaper-data-YYYYMMDD.tar.gz`（不含 `cache/`）。
- 教學：`scp` 上傳 → 主機上停服務 → 解壓到 data → 啟動。
- 搬完後 Mac 的伺服器不再是正式伺服器；教學提醒不要讓兩台同時給板子用。

### 5.6 手機 app
- 新增登入畫面：密碼輸入框、「登入」按鈕、錯誤訊息（「密碼不對」「嘗試太多次，請 10 分鐘後再試」）；風格與現有 app 一致。
- 設定頁新增「登出」。
- 所有 API 收到 401 → 回到登入畫面；登入成功 → 回到原本的分頁。
- app 網址改為 `https://<name>.duckdns.org`，需重新「加入主畫面」。

## 6. 教學文件（`docs/guides/`）
- `06-註冊Oracle雲端.md`：註冊、選地區（大阪／東京）、升級隨用隨付、設預算警示。
- `07-建立雲端主機.md`：建 A1 主機（2 OCPU / 12GB / Ubuntu 24.04）、下載 SSH 金鑰、開放 80/443、額滿時的處理。
- `08-DuckDNS網址.md`：註冊、取子網域、填入主機 IP。
- `09-部署與更新.md`：SSH 連線、執行 `setup.sh`、記下密碼與金鑰、日後更新。
- `10-搬家與重新燒錄.md`：匯出資料、上傳、改 `secrets.h`、燒錄、手機重新加入主畫面。

## 7. 測試
- 伺服器（pytest）：未登入 401、錯密碼 401、正確登入後可存取、cookie 遭竄改 401、cookie 過期 401、登出後 401、第 6 次錯誤回 429、裝置 API 無金鑰／錯金鑰 401、正確金鑰 200、靜態檔不需登入。
- 部署腳本：`bash -n` 語法檢查與 shellcheck；實際在使用者的主機上跑一次（第一次部署即驗證）。
- 韌體：先在家用 http 模式驗證金鑰 header，再改 https 驗證雲端；斷線、錯金鑰的序列埠輸出。

## 8. 交給建造者的決定
- 簽章 cookie 的實作細節（可用標準庫 hmac，不必加套件）。
- 防爆破的記憶體內實作（單一行程即可）。
- Caddyfile 與 systemd unit 的細節。
- 登入畫面的視覺細節（沿用現有設計語彙）。

## 9. 已知風險
- Oracle A1 熱門地區額滿 → 教學提供換地區、改用較小規格（1 OCPU / 6GB）的步驟。
- DuckDNS 服務中斷 → 網址暫時失效；板子停在最後一張，不會壞。
- Let's Encrypt 根憑證更換 → 韌體的 CA bundle 隨 arduino-esp32 更新。
- 使用者沒升級 PAYG → 主機可能被回收；教學把這一步放在最前面並標成必做。
