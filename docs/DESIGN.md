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

## Approach: all onboard (Approach A)

Rejected alternatives:
- **Laptop base station:** dies in WiFi dead zones across rooms; laptop must stay awake.
- **Hybrid split (detection onboard, voice offboard):** two compute stacks for a first build; adds complexity without clear need.

Approach A keeps it self-contained. Services are split cleanly so voice can move
offboard later if Pi 5 proves too slow.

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
