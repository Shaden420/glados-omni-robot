// ESP32 motor controller for 3-wheel omni base
// Reads velocity commands over UART from the Pi, drives 3 DC motors with encoders.
//
// Expected UART command format: "S w0 w1 w2\n"  (wheel speeds in m/s)
// Responds: "OK\n"
//
// TODO: implement encoder reading, PID, motor PWM. This stub parses commands
// and echoes them back so the Pi side can be developed first.

#include <HardwareSerial.h>

HardwareSerial& piSerial = Serial1;  // UART1 to Pi

float targetSpeeds[3] = {0, 0, 0};

void setup() {
  // Motor driver pins (set these to your actual wiring)
  // e.g. ledcSetup, ledcAttachPin, pinMode for direction pins

  piSerial.begin(115200);
  Serial.begin(115200);  // debug
}

void loop() {
  if (piSerial.available()) {
    String line = piSerial.readStringUntil('\n');
    line.trim();

    if (line.startsWith("S ")) {
      // Parse "S w0 w1 w2"
      int idx = 0;
      char* buf = (char*)line.c_str();
      char* tok = strtok(buf, " ");
      while (tok != NULL && idx < 4) {
        if (idx > 0) {
          targetSpeeds[idx - 1] = atof(tok);
        }
        tok = strtok(NULL, " ");
        idx++;
      }
      piSerial.println("OK");
    }
  }

  // TODO: run PID loop here using encoder feedback, set motor PWM
  // For now just do nothing with targetSpeeds

  delay(10);
}
