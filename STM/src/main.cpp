#include <Arduino.h>
#include "oled_driver.h"
#include "robo_eyes.h"
#include "motor_controller.h"

void setup() {
  Serial1.begin(115200);
  Serial1.println("\n[BOOT] STM32 Robot Starting...");

  pinMode(LED_BUILTIN, OUTPUT);
  digitalWrite(LED_BUILTIN, HIGH); // Tắt LED PC13 (active LOW trên Blue Pill)

  if (!oledInit()) {
    Serial1.println("[OLED] Init FAILED! Check PB6(SCL), PB7(SDA)");
    // Nháy LED báo lỗi nếu không tìm thấy OLED
    while (true) {
      digitalWrite(LED_BUILTIN, LOW);
      delay(200);
      digitalWrite(LED_BUILTIN, HIGH);
      delay(200);
    }
  }
  Serial1.println("[OLED] Init OK");

  roboEyesInit();
  motorInit();
}

void loop() {
  unsigned long now = millis();
  roboEyesUpdate(now);
  motorUpdate(now);
}
