# 韌體

- 板子：GoodDisplay ESP32-133C02（ESP32-S3 N16R8），面板 GDEP133C02（13.3" Spectra 6，1200×1600）
- 腳位：`include/pins.h`（來源：[GoodDisplay 使用手冊](https://www.good-display.com/companyfile/2213.html) p5–6；手冊有版權，下載後放在 `vendor/`，不進 git）
- 驅動：`src/epd13in3e.cpp`（初始化序列依 Waveshare 13.3" e-Paper (E) 同款面板）

## 實測（2026-12-20）

- 測試圖（`pio run -e testpattern -t upload`）：六條色帶順序正確（黑白黃紅藍綠），左上角方塊位置正確，左右兩半拼接正常。
- 整頁刷新：**27.4 秒**（`display done in 27351 ms`）。
- 序列燒錄速度：CH340 只能穩定跑 115200 baud。

燒錄與回復步驟見 `docs/guides/01-備份與燒錄.md`。
