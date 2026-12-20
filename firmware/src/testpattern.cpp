#include "testpattern.h"
#include "epd13in3e.h"

static const uint8_t kBands[6] = {0x0, 0x1, 0x2, 0x3, 0x5, 0x6};  // K W Y R B G
static constexpr int kW = 1200, kH = 1600, kRowBytes = kW / 2;

void testpattern_fill(uint8_t* frame) {
  for (int y = 0; y < kH; y++) {
    uint8_t c = kBands[y * 6 / kH];
    memset(frame + y * kRowBytes, (c << 4) | c, kRowBytes);
  }
  for (int y = 0; y < 100; y++) {
    memset(frame + y * kRowBytes, 0x11, 50);  // 100 px wide = 50 bytes, white
  }
}
