#pragma once

#include <Arduino.h>
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>

#define SCREEN_WIDTH 128 // OLED display width, in pixels (128 cho OLED 0.91" 128x32 hoặc 0.96" 128x64)
#define SCREEN_HEIGHT 32 // OLED display height, in pixels (đổi thành 64 nếu dùng OLED 0.96" 128x64)

// STM32 Blue Pill I2C1: PB7 (SDA), PB6 (SCL)
#define I2C_SDA_PIN    PB7
#define I2C_SCL_PIN    PB6
#define OLED_RESET     -1   // Reset pin # (or -1 if sharing Arduino reset pin)
#define SCREEN_ADDRESS 0x3C ///< See datasheet for Address; 0x3D for 128x64, 0x3C for 128x32

extern Adafruit_SSD1306 display;

bool oledInit();
void oledFlush();
