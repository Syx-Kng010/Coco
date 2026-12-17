#include "motor_controller.h"
#include <L298NX2.h>

namespace {

enum RobotAction : uint8_t {
  ACT_THINK = 0,       // Đứng yên suy nghĩ
  ACT_WIGGLE_IN_PLACE, // Di chuyển / lắc nhẹ tại chỗ
  ACT_FORWARD_SHORT,   // Tiến lên ngắn
  ACT_BACKWARD_SHORT,  // Lùi xuống ngắn
  ACT_TURN_LEFT,       // Quay trái
  ACT_TURN_RIGHT,      // Quay phải
  ACT_COUNT
};

// Khởi tạo đối tượng L298NX2 khi gọi motorInit() (sau khi setup hệ thống & OLED xong)
L298NX2 &getMotors() {
  static L298NX2 instance(
      MOTOR_ENA_PIN, MOTOR_IN1_PIN, MOTOR_IN2_PIN,
      MOTOR_ENB_PIN, MOTOR_IN3_PIN, MOTOR_IN4_PIN);
  return instance;
}

RobotAction currentAction = ACT_THINK;
bool inDeadTime = false;
unsigned long actionEndMs = 0;

// Biến phục vụ hành động di chuyển tại chỗ (lắc qua lại nhẹ)
uint8_t wiggleStep = 0;
uint8_t wiggleTotalSteps = 0;
unsigned long nextWiggleStepMs = 0;
unsigned short wiggleSpeed = 150;

const unsigned long DEAD_TIME_MS = 80; // Thời gian nghỉ ngắn bảo vệ cầu H khi đổi chiều

const char *actionToStr(RobotAction action) {
  switch (action) {
    case ACT_THINK:           return "THINK (STOP)";
    case ACT_WIGGLE_IN_PLACE: return "WIGGLE_IN_PLACE";
    case ACT_FORWARD_SHORT:   return "FORWARD_SHORT";
    case ACT_BACKWARD_SHORT:  return "BACKWARD_SHORT";
    case ACT_TURN_LEFT:       return "TURN_LEFT";
    case ACT_TURN_RIGHT:      return "TURN_RIGHT";
    default:                  return "UNKNOWN";
  }
}

const char *dirToStr(L298N::Direction dir) {
  switch (dir) {
    case L298N::FORWARD:  return "FWD";
    case L298N::BACKWARD: return "BWD";
    case L298N::STOP:
    default:              return "STOP";
  }
}

void logMotorState(const char *tag, unsigned long durationMs) {
  L298NX2 &motors = getMotors();
  Serial.print("[");
  Serial.print(millis());
  Serial.print(" ms] ");
  Serial.print(tag);
  Serial.print(" | L(");
  Serial.print(dirToStr(motors.getDirectionA()));
  Serial.print(", PWM=");
  Serial.print(motors.getSpeedA());
  Serial.print(", IN1=");
  Serial.print(digitalRead(MOTOR_IN1_PIN));
  Serial.print(", IN2=");
  Serial.print(digitalRead(MOTOR_IN2_PIN));
  Serial.print(") | R(");
  Serial.print(dirToStr(motors.getDirectionB()));
  Serial.print(", PWM=");
  Serial.print(motors.getSpeedB());
  Serial.print(", IN3=");
  Serial.print(digitalRead(MOTOR_IN3_PIN));
  Serial.print(", IN4=");
  Serial.print(digitalRead(MOTOR_IN4_PIN));
  Serial.print(")");
  if (durationMs > 0) {
    Serial.print(" | dur=");
    Serial.print(durationMs);
    Serial.print("ms");
  }
  Serial.println();
}

void applyWiggleStep(unsigned long now) {
  L298NX2 &motors = getMotors();
  motors.setSpeed(wiggleSpeed);

  // Luân phiên xoay nhẹ trái - phải tại chỗ
  if (wiggleStep % 2 == 0) {
    motors.backwardA();
    motors.forwardB();
  } else {
    motors.forwardA();
    motors.backwardB();
  }

  unsigned long stepDur = random(110, 170);
  wiggleStep++;
  nextWiggleStepMs = now + stepDur;
  logMotorState("WIGGLE_STEP", stepDur);
}

void startAction(RobotAction action, unsigned long now) {
  L298NX2 &motors = getMotors();
  currentAction = action;

  unsigned short speed = (unsigned short)random(180, 245);
  unsigned long dur = 0;

  switch (action) {
    case ACT_THINK:
      motors.stop();
      dur = random(900, 2200);
      actionEndMs = now + dur;
      logMotorState(actionToStr(action), dur);
      break;

    case ACT_WIGGLE_IN_PLACE:
      wiggleStep = 0;
      wiggleTotalSteps = (uint8_t)random(3, 6);
      wiggleSpeed = (unsigned short)random(175, 225);
      applyWiggleStep(now);
      actionEndMs = now + 1500; // Giới hạn dự phòng, kết thúc theo số bước
      break;

    case ACT_FORWARD_SHORT:
      motors.setSpeed(speed);
      motors.forward();
      dur = random(260, 550);
      actionEndMs = now + dur;
      logMotorState(actionToStr(action), dur);
      break;

    case ACT_BACKWARD_SHORT:
      motors.setSpeed(speed);
      motors.backward();
      dur = random(260, 550);
      actionEndMs = now + dur;
      logMotorState(actionToStr(action), dur);
      break;

    case ACT_TURN_LEFT:
      motors.setSpeed(speed);
      motors.backwardA();
      motors.forwardB();
      dur = random(240, 520);
      actionEndMs = now + dur;
      logMotorState(actionToStr(action), dur);
      break;

    case ACT_TURN_RIGHT:
      motors.setSpeed(speed);
      motors.forwardA();
      motors.backwardB();
      dur = random(240, 520);
      actionEndMs = now + dur;
      logMotorState(actionToStr(action), dur);
      break;

    default:
      motors.stop();
      dur = 1000;
      actionEndMs = now + dur;
      logMotorState(actionToStr(action), dur);
      break;
  }
}

RobotAction pickNextAction() {
  RobotAction next = currentAction;
  while (next == currentAction) {
    next = (RobotAction)random(0, ACT_COUNT);
  }
  return next;
}

} // namespace

void motorInit() {
  L298NX2 &motors = getMotors();
  motors.stop();

  Serial.println("[MOTOR] Init L298N: ENA=PA0, IN1=PA1, IN2=PA2 | ENB=PA6, IN3=PB0, IN4=PB1");

  currentAction = ACT_THINK;
  inDeadTime = false;
  unsigned long initDur = random(800, 1500);
  actionEndMs = millis() + initDur;
  logMotorState("INIT -> THINK", initDur);
}

void motorStop() {
  getMotors().stop();
  logMotorState("MANUAL_STOP", 0);
}

void motorUpdate(unsigned long now) {
  // Đang trong khoảng nghỉ ngắn trước khi thực hiện hành động mới
  if (inDeadTime) {
    if ((long)(now - actionEndMs) >= 0) {
      inDeadTime = false;
      startAction(pickNextAction(), now);
    }
    return;
  }

  // Xử lý các nhịp lắc nhẹ khi đang ở chế độ di chuyển tại chỗ
  if (currentAction == ACT_WIGGLE_IN_PLACE) {
    if (wiggleStep < wiggleTotalSteps) {
      if ((long)(now - nextWiggleStepMs) >= 0) {
        applyWiggleStep(now);
      }
      return;
    }
    // Đã xong bước cuối: chờ nốt nhịp cuối rồi dừng
    if ((long)(now - nextWiggleStepMs) >= 0) {
      getMotors().stop();
      inDeadTime = true;
      actionEndMs = now + DEAD_TIME_MS;
      logMotorState("DEAD_TIME", DEAD_TIME_MS);
    }
    return;
  }

  // Kiểm tra hết thời gian hành động hiện tại
  if ((long)(now - actionEndMs) >= 0) {
    getMotors().stop();
    inDeadTime = true;
    actionEndMs = now + DEAD_TIME_MS;
    logMotorState("DEAD_TIME", DEAD_TIME_MS);
  }
}
