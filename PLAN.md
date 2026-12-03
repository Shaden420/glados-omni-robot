name: Hybrid ESP32-S3 + PC Architecture

phases:
  - title: Hardware ESP32-S3 firmware
    detail: Camera stream, mic, I2S speaker, 3x DRV8833 motors, VL53L0X ToF auto-brake, UDP control
  - title: PC Python state machine
    detail: YOLO11n person following, Whisper STT, LLM persona, TTS, web joystick manual control, UDP to ESP32
  - title: Chassis & docs
    detail: OpenSCAD base + power bank holder + camera tilt, shopping list, wiring rules
  - title: Tests & CI
    detail: Kinematics tests, UDP protocol tests, config validation
