# 03 申請天氣、空品的 API 金鑰（免費）

兩個金鑰都填在 `server/.env`，填好後重新啟動 `./run.sh`。

## 中央氣象署（天氣）

1. 打開 <https://opendata.cwa.gov.tw/>，右上角「登入／註冊」，用 Email 註冊並完成驗證。
2. 登入後點右上角「會員資訊 → API 授權碼」，按「取得授權碼」。
3. 複製那串 `CWA-XXXXXXXX-...`，填進 `.env`：
   ```
   CWA_API_KEY=CWA-XXXXXXXX-XXXX-XXXX-XXXX-XXXXXXXXXXXX
   ```
4. 測試（應該看到含有「新竹市」「東區」的 JSON）：
   ```bash
   curl -s "https://opendata.cwa.gov.tw/api/v1/rest/datastore/F-D0047-053?Authorization=你的金鑰&LocationName=東區" | head -c 400
   ```

## 環境部（空氣品質）

1. 打開 <https://data.moenv.gov.tw/>，右上角「登入」→「註冊會員」。
2. 登入後到「會員專區 → API 金鑰」申請，金鑰會寄到你的 Email。
3. 填進 `.env`：
   ```
   MOENV_API_KEY=xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx
   ```
4. 測試（應該看到 `"sitename":"新竹"` 和 `aqi`）：
   ```bash
   curl -s "https://data.moenv.gov.tw/api/v2/aqx_p_432?api_key=你的金鑰&format=JSON&filters=sitename,EQ,新竹" | head -c 400
   ```

## 沒有生效？

- 天氣頁顯示「天氣資料暫缺」：檢查 `.env` 的金鑰有沒有多打空白，並確認已經重新啟動伺服器。
- 伺服器的終端機會印出 `source weather failed: ...`，把這行給我看就能判斷是哪裡出錯。
