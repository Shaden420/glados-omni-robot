# Hardware design

Architecture: **ESP32-S3 car + PC brain**.

The car carries an ESP32-S3 with camera, mic, I2S speaker, 3 N20 motors and
VL53L0X ToF sensors. It streams camera + mic to your PC over WiFi and plays TTS
audio back. The PC runs all AI. A local ToF auto-brake (<2 ms) stops the car even
if WiFi drops.

- **Cost:** ~€80–110 total
- **WiFi dependency:** yes, for AI; local auto-brake still works

## Shopping list

**Amazon.de (reliability, fast delivery)**

| Item | Price | Notes |
|------|-------|-------|
| Freenove Ultimate Starter Kit for ESP32-S3-WROOM CAM | €48–55 | Pre-soldered ESP32-S3 CAM (built-in camera + mic), DuPont wires, 240+ parts |
| Anker Nano 5000mAh Power Bank (A1653) or INIU 5000mAh Mini (P81) | €18–25 | ~100 g, 3–4 h mixed runtime |
| USB-C Breakout Board with Screw Terminals | €5–7 | Solder-free 5V/GND to motor drivers |

**AliExpress (~€20–30 total)** — select pre-soldered header pins on everything

| Item | Qty | Notes |
|------|-----|-------|
| N20 Micro Gearmotors (6V, 500–600 RPM) | 3 (+1 spare) | Pre-attached wires/JST leads |
| 48mm (or 38mm) Plastic Omni Wheels | 3 | 3mm D-shaft hub, must match N20 shafts |
| DRV8833 (or TB6612FNG) Dual Motor Driver Modules | 2 (+1 spare) | Pre-soldered pins |
| MAX98357A I2S Class-D Amplifier | 1 | Pre-soldered |
| Mini Speaker (20–28mm, 3W, 4Ω) | 1 | JST-PH 2.0 plug |
| VL53L0X Time-of-Flight Laser Distance Sensors | 1–3 | Front essential; sides optional |

### Critical wiring rules

1. **Separate power rails:** ESP32-S3 via USB-C (power bank output 1); DRV8833 motor drivers from output 2 (5V). Common GND between them.
2. **DRV8833 EEP pin:** tie EEP (sleep) to 3V3 or motors won't spin.
3. **Avoid reserved pins:** on Freenove ESP32-S3 CAM, leave GPIO 4–18 and 38–40 untouched. Use GPIO 1, 2, 19, 20, 21, 35, 36, 41, 42, 45, 47, 48 for motors, I2S speaker, I2C sensors.
4. **Secure jumper wires:** hot glue or tape female DuPont plugs after testing — floor vibration shakes them loose.

### Orientation

Flat edge forward (front camera + ToF unobstructed), single wheel at the back. Wheels at 90°/210°/330°.


## 3D-printed parts

- `hardware/chassis/base.scad` — rounded-triangle base, power bank holder, camera tilt bracket
- `hardware/chassis/wheel_mount.scad` — N20 motor + 48 mm omni wheel mount
- `hardware/chassis/assembly.scad` — full assembly preview

Print in PETG or ABS. PLA is fine indoors but softens in hot cars.

## Floor note

Omni wheels need hard, smooth floor. If the prank room has carpet, test one wheel
module before printing the full chassis — you may need larger wheels, treaded
rollers, or a different drive.

## Streaming protocol

Camera frames and mic audio go to the PC as chunked UDP datagrams:

- **Video (`PORT_VID` 4211):** `[0xA5][frame_id u16 BE][chunk_idx u8][chunk_count u8][JPEG chunk <=1400 B]`
- **Mic (`PORT_AUD_IN` 4212):** `[0xA6][seq u16 BE][len u16 BE][PCM16 LE]` — 16 kHz mono
- **Speaker (`PORT_AUD_OUT` 4213):** `[0xA7][seq u16 BE][len u16 BE][PCM16 LE]`
- **Motor (`PORT_CMD` 4210):** ASCII `"S w0 w1 w2\n"` in m/s

The PC reassembles video chunks per frame and drops incomplete frames older
than 1 s, so packet loss costs one frame rather than corrupting the stream.
See `pc/state_machine.py` (`UdpVideoReceiver`, `UdpAudioReceiver`).
