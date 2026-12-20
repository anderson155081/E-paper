// Panel driver for GDEP133C02 (13.3" Spectra 6, dual controller).
// Init sequence and register values follow the Waveshare 13.3" e-Paper (E) driver for the same panel.
#include "epd13in3e.h"
#include <SPI.h>
#include "pins.h"

static SPIClass spi(FSPI);
static const SPISettings kSpi(10000000, MSBFIRST, SPI_MODE0);

static void cs_all(int v) { digitalWrite(PIN_EPD_CS_M, v); digitalWrite(PIN_EPD_CS_S, v); }

static void send(uint8_t cmd, const uint8_t* data, size_t len) {
  spi.beginTransaction(kSpi);
  spi.transfer(cmd);
  if (len) spi.writeBytes(data, len);
  spi.endTransaction();
}

// Send one register to the selected chip(s): which = 0 both, 1 master only.
static void reg(int which, uint8_t cmd, std::initializer_list<uint8_t> v) {
  if (which == 1) digitalWrite(PIN_EPD_CS_M, LOW); else cs_all(LOW);
  send(cmd, v.begin(), v.size());
  cs_all(HIGH);
}

static void wait_busy() {
  uint32_t t = millis();
  while (digitalRead(PIN_EPD_BUSY) == LOW) {  // LOW = busy
    delay(10);
    if (millis() - t > 60000) { Serial.println("epd: busy timeout"); break; }
  }
  delay(20);
}

static void reset() {
  for (int i = 0; i < 2; i++) {
    digitalWrite(PIN_EPD_RST, HIGH); delay(30);
    digitalWrite(PIN_EPD_RST, LOW);  delay(30);
  }
  digitalWrite(PIN_EPD_RST, HIGH); delay(30);
}

void epd_begin() {
  pinMode(PIN_LDO_EN, OUTPUT); digitalWrite(PIN_LDO_EN, HIGH);
  pinMode(PIN_EPD_BUSY, INPUT);
  pinMode(PIN_EPD_RST, OUTPUT);
  pinMode(PIN_EPD_DC, OUTPUT); digitalWrite(PIN_EPD_DC, LOW);  // Waveshare never drives DC
  pinMode(PIN_EPD_CS_M, OUTPUT); pinMode(PIN_EPD_CS_S, OUTPUT); cs_all(HIGH);
  static bool spi_ready = false;
  if (!spi_ready) { spi.begin(PIN_EPD_SCK, PIN_EPD_MISO, PIN_EPD_MOSI, -1); spi_ready = true; }
  delay(50);
  reset();

  reg(1, 0x74, {0xC0, 0x1C, 0x1C, 0xCC, 0xCC, 0xCC, 0x15, 0x15, 0x55});  // AN_TM
  reg(0, 0xF0, {0x49, 0x55, 0x13, 0x5D, 0x05, 0x10});                    // CMD66
  reg(0, 0x00, {0xDF, 0x69});                                            // PSR
  reg(0, 0x50, {0xF7});                                                  // CDI
  reg(0, 0x60, {0x03, 0x03});                                            // TCON
  reg(0, 0x86, {0x10});                                                  // AGID
  reg(0, 0xE3, {0x22});                                                  // PWS
  reg(0, 0xE0, {0x01});                                                  // CCSET
  reg(0, 0x61, {0x04, 0xB0, 0x03, 0x20});                                // TRES
  reg(1, 0x01, {0x0F, 0x00, 0x28, 0x2C, 0x28, 0x38});                    // PWR
  reg(1, 0xB6, {0x07});                                                  // EN_BUF
  reg(1, 0x06, {0xE8, 0x28});                                            // BTST_P
  reg(1, 0xB7, {0x01});                                                  // BOOST_VDDP_EN
  reg(1, 0x05, {0xE8, 0x28});                                            // BTST_N
  reg(1, 0xB0, {0x01});                                                  // BUCK_BOOST_VDDN
  reg(1, 0xB1, {0x02});                                                  // TFT_VCOM_POWER
}

static void send_half(int cs_pin, const uint8_t* frame, size_t offset) {
  digitalWrite(cs_pin, LOW);
  spi.beginTransaction(kSpi);
  spi.transfer(0x10);  // DTM
  for (int y = 0; y < 1600; y++) spi.writeBytes(frame + y * 600 + offset, 300);
  spi.endTransaction();
  cs_all(HIGH);
}

void epd_display(const uint8_t* frame) {
  send_half(PIN_EPD_CS_M, frame, 0);
  send_half(PIN_EPD_CS_S, frame, 300);
  reg(0, 0x04, {});        // PON
  wait_busy();
  delay(50);
  reg(0, 0x12, {0x00});    // DRF
  wait_busy();
  reg(0, 0x02, {0x00});    // POF
}

void epd_sleep() {
  reg(0, 0x07, {0xA5});
  digitalWrite(PIN_LDO_EN, LOW);
}
