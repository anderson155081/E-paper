#pragma once
#include <Arduino.h>

enum class FetchResult { Unchanged, NewFrame, Error, Unauthorized };

void net_begin();                       // connect WiFi (blocking up to ~20 s), start mDNS resolver
bool net_ensure();                      // reconnect if needed; true when connected
// GET /api/device/frame?have=<hash>. On NewFrame, buf holds exactly EPD_FRAME_BYTES and
// hash_inout is updated. buf is only written after a complete, verified download.
FetchResult fetch_frame(uint8_t* buf, char* hash_inout /*17 bytes*/, uint32_t* next_poll_s);
void post_status(uint32_t last_refresh_ms);
void post_button(const char* name);
