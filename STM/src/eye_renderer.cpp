#include "eye_renderer.h"
#include "oled_driver.h"

void drawSingleEye(int16_t cx, int16_t cy, int16_t w, int16_t h, int16_t r,
                   bool isLeft, float angry, float tired, float happy) {
  if (w < 2) w = 2;
  if (h < 2) h = 2;
  int16_t maxR = (w < h ? w : h) / 2;
  if (r > maxR) r = maxR;
  if (r < 0) r = 0;

  int16_t x = cx - w / 2;
  int16_t y = cy - h / 2;

  // Vẽ nền mắt trắng (không tròng)
  display.fillRoundRect(x, y, w, h, r, SSD1306_WHITE);

  // Với biểu cảm HAPPY: vuốt nhọn 2 chân vòm dưới trước khi khoét cung tròn đen
  if (happy > 0.05f && h > 8) {
    float happyFactor = (happy > 1.0f) ? 1.0f : happy;
    int16_t ext = (int16_t)roundf(r * happyFactor);
    if (ext > 0) {
      display.fillRect(x, y + h - ext, ext, ext, SSD1306_WHITE);
      display.fillRect(x + w - ext, y + h - ext, ext, ext, SSD1306_WHITE);
    }

    int16_t cutR = (int16_t)roundf(w * 0.56f);
    int16_t startY = y + h + cutR + 1;
    int16_t endY = y + h + (int16_t)roundf(cutR * 0.25f);
    int16_t cyCut = (int16_t)roundf(lerpVal((float)startY, (float)endY, happyFactor));
    display.fillCircle(cx, cyCut, cutR, SSD1306_BLACK);
  }

  // Biểu cảm ANGRY: cắt chéo góc trên phía trong
  if (angry > 0.05f && h > 6) {
    int16_t cutW = (int16_t)roundf(w * 0.85f * angry);
    int16_t cutH = (int16_t)roundf(h * 0.48f * angry);
    if (isLeft) {
      display.fillTriangle(x + w, y - 1, x + w - 1 - cutW, y - 1, x + w, y + cutH, SSD1306_BLACK);
    } else {
      display.fillTriangle(x - 1, y - 1, x + cutW, y - 1, x - 1, y + cutH, SSD1306_BLACK);
    }
  }

  // Biểu cảm TIRED: cắt chéo góc trên phía ngoài
  if (tired > 0.05f && h > 6) {
    int16_t cutW = (int16_t)roundf(w * 0.85f * tired);
    int16_t cutH = (int16_t)roundf(h * 0.45f * tired);
    if (isLeft) {
      display.fillTriangle(x - 1, y - 1, x + cutW, y - 1, x - 1, y + cutH, SSD1306_BLACK);
    } else {
      display.fillTriangle(x + w, y - 1, x + w - 1 - cutW, y - 1, x + w, y + cutH, SSD1306_BLACK);
    }
  }
}

void renderEyes(const EyeParams &eye, float centerX, float centerY, float blinkScale) {
  display.clearDisplay();

  float totalW = eye.wL + eye.space + eye.wR;
  float leftEdge = centerX - totalW * 0.5f;

  int16_t cxL = (int16_t)roundf(leftEdge + eye.wL * 0.5f);
  int16_t cxR = (int16_t)roundf(leftEdge + eye.wL + eye.space + eye.wR * 0.5f);
  int16_t cy = (int16_t)roundf(centerY);

  int16_t drawHL = (int16_t)roundf(eye.hL * blinkScale);
  int16_t drawHR = (int16_t)roundf(eye.hR * blinkScale);

  drawSingleEye(cxL, cy, (int16_t)roundf(eye.wL), drawHL, (int16_t)roundf(eye.rL),
                true, eye.angry, eye.tired, eye.happy);

  drawSingleEye(cxR, cy, (int16_t)roundf(eye.wR), drawHR, (int16_t)roundf(eye.rR),
                false, eye.angry, eye.tired, eye.happy);

  oledFlush();
}
