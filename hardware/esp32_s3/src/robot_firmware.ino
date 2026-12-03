// GLaDOS Omni Robot — ESP32-S3 Firmware (car side)
// Board: Freenove ESP32-S3-WROOM CAM (or any ESP32-S3 with camera + mic)
// Responsibilities:
//   - Stream camera JPEG frames to PC over UDP
//   - Stream I2S microphone audio to PC over UDP
//   - Play I2S speaker audio (TTS from PC) received over UDP
//   - Drive 3 omni wheels via 3x DRV8833 motor driver modules
//   - Read VL53L0X ToF sensors; local auto-brake (<2 ms) if obstacle too close
//   - Receive motor velocity commands from PC over UDP
//
// Wiring rules (see docs/HARDWARE.md):
//   1. ESP32-S3 powered via USB-C from power bank output 1
//   2. DRV8833 motor drivers powered from power bank output 2 (5V)
//   3. Common GND between ESP32-S3 and motor drivers
//   4. DRV8833 EEP (sleep) pin tied to 3V3 so motors can spin
//   5. Avoid camera/mic pins (GPIO 4-18, 38-40 on Freenove CAM)

#include <Arduino.h>
#include <WiFi.h>
#include <AsyncUDP.h>

// --- Configuration (edit config.h) ---
#include "config.h"

// --- WiFi + UDP ---
AsyncUDP udpCmd;   // receives motor commands from PC
AsyncUDP udpVid;   // sends camera frames to PC
AsyncUDP udpAudIn; // sends mic audio to PC
AsyncUDP udpAudOut;// receives speaker audio from PC

IPAddress pcIP(192, 168, 1, 100); // set in config.h
const uint16_t PORT_CMD = 4210;   // PC -> ESP32 motor commands
const uint16_t PORT_VID = 4211;   // ESP32 -> PC camera frames
const uint16_t PORT_AUD_IN = 4212;// ESP32 -> PC mic audio
const uint16_t PORT_AUD_OUT = 4213;// PC -> ESP32 speaker audio

// --- Motor pins (3x DRV8833, 6 PWM pins) ---
// Wheel 0: GPIO 1, 2
// Wheel 1: GPIO 19, 20
// Wheel 2: GPIO 21, 35
const int MOTOR_PINS[3][2] = {
  {1, 2},
  {19, 20},
  {21, 35},
};
const int PWM_FREQ = 10000;
const int PWM_RES = 8; // 0-255

// --- ToF sensors (VL53L0X, I2C) ---
// Front sensor: GPIO 16 (SDA), 17 (SCL) — adjust to your wiring
// Side sensors optional
#include <Wire.h>
#include <VL53L0X.h> // install via Library Manager: Pololu VL53L0X
VL53L0X tofFront;
const float TOF_BRAKE_DISTANCE_M = 0.30; // auto-brake under 30 cm
bool tofBrakeActive = false;

// --- I2S (microphone + speaker) ---
// MAX98357A I2S amp: BCLK GPIO 45, LRC GPIO 46, DIN GPIO 47 (adjust)
// I2S mic: on ESP32-S3 CAM built-in mic (I2S0)
// This is a stub — wire in your preferred I2S driver.

// --- State ---
float targetWheelSpeeds[3] = {0, 0, 0}; // m/s, from PC
unsigned long lastCmdTime = 0;
const unsigned long CMD_TIMEOUT_MS = 500; // stop if no command for 500 ms

void setup() {
  Serial.begin(115200);
  while (!Serial) { delay(10); }

  // --- Motor driver setup ---
  for (int i = 0; i < 3; i++) {
    ledcSetup(i * 2, PWM_FREQ, PWM_RES);
    ledcAttachPin(MOTOR_PINS[i][0], i * 2);
    ledcSetup(i * 2 + 1, PWM_FREQ, PWM_RES);
    ledcAttachPin(MOTOR_PINS[i][1], i * 2 + 1);
    setMotorSpeed(i, 0);
  }

  // --- ToF sensor setup ---
  Wire.begin(16, 17); // SDA, SCL — adjust
  if (!tofFront.init()) {
    Serial.println("ToF front sensor not found!");
  } else {
    tofFront.setTimeout(50);
    Serial.println("ToF front sensor ready");
  }

  // --- WiFi ---
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  Serial.print("Connecting to WiFi");
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println();
  Serial.print("ESP32-S3 IP: ");
  Serial.println(WiFi.localIP());

  // --- UDP ---
  udpCmd.listen(PORT_CMD);
  udpCmd.onPacket([](AsyncUDPPacket &packet) {
    handleMotorCommand(packet.data(), packet.length());
  });

  udpVid.connect(pcIP, PORT_VID);
  udpAudIn.connect(pcIP, PORT_AUD_IN);
  udpAudOut.connect(pcIP, PORT_AUD_OUT);
  udpAudOut.onPacket([](AsyncUDPPacket &packet) {
    handleSpeakerAudio(packet.data(), packet.length());
  });

  Serial.println("Firmware ready. Waiting for PC commands...");
}

void loop() {
  // --- ToF auto-brake (<2 ms local safety) ---
  checkToFBrake();

  // --- Timeout safety: stop motors if PC silent ---
  if (millis() - lastCmdTime > CMD_TIMEOUT_MS) {
    stopMotors();
  }

  // --- Stream camera frame (capture JPEG, send via UDP) ---
  streamCameraFrame();

  // --- Stream mic audio ---
  streamMicAudio();

  // --- Apply motor speeds (unless ToF brake overrides) ---
  if (!tofBrakeActive) {
    applyMotorSpeeds(targetWheelSpeeds);
  } else {
    stopMotors();
  }

  delay(10); // ~100 Hz control loop
}

// --- Motor control ---

void setMotorSpeed(int wheel, int8_t pwm) {
  // pwm: -255 (reverse) to 255 (forward)
  if (pwm >= 0) {
    ledcWrite(wheel * 2, pwm);
    ledcWrite(wheel * 2 + 1, 0);
  } else {
    ledcWrite(wheel * 2, 0);
    ledcWrite(wheel * 2 + 1, -pwm);
  }
}

void applyMotorSpeeds(float speeds[3]) {
  // Convert m/s to PWM (-255..255). Calibrate MAX_PWM_MPS to your motors.
  const float MAX_PWM_MPS = 0.8; // tune: m/s at full PWM
  for (int i = 0; i < 3; i++) {
    int8_t pwm = (int8_t)constrain(speeds[i] / MAX_PWM_MPS * 255.0, -255, 255);
    setMotorSpeed(i, pwm);
  }
}

void stopMotors() {
  for (int i = 0; i < 3; i++) setMotorSpeed(i, 0);
}

// --- ToF safety ---

void checkToFBrake() {
  float dist = readToFFront();
  if (dist >= 0 && dist < TOF_BRAKE_DISTANCE_M) {
    tofBrakeActive = true;
  } else {
    tofBrakeActive = false;
  }
}

float readToFFront() {
  if (!tofFront) return -1;
  tofFront.readRangeSingleMillimeters();
  if (tofFront.timeoutOccurred()) return -1;
  return tofFront.rangeMillimeters() / 1000.0;
}

// --- UDP handlers ---

void handleMotorCommand(uint8_t *data, size_t len) {
  // Expected format: "S w0 w1 w2\n" (wheel speeds in m/s)
  lastCmdTime = millis();
  char buf[128];
  size_t copyLen = min(len, sizeof(buf) - 1);
  memcpy(buf, data, copyLen);
  buf[copyLen] = 0;

  float w0, w1, w2;
  if (sscanf(buf, "S %f %f %f", &w0, &w1, &w2) == 3) {
    targetWheelSpeeds[0] = w0;
    targetWheelSpeeds[1] = w1;
    targetWheelSpeeds[2] = w2;
    Serial.printf("CMD: w0=%.3f w1=%.3f w2=%.3f\n", w0, w1, w2);
  }
}

void handleSpeakerAudio(uint8_t *data, size_t len) {
  // Play received PCM via I2S to MAX98357A speaker
  // stub: write to I2S
  // i2s_write(I2S_NUM_0, data, len, portMAX_DELAY);
}

// --- Camera / mic streaming (stubs) ---

void streamCameraFrame() {
  // Capture JPEG from OV2640, send via udpVid
  // Implement with ESP32 camera driver
  static unsigned long lastFrame = 0;
  if (millis() - lastFrame > 33) { // ~30 FPS
    lastFrame = millis();
    // uint8_t *jpg = captureJpeg();
    // udpVid.write(jpg, jpgLen);
  }
}

void streamMicAudio() {
  // Read I2S microphone samples, send via udpAudIn
  // stub
}
