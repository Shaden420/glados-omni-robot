// GLaDOS Omni Robot — ESP32-S3 Firmware (car side)
// Board: Freenove ESP32-S3-WROOM CAM (or any ESP32-S3 with camera + mic)
// Responsibilities:
//   - Stream camera JPEG frames to PC over UDP (chunked, reassembled by PC)
//   - Stream I2S microphone PCM to PC over UDP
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
#include <esp_camera.h>
#include <driver/i2s.h>
#include <math.h>

// --- Configuration (edit config.h) ---
#include "config.h"

// --- WiFi + UDP ---
AsyncUDP udpCmd;    // receives motor commands from PC
AsyncUDP udpVid;    // sends camera frames to PC
AsyncUDP udpAudIn;  // sends mic audio to PC
AsyncUDP udpAudOut; // receives speaker audio from PC

IPAddress pcIP(192, 168, 1, 100); // set in config.h
const uint16_t PORT_CMD = 4210;    // PC -> ESP32 motor commands
const uint16_t PORT_VID = 4211;    // ESP32 -> PC camera frames
const uint16_t PORT_AUD_IN = 4212; // ESP32 -> PC mic audio
const uint16_t PORT_AUD_OUT = 4213;// PC -> ESP32 speaker audio

// --- Wire protocol -----------------------------------------------------------
// Video:  [0xA5][frame_id u16 BE][chunk_idx u8][chunk_count u8][payload...]
// Audio:  [0xA6][seq u16 BE][len u16 BE][PCM16 LE samples...]  (mic -> PC)
// Speaker:[0xA7][seq u16 BE][len u16 BE][PCM16 LE samples...]  (PC -> ESP32)
static const uint8_t MAGIC_VIDEO = 0xA5;
static const uint8_t MAGIC_AUDIO_IN = 0xA6;
static const uint8_t MAGIC_AUDIO_OUT = 0xA7;
static const size_t VIDEO_HEADER = 5;
static const size_t VIDEO_CHUNK_MAX = 1400; // safe under path MTU
static const size_t AUDIO_HEADER = 5;
static const size_t AUDIO_SAMPLES_PER_PACKET = 256;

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
#include <Wire.h>
#include <VL53L0X.h> // install via Library Manager: Pololu VL53L0X
VL53L0X tofFront;
// TOF_BRAKE_DISTANCE_M / TOF_ENABLED come from config.h
bool tofBrakeActive = false;
bool tofReady = false;  // false = sensor missing/faulted -> fail safe (brake)

// --- I2S (microphone + speaker) ---
// MAX98357A I2S amp: BCLK GPIO 45, LRC GPIO 46, DIN GPIO 47 (adjust)
// I2S mic: pins in config.h (MIC_I2S_SCK / MIC_I2S_WS / MIC_I2S_SD)
static const i2s_port_t MIC_PORT = I2S_NUM_0;
static const i2s_port_t SPK_PORT = I2S_NUM_1;
bool micReady = false;
bool speakerReady = false;
uint16_t videoFrameId = 0;
uint16_t audioSeq = 0;

// --- State ---
float targetWheelSpeeds[3] = {0, 0, 0}; // m/s, from PC
unsigned long lastCmdTime = 0;
const unsigned long CMD_TIMEOUT_MS = 500; // stop if no command for 500 ms

void setup() {
  Serial.begin(115200);
  delay(100);
  Serial.println("\nGLaDOS omni robot starting...");

  // --- Motor driver setup ---
  for (int i = 0; i < 3; i++) {
    ledcAttach(MOTOR_PINS[i][0], PWM_FREQ, PWM_RES);
    ledcAttach(MOTOR_PINS[i][1], PWM_FREQ, PWM_RES);
    setMotorSpeed(i, 0);
  }

  // --- ToF sensor setup ---
  Wire.begin(16, 17); // SDA, SCL — adjust
  if (!tofFront.init()) {
    // Fail safe: with no distance sensor the car must not drive.
    Serial.println("ToF front sensor not found — auto-brake locked on!");
    tofReady = false;
  } else {
    tofFront.setTimeout(50);
    tofReady = true;
    Serial.println("ToF front sensor ready");
  }

  // --- Camera + I2S ---
  initCamera();
  initMicrophone();
  initSpeaker();

  // --- WiFi ---
  pcIP.fromString(PC_IP);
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
    // Only the configured PC may drive the car; ignore every other LAN host.
    if (packet.remoteIP() != pcIP) {
      Serial.printf("Rejected motor packet from %s\n",
                    packet.remoteIP().toString().c_str());
      return;
    }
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

  // --- Stream sensors ---
  streamCameraFrame();
  streamMicAudio();

  // --- Apply motor speeds (unless ToF brake overrides) ---
  if (!tofBrakeActive) {
    applyMotorSpeeds(targetWheelSpeeds);
  } else {
    stopMotors();
  }

  delay(10); // ~100 Hz control loop
}

// --- Camera -----------------------------------------------------------------

void initCamera() {
  camera_config_t cfg = {};
  cfg.ledc_channel = LEDC_CHANNEL_0;
  cfg.ledc_timer = LEDC_TIMER_0;
  cfg.pin_d0 = CAM_PIN_Y2;
  cfg.pin_d1 = CAM_PIN_Y3;
  cfg.pin_d2 = CAM_PIN_Y4;
  cfg.pin_d3 = CAM_PIN_Y5;
  cfg.pin_d4 = CAM_PIN_Y6;
  cfg.pin_d5 = CAM_PIN_Y7;
  cfg.pin_d6 = CAM_PIN_Y8;
  cfg.pin_d7 = CAM_PIN_Y9;
  cfg.pin_xclk = CAM_PIN_XCLK;
  cfg.pin_pclk = CAM_PIN_PCLK;
  cfg.pin_vsync = CAM_PIN_VSYNC;
  cfg.pin_href = CAM_PIN_HREF;
  cfg.pin_sccb_sda = CAM_PIN_SIOD;
  cfg.pin_sccb_scl = CAM_PIN_SIOC;
  cfg.pin_pwdn = CAM_PIN_PWDN;
  cfg.pin_reset = CAM_PIN_RESET;
  cfg.xclk_freq_hz = 20000000;
  cfg.pixel_format = PIXFORMAT_JPEG;
  cfg.frame_size = CAM_FRAME_SIZE; // FRAMESIZE_VGA
  cfg.jpeg_quality = 12;
  cfg.fb_count = 2;
  cfg.fb_location = CAMERA_FB_IN_PSRAM;
  cfg.grab_mode = CAMERA_GRAB_LATEST;

  esp_err_t err = esp_camera_init(&cfg);
  if (err != ESP_OK) {
    Serial.printf("Camera init failed: 0x%x\n", err);
  } else {
    Serial.println("Camera ready");
  }
}

void sendVideoChunk(const uint8_t *payload, size_t len, uint8_t idx, uint8_t count) {
  uint8_t buf[VIDEO_HEADER + VIDEO_CHUNK_MAX];
  buf[0] = MAGIC_VIDEO;
  buf[1] = (videoFrameId >> 8) & 0xFF;
  buf[2] = videoFrameId & 0xFF;
  buf[3] = idx;
  buf[4] = count;
  memcpy(buf + VIDEO_HEADER, payload, len);
  udpVid.write(buf, VIDEO_HEADER + len);
}

void streamCameraFrame() {
  static unsigned long lastFrame = 0;
  if (millis() - lastFrame < 33) return; // ~30 FPS cap
  lastFrame = millis();

  camera_fb_t *fb = esp_camera_fb_get();
  if (!fb) return;

  const size_t chunkCount =
      (fb->len + VIDEO_CHUNK_MAX - 1) / VIDEO_CHUNK_MAX;
  if (chunkCount > 255) { // a >350 KB frame would overflow the u8 counter
    esp_camera_fb_return(fb);
    return;
  }
  for (uint8_t i = 0; i < (uint8_t)chunkCount; i++) {
    const size_t off = (size_t)i * VIDEO_CHUNK_MAX;
    const size_t remain = fb->len - off;
    const size_t len = remain < VIDEO_CHUNK_MAX ? remain : VIDEO_CHUNK_MAX;
    sendVideoChunk(fb->buf + off, len, i, (uint8_t)chunkCount);
  }
  videoFrameId++;
  esp_camera_fb_return(fb);
}

// --- Microphone (I2S, 16 kHz mono PCM16 -> PC) ------------------------------

void initMicrophone() {
  i2s_config_t cfg = {};
  cfg.mode = (i2s_mode_t)(I2S_MODE_MASTER | I2S_MODE_RX);
  cfg.sample_rate = MIC_SAMPLE_RATE; // 16000
  cfg.bits_per_sample = I2S_BITS_PER_SAMPLE_16BIT;
  cfg.channel_format = I2S_CHANNEL_FMT_ONLY_LEFT;
  cfg.communication_format = I2S_COMM_FORMAT_STAND_I2S;
  cfg.intr_alloc_flags = ESP_INTR_FLAG_LEVEL1;
  cfg.dma_buf_count = 4;
  cfg.dma_buf_len = 256;
  cfg.use_apll = false;

  if (i2s_driver_install(MIC_PORT, &cfg, 0, NULL) != ESP_OK) {
    Serial.println("Mic I2S install failed");
    return;
  }
  i2s_pin_config_t pins = {};
  pins.bck_io_num = MIC_I2S_SCK;
  pins.ws_io_num = MIC_I2S_WS;
  pins.data_out_num = I2S_PIN_NO_CHANGE;
  pins.data_in_num = MIC_I2S_SD;
  if (i2s_set_pin(MIC_PORT, &pins) != ESP_OK) {
    Serial.println("Mic I2S pins failed");
    return;
  }
  micReady = true;
  Serial.println("Microphone ready");
}

void streamMicAudio() {
  if (!micReady) return;
  static int16_t samples[AUDIO_SAMPLES_PER_PACKET];
  size_t bytesRead = 0;
  if (i2s_read(MIC_PORT, samples, sizeof(samples), &bytesRead, 0) != ESP_OK) {
    return;
  }
  if (bytesRead == 0) return;

  uint8_t buf[AUDIO_HEADER + sizeof(samples)];
  buf[0] = MAGIC_AUDIO_IN;
  buf[1] = (audioSeq >> 8) & 0xFF;
  buf[2] = audioSeq & 0xFF;
  buf[3] = (bytesRead >> 8) & 0xFF;
  buf[4] = bytesRead & 0xFF;
  memcpy(buf + AUDIO_HEADER, samples, bytesRead);
  udpAudIn.write(buf, AUDIO_HEADER + bytesRead);
  audioSeq++;
}

// --- Speaker (I2S, 16 kHz mono PCM16 from PC) -------------------------------

void initSpeaker() {
  i2s_config_t cfg = {};
  cfg.mode = (i2s_mode_t)(I2S_MODE_MASTER | I2S_MODE_TX);
  cfg.sample_rate = AUDIO_SAMPLE_RATE; // 16000
  cfg.bits_per_sample = I2S_BITS_PER_SAMPLE_16BIT;
  cfg.channel_format = I2S_CHANNEL_FMT_ONLY_LEFT;
  cfg.communication_format = I2S_COMM_FORMAT_STAND_I2S;
  cfg.intr_alloc_flags = ESP_INTR_FLAG_LEVEL1;
  cfg.dma_buf_count = 4;
  cfg.dma_buf_len = 256;

  if (i2s_driver_install(SPK_PORT, &cfg, 0, NULL) != ESP_OK) {
    Serial.println("Speaker I2S install failed");
    return;
  }
  i2s_pin_config_t pins = {};
  pins.bck_io_num = SPK_I2S_BCLK;
  pins.ws_io_num = SPK_I2S_LRC;
  pins.data_out_num = SPK_I2S_DIN;
  pins.data_in_num = I2S_PIN_NO_CHANGE;
  if (i2s_set_pin(SPK_PORT, &pins) != ESP_OK) {
    Serial.println("Speaker I2S pins failed");
    return;
  }
  speakerReady = true;
  Serial.println("Speaker ready");
}

void handleSpeakerAudio(uint8_t *data, size_t len) {
  if (!speakerReady) return;
  if (len < AUDIO_HEADER || data[0] != MAGIC_AUDIO_OUT) {
    // Legacy/raw PCM: play the whole datagram.
    if (len == 0) return;
    size_t written = 0;
    i2s_write(SPK_PORT, data, len, &written, pdMS_TO_TICKS(5));
    return;
  }
  const size_t payloadLen = (data[3] << 8) | data[4];
  if (AUDIO_HEADER + payloadLen > len) return;
  size_t written = 0;
  // Short timeout: this runs in the AsyncUDP/lwIP task, so blocking here
  // stalls all network processing.
  i2s_write(SPK_PORT, data + AUDIO_HEADER, payloadLen, &written,
            pdMS_TO_TICKS(5));
}

// --- Motor control ---

void setMotorSpeed(int wheel, int pwm) {
  // pwm: -255 (reverse) to 255 (forward)
  const int fwdPin = MOTOR_PINS[wheel][0];
  const int revPin = MOTOR_PINS[wheel][1];
  if (pwm >= 0) {
    ledcWrite(fwdPin, pwm);
    ledcWrite(revPin, 0);
  } else {
    ledcWrite(fwdPin, 0);
    ledcWrite(revPin, -pwm);
  }
}

void applyMotorSpeeds(float speeds[3]) {
  // Convert m/s to PWM (-255..255). MAX_PWM_MPS comes from config.h — tune it.
  for (int i = 0; i < 3; i++) {
    int pwm = (int)constrain(speeds[i] / MAX_PWM_MPS * 255.0, -255, 255);
    setMotorSpeed(i, pwm);
  }
}

void stopMotors() {
  for (int i = 0; i < 3; i++) setMotorSpeed(i, 0);
}

// --- ToF safety ---

void checkToFBrake() {
  if (!TOF_ENABLED) {
    tofBrakeActive = false;
    return;
  }
  // readToFFront() returns -1 for both "absent" and "I2C fault". Treat any
  // non-positive reading as a fault and brake: fail safe, never fail open.
  if (!tofReady) {
    tofBrakeActive = true;
    return;
  }
  float dist = readToFFront();
  tofBrakeActive = (dist <= 0.0f) || (dist < TOF_BRAKE_DISTANCE_M);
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
  char buf[128];
  size_t copyLen = min(len, sizeof(buf) - 1);
  memcpy(buf, data, copyLen);
  buf[copyLen] = 0;

  float w0, w1, w2;
  if (sscanf(buf, "S %f %f %f", &w0, &w1, &w2) != 3) {
    return;  // junk packet must NOT refresh the watchdog
  }
  // Reject NaN/Inf: constrain(NaN) yields NaN and (int)NaN is undefined.
  if (!isfinite(w0) || !isfinite(w1) || !isfinite(w2)) {
    return;
  }
  targetWheelSpeeds[0] = w0;
  targetWheelSpeeds[1] = w1;
  targetWheelSpeeds[2] = w2;
  lastCmdTime = millis();  // only a valid command keeps the motors alive
  Serial.printf("CMD: w0=%.3f w1=%.3f w2=%.3f\n", w0, w1, w2);
}
