# 06 註冊 Oracle Cloud（永久免費）

大約 15 分鐘。需要：Email、手機（收簡訊）、一張信用卡（只做驗證，不會扣款）。

## 1. 註冊

1. 打開 <https://signup.cloud.oracle.com/>。
2. 填國家／地區（Taiwan）、姓名、Email，按「Verify my email」，到信箱點驗證連結。
3. 設定密碼，填 **Cloud Account Name**（帳號名稱，之後登入要用，請記下來）。
4. **Home Region（家目錄區）**：選 **Japan Central (Osaka)** 或 **Japan East (Tokyo)**。
   - ⚠️ **這個選了之後就不能改**，免費主機只能開在這個地區。
   - 大阪通常比東京容易開到免費主機，建議選大阪。
5. 填地址、手機號碼（收簡訊驗證碼）。
6. 填信用卡：Oracle 會做一筆小額的授權驗證，之後會自動取消，**不會真的扣款**。
7. 勾選同意條款，按「Start my free trial」。帳號建立需要幾分鐘到半小時，完成後會收到 Email。

## 2. 升級成「隨用隨付」（必做）

只用免費帳號的話，主機如果太閒（我們的伺服器大部分時間都很閒），Oracle 會在 7 天後回收它。升級成隨用隨付後就不會被回收，而 **永久免費（Always Free）範圍內的資源仍然完全不收費**。

1. 登入 <https://cloud.oracle.com/>（輸入 Cloud Account Name，再輸入 Email 和密碼）。
2. 左上角 ☰ 選單 → **Billing & Cost Management** → **Upgrade and Manage Payment**。
3. 選 **Pay As You Go** → **Upgrade your account**，確認信用卡資料。
4. 升級需要一點時間審核（幾分鐘到一兩天），完成後會收到 Email。等收到信再做下一步也可以，但**建立主機前最好已經升級完成**。

## 3. 設定預算警示（保險用）

萬一不小心開了要付費的東西，會馬上收到通知。

1. ☰ 選單 → **Billing & Cost Management** → **Budgets** → **Create Budget**。
2. Name：`alert`；Budget Amount：`1`（美元）。
3. 在 Alert 的區塊：Threshold Metric 選 **Actual Spend**，Threshold 填 `100`（%），Email 填你的信箱。
4. 按 **Create**。

## 完成之後

- 記下：Cloud Account Name、登入 Email、選的地區。
- 接著做 [07 建立雲端主機](07-建立雲端主機.md)。
