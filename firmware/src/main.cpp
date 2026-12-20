#include <Arduino.h>
#include "epd13in3e.h"
#include "netclient.h"
#include "pins.h"
#include "testpattern.h"

static uint8_t* frame = nullptr;
static char hash[17] = "";
static uint32_t next_poll_s = 30, backoff_s = 0, next_at = 0;

static void show() {
  digitalWrite(PIN_LED, LOW);
  uint32_t t0 = millis();
  epd_begin();
  epd_display(frame);
  epd_sleep();
  uint32_t ms = millis() - t0;
  digitalWrite(PIN_LED, HIGH);
  Serial.printf("display done in %lu ms\n", ms);
  post_status(ms);
}

static bool pressed(int pin) {
  if (digitalRead(pin) != LOW) return false;
  delay(50);
  if (digitalRead(pin) != LOW) return false;
  while (digitalRead(pin) == LOW) delay(10);
  return true;
}

void setup() {
  Serial.begin(115200);
  delay(300);
  pinMode(PIN_LED, OUTPUT); digitalWrite(PIN_LED, HIGH);
  pinMode(PIN_BTN_REFRESH, INPUT_PULLUP);
  pinMode(PIN_BTN_NEXT, INPUT_PULLUP);
  frame = (uint8_t*)ps_malloc(EPD_FRAME_BYTES);
  if (!frame) { Serial.println("ps_malloc failed"); while (true) delay(1000); }
#ifdef TEST_PATTERN_ONLY
  testpattern_fill(frame);
  uint32_t t0 = millis();
  epd_begin();
  epd_display(frame);
  epd_sleep();
  Serial.printf("display done in %lu ms\n", millis() - t0);
  while (true) delay(1000);
#endif
  net_begin();  // e-paper keeps its picture without power, so no redraw at boot
  post_status(0);
}

void loop() {
  bool now = false;
  if (pressed(PIN_BTN_REFRESH)) { Serial.println("button: refresh"); post_button("refresh"); now = true; }
  if (pressed(PIN_BTN_NEXT)) { Serial.println("button: next"); post_button("next"); now = true; }
  if (!now && millis() < next_at) { delay(20); return; }

  switch (fetch_frame(frame, hash, &next_poll_s)) {
    case FetchResult::NewFrame: backoff_s = 0; show(); break;
    case FetchResult::Unchanged: backoff_s = 0; break;
    case FetchResult::Error: backoff_s = backoff_s ? min<uint32_t>(backoff_s * 2, 300) : 30; break;
  }
  uint32_t wait = backoff_s ? backoff_s : (next_poll_s ? next_poll_s : 30);
  next_at = millis() + wait * 1000;
}
