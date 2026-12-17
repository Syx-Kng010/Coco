#pragma once

#include <Arduino.h>
#include "eye_expressions.h"

void drawSingleEye(int16_t cx, int16_t cy, int16_t w, int16_t h, int16_t r,
                   bool isLeft, float angry, float tired, float happy);

void renderEyes(const EyeParams &eye, float centerX, float centerY, float blinkScale);
