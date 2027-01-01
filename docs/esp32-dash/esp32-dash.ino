// TRACE ESP32 dash -- an example, not a product. Shows speed / gear / RPM / fuel from GT7 telemetry on the serial
// monitor and a row of LEDs (a shift-light bar). Swap show() for your display library (TFT_eSPI, U8g2, ...).
//
// How the data gets here: TRACE forwards GT7's raw packets to this board (settings.json: "FORWARD_TO": ["<esp32-ip>:33741"]),
// so the PC and the ESP32 both get telemetry even though only one program can listen on the console's port.
// The packets are still encrypted; gt7_decode.h decrypts them. See README.md in this folder.
//
// UNTESTED ON HARDWARE: the decryption was checked against a reference Salsa20 on a PC; this sketch has not been run on a board.
#include <WiFi.h>
#include <WiFiUdp.h>
#include "gt7_decode.h"

const char *WIFI_SSID = "your-wifi";
const char *WIFI_PASS = "your-password";
const uint16_t LISTEN_PORT = 33741;                    // must match the port in FORWARD_TO
const int LEDS[] = {13, 12, 14, 27, 26, 25, 33, 32};   // 8 LEDs, low RPM -> high
const float RPM_LOW = 4000, RPM_HIGH = 7500;           // bar starts / is full; set for your car

WiFiUDP udp;
uint8_t buf[512];
uint32_t lastShown = 0, lastPacket = 0;

void show(const gt7::Dash &d) {
  Serial.printf("%5.0f km/h  gear %d  %5.0f rpm  fuel %4.1f\n", d.speed_kmh, d.gear, d.rpm, d.fuel);
  float f = (d.rpm - RPM_LOW) / (RPM_HIGH - RPM_LOW);
  int lit = f <= 0 ? 0 : f >= 1 ? 8 : (int)(f * 8) + 1;
  for (int i = 0; i < 8; i++) digitalWrite(LEDS[i], i < lit);
}

void setup() {
  Serial.begin(115200);
  for (int p : LEDS) pinMode(p, OUTPUT);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  while (WiFi.status() != WL_CONNECTED) { delay(300); Serial.print('.'); }
  Serial.printf("\nIP %s, listening on UDP %u\n", WiFi.localIP().toString().c_str(), LISTEN_PORT);
  udp.begin(LISTEN_PORT);
}

void loop() {
  int n = udp.parsePacket();
  if (n >= 0x44 && n <= (int)sizeof buf) {
    udp.read(buf, n);
    if (gt7::decrypt(buf, n)) {
      lastPacket = millis();
      if (millis() - lastShown > 33) { lastShown = millis(); show(gt7::read(buf)); }   // ~30 fps is plenty
    }
  } else if (n > 0) {
    udp.flush();
  }
  if (lastPacket && millis() - lastPacket > 3000) {      // game paused / TRACE stopped: turn the LEDs off
    for (int p : LEDS) digitalWrite(p, LOW);
    lastPacket = 0;
  }
}
