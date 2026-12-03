# Design: GLaDOS omniwheel prank robot

## Intent

A self-contained, 3D-printed robot on a 3-wheel omni base that roams the house,
finds people, and talks to them in a GLaDOS-style voice. Three modes:
follow-and-comment, peek-a-boo, free roam. All compute onboard (Raspberry Pi 5).

## Goals

- Person detection + tracking from onboard camera
- Voice conversation: hear → transcribe → GLaDOS persona → speak
- Holonomic omniwheel drive (strafing, circling)
- Three behavior modes switchable in software
- No laptop or WiFi required during the prank

## Non-goals

- Stair handling (no stairs in prank area)
- Thick-carpet optimization (floor type unknown — test first)
- Facial recognition (person detection only)
- Multi-person tracking (track the nearest person)

## Constraints

- Pi 5 onboard, 3D-printed chassis
- Multiple rooms, no stairs
- Answers spoken input
- Two builders with Pi/soldering experience

## Approach: two supported architectures

### Hybrid (recommended): ESP32-S3 car + PC brain

**Chosen as primary path** after weighing the friend's detailed plan against the all-onboard option.

- **ESP32-S3 on the car:** streams camera + mic to PC over WiFi, plays TTS audio via I2S, drives 3 motors via UDP, reads VL53L0X ToF sensors with local auto-brake (<2 ms).
- **PC (your machine):** fast reflex loop (YOLO11n at ~30 FPS) + slow brain loop (Whisper STT + LLM + TTS), connected by a shared state machine (IDLE, FOLLOW, ROAM, MANUAL).
- **Room recognition:** 2–3 reference photos per room + text description (no LiDAR, no floorplans).
- **Manual control:** PC keyboard/gamepad or phone web joystick over WiFi — zero extra hardware.

Why: cheaper (~€80–110 vs €140–290), the PC has far more AI headroom, naturally split between two builders (ESP32 firmware vs PC Python), and ToF auto-brake keeps the car safe even if WiFi drops.

Weakness: WiFi dependency across rooms. Mitigated by local ToF auto-brake and manual override.

### All-onboard: Raspberry Pi 5

Pi 5 on the car runs the full stack (camera, mic, speaker, motors, YOLO/MediaPipe, Whisper, small quantized LLM, Piper TTS). No WiFi needed. More expensive and heavier; Pi 5 responses are slower (2–6 s).

Kept as an alternative since you already have Pis. The repo's `src/glados_robot/` package is this path.

## Software architecture

Four services, loosely coupled:

```
perception:   camera -> person detection (MediaPipe/Yolo) -> centroid tracker
drive:        person position -> kinematics -> motor commands (3-wheel omni)
voice:        VAD -> Whisper ASR -> GLaDOS LLM -> Piper TTS -> speaker
modes:        follow / peekaboo / free_roam state machine
```

The orchestrator (`robot.py`) runs a single sense → think → act loop at camera
FPS. Each service is swappable (mock for dev, real for Pi).

## Kinematics (3-wheel kiwi drive)

Wheels at 0°, 120°, 240°, tangential drive direction:

    v_wheel_i = vx*cos(theta_i) + vy*sin(theta_i) - omega * L

See `src/glados_robot/kinematics.py` for implementation + round-trip tests.

## Voice pipeline

1. Wake word / VAD triggers listening
2. Audio → Whisper tiny (int8, CPU) → text
3. Text → quantized 2–3B LLM (llama.cpp) with GLaDOS system prompt → reply
4. Reply → Piper TTS → speaker

Whisper tiny + a small quantized LLM fits on Pi 5 but responses will be
2–6 seconds. That's acceptable for a prank — the delay is part of the character.

## Modes

- **follow:** track nearest person, keep at ~1 m, comment periodically
- **peekaboo:** wait quietly, entrance line when someone enters view, small wiggle
- **free_roam:** wander randomly, comment on encounters

## Risks & mitigations

| Risk | Mitigation |
|------|------------|
| Pi 5 too slow for voice pipeline | Profile Whisper + LLM early; move ASR/LLM to laptop if needed (Approach C) |
| Omni wheels slip on carpet | Test one wheel module on actual floor before full build |
| Motors reset Pi via power noise | Separate BEC for Pi, common ground only |
| Robot gets stuck under furniture | Time-of-flight sensors or "no progress → reverse" recovery |
