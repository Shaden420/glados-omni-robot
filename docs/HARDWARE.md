# Hardware design

Two supported architectures. Pick one:

| | **Hybrid (recommended)** | **All-onboard** |
|---|---|---|
| Car brain | ESP32-S3 (camera + mic + I2S + motors + ToF) | Raspberry Pi 5 |
| AI compute | Your PC over WiFi | Pi 5 onboard |
| Cost | ~€80–110 total | ~€140–290 total |
| WiFi dependency | Yes (local auto-brake still works) | No |
| Best for | Two builders splitting work, best AI quality | Self-contained, any room |

## Hybrid architecture (ESP32-S3 + PC)

### Shopping list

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

## All-onboard architecture (Raspberry Pi 5)

| Item | Qty | Notes |
|------|-----|-------|
| Raspberry Pi 5 (4 or 8 GB) | 1 | Main brain |
| Raspberry Pi Camera Module 3 | 1 | Person detection |
| USB mic / mic array | 1 | Hearing |
| Speaker + amp (I2S or USB) | 1 | GLaDOS voice |
| Omni wheel, ~65–100 mm | 3 | Polyurethane rollers |
| DC gear motor with encoder | 3 | 12 V or 6 V depending on battery |
| Motor driver board | 3 | Or one 3-channel driver |
| VL53L0X ToF sensor | 1–3 | Crash prevention |
| 2S or 3S LiPo | 1 | Main power |
| 5 V BEC / buck converter | 1 | Pi power (separate from motors) |
| 3D-printed chassis | 1 | See `hardware/chassis/` |

**Power rule:** do NOT power the Pi from the motor rail. LiPo → motors; LiPo → BEC (5 V, 3 A+) → Pi; common ground only.

## 3D-printed parts

- `hardware/chassis/base.scad` — rounded-triangle base, power bank holder, camera tilt bracket
- `hardware/chassis/wheel_mount.scad` — N20 motor + 48 mm omni wheel mount
- `hardware/chassis/assembly.scad` — full assembly preview

Print in PETG or ABS. PLA is fine indoors but softens in hot cars.

## Floor note

Omni wheels need hard, smooth floor. If the prank room has carpet, test one wheel
module before printing the full chassis — you may need larger wheels, treaded
rollers, or a different drive.
