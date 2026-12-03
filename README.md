# GLaDOS Omniwheel Prank Robot

A 3D-printed, 3-wheel omni (kiwi drive) robot that roams the house, finds people, and talks to them in a GLaDOS-style voice.

Three behavior modes:
- **Follow-and-comment** — tracks a person and follows at a set distance while the GLaDOS voice reacts
- **Peek-a-boo** — waits, detects someone entering view, then pops out with an entrance line
- **Free roam** — wanders around and comments when it runs into someone

## Architecture: ESP32-S3 car + PC brain

The car is a cheap ESP32-S3 with camera, mic, I2S speaker, 3 N20 motors, and VL53L0X ToF sensors. It streams camera + mic to your PC over WiFi and plays TTS audio back. The PC runs the AI: YOLO11n person tracking at ~30 FPS, Whisper STT, LLM persona, TTS.

- **Cost:** ~€80–110 total
- **Code:** `hardware/esp32_s3/` (firmware) + `pc/` (PC state machine)
- **Best for:** two builders splitting the work; best AI quality; WiFi available in the prank area


## Repo layout

```
hardware/
  esp32_s3/          # ESP32-S3 firmware (hybrid car side)
  chassis/           # OpenSCAD 3D-printable chassis
  electronics/       # wiring notes, ESP32 motor controller stub
pc/                  # PC state machine brain (hybrid)
  state_machine.py   # fast reflex loop + slow brain loop + room recognition
  cli.py             # main entry point
  web_joystick.py    # phone web joystick for manual control
src/glados_robot/    # Shared robot core (runs on the PC)
  kinematics.py      # 3-wheel 120° omni inverse kinematics
  motor_driver.py    # mock / ESP32 UDP / ESP32 UART drivers
  perception/        # person detection, tracker, VL53L0X ToF
  voice/             # ASR → GLaDOS persona LLM → TTS
  modes/             # follow / peek-a-boo / free-roam / manual
  robot.py           # main orchestrator
docs/
  DESIGN.md          # architecture + trade-offs
  HARDWARE.md        # shopping lists, wiring rules
  BUILD.md           # build steps
```

## Quick start — hybrid (ESP32-S3 + PC)

```bash
# 1. Flash ESP32-S3 firmware
#    Copy hardware/esp32_s3/src/config.h.example → config.h, edit WiFi + PC IP
#    Open hardware/esp32_s3/src/robot_firmware.ino in Arduino IDE (ESP32 board)
#    Install libraries: AsyncUDP, VL53L0X (Pololu), ESP32 camera driver
#    Flash to the Freenove ESP32-S3-WROOM CAM

# 2. Run the PC brain
cd pc
pip install -r ../requirements.txt flask
cp config.yaml.example config.yaml   # edit esp32.ip, camera source
python cli.py --camera local --esp32-ip 192.168.1.50

# 3. Manual control (phone web joystick)
python web_joystick.py --esp32-ip 192.168.1.50
# Open http://<your-pc-ip>:8080 on your phone
```


## Hardware summary

See `docs/HARDWARE.md` for the full shopping list. The car:

- **Amazon.de:** Freenove ESP32-S3-WROOM CAM starter kit (~€50), 5000 mAh power bank (~€20), USB-C breakout (~€6)
- **AliExpress (~€25):** 3–4× N20 6V 500–600 RPM gearmotors, 3× 48 mm omni wheels, 2–3× DRV8833 motor drivers, MAX98357A I2S amp + 3W speaker, 1–3× VL53L0X ToF sensors
- **3D print:** chassis from `hardware/chassis/`

## Disclaimer

This is a prank robot. Don't chase people into traffic, down stairs, or anywhere they don't want to be followed. Don't record people without consent. Use responsibly.

## License

MIT — see `LICENSE`.
