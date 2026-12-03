# Build guide

Two builds — pick the architecture from `docs/DESIGN.md`.

## Hybrid build (ESP32-S3 + PC) — recommended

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

In Arduino IDE (ESP32 board package installed):
- Open `hardware/esp32_s3/src/robot_firmware.ino`
- Install libraries: `AsyncUDP` (built-in), `VL53L0X` (Pololu), ESP32 camera
- Select board: "ESP32S3 Dev Module", enable PSRAM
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
# Open http://<pc-ip>:8080 on your phone
```

### 6. Room recognition setup

```bash
mkdir -p pc/rooms/livingroom pc/rooms/kitchen
# Put 2-3 reference photos per room as .jpg
# Add pc/rooms/livingroom/description.txt: "sofa, TV, coffee table"
```

## All-onboard build (Pi 5)

### 1. Print the chassis

Same as above.

### 2. Wire the electronics

See `docs/HARDWARE.md` all-onboard section. Key rule: motors and Pi on separate
power rails, common ground only.

### 3. Install software on the Pi

```bash
sudo apt update && sudo apt install -y python3-pip libcamera-dev
pip3 install -r requirements.txt
cp config.yaml.example config.yaml
# Edit config.yaml: motor_driver, serial port, model paths, tof_sensor
```

### 4. Test

```bash
python -m glados_robot.cli --sim   # no hardware
python -m glados_robot.cli         # on the robot
```

## Calibration (both builds)

- **Wheel base radius:** measure center-to-wheel distance, set in config
- **Max wheel speed:** tune so the robot doesn't tip
- **Distance calibration:** measure a person at 1 m, note bbox height
- **ToF brake distance:** default 30 cm — raise if it brakes too aggressively
- **Follow distance:** set `follow_distance_m` to how close you want it
