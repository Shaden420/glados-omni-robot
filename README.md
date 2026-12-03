# GLaDOS Omniwheel Prank Robot

A 3D-printed, Raspberry Pi–powered robot on a 3-wheel omni base that roams the house, finds people, and talks to them in a GLaDOS-style voice.

Three behavior modes:
- **Follow-and-comment** — tracks a person and follows at a set distance while the GLaDOS voice reacts
- **Peek-a-boo** — waits, detects someone entering view, then pops out with an entrance line
- **Free roam** — wanders around and comments when it runs into someone

All compute runs on the Pi (camera, microphones, speaker, motors, LLM, TTS) — no laptop or WiFi required during the prank.

## Hardware

- Raspberry Pi 5
- Raspberry Pi Camera Module 3
- USB microphone or mic array
- Small speaker + amplifier (I2S or USB audio)
- 3× omni wheels, 3× DC gear motors with encoders
- Motor driver (ESP32 over UART, or a Pi HAT)
- 2S/3S LiPo + BEC (separate power for motors and Pi)
- 3D-printed chassis (see `hardware/chassis/`)

See `docs/HARDWARE.md` for the parts list and wiring, `docs/BUILD.md` for assembly.

## Software

```
src/glados_robot/
├── kinematics.py      # 3-wheel 120° omni inverse kinematics
├── motor_driver.py    # motor driver abstraction (ESP32 UART / Pi HAT / mock)
├── perception/        # person detection + tracking
├── voice/             # ASR → GLaDOS persona LLM → TTS
├── modes/             # follow / peek-a-boo / free-roam state machine
└── robot.py           # main orchestrator
```

## Quick start

```bash
# Clone
git clone https://github.com/Shaden420/glados-omni-robot.git
cd glados-omni-robot

# Install dependencies
pip install -r requirements.txt

# Copy and edit config
cp config.yaml.example config.yaml
nano config.yaml

# Run in simulation (no hardware)
python -m glados_robot.cli --sim

# Run on the robot
python -m glados_robot.cli
```

## Modes

| Mode | What it does |
|------|--------------|
| `follow` | Finds the nearest person, keeps them centered at ~1 m, comments as it follows |
| `peekaboo` | Stays quiet until a person enters camera view, then says an entrance line |
| `free_roam` | Wanders around rooms, avoids obstacles, comments on encounters |

Switch modes at runtime via config or the CLI.

## Disclaimer

This is a prank robot. Don't chase people into traffic, down stairs, or anywhere they don't want to be followed. Don't record people without consent. Use responsibly.

## License

MIT — see `LICENSE`.