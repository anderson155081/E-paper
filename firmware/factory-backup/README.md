# 出廠韌體備份

- 檔案：`esp32-133c02-factory.bin`（16,777,216 bytes，整顆 16MB flash，不進 git）
- 備份日期：2026-12-20
- SHA-256：`f5e04f635ac61b0291f568e346ed3e0a5e38043b845b406b4eff8a272ab4bf74`
- 驗證：`esptool verify-flash 0 esp32-133c02-factory.bin` → `Verification successful (digest matched)`（晶片上算出的 MD5 與檔案一致）

**請另外複製一份到雲端硬碟。** 回復方法見 `docs/guides/01-備份與燒錄.md` 第 4 節。
