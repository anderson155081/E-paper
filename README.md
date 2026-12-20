# elec-paper：牆上的六色電子紙看板

13.3 吋 E Ink Spectra 6（GoodDisplay ESP32-133C02 驅動板）＋ Mac 上的伺服器 ＋ 手機網頁 app。

- `firmware/`：ESP32-S3 韌體，負責連 WiFi、跟伺服器拿畫面、刷屏
- `server/`：Python 伺服器，負責排版、轉六色、排程，並提供手機 app
- `docs/guides/`：一步一步的教學

## 快速開始

1. [備份出廠韌體與燒錄](docs/guides/01-備份與燒錄.md)
2. [啟動伺服器](docs/guides/02-啟動伺服器.md)
3. [申請天氣金鑰](docs/guides/03-申請API金鑰.md)
4. [手機加到主畫面](docs/guides/04-手機加到主畫面.md)
5. [上牆與走線](docs/guides/05-上牆與走線.md)

## 開發

```bash
cd server && uv run pytest              # 伺服器測試
uv run python -m elecpaper.preview stocks /tmp/stocks.png   # 預覽某一頁
cd firmware && pio run                  # 編譯韌體
```

## 授權

程式碼以 [MIT 授權](LICENSE) 釋出。內附的 Noto Sans TC 字型為 SIL Open Font License 1.1。
面板初始化序列參考 Waveshare 13.3" e-Paper (E) 驅動。GoodDisplay 使用手冊有版權，請自行到[官方網站](https://www.good-display.com/companyfile/2213.html)下載。
