#pragma once
#include <Arduino.h>
// Six horizontal bands (top to bottom): black, white, yellow, red, blue, green,
// plus a 100x100 white square at the top-left (on the black band) to show orientation.
void testpattern_fill(uint8_t* frame);
