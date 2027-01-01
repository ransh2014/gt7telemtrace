// Host-side check: g++ test_decode.cpp -o t && ./t  < packet.bin   (prints speed rpm fuel gear, or FAIL)
#include <stdio.h>
#include "gt7_decode.h"
int main() {
  uint8_t buf[400]; int n = fread(buf, 1, sizeof buf, stdin);
  if (!gt7::decrypt(buf, n)) { puts("FAIL"); return 1; }
  gt7::Dash d = gt7::read(buf);
  printf("%.1f %.0f %.2f %d\n", d.speed_kmh, d.rpm, d.fuel, d.gear);
  return 0;
}
