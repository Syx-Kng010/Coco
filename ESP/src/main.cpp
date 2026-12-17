

#include <Arduino.h>
#include <WiFi.h>
#include <PubSubClient.h>

// ================= WIFI =================
const char* WIFI_SSID = "Vu Khang Vuong";
const char* WIFI_PASSWORD = "28102006";

// ================= MQTT =================
const char* MQTT_SERVER = "broker.hivemq.com";
const int MQTT_PORT = 1883;
const char* MQTT_TOPIC = "khangsynguyen";

// ================= UART =================
#define UART_TX_PIN 43
#define UART_BAUDRATE 115200

// ================= OBJECTS =================
WiFiClient espClient;
PubSubClient mqttClient(espClient);

// ================= MQTT CALLBACK =================
void mqttCallback(char* topic, byte* payload, unsigned int length) {

    // Chuyển payload thành String
    String message = "";

    for (unsigned int i = 0; i < length; i++) {
        message += (char)payload[i];
    }

    message.trim();

    Serial.print("MQTT received: ");
    Serial.println(message);

    // Kiểm tra dữ liệu
    if (message == "true") {

        Serial1.println("on");

        Serial.println("UART TX: on");

    }
    else if (message == "false") {

        Serial1.println("off");

        Serial.println("UART TX: off");

    }
    else {
        Serial.println("Invalid MQTT data!");
    }
}

// ================= WIFI CONNECTION =================
void connectWiFi() {

    Serial.print("Connecting to WiFi");

    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);

    while (WiFi.status() != WL_CONNECTED) {
        delay(500);
        Serial.print(".");
    }

    Serial.println("\nWiFi connected!");
    Serial.print("IP: ");
    Serial.println(WiFi.localIP());
}

// ================= MQTT CONNECTION =================
void reconnectMQTT() {

    if (mqttClient.connected()) return;

    static unsigned long lastAttempt = 0;

    if (millis() - lastAttempt < 3000) return;

    lastAttempt = millis();

    Serial.print("Connecting to MQTT...");

    // Client ID ngẫu nhiên
    String clientId = "ESP32S3-";
    clientId += String((uint32_t)ESP.getEfuseMac(), HEX);

    if (mqttClient.connect(clientId.c_str())) {

        Serial.println("Connected!");

        // Subscribe topic
        if (mqttClient.subscribe(MQTT_TOPIC)) {
            Serial.print("Subscribed: ");
            Serial.println(MQTT_TOPIC);
        }
        else {
            Serial.println("Subscribe failed!");
        }

    }
    else {

        Serial.print("Failed, state = ");
        Serial.println(mqttClient.state());

    }
}

// ================= SETUP =================
void setup() {

    Serial.begin(115200);

    // UART TX
    Serial1.begin(
        UART_BAUDRATE,
        SERIAL_8N1,
        -1,
        UART_TX_PIN
    );

    Serial.println("\nESP32-S3 MQTT UART Controller");

    // WiFi
    connectWiFi();

    // MQTT
    mqttClient.setServer(MQTT_SERVER, MQTT_PORT);
    mqttClient.setCallback(mqttCallback);

    // Kết nối MQTT lần đầu
    reconnectMQTT();
}

// ================= LOOP =================
void loop() {

    // Kiểm tra WiFi
    if (WiFi.status() != WL_CONNECTED) {
        connectWiFi();
    }

    // Duy trì MQTT
    if (!mqttClient.connected()) {
        reconnectMQTT();
    }

    // Xử lý MQTT liên tục
    mqttClient.loop();
}
