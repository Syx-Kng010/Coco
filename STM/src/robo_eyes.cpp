#include "robo_eyes.h"
#include "eye_expressions.h"
#include "eye_renderer.h"
#include "oled_driver.h"

namespace {

enum BlinkState : uint8_t {
  BLINK_IDLE = 0,
  BLINK_CLOSING,
  BLINK_OPENING
};

const unsigned long FRAME_INTERVAL_MS = 35; // ~28 FPS ổn định trên I2C 100kHz

EyeParams currEye;
EyeParams targetEye;

EyeExpression currentExpr = EXPR_NORMAL;
bool mirrorCurious = false;

float currCenterX = SCREEN_WIDTH / 2.0f;
float currCenterY = SCREEN_HEIGHT / 2.0f;
float targetCenterX = SCREEN_WIDTH / 2.0f;
float targetCenterY = SCREEN_HEIGHT / 2.0f;

BlinkState blinkState = BLINK_IDLE;
float blinkScale = 1.0f;

unsigned long lastFrameMs = 0;
unsigned long nextExprMs = 0;
unsigned long nextMoveMs = 0;
unsigned long nextBlinkMs = 0;

void pickRandomMoveTarget() {
  const float marginX = 3.0f;
  const float marginY = 2.0f;

  float totalW = targetEye.wL + targetEye.space + targetEye.wR;
  float maxH = (targetEye.hL > targetEye.hR) ? targetEye.hL : targetEye.hR;

  float minX = marginX + totalW * 0.5f;
  float maxX = SCREEN_WIDTH - marginX - totalW * 0.5f;
  float minY = marginY + maxH * 0.5f;
  float maxY = SCREEN_HEIGHT - marginY - maxH * 0.5f;

  if (maxX < minX) {
    minX = maxX = SCREEN_WIDTH * 0.5f;
  }
  if (maxY < minY) {
    minY = maxY = SCREEN_HEIGHT * 0.5f;
  }

  targetCenterX = minX + (random(0, 1001) / 1000.0f) * (maxX - minX);
  targetCenterY = minY + (random(0, 1001) / 1000.0f) * (maxY - minY);
}

void pickRandomExpression() {
  EyeExpression next = currentExpr;
  while (next == currentExpr) {
    next = (EyeExpression)random(0, EXPR_COUNT);
  }
  currentExpr = next;
  if (currentExpr == EXPR_CURIOUS) {
    mirrorCurious = (random(0, 2) == 1);
  }
  targetEye = getExpressionParams(currentExpr, mirrorCurious);

  // Đảo LED PC13 mỗi lần đổi biểu cảm để dễ quan sát trạng thái hoạt động
  digitalWrite(LED_BUILTIN, !digitalRead(LED_BUILTIN));

  // Cập nhật lại giới hạn di chuyển theo kích thước mắt mới
  pickRandomMoveTarget();
}

void updateAnimation(unsigned long now) {
  // Đổi biểu cảm ngẫu nhiên
  if ((long)(now - nextExprMs) >= 0) {
    pickRandomExpression();
    nextExprMs = now + random(1800, 3600);
  }

  // Di chuyển vị trí cặp mắt ngẫu nhiên trong khung OLED
  if ((long)(now - nextMoveMs) >= 0) {
    pickRandomMoveTarget();
    nextMoveMs = now + random(700, 1700);
  }

  // Chớp mắt tự nhiên ngẫu nhiên
  if (blinkState == BLINK_IDLE && (long)(now - nextBlinkMs) >= 0) {
    blinkState = BLINK_CLOSING;
  }

  if (blinkState == BLINK_CLOSING) {
    blinkScale -= 0.34f;
    if (blinkScale <= 0.10f) {
      blinkScale = 0.10f;
      blinkState = BLINK_OPENING;
    }
  } else if (blinkState == BLINK_OPENING) {
    blinkScale += 0.30f;
    if (blinkScale >= 1.0f) {
      blinkScale = 1.0f;
      blinkState = BLINK_IDLE;
      nextBlinkMs = now + random(2000, 4200);
    }
  }

  // Nội suy mượt kích thước, góc bo, mi mắt và vị trí
  const float shapeSpeed = 0.28f;
  const float moveSpeed = 0.22f;

  currEye.wL = lerpVal(currEye.wL, targetEye.wL, shapeSpeed);
  currEye.hL = lerpVal(currEye.hL, targetEye.hL, shapeSpeed);
  currEye.rL = lerpVal(currEye.rL, targetEye.rL, shapeSpeed);
  currEye.wR = lerpVal(currEye.wR, targetEye.wR, shapeSpeed);
  currEye.hR = lerpVal(currEye.hR, targetEye.hR, shapeSpeed);
  currEye.rR = lerpVal(currEye.rR, targetEye.rR, shapeSpeed);
  currEye.space = lerpVal(currEye.space, targetEye.space, shapeSpeed);
  currEye.angry = lerpVal(currEye.angry, targetEye.angry, shapeSpeed);
  currEye.tired = lerpVal(currEye.tired, targetEye.tired, shapeSpeed);
  currEye.happy = lerpVal(currEye.happy, targetEye.happy, shapeSpeed);

  currCenterX = lerpVal(currCenterX, targetCenterX, moveSpeed);
  currCenterY = lerpVal(currCenterY, targetCenterY, moveSpeed);
}

} // namespace

void roboEyesInit() {
  randomSeed(analogRead(PA0) ^ micros());

  currEye = getExpressionParams(EXPR_NORMAL, false);
  targetEye = currEye;
  pickRandomMoveTarget();

  unsigned long now = millis();
  nextExprMs = now + 1500;
  nextMoveMs = now + 700;
  nextBlinkMs = now + 2000;

  renderEyes(currEye, currCenterX, currCenterY, blinkScale);
}

void roboEyesUpdate(unsigned long now) {
  if (now - lastFrameMs >= FRAME_INTERVAL_MS) {
    lastFrameMs = now;
    updateAnimation(now);
    renderEyes(currEye, currCenterX, currCenterY, blinkScale);
  }
}
