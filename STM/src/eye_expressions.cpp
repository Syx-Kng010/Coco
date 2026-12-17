#include "eye_expressions.h"
#include "oled_driver.h"

float lerpVal(float a, float b, float t) {
  return a + (b - a) * t;
}

EyeParams getExpressionParams(EyeExpression expr, bool mirror) {
  // Giữ đúng tỷ lệ hình dáng mắt theo chiều cao màn hình (1.0 cho 128x32, 2.0 cho 128x64)
  const float s = SCREEN_HEIGHT / 32.0f;

  EyeParams p = {};
  switch (expr) {
    case EXPR_NORMAL:
      p = {15 * s, 22 * s, 6 * s, 15 * s, 22 * s, 6 * s, 10 * s, 0.0f, 0.0f, 0.0f};
      break;
    case EXPR_TIRED:
      p = {16 * s, 22 * s, 6 * s, 16 * s, 22 * s, 6 * s, 10 * s, 0.0f, 1.0f, 0.0f};
      break;
    case EXPR_ANGRY:
      p = {16 * s, 22 * s, 6 * s, 16 * s, 22 * s, 6 * s, 10 * s, 1.0f, 0.0f, 0.0f};
      break;
    case EXPR_HAPPY:
      p = {16 * s, 19 * s, 6 * s, 16 * s, 19 * s, 6 * s, 10 * s, 0.0f, 0.0f, 1.0f};
      break;
    case EXPR_WIDE:
      p = {20 * s, 21 * s, 4 * s, 20 * s, 21 * s, 4 * s, 8 * s, 0.0f, 0.0f, 0.0f};
      break;
    case EXPR_SQUINT:
      p = {20 * s, 10 * s, 4 * s, 20 * s, 10 * s, 4 * s, 10 * s, 0.0f, 0.0f, 0.0f};
      break;
    case EXPR_CURIOUS:
    default:
      if (!mirror) {
        p = {19 * s, 19 * s, 5 * s, 15 * s, 15 * s, 7 * s, 9 * s, 0.0f, 0.0f, 0.0f};
      } else {
        p = {15 * s, 15 * s, 7 * s, 19 * s, 19 * s, 5 * s, 9 * s, 0.0f, 0.0f, 0.0f};
      }
      break;
  }
  return p;
}
