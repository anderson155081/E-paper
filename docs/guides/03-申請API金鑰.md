# 03 申請天氣的 API 金鑰（免費）

金鑰填在 `server/.env`，填好後重新啟動 `./run.sh`。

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

天氣頁會用到兩份資料：逐 3 小時預報（F-D0047-053）和一週預報（F-D0047-055），同一把金鑰都能用。
   ```

## 沒有生效？

- 天氣頁顯示「天氣資料暫缺」：檢查 `.env` 的金鑰有沒有多打空白，並確認已經重新啟動伺服器。
- 伺服器的終端機會印出 `source weather failed: ...`，把這行給我看就能判斷是哪裡出錯。
