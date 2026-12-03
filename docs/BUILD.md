# Build guide

## Build (ESP32-S3 car + PC brain)

### 1. Print the chassis

```bash
cd hardware/chassis
openscad -o base.stl base.scad
openscad -o wheel_mount.stl wheel_mount.scad
```

Print 1× base, 3× wheel mount, in PETG or ABS. M3 screws + heat-set inserts.

### 2. Wire the electronics

Follow the rules in `docs/HARDWARE.md`:
- Power bank output 1 → ESP32-S3 USB-C
- Power bank output 2 → DRV8833 drivers (5 V), common GND
- DRV8833 EEP → 3V3 (or motors won't spin)
- Front VL53L0X on I2C (free pins, not camera/mic pins)
- MAX98357A I2S amp → speaker
- N20 motors → DRV8833 outputs, omni wheels on shafts

### 3. Flash the ESP32-S3 firmware

```bash
cp hardware/esp32_s3/src/config.h.example hardware/esp32_s3/src/config.h
# Edit config.h: WiFi SSID/password, PC IP
```

In Arduino IDE (ESP32 board package **3.x** — the firmware uses the new
`ledcAttach`/`ledcWrite` API):
- Open `hardware/esp32_s3/src/robot_firmware.ino`
- Install libraries: `VL53L0X` (Pololu); AsyncUDP and `esp_camera` ship with the core
- Select board: "ESP32S3 Dev Module", enable PSRAM
- **Verify the camera and mic pins** in `config.h` against the camera example
  sketch that ships with your board — wrong pins mean a black stream
- Flash

### 4. Run the PC brain

```bash
cd pc
pip install -r requirements.txt
cp config.yaml.example config.yaml
# Edit config.yaml: esp32.ip, camera source, rooms_dir
python cli.py --camera local --esp32-ip 192.168.1.50
```

### 5. Manual control (optional)

```bash
cd pc
python web_joystick.py --esp32-ip 192.168.1.50
# Open the printed URL (http://<pc-ip>:8080/#token=...) on your phone
```

### 6. Room recognition setup

```bash
mkdir -p pc/rooms/livingroom pc/rooms/kitchen
# Put 2-3 reference photos per room as .jpg
# Add pc/rooms/livingroom/description.txt: "sofa, TV, coffee table"
```


## Calibration

- **Wheel base radius:** measure center-to-wheel distance, set in config
- **Max wheel speed:** tune so the robot doesn't tip
- **Distance calibration:** measure a person at 1 m, note bbox height
- **ToF brake distance:** default 30 cm — raise if it brakes too aggressively
- **Follow distance:** set `follow_distance_m` to how close you want it

## Streaming protocol

The car streams to the PC over UDP; the PC reassembles and decodes.

**Camera (`PORT_VID` 4211)** — chunked JPEG, each datagram:

| byte | field |
|------|-------|
| 0 | magic `0xA5` |
| 1–2 | frame id, big-endian u16 |
| 3 | chunk index (0-based) |
| 4 | chunk count |
| 5+ | JPEG payload (<= 1400 bytes, safely under path MTU) |

The PC (`pc/state_machine.py::UdpVideoReceiver`) buffers chunks per frame,
decodes when all arrive, and drops incomplete frames older than 1 s.

**Microphone (`PORT_AUD_IN` 4212)** — 16 kHz mono PCM16 LE:

| byte | field |
|------|-------|
| 0 | magic `0xA6` |
| 1–2 | sequence, big-endian u16 |
| 3–4 | payload length |
| 5+ | PCM samples |

**Speaker (`PORT_AUD_OUT` 4213)** — same layout with magic `0xA7`; the ESP32
writes payloads straight to the I2S amp.

**Motor commands (`PORT_CMD` 4210)** — ASCII `"S w0 w1 w2\n"` in m/s.
