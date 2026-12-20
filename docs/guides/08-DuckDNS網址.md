# 08 申請免費網址（DuckDNS）

大約 5 分鐘。讓主機有一個固定的網址（例如 `mywall.duckdns.org`），才能申請 HTTPS 憑證。

1. 打開 <https://www.duckdns.org/>，右上角用 **GitHub** 或 **Google** 帳號登入。
2. 登入後頁面上方有一串 **token**（像 `a1b2c3d4-...`）。**這是密碼，不要給別人**，先記在安全的地方，之後部署時要貼上。
3. 在 **sub domain** 欄位輸入你想要的名字（例如 `anderson-wall`），按 **add domain**。
   名字會出現在網址裡，建議不要用真實姓名或地址。
4. 在剛建立的那一列，**current ip** 改成 [07](07-建立雲端主機.md) 記下的 **主機公開 IP**，按 **update ip**。
5. 等一分鐘，在 Mac 終端機確認：
   ```bash
   dig +short 你的名字.duckdns.org
   ```
   印出的 IP 跟主機公開 IP 一樣就成功了。

之後安裝腳本會設定主機每 5 分鐘自動回報 IP 給 DuckDNS，所以就算主機 IP 改變，網址也會自動跟上。

## 完成之後

記下：**子網域名稱**（例如 `anderson-wall`）和 **token**。
接著就可以部署了（09，下一步我會準備好）。
