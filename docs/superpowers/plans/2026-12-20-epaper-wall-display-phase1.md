# 牆上電子紙看板 第一批 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** ESP32-133C02 驅動板 + 13.3" Spectra 6 屏，從 Mac 上的伺服器拿整張畫面顯示；伺服器提供相框、天氣、股票三種頁面與排程；手機網頁 app 控制。

**Architecture:** Mac 上的 FastAPI 伺服器用 HTML 模板 + Playwright 截圖產生 1200×1600 畫面，轉成六色並打包成面板原生 4bpp 格式（960,000 bytes），計算 hash。ESP32-S3 每 30 秒 `GET /api/device/frame?have=<hash>`，有新畫面就下載到 PSRAM 再刷屏。手機開同一個伺服器提供的網頁 app。

**Tech Stack:** Python 3.12、uv、FastAPI、uvicorn、Jinja2、Playwright（Chromium）、Pillow、pillow-heif、numpy、httpx、APScheduler、SQLite（標準庫 sqlite3）、zeroconf、pytest、respx；韌體 PlatformIO + Arduino（arduino-esp32 3.x）。

**Spec:** `docs/superpowers/specs/2026-12-20-epaper-wall-display-design.md`

## Global Constraints

- 面板原生方向 **1200 寬 × 1600 高（直式）**；橫式設定時伺服器畫 1600×1200 再順時針轉 90° 成原生方向。
- 色彩索引（面板原生）：`BLACK=0x0, WHITE=0x1, YELLOW=0x2, RED=0x3, BLUE=0x5, GREEN=0x6`（來源：Waveshare 13.3" E 驅動，與 GDEP133C02 同面板；Task 3 用測試圖實際驗證）。
- 打包：每 byte 2 像素，高 4 bit 是左邊像素；每列 600 bytes，共 1600 列 = **960,000 bytes**。主晶片（`CSB_M`）收每列前 300 bytes（左半 600 px），副晶片（`CSB_S`）收每列後 300 bytes。
- 所有時間用 **`Asia/Taipei`**，不依賴 Mac 系統時區。
- 漲＝紅、跌＝綠。
- 自動刷新間隔至少 **60 分鐘**，進入新排程時段時例外；手動操作（手機推送、按鈕）立即生效且不受夜間時段與 60 分鐘限制。
- 夜間 **23:00–07:00** 不自動刷新。
- 輪詢間隔預設 **30 秒**；伺服器連不上時指數退避，最長 **5 分鐘**，畫面保持不動。
- 資訊頁只使用六個純色（CSS 變數），轉色時**不抖色**；照片才抖色。
- API 金鑰只放 `server/.env`；WiFi 帳密只放 `firmware/include/secrets.h`；兩者都在 `.gitignore`。
- 使用者介面文字全部繁體中文。
- 不做：留言板、登入、雲端部署、OTA（延後）、原生 App。

## Review Focus

1. **下載到一半斷線**（Mac 闔上、WiFi 抖動）：板子必須確認收到剛好 960,000 bytes 且 hash 相符才刷屏，否則保留舊畫面 → Task 5 加檢查與手動測試步驟。
2. **iPhone 上傳 HEIC、超大照片（4800 萬像素）、橫拍照片的 EXIF 方向** → Task 7 加 HEIC 與 EXIF 測試、縮圖後才處理。
3. **Mac 時區不是台北、或跨日** → 排程與收盤判斷全部用 `Asia/Taipei`，Task 10 的測試用帶時區的時間。
4. **外部 API 掛掉或回傳格式變了** → 顯示最後一次成功的值與「更新於 HH:MM」，不讓整頁渲染失敗 → Task 8、9 各加失敗測試。
5. **Mac 睡眠後喚醒**：伺服器不該補刷錯過的每個時段，只算出「現在」該顯示什麼 → Task 10 的 `decide()` 是純函式，用跳時間的測試覆蓋。

---

## 檔案結構

```
elec-paper/
  .gitignore
  README.md
  docs/guides/01-備份與燒錄.md … 05-上牆與走線.md
  firmware/
    platformio.ini
    include/pins.h               # GPIO 定義（Task 3 從官方範例確認）
    include/secrets.example.h    # WIFI_SSID / WIFI_PASS / SERVER_HOST / SERVER_PORT
    src/epd13in3e.h/.cpp         # 面板驅動：init / display(const uint8_t*) / sleep
    src/testpattern.h/.cpp       # 韌體內建色條，驗證腳位與顏色
    src/netclient.h/.cpp         # WiFi、輪詢、下載、回報、按鈕
    src/main.cpp
    factory-backup/              # 出廠韌體備份（.bin 不進 git）
  server/
    pyproject.toml
    .env.example                 # CWA_API_KEY= MOENV_API_KEY= DATA_DIR=./data
    elecpaper/
      config.py      # Settings
      epaper.py      # 調色盤、轉色、抖色、打包、hash
      db.py          # SQLite schema 與存取
      frames.py      # FrameStore：目前畫面
      render.py      # HtmlRenderer（Playwright）
      photos.py      # 上傳、正規化、輪播
      sources/       # cache.py twse.py us.py crypto.py fx.py weather.py aqi.py
      pages/         # testpattern.py photo.py weather.py stocks.py + templates/*.html
      scheduler.py   # decide() 與排程執行
      api_device.py  # /api/device/*
      api_app.py     # /api/app/*
      main.py        # FastAPI app、靜態檔、mDNS、啟動
      fonts/NotoSansTC-*.otf
    web/             # index.html app.js style.css manifest.json icon.png
    tests/
```

---

### Task 1: 專案初始化、備份出廠韌體

**Files:**
- Create: `.gitignore`, `README.md`, `docs/guides/01-備份與燒錄.md`, `firmware/factory-backup/README.md`

**Interfaces:**
- Produces: `firmware/factory-backup/esp32-133c02-factory.bin`（16MB，不進 git）與其 SHA-256 記錄在 `firmware/factory-backup/README.md`。

- [ ] **Step 1:** `git init`，`.gitignore` 包含 `*.bin`、`server/.env`、`firmware/include/secrets.h`、`server/data/`、`.pio/`、`.venv/`、`__pycache__/`。
- [ ] **Step 2:** 安裝 esptool：`pipx install esptool`（沒有 pipx 就 `brew install pipx`）。驗證：`esptool version` 印出 v5.x。
- [ ] **Step 3:** 備份：`esptool --port /dev/cu.usbserial-1130 read-flash 0 0x1000000 firmware/factory-backup/esp32-133c02-factory.bin`。預期：檔案大小剛好 16777216 bytes。
- [ ] **Step 4:** 再讀一次存成 `/tmp/verify.bin`，兩個檔案 `shasum -a 256` 相同才算備份成功；把 SHA-256 寫入 `firmware/factory-backup/README.md`，並提醒使用者把 `.bin` 另外複製到雲端硬碟。
- [ ] **Step 5:** 寫 `docs/guides/01-備份與燒錄.md`：上面的備份步驟、回復指令 `esptool --port … write-flash 0 esp32-133c02-factory.bin`、如何進下載模式（按住 BOOT 再按 RST，若自動進入失敗時）、如何找序列埠（`ls /dev/cu.usbserial-*`）。
- [ ] **Step 6:** Commit `chore: init project, back up factory firmware`。

---

### Task 2: 六色轉換與打包（`epaper.py`）

**Files:**
- Create: `server/pyproject.toml`, `server/elecpaper/__init__.py`, `server/elecpaper/epaper.py`
- Test: `server/tests/test_epaper.py`

**Interfaces:**
- Produces:
  - `WIDTH = 1200`, `HEIGHT = 1600`, `FRAME_BYTES = 960_000`
  - `class Color(IntEnum): BLACK=0 WHITE=1 YELLOW=2 RED=3 BLUE=5 GREEN=6`
  - `PURE_RGB: dict[Color, tuple[int,int,int]]` — 純色（給 CSS 與最近色映射）：黑 `(0,0,0)`、白 `(255,255,255)`、黃 `(255,255,0)`、紅 `(255,0,0)`、藍 `(0,0,255)`、綠 `(0,255,0)`
  - `MEASURED_RGB: dict[Color, tuple[int,int,int]]` — 實測色（給照片抖色），初始值：黑 `(25,30,33)`、白 `(232,232,224)`、黃 `(239,222,68)`、紅 `(178,19,24)`、藍 `(33,87,186)`、綠 `(57,123,73)`；Task 7 用實拍校正。
  - `quantize_exact(img: Image.Image) -> np.ndarray` — 回傳 shape `(1600,1200)` 的 `uint8` 索引陣列，最近純色，不抖色。
  - `quantize_dither(img: Image.Image) -> np.ndarray` — 對 `MEASURED_RGB` 做 Floyd–Steinberg。
  - `to_native(img: Image.Image, orientation: Literal["portrait","landscape"]) -> Image.Image` — 縮放／旋轉成 1200×1600。
  - `pack(indices: np.ndarray) -> bytes` — 960,000 bytes。
  - `frame_hash(data: bytes) -> str` — SHA-256 hex 前 16 字元。
  - `preview_png(indices: np.ndarray) -> bytes` — 用 `MEASURED_RGB` 上色的 PNG，給 app 預覽。

- [ ] **Step 1: 寫失敗測試**

```python
def test_pack_two_pixels_per_byte_high_nibble_left():
    idx = np.full((1600, 1200), Color.WHITE, np.uint8)
    idx[0, 0] = Color.RED; idx[0, 1] = Color.BLUE
    data = pack(idx)
    assert len(data) == FRAME_BYTES
    assert data[0] == 0x35
    assert data[1] == 0x11

def test_pack_rejects_wrong_shape():
    with pytest.raises(ValueError):
        pack(np.zeros((1200, 1600), np.uint8))

def test_quantize_exact_maps_pure_colors_and_antialias_edges():
    img = Image.new("RGB", (1200, 1600), (255, 255, 255))
    img.putpixel((5, 5), (250, 10, 10)); img.putpixel((6, 5), (128, 128, 128))
    idx = quantize_exact(img)
    assert idx[5, 5] == Color.RED
    assert idx[5, 6] in (Color.BLACK, Color.WHITE)
    assert set(np.unique(idx)) <= {c.value for c in Color}

def test_quantize_dither_only_uses_palette_and_mixes_for_gray():
    idx = quantize_dither(Image.new("RGB", (1200, 1600), (128, 128, 128)))
    vals = set(np.unique(idx))
    assert vals <= {c.value for c in Color} and len(vals) >= 2

def test_to_native_landscape_rotates():
    assert to_native(Image.new("RGB", (1600, 1200)), "landscape").size == (1200, 1600)

def test_frame_hash_stable():
    assert frame_hash(b"abc") == frame_hash(b"abc") != frame_hash(b"abd")
```

- [ ] **Step 2:** `cd server && uv run pytest tests/test_epaper.py -v` → FAIL（模組不存在）。
- [ ] **Step 3:** 實作。最近色用 numpy 對六色算平方距離取 argmin；抖色用 numpy 逐列 Floyd–Steinberg（一列內迴圈即可，1200×1600 在 Mac 上數秒內完成可接受）。`pyproject.toml` 宣告 Global Constraints 中的依賴與 `[tool.pytest.ini_options] testpaths=["tests"]`。
- [ ] **Step 4:** 測試全過。
- [ ] **Step 5:** Commit `feat(server): six-colour quantize and panel packing`。

---

### Task 3: 韌體面板驅動 + 內建色條（確認腳位與顏色）

**Files:**
- Create: `firmware/platformio.ini`, `firmware/include/pins.h`, `firmware/src/epd13in3e.h`, `firmware/src/epd13in3e.cpp`, `firmware/src/testpattern.h`, `firmware/src/testpattern.cpp`, `firmware/src/main.cpp`

**Interfaces:**
- Produces（`epd13in3e.h`）:
  - `void epd_begin();` — GPIO、SPI、reset、初始化序列
  - `void epd_display(const uint8_t* frame);` — frame 是 Task 2 格式的 960,000 bytes；依 Global Constraints 分送 CS_M／CS_S，然後刷新並等 BUSY
  - `void epd_sleep();`
  - `constexpr size_t EPD_FRAME_BYTES = 960000;`
- Produces（`testpattern.h`）: `void testpattern_fill(uint8_t* frame);` — 六條直式色條（由上到下：黑白黃紅藍綠），左上角一個 100×100 黑方塊標示方向。

- [ ] **Step 1: 取得官方腳位（需要使用者）**：請使用者在瀏覽器開 <https://www.good-display.com/companyfile/2135.html> 下載「ESP32-133C02-IL Sample Code」，以及 <https://www.good-display.com/companyfile/2213.html> 的使用手冊，放到 `firmware/vendor/`。從中把 `CSB_M`、`CSB_S`、`SCL`、`SI0`–`SI3`、`DC`、`BUSY`、`RST`、面板電源致能腳、按鈕 SW1–SW4、LED 的 GPIO 抄進 `include/pins.h`（每行附註來源檔名與行號）。拿不到就停下來回報，不要猜腳位。
- [ ] **Step 2:** `platformio.ini`：`platform = espressif32`、`board = esp32-s3-devkitc-1`、`framework = arduino`、`board_build.arduino.memory_type = qio_opi`、`board_build.flash_size = 16MB`、`build_flags = -DBOARD_HAS_PSRAM`、`monitor_speed = 115200`、`upload_port = /dev/cu.usbserial-1130`。
- [ ] **Step 3:** 驅動：初始化序列與指令值照官方範例；若官方範例只有 QSPI 寫法，先用單線 SPI（資料只走 `SI0`）實作，速度可接受（960KB 約數秒）。`epd_display` 依 Global Constraints 切左右半送出。
- [ ] **Step 4:** `main.cpp` 暫時只做：`ps_malloc(EPD_FRAME_BYTES)` → `testpattern_fill` → `epd_display` → `epd_sleep`，序列埠印出每步耗時。
- [ ] **Step 5: 驗證（需要使用者看屏）**：`pio run -t upload && pio device monitor`。預期：序列埠印出 `display done in XXXXX ms`（20–35 秒），屏上六條色條顏色和順序正確，黑方塊在左上，左右兩半沒有錯位。顏色不對 → 修正 `Color` 對應（同時改 Task 2 的 `Color`）；左右顛倒 → 對調 CS。把實測刷新時間記在 `firmware/README.md`。
- [ ] **Step 6:** Commit `feat(firmware): panel driver and built-in test pattern`。

---

### Task 4: 伺服器裝置 API、FrameStore、測試圖頁

**Files:**
- Create: `server/elecpaper/config.py`, `server/elecpaper/db.py`, `server/elecpaper/frames.py`, `server/elecpaper/pages/testpattern.py`, `server/elecpaper/api_device.py`, `server/elecpaper/main.py`, `server/.env.example`
- Test: `server/tests/test_api_device.py`, `server/tests/test_frames.py`

**Interfaces:**
- Consumes: Task 2 的 `pack`, `frame_hash`, `preview_png`, `quantize_exact`
- Produces:
  - `class Settings(BaseSettings)`: `cwa_api_key: str = ""`, `moenv_api_key: str = ""`, `data_dir: Path = Path("data")`, `poll_seconds: int = 30`, `port: int = 8000`
  - `db.connect(path: Path) -> sqlite3.Connection`（建立所有表：`settings(key TEXT PK, value TEXT)`、`photos(id INTEGER PK, filename TEXT, sort INTEGER, created_at TEXT)`、`symbols(id INTEGER PK, market TEXT CHECK(market IN ('tw','us','crypto')), code TEXT, name TEXT, quantity REAL DEFAULT 0, sort INTEGER)`、`schedule(id INTEGER PK, start TEXT, end TEXT, weekdays TEXT, page TEXT)`、`device_status(id INTEGER PK CHECK(id=1), payload TEXT, seen_at TEXT)`），`db.get_setting(conn, key, default)`, `db.set_setting(conn, key, value)`
  - `class Frame(NamedTuple): data: bytes; hash: str; preview: bytes; page: str; created_at: datetime`
  - `class FrameStore`: `set(indices: np.ndarray, page: str) -> Frame`, `current() -> Frame | None`，同時把 `current.bin`／`current.png`／`current.json` 寫進 `data_dir`，啟動時讀回
  - `pages.testpattern.build(orientation: str) -> Image.Image`
  - 路由：`GET /api/device/frame?have=` → 304 或 200（`application/octet-stream`，header `X-Frame-Hash`、`X-Next-Poll`、`Content-Length: 960000`）；尚無畫面時回 204。`POST /api/device/status`（JSON：`fw`, `rssi`, `last_refresh_ms`, `reset_reason`）→ 204，存入 `device_status`。`POST /api/device/button`（JSON：`{"button": "next"|"refresh"}`）→ 204，呼叫 Task 10 會接上的 `on_button` hook（本 task 先用 no-op）。
  - `main.create_app(settings: Settings) -> FastAPI`

- [ ] **Step 1: 寫失敗測試**

```python
def test_frame_204_when_empty(client): assert client.get("/api/device/frame").status_code == 204

def test_frame_200_then_304(client, store):
    f = store.set(quantize_exact(testpattern.build("portrait")), "test")
    r = client.get("/api/device/frame?have=")
    assert r.status_code == 200 and len(r.content) == 960_000
    assert r.headers["X-Frame-Hash"] == f.hash and r.headers["X-Next-Poll"] == "30"
    assert client.get(f"/api/device/frame?have={f.hash}").status_code == 304

def test_status_is_stored(client, conn):
    client.post("/api/device/status", json={"fw": "0.1", "rssi": -60, "last_refresh_ms": 25000, "reset_reason": "poweron"})
    assert json.loads(conn.execute("select payload from device_status").fetchone()[0])["rssi"] == -60

def test_store_survives_restart(tmp_path):
    a = FrameStore(tmp_path); f = a.set(np.ones((1600,1200), np.uint8), "x")
    assert FrameStore(tmp_path).current().hash == f.hash
```

- [ ] **Step 2:** 跑測試 → FAIL。
- [ ] **Step 3:** 實作。`main.py` 啟動時若沒有目前畫面，就放測試圖。啟動指令：`uv run python -m elecpaper.main`（綁 `0.0.0.0:8000`）。
- [ ] **Step 4:** 測試全過；手動 `curl -s -o /tmp/f.bin http://localhost:8000/api/device/frame && wc -c /tmp/f.bin` → `960000`。
- [ ] **Step 5:** Commit `feat(server): device frame API and frame store`。

---

### Task 5: 韌體連網輪詢、下載、回報、按鈕

**Files:**
- Create: `firmware/include/secrets.example.h`, `firmware/src/netclient.h`, `firmware/src/netclient.cpp`
- Modify: `firmware/src/main.cpp`

**Interfaces:**
- Consumes: Task 3 `epd_*`，Task 4 的三個裝置 API
- Produces（`netclient.h`）:
  - `enum class FetchResult { Unchanged, NewFrame, Error };`
  - `FetchResult fetch_frame(uint8_t* buf, char* hash_inout /*17 bytes*/, uint32_t* next_poll_s);`
  - `void post_status(uint32_t last_refresh_ms);`
  - `void post_button(const char* name);`

- [ ] **Step 1:** `secrets.example.h` 定義 `WIFI_SSID`、`WIFI_PASS`、`SERVER_HOST`（預設 `"<mac主機名>.local"`）、`SERVER_PORT 8000`；說明複製成 `secrets.h`。
- [ ] **Step 2:** 實作 `fetch_frame`：HTTPClient，送 `have`；200 時**下載到暫存 PSRAM buffer**，只有在「實收 bytes == 960000 且 `X-Frame-Hash` 存在」時才 memcpy 進顯示 buffer 並回傳 `NewFrame`；否則回傳 `Error`，顯示 buffer 不動。mDNS 解析失敗時用 `MDNS.queryHost` 重試。
- [ ] **Step 3:** `main.cpp` 迴圈：WiFi 斷了就重連；`fetch_frame` → `NewFrame` 時 `epd_begin`→`epd_display`→`epd_sleep`，量時間後 `post_status`；`Error` 時退避 30→60→120→240→300 秒；成功後回到 `X-Next-Poll`。開機時不刷屏（電子紙斷電仍保留畫面），等第一次 fetch 有新畫面才刷；開機時 hash 從空字串開始，所以重開機後一定會重刷一次目前畫面。
- [ ] **Step 4:** 按鈕：SW1 = `refresh`（立即 fetch），SW2 = `next`（`post_button("next")` 後立即 fetch）。去彈跳 50ms。
- [ ] **Step 5: 端對端驗證（需要使用者）**：Mac 啟動伺服器；板子燒錄；預期序列埠顯示 `200 960000 bytes` → 刷出測試圖 → 之後每 30 秒 `304`。
- [ ] **Step 6: 斷線驗證**：下載中途關掉伺服器（Ctrl-C）→ 序列埠顯示 `short read`，畫面不變，退避重試；重新啟動伺服器後恢復 `304`。
- [ ] **Step 7:** Commit `feat(firmware): poll server, download frame, report status, buttons`。

---

### Task 6: HTML 渲染器

**Files:**
- Create: `server/elecpaper/render.py`, `server/elecpaper/pages/templates/base.html`, `server/elecpaper/fonts/`（Noto Sans TC Regular/Bold，SIL OFL，附授權檔）
- Test: `server/tests/test_render.py`

**Interfaces:**
- Produces:
  - `class HtmlRenderer`: `async start()`, `async stop()`, `async render(template: str, ctx: dict, size: tuple[int,int]) -> Image.Image`
  - `base.html` 定義 CSS 變數 `--black --white --yellow --red --blue --green`（值等於 `PURE_RGB`）、`@font-face` 指向本機字型、關閉字體平滑以外的特效（`-webkit-font-smoothing: none` 無效時依賴最近色映射），頁面 `{% block body %}`。

- [ ] **Step 1: 寫失敗測試**

```python
async def test_render_size_and_pure_palette(renderer):
    img = await renderer.render("base.html", {"title": "測試"}, (1200, 1600))
    assert img.size == (1200, 1600)
    idx = quantize_exact(img)
    assert (idx == Color.BLACK).sum() > 500   # 中文標題有畫出來
```

- [ ] **Step 2:** 跑測試 → FAIL。
- [ ] **Step 3:** 實作：一個長駐的 headless Chromium，`page.set_content` + `screenshot(type="png")`，viewport = size，`device_scale_factor=1`。安裝：`uv run playwright install chromium`（寫進 README）。
- [ ] **Step 4:** 測試全過。
- [ ] **Step 5:** Commit `feat(server): html renderer with bundled CJK font`。

---

### Task 7: 相片上傳與相框頁

**Files:**
- Create: `server/elecpaper/photos.py`, `server/elecpaper/pages/photo.py`, `server/elecpaper/pages/templates/photo_overlay.html`
- Test: `server/tests/test_photos.py`

**Interfaces:**
- Consumes: Task 2、Task 4 `db`、Task 6（日期角標用）
- Produces:
  - `photos.add(conn, data_dir, upload: bytes, filename: str) -> int` — 支援 JPEG／PNG／HEIC（`pillow_heif.register_heif_opener()`）；依 EXIF 轉正；先縮到長邊 2400 px；存成 `data_dir/photos/<id>.jpg`；同時存抖色後預覽 `data_dir/photos/<id>.preview.png`
  - `photos.delete(conn, data_dir, photo_id) -> None`, `photos.reorder(conn, ids: list[int]) -> None`, `photos.list(conn) -> list[dict]`
  - `photos.next_id(conn, current_id: int | None) -> int | None` — 依 `sort` 循環
  - `pages.photo.build(photo_path: Path, orientation: str, show_date: bool, today: date) -> np.ndarray` — 裁切填滿（置中）、飽和度 ×1.2、對比 ×1.1，`quantize_dither`；`show_date` 時在右下角畫白底黑字 `12月20日 週日` 小標籤（該區域用 `quantize_exact` 覆蓋）

- [ ] **Step 1: 寫失敗測試**

```python
def test_add_heic(conn, tmp_path, heic_bytes):
    pid = photos.add(conn, tmp_path, heic_bytes, "IMG_0001.HEIC")
    assert (tmp_path / "photos" / f"{pid}.jpg").exists()

def test_exif_rotation_applied(conn, tmp_path, jpeg_with_exif_orientation_6):  # 400x200 原圖
    pid = photos.add(conn, tmp_path, jpeg_with_exif_orientation_6, "a.jpg")
    assert Image.open(tmp_path / "photos" / f"{pid}.jpg").size == (200, 400)

def test_huge_photo_downscaled(conn, tmp_path):
    pid = photos.add(conn, tmp_path, make_jpeg(8000, 6000), "big.jpg")
    assert max(Image.open(tmp_path / "photos" / f"{pid}.jpg").size) == 2400

def test_rejects_non_image(conn, tmp_path):
    with pytest.raises(ValueError): photos.add(conn, tmp_path, b"not an image", "x.jpg")

def test_next_id_cycles(conn): ...  # 三張照片 1→2→3→1；空清單回 None

def test_build_photo_page_shape(tmp_path):
    assert photo_page.build(sample_jpg, "portrait", False, date(2026,12,20)).shape == (1600, 1200)
```

- [ ] **Step 2:** 跑測試 → FAIL。
- [ ] **Step 3:** 實作（測試用的 HEIC fixture 用 `pillow_heif` 在 conftest 產生）。
- [ ] **Step 4:** 測試全過。
- [ ] **Step 5: 校正色彩（需要使用者）**：上傳一張色彩豐富的照片推到牆上，用手機拍下與 app 預覽對照；若預覽明顯比實物鮮豔或偏色，調整 `MEASURED_RGB` 讓預覽接近實物。
- [ ] **Step 6:** Commit `feat(server): photo upload and photo frame page`。

---

### Task 8: 行情資料來源與股票頁

**Files:**
- Create: `server/elecpaper/sources/cache.py`, `sources/twse.py`, `sources/us.py`, `sources/crypto.py`, `sources/fx.py`, `server/elecpaper/pages/stocks.py`, `pages/templates/stocks.html`
- Test: `server/tests/test_sources_market.py`, `server/tests/test_stocks_page.py`, `server/tests/fixtures/*.json`

**Interfaces:**
- Produces:
  - `@dataclass Quote: market: str; code: str; name: str; price: float; change: float; change_pct: float; currency: Literal["TWD","USD"]; as_of: datetime`
  - `class Cached[T]`（`cache.py`）：`async get(fetch: Callable[[], Awaitable[T]]) -> tuple[T | None, datetime | None, bool]` — 回傳（值, 最後成功時間, 是否為舊值）；抓取失敗時回傳上次成功的值並標記為舊值，從未成功回 `(None, None, True)`；同時持久化到 `data_dir/cache/<name>.json`
  - `twse.fetch_quotes(client: httpx.AsyncClient, codes: list[str]) -> list[Quote]` — `https://mis.twse.com.tw/stock/api/getStockInfo.jsp?ex_ch=tse_2330.tw|tse_0050.tw`；`z` 為 `"-"` 時用最佳買價 `b` 的第一個值，再不行用昨收 `y`；change = price − `y`
  - `us.fetch_quotes(client, codes) -> list[Quote]` — 實作者挑一個免費來源（建議 Yahoo `query1.finance.yahoo.com/v8/finance/chart/{code}`），解析成 `Quote`，`currency="USD"`
  - `crypto.fetch_btc(client) -> Quote` — CoinGecko `/api/v3/simple/price?ids=bitcoin&vs_currencies=usd,twd&include_24hr_change=true`；`code="BTC"`, `currency="USD"`, change 用 24 小時
  - `fx.fetch_usd_twd(client) -> float` — 實作者挑免費來源（例如 `open.er-api.com/v6/latest/USD`）
  - `pages.stocks.build_context(quotes: list[Quote], holdings: dict[tuple[str,str], float], usd_twd: float | None, stale: bool, updated: datetime) -> dict` — 每列 `name, price, change, change_pct, color("red"|"green"|"black"), quantity, value_twd, today_pl_twd`；總計 `total_value_twd`, `total_today_pl_twd`；`usd_twd is None` 時美元部位不計入總計並標註「匯率暫缺」
  - `pages.stocks.build(renderer, ctx, orientation) -> np.ndarray`

- [ ] **Step 1: 寫失敗測試**（fixtures 是錄下來的真實回應）

```python
def test_twse_parses_fixture(respx_mock): ...        # 2330、0050：price、change 正確
def test_twse_uses_bid_when_no_trade(respx_mock): ... # z="-" → 用 b 第一個值
def test_cached_returns_last_good_on_failure(tmp_path):
    # 第一次成功、第二次 raise → 回傳第一次的值且 stale=True
def test_context_colors_and_totals():
    ctx = build_context([Quote("tw","2330","台積電",1000,10,1.0,"TWD",now),
                         Quote("us","AAPL","AAPL",200,-2,-1.0,"USD",now),
                         Quote("crypto","BTC","比特幣",100000,1000,1.0,"USD",now)],
                        {("tw","2330"):1000, ("us","AAPL"):10, ("crypto","BTC"):0.1}, 32.0, False, now)
    assert ctx["rows"][0]["color"] == "red" and ctx["rows"][1]["color"] == "green"
    assert ctx["total_value_twd"] == 1000*1000 + 200*10*32 + 100000*0.1*32
    assert ctx["total_today_pl_twd"] == 10*1000 + (-2)*10*32 + 1000*0.1*32
def test_context_without_fx_excludes_usd(): ...       # usd_twd=None → 只算台股，有「匯率暫缺」
def test_zero_quantity_row_has_no_value(): ...         # quantity=0 → value_twd 與 today_pl_twd 為 None，不出現在總計
```

- [ ] **Step 2:** 跑測試 → FAIL。
- [ ] **Step 3:** 實作來源與 context。`stocks.html`：標題「股票」、右上「更新於 HH:MM」（舊值時加「（資料延遲）」）；每檔一列：名稱、現價、漲跌、漲跌幅、市值、今日損益；最下面一行粗體「總市值 NT$… ／ 今日 +NT$…」。數字用千分位。**不顯示成本**。
- [ ] **Step 4:** 測試全過；手動：`uv run python -m elecpaper.pages.stocks --out /tmp/stocks.png` 產生預覽 PNG 目視檢查。
- [ ] **Step 5:** Commit `feat(server): market data sources and stocks page`。

---

### Task 9: 天氣、空品與早安頁

**Files:**
- Create: `server/elecpaper/sources/weather.py`, `sources/aqi.py`, `server/elecpaper/pages/weather.py`, `pages/templates/weather.html`
- Test: `server/tests/test_sources_weather.py`, `server/tests/test_weather_page.py`, fixtures

**Interfaces:**
- Consumes: Task 6、Task 8 的 `Cached`、`build_context`
- Produces:
  - `@dataclass Weather: temp: float; t_min: float; t_max: float; desc: str; pop_12h: list[tuple[datetime,int]]; as_of: datetime`
  - `weather.fetch_hsinchu(client, api_key) -> Weather` — 中央氣象署開放資料，新竹市鄉鎮預報（`F-D0047-053`，地點「東區」）；實際溫度可加 `O-A0003-001` 新竹測站
  - `@dataclass Aqi: aqi: int; status: str; pm25: float; site: str; as_of: datetime`
  - `aqi.fetch_hsinchu(client, api_key) -> Aqi` — 環境部 `aqx_p_432`，測站「新竹」
  - `pages.weather.build(renderer, weather: Weather|None, aqi: Aqi|None, stocks_ctx: dict|None, now: datetime, orientation: str) -> np.ndarray` — 上方日期（`12月20日 星期日`）、大字溫度、最高最低、描述；中間未來 12 小時降雨機率長條（藍色）；AQI 數字與狀態（≤50 綠、≤100 黃、其他紅）；下方一列股票摘要（只顯示名稱、現價、漲跌幅）
- 未設定 API key：對應區塊顯示「尚未設定金鑰」，不拋例外。

- [ ] **Step 1: 寫失敗測試**：解析 fixtures（溫度、降雨機率序列長度 ≥ 2、AQI 數值）；`api_key=""` 時 `build` 仍回傳 (1600,1200) 且不拋例外；AQI 顏色分級三個邊界值（50、51、101）。
- [ ] **Step 2:** 跑測試 → FAIL。
- [ ] **Step 3:** 實作。
- [ ] **Step 4:** 測試全過；手動產生預覽 PNG 檢查。
- [ ] **Step 5:** Commit `feat(server): weather, AQI and morning page`。

---

### Task 10: 排程與刷新規則

**Files:**
- Create: `server/elecpaper/scheduler.py`
- Modify: `server/elecpaper/main.py`, `server/elecpaper/api_device.py`（接上 `on_button`）
- Test: `server/tests/test_scheduler.py`

**Interfaces:**
- Consumes: Task 4 `FrameStore`、Task 7–9 的 `build`
- Produces:
  - `TZ = ZoneInfo("Asia/Taipei")`
  - `@dataclass Slot: start: time; end: time; weekdays: set[int]; page: Literal["photo","weather","stocks","quiet"]`
  - `DEFAULT_SLOTS`：`07:00–09:00 每天 weather`、`13:30–15:00 週一至五 stocks`、`23:00–07:00 每天 quiet`；其他時間 `photo`
  - `@dataclass State: last_auto_refresh: datetime|None; last_slot_key: str|None; manual_page: str|None; manual_until_slot_key: str|None; last_photo_change: datetime|None`
  - `@dataclass Decision: page: str|None; reason: Literal["slot_change","interval","photo_rotate","none","quiet"]`
  - `decide(now: datetime, slots: list[Slot], state: State, photo_interval: timedelta = timedelta(hours=2), min_gap: timedelta = timedelta(minutes=60)) -> Decision` — **純函式**
  - `class Runner`：每 60 秒 `decide`，需要時建頁 → `FrameStore.set`（hash 沒變就不算一次刷新）；`push(page: str)` 給手動推送用（立即建頁、設定 `manual_page` 到下一個時段）；`on_button("next"|"refresh")`
  - 「下一頁」循環：photo（下一張）→ weather → stocks → photo

- [ ] **Step 1: 寫失敗測試**（全部用帶 `Asia/Taipei` 的時間）

```python
def at(h, m, day=21): return datetime(2026, 12, day, h, m, tzinfo=TZ)   # 12/21 是週一

def test_slot_change_refreshes_immediately():
    s = State(last_auto_refresh=at(6, 50), last_slot_key="quiet", ...)
    assert decide(at(7, 0), DEFAULT_SLOTS, s) == Decision("weather", "slot_change")

def test_min_gap_blocks_second_refresh_within_hour():
    s = State(last_auto_refresh=at(7, 0), last_slot_key="weather@2026-12-21", ...)
    assert decide(at(7, 30), DEFAULT_SLOTS, s).page is None
    assert decide(at(8, 0), DEFAULT_SLOTS, s) == Decision("weather", "interval")

def test_quiet_hours_never_auto_refresh():
    assert decide(at(23, 30), DEFAULT_SLOTS, State(...)).reason == "quiet"

def test_stocks_slot_weekdays_only():
    assert decide(at(13, 30, day=26), DEFAULT_SLOTS, State(...)).page != "stocks"   # 12/26 週六

def test_wake_from_sleep_does_not_replay():
    # 上次 06:50，Mac 睡到 14:00 → 只回傳 stocks 一次
    assert decide(at(14, 0), DEFAULT_SLOTS, State(last_auto_refresh=at(6, 50), ...)).page == "stocks"

def test_manual_push_holds_until_next_slot(): ...
def test_photo_rotates_every_two_hours(): ...
def test_runner_push_at_night_builds_frame(runner): ...  # 手動在 23:30 推 weather → FrameStore 有新畫面
def test_button_next_cycles(runner): ...                  # photo → weather → stocks → photo
```

- [ ] **Step 2:** 跑測試 → FAIL。
- [ ] **Step 3:** 實作。時段 key 用 `f"{page}@{slot開始日期}"`，跨午夜的 quiet 時段以開始那天為準。`schedule` 表為空時寫入 `DEFAULT_SLOTS`。
- [ ] **Step 4:** 測試全過。
- [ ] **Step 5:** Commit `feat(server): schedule and refresh rules`。

---

### Task 11: 手機網頁 app

**Files:**
- Create: `server/elecpaper/api_app.py`, `server/web/index.html`, `web/app.js`, `web/style.css`, `web/manifest.json`, `web/icon.png`
- Modify: `server/elecpaper/main.py`（掛載 `/` 靜態檔、mDNS 發布 `_http._tcp`）
- Test: `server/tests/test_api_app.py`

**Interfaces:**
- Consumes: Task 4、7、8、10
- Produces（全部 JSON，前綴 `/api/app`）:
  - `GET /status` → `{"server_time","current":{"page","hash","created_at"},"device":{"online": bool, "seen_at", "rssi", "last_refresh_ms"}}`；`online` = 90 秒內有輪詢
  - `GET /preview.png` → 目前畫面預覽
  - `POST /push` `{"page":"photo"|"weather"|"stocks"|"test"}` → 202
  - `GET/POST /photos`（multipart，多檔）、`DELETE /photos/{id}`、`POST /photos/order` `{"ids":[...]}`、`GET /photos/{id}/preview.png`、`POST /photos/{id}/push`
  - `GET/PUT /symbols` `[{"market","code","name","quantity"}]`
  - `GET/PUT /schedule` `[{"start":"07:00","end":"09:00","weekdays":[0..6],"page"}]` — 驗證 `HH:MM` 格式與 page 值，錯誤回 422
  - `GET/PUT /settings` `{"orientation","photo_interval_hours","show_date","quiet_start","quiet_end","min_gap_minutes"}`
- 前端：無框架原生 JS，行動版單欄、底部五個頁籤：**首頁**（預覽圖、板子線上狀態、上次刷新、「推送到牆上」三顆按鈕）、**相片**（多選上傳、六色預覽格狀清單、刪除、上下移排序、單張推送）、**股票**（新增代號＋市場＋數量，刪除）、**排程**（時段列表編輯）、**設定**。`manifest.json` 讓 Safari 可加入主畫面。

- [ ] **Step 1: 寫失敗測試**：每個端點一個成功案例；`PUT /schedule` 給 `"25:00"` → 422；上傳非圖片 → 400 且訊息為「不支援的檔案格式」；`/status` 在 90 秒內有輪詢 → `online: true`，否則 `false`。
- [ ] **Step 2:** 跑測試 → FAIL。
- [ ] **Step 3:** 實作 API 與前端。
- [ ] **Step 4:** 測試全過。
- [ ] **Step 5: 手動驗證（用 Playwright 手機尺寸截圖，`iPhone 15` 裝置）**：首頁、相片頁、股票頁在 393px 寬沒有橫向捲動；上傳兩張照片、推送相框、推送股票，`/api/app/status` 的 `current.page` 依序變化。
- [ ] **Step 6:** Commit `feat: phone web app`。

---

### Task 12: 教學文件與一鍵啟動

**Files:**
- Create: `server/run.sh`, `docs/guides/02-啟動伺服器.md`, `03-申請API金鑰.md`, `04-手機加到主畫面.md`, `05-上牆與走線.md`
- Modify: `README.md`

- [ ] **Step 1:** `run.sh`：檢查 `uv`、`.env` 存在（不存在就從 `.env.example` 複製並提示），`uv sync`，`uv run playwright install chromium`（已裝就略過），啟動伺服器，印出 `http://$(scutil --get LocalHostName).local:8000`。
- [ ] **Step 2:** 02：安裝 uv、執行 `run.sh`、如何讓 Mac 不睡眠（`caffeinate -s` 或系統設定）、Mac 防火牆允許連入。
- [ ] **Step 3:** 03：中央氣象署開放資料平台註冊與取得授權碼；環境部環境資料開放平台註冊與取得 API key；填入 `.env`；用 `curl` 驗證兩個 key 的指令。
- [ ] **Step 4:** 04：iPhone Safari 開網址 →「分享」→「加入主畫面」；手機必須連同一個 WiFi。
- [ ] **Step 5:** 05：量測 USB-C 線長、選擇細扁線、線槽／壓條沿牆走、畫框背面固定驅動板與排線的注意事項（FPC 排線不可對折）、螺絲或無痕掛勾的承重。
- [ ] **Step 6: 全流程驗證**：照著 02 → 04 從零走一次，確認每一步指令都能照抄執行。
- [ ] **Step 7:** Commit `docs: setup guides and run script`。

---

## 延後（不在第一批）
- OTA 更新、手機配網、登入、搬到常開主機或雲端。
