#pragma once
// Preencha antes de gravar. Broker na mesma rede do ESP32.
const char* WIFI_SSID = "SUA_REDE";
const char* WIFI_PASS = "SUA_SENHA";
const char* MQTT_HOST = "192.168.1.100";
const uint16_t MQTT_PORT = 1883;
const char* MQTT_USER = "";
const char* MQTT_PASS = "";
const char* BASE_TOPIC = "planta/esteira01";
// Mapeamento inferido dos índices do .ckt e do cabeçalho DevKitC-1.
// Confira os rótulos GPIO no Cirkit antes de energizar.
const int IN_PINS[] = {4, 5, 6, 7};
const int TRIG_PIN = 15, ECHO_PIN = 16, POT_PIN = 8;
const float STEPS_PER_REV = 4096.0f; // meia etapa, calibrar redução real
const float MAX_RPM = 8.0f;          // ajustar após teste mecânico
const float DETECT_CM = 10.0f, RELEASE_CM = 14.0f;
const uint32_t REMOTE_TIMEOUT_MS = 6000;
