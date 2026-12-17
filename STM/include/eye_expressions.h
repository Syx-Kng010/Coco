#pragma once

#include <Arduino.h>

// 7 biểu cảm tương ứng trong hình mẫu (không có tròng mắt)
enum EyeExpression : uint8_t {
  EXPR_NORMAL = 0, // Trụ đứng bo tròn (giữa - trái)
  EXPR_TIRED,      // Buồn / mệt: vát chéo góc trên ngoài (trên - trái)
  EXPR_ANGRY,      // Giận: vát chéo góc trên trong (trên - giữa)
  EXPR_HAPPY,      // Vui: vòm cong hướng lên (trên - phải)
  EXPR_WIDE,       // Vuông bo góc lớn (dưới - trái)
  EXPR_SQUINT,     // Nheo ngang (dưới - giữa)
  EXPR_CURIOUS,    // Bất đối xứng: 1 vuông bo, 1 tròn nhỏ hơn (dưới - phải)
  EXPR_COUNT
};

struct EyeParams {
  float wL, hL, rL;
  float wR, hR, rR;
  float space;
  float angry;
  float tired;
  float happy;
};

float lerpVal(float a, float b, float t);
EyeParams getExpressionParams(EyeExpression expr, bool mirror);
