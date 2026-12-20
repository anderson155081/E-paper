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

// Non-blocking: true once per press (HIGH -> LOW edge held for 50 ms). A pin that is already LOW
// at boot (or stuck LOW) never reports a press, so it can't stall the loop.
struct Button { int pin; int last; uint32_t since; bool fired; };
static Button btn_refresh{PIN_BTN_REFRESH, HIGH, 0, true}, btn_next{PIN_BTN_NEXT, HIGH, 0, true};

static bool pressed(Button& b) {
  int v = digitalRead(b.pin);
  if (v != b.last) { b.last = v; b.since = millis(); if (v == HIGH) b.fired = false; }
  if (v == LOW && !b.fired && millis() - b.since >= 50) { b.fired = true; return true; }
  return false;
}

void setup() {
  Serial.begin(115200);
  delay(300);
  pinMode(PIN_LED, OUTPUT); digitalWrite(PIN_LED, HIGH);
  pinMode(PIN_BTN_REFRESH, INPUT_PULLUP);
  pinMode(PIN_BTN_NEXT, INPUT_PULLUP);
  delay(5);
  btn_refresh.last = digitalRead(PIN_BTN_REFRESH);
  btn_next.last = digitalRead(PIN_BTN_NEXT);
  Serial.printf("buttons at boot: refresh(IO%d)=%d next(IO%d)=%d\n", PIN_BTN_REFRESH, btn_refresh.last,
                PIN_BTN_NEXT, btn_next.last);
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
  if (pressed(btn_refresh)) { Serial.println("button: refresh"); post_button("refresh"); now = true; }
  if (pressed(btn_next)) { Serial.println("button: next"); post_button("next"); now = true; }
  if (!now && millis() < next_at) { delay(20); return; }

  switch (fetch_frame(frame, hash, &next_poll_s)) {
    case FetchResult::NewFrame: backoff_s = 0; show(); break;
    case FetchResult::Unchanged: backoff_s = 0; break;
    case FetchResult::Error: backoff_s = backoff_s ? min<uint32_t>(backoff_s * 2, 300) : 5; break;
    case FetchResult::Unauthorized: backoff_s = 300; break;
  }
  uint32_t wait = backoff_s ? backoff_s : (next_poll_s ? next_poll_s : 30);
  next_at = millis() + wait * 1000;
}
