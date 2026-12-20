#pragma once
// Source: GoodDisplay "ESP32-133C02-IL Driver Development Board User Manual", pages 5-6
// (download: https://www.good-display.com/companyfile/2213.html; keep a local copy in firmware/vendor/, not committed).
#define PIN_EPD_MOSI   41  // p5 "EPD_MOSI-----IO41"
#define PIN_EPD_MISO   40  // p5 "EPD_MISO-----IO40"
#define PIN_EPD_SCK     9  // p6 "EPD_SCK-----IO9"
#define PIN_EPD_CS_M   18  // p5 "EPD_CS_M-----IO18"
#define PIN_EPD_CS_S   17  // p5 "EPD_CS_S-----IO17"
#define PIN_EPD_DC      2  // p6 "EPD_DC-----IO2"
#define PIN_EPD_RST     6  // p5 "EPD_RST-----IO6"
#define PIN_EPD_BUSY    7  // p6 "EPD_BUSY-----IO7"
#define PIN_LDO_EN     48  // p6 "LDO_EN------IO48", enabled at high level
#define PIN_LED        45  // p6 "LED------IO45", lights at low level
// Buttons: manual lists IO12 (function/"reset" button, active low) and IO13 (IP5306 power, not for us).
// BOOT button on GPIO0 is always present on ESP32-S3 boards.
#define PIN_BTN_REFRESH 0
#define PIN_BTN_NEXT   12
