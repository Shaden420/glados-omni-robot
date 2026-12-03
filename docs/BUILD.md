# Build guide

## 1. Print the chassis

```bash
# In the chassis directory, generate STL files from the OpenSCAD sources
openscad -o base.stl base.scad
openscad -o wheel_mount.stl wheel_mount.scad
```

Assemble with M3 screws and heat-set inserts. Mount the Pi on top, camera facing
forward, motors at 120° intervals.

## 2. Wire the electronics

See `docs/HARDWARE.md` for the power separation rule (motors and Pi on separate
rails, common ground).

If using the ESP32 motor controller:
- ESP32 TX → Pi RX (UART)
- ESP32 RX → Pi TX (through level shifter if needed)
- ESP32 → 3 motor drivers → 3 motors
- Encoders → ESP32 GPIO

## 3. Install software on the Pi

```bash
# On the Pi 5
sudo apt update && sudo apt install -y python3-pip libcamera-dev
pip3 install -r requirements.txt

# Download a quantized GLaDOS persona model (gguf) to models/
# Download a Piper voice model to voices/
cp config.yaml.example config.yaml
# Edit config.yaml: motor_driver, serial port, model paths
```

## 4. Test

```bash
# Simulation first — verifies the loop without hardware
python -m glados_robot.cli --sim

# Then on the robot
python -m glados_robot.cli
```

## 5. Calibrate

- **Wheel base radius:** measure center-to-wheel distance, set in config
- **Max wheel speed:** tune `max_wheel_speed_mps` so the robot doesn't tip
- **Distance calibration:** measure a person at 1 m, note bbox height, set
  `bbox_height_to_m` in the tracker
- **Follow distance:** set `follow_distance_m` to how close you want it to get
