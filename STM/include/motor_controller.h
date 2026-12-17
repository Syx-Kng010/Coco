#pragma once

#include <Arduino.h>

// Cấu hình chân L298N -> STM32F103C8T6
// Motor trái (Kênh A)
#define MOTOR_ENA_PIN PA0 // PWM motor trái (TIM2_CH1)
#define MOTOR_IN1_PIN PA1 // Chiều quay
#define MOTOR_IN2_PIN PA2 // Chiều quay

// Motor phải (Kênh B)
#define MOTOR_ENB_PIN PA6 // PWM motor phải (TIM3_CH1)
#define MOTOR_IN3_PIN PB0 // Chiều quay
#define MOTOR_IN4_PIN PB1 // Chiều quay

void motorInit();
void motorUpdate(unsigned long now);
void motorStop();
