#pragma once
#include <Arduino.h>

constexpr size_t EPD_FRAME_BYTES = 960000;  // 1200 x 1600, 4 bpp

void epd_begin();                       // power, GPIO, SPI, reset, init sequence
void epd_display(const uint8_t* frame); // left 300 bytes of each row -> CS_M, right 300 -> CS_S
void epd_sleep();
