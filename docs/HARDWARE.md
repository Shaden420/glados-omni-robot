# Hardware design

## Chassis: 3-wheel omni (kiwi drive)

Three omni wheels mounted 120° apart around a circular base, each driven by a
DC gear motor.  Tangential wheel orientation (drive direction 90° offset from
radial) gives holonomic motion: forward/back, strafe left/right, and rotate —
all independent.

Good for:
- Keeping a person centered without turning the whole robot (less obvious)
- Tight spaces, circling around furniture

Bad for:
- Thick carpet — omni rollers slip, the robot drifts. Test on your actual floor first.
- Stairs (no cliff detection yet)

## Bill of materials

| Item | Qty | Notes |
|------|-----|-------|
| Raspberry Pi 5 (4 or 8 GB) | 1 | Main brain |
| Raspberry Pi Camera Module 3 | 1 | Person detection |
| USB mic / mic array | 1 | Hearing |
| Speaker + amp (I2S or USB) | 1 | GLaDOS voice |
| Omni wheel, ~65–100 mm | 3 | Polyurethane rollers |
| DC gear motor with encoder | 3 | 12 V or 6 V depending on battery |
| Motor driver board | 3 | Or one 3-channel driver |
| ESP32 (optional UART motor ctrl) | 1 | Offloads PWM from Pi |
| 2S or 3S LiPo | 1 | Main power |
| 5 V BEC / buck converter | 1 | Pi power (separate from motors) |
| 3D-printed chassis | 1 | See `hardware/chassis/` |

## Power (important)

Do NOT power the Pi from the same rail as the motors. Motor noise will reset the Pi.
- LiPo → motor driver → motors
- LiPo → BEC (5 V, 3 A+) → Pi 5
- Common ground between Pi and motor driver

## Motor driver options

### Option A: ESP32 over UART (recommended)
ESP32 reads 3 encoder inputs, runs PID, accepts velocity commands over UART from
the Pi. Keeps motor timing off the Pi and the wiring simple.

See `hardware/electronics/esp32_motor_controller.ino` for the stub firmware.

### Option B: Pi HAT
3-channel DC motor driver HAT connected to Pi GPIO/I2C. Simpler wiring but the
Pi handles PWM timing (jitter under load).

## 3D-printed parts

- `hardware/chassis/base.scad` — round base, Pi mount, camera mount, motor mounts
- `hardware/chassis/wheel_mount.scad` — holds motor + omni wheel
- `hardware/chassis/assembly.scad` — full assembly preview

Print in PETG or ABS (PLA is fine indoors but softens in hot cars).

## Floor note

You said the floor type is unknown. Omni wheels need hard, smooth floor. If the
prank room has carpet, test one wheel module before printing the full chassis —
you may need larger wheels, treaded rollers, or a different drive.
