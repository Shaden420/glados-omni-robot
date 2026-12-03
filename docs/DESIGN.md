# Design: GLaDOS omniwheel prank robot

## Intent

A 3D-printed robot on a 3-wheel omni base that roams the house, finds people,
and talks to them in a GLaDOS-style voice. Three modes: follow-and-comment,
peek-a-boo, free roam. All AI compute runs on the PC; the car is a thin,
real-time ESP32-S3 client.

## Goals

- Person detection + tracking from the car's camera
- Voice conversation: hear → transcribe → GLaDOS persona → speak
- Holonomic omniwheel drive (strafing, circling)
- Three behavior modes switchable in software
- Cheap enough to build twice, split cleanly between two builders

## Non-goals

- Stair handling (no stairs in prank area)
- Thick-carpet optimization (floor type unknown — test first)
- Facial recognition (person detection only)
- Multi-person tracking (track the nearest person)

## Constraints

- ESP32-S3 onboard the car, 3D-printed chassis
- Multiple rooms, no stairs
- Answers spoken input
- Two builders with soldering experience (one SWE per side: firmware / PC)

## Approach: ESP32-S3 car + PC brain

- **ESP32-S3 on the car:** streams camera + mic to PC over WiFi, plays TTS audio via I2S, drives 3 motors via UDP, reads VL53L0X ToF sensors with local auto-brake (<2 ms).
- **PC:** fast reflex loop (YOLO11n at ~30 FPS) + slow brain loop (Whisper STT + LLM + TTS), connected by a shared state machine (IDLE, FOLLOW, ROAM, MANUAL).
- **Room recognition:** 2–3 reference photos per room + text description (no LiDAR, no floorplans).
- **Manual control:** PC keyboard/gamepad or phone web joystick over WiFi — zero extra hardware.

Why: cheap (~€80–110), the PC has far more AI headroom than any small board, the
work splits naturally into ESP32 firmware vs PC Python, and ToF auto-brake keeps
the car safe even if WiFi drops.

Weakness: WiFi dependency across rooms. Mitigated by local ToF auto-brake and
manual override.

## Software architecture

Four services, loosely coupled:

```
perception:   camera -> person detection (MediaPipe/Yolo) -> centroid tracker
drive:        person position -> kinematics -> motor commands (3-wheel omni)
voice:        VAD -> Whisper ASR -> GLaDOS LLM -> Piper TTS -> speaker
modes:        follow / peekaboo / free_roam state machine
```

The PC orchestrator (`pc/state_machine.py` + `pc/cli.py`) runs a sense → think →
act loop. `src/glados_robot/` is the shared robot core (kinematics, modes,
perception, voice) that the PC runs; the car firmware is a thin client.

## Kinematics (3-wheel kiwi drive)

Wheels at 0°, 120°, 240°, tangential drive direction:

    v_wheel_i = vx*cos(theta_i) + vy*sin(theta_i) - omega * L

See `src/glados_robot/kinematics.py` for implementation + round-trip tests.

## Voice pipeline

1. Wake word / VAD triggers listening
2. Audio → Whisper tiny (int8, CPU) → text
3. Text → quantized 2–3B LLM (llama.cpp) with GLaDOS system prompt → reply
4. Reply → Piper TTS → speaker

Whisper tiny + a small quantized LLM runs comfortably on the PC. Round-trip
latency over WiFi is ~35–65 ms plus model time — the delay is part of the
character.

## Modes

- **follow:** track nearest person, keep at ~1 m, comment periodically
- **peekaboo:** wait quietly, entrance line when someone enters view, small wiggle
- **free_roam:** wander randomly, comment on encounters

## Risks & mitigations

| Risk | Mitigation |
|------|------------|
| WiFi drops mid-room | Local ToF auto-brake on the car; watchdog stops motors after 500 ms without a command |
| Omni wheels slip on carpet | Test one wheel module on actual floor before full build |
| Motors reset the ESP32 via power noise | Separate power rails, common ground only; DRV8833 EEP tied to 3V3 |
| Robot gets stuck under furniture | Time-of-flight sensors or "no progress → reverse" recovery |
| Camera stream bandwidth | JPEG over UDP, reduce FPS/resolution if the WiFi link saturates |
