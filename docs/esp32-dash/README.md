# ESP32 dash (example)

A small example of a hardware dash fed by TRACE: speed, gear, RPM and fuel on the serial monitor, plus an 8-LED shift-light bar.
It is a starting point, not a finished product, and **it has not been run on a real board**. What was checked: the Salsa20
decryption in `gt7_decode.h` produces the same bytes as a reference implementation.

## How it works

Only one program on your network can listen to the console's telemetry port, and TRACE is using it. So TRACE *forwards* every
packet to the ESP32 as well. The packets stay encrypted in transit; the ESP32 decrypts them itself (no library needed).

1. Flash `esp32-dash.ino` (it includes `gt7_decode.h`), after setting `WIFI_SSID`, `WIFI_PASS`, the LED pins and the RPM range.
2. Note the IP the board prints on the serial monitor.
3. Tell TRACE to forward to it: in `settings.json` (in your TRACE data folder) set

       "FORWARD_TO": ["192.168.1.60:33741"]

   (use your board's IP; restart TRACE or `gt7telem-serve`). Several targets are allowed. Forwarding sends the raw bytes unchanged.
4. Start a race. The serial monitor prints a line about 30 times a second and the LEDs follow the RPM.

## Other displays

Replace `show()` with your display code. `gt7::read()` returns `speed_kmh`, `rpm`, `fuel` and `gear`; `gt7_decode.h` documents the
offsets (the same ones `src/gt7telem/core/udp.py` uses), so adding throttle (0x91), brake (0x92) or tyre temperatures means adding a line.

`test_decode.cpp` is a host-side check you can build with any C++ compiler: pipe a captured packet into it and it prints the fields.
