#include "oled_driver.h"

// Dùng tốc độ I2C cố định 100kHz để tránh Adafruit_SSD1306 gọi setClock() liên tục gây treo I2C1 trên STM32F103
Adafruit_SSD1306 display(SCREEN_WIDTH, SCREEN_HEIGHT, &Wire, OLED_RESET, 100000UL, 100000UL);

bool oledInit() {
  Wire.setSDA(I2C_SDA_PIN);
  Wire.setSCL(I2C_SCL_PIN);
  Wire.begin();

  // periphBegin = false vì đã gọi Wire.begin() với chân PB7/PB6 ở trên
  return display.begin(SSD1306_SWITCHCAPVCC, SCREEN_ADDRESS, true, false);
}

// Gửi framebuffer trực tiếp qua Wire mà không gọi setClock() mỗi frame
// (tránh lỗi disable/re-init I2C1 liên tục trên STM32F103)
void oledFlush() {
  uint8_t pages = (SCREEN_HEIGHT + 7) / 8;

  Wire.beginTransmission(SCREEN_ADDRESS);
  Wire.write((uint8_t)0x00); // Command mode
  Wire.write((uint8_t)SSD1306_COLUMNADDR);
  Wire.write((uint8_t)0);
  Wire.write((uint8_t)(SCREEN_WIDTH - 1));
  Wire.write((uint8_t)SSD1306_PAGEADDR);
  Wire.write((uint8_t)0);
  Wire.write((uint8_t)(pages - 1));
  if (Wire.endTransmission() != 0) {
    // Khởi động lại I2C nếu bus gặp lỗi
    Wire.begin();
    return;
  }

  uint16_t count = (uint16_t)SCREEN_WIDTH * pages;
  const uint8_t *ptr = display.getBuffer();

  Wire.beginTransmission(SCREEN_ADDRESS);
  Wire.write((uint8_t)0x40); // Data mode
  uint8_t bytesOut = 1;

  while (count--) {
    if (bytesOut >= 32) {
      Wire.endTransmission();
      Wire.beginTransmission(SCREEN_ADDRESS);
      Wire.write((uint8_t)0x40);
      bytesOut = 1;
    }
    Wire.write(*ptr++);
    bytesOut++;
  }
  Wire.endTransmission();
}
