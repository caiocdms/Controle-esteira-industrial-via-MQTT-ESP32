#include <Arduino.h>
#include <WiFi.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>   // ArduinoJson 7.x
#include <esp_system.h>
#include <freertos/FreeRTOS.h>
#include <freertos/task.h>
#include <freertos/semphr.h>
#include <math.h>

// ================== MQTT / SIMULACAO ==================
// Broker publico: SOMENTE para simulacao, nunca para acionar motor real.
const char* ssid = "Sua_rede";    
const char* password = "Senha_do_wifi";
const char* mqtt_server = "IP__seu_computador";
const uint16_t mqtt_port = Porta_escolhida;
const char* BASE_TOPIC = "planta/esteira01";
const char* mqtt_user = "esteira";
const char* mqtt_pass = "SENHA_MQTT";

WiFiClient espClient;
PubSubClient client(espClient);
String topicoDados, topicoComando, topicoAck, topicoStatus;
String sessionId;
String comandosVistos[16];
int indiceVistos = 0;
SemaphoreHandle_t guard = nullptr;

// ================== PINOS E PARAMETROS ==================
const int motor[4] = {4, 5, 6, 7};
#define TRIG 15
#define ECHO 16
#define POTENCIOMETRO 8

const float MAX_RPM = 8.0f;
const float PASSOS_VOLTA = 4096.0f;  // estimativa em meio passo
const float DETECCAO_CM = 10.0f;
const float LIBERACAO_CM = 14.0f;
const uint32_t TIMEOUT_REMOTO = 6000;
const uint32_t INTERVALO_POT = 20;
const uint32_t INTERVALO_SENSOR = 65;
const uint32_t INTERVALO_MQTT = 500;

const uint8_t sequencia[8][4] = {
  {1,0,0,0}, {1,1,0,0}, {0,1,0,0}, {0,1,1,0},
  {0,0,1,0}, {0,0,1,1}, {0,0,0,1}, {1,0,0,1}
};

// Estado compartilhado: acessar somente com guard adquirido.
uint32_t contador = 0, passosEmitidos = 0;
uint32_t ultimoHeartbeat = 0;
int passo = 0;
float speedPct = 0, distancia = -1;
bool manualEnabled = true, motorLigado = false;
bool manualArmado = false, remotoSolicitado = false;
bool heartbeatValido = false, mqttOnline = false;
bool sensorOk = false, objetoPresente = false;

#define LOCK xSemaphoreTake(guard, portMAX_DELAY)
#define UNLOCK xSemaphoreGive(guard)

// ================== CONTROLE DO MOTOR ==================
// Chamadas apenas com guard adquirido.
void desligarMotor() {
  motorLigado = false;
  for (int i = 0; i < 4; i++) digitalWrite(motor[i], LOW);
}

bool remotoDisponivel() {
  return mqttOnline && heartbeatValido &&
         uint32_t(millis() - ultimoHeartbeat) <= TIMEOUT_REMOTO;
}

void atualizarAcionamento() {
  if (manualEnabled) {
    motorLigado = manualArmado && speedPct > 0;
  } else {
    if (!remotoDisponivel()) remotoSolicitado = false;
    motorLigado = remotoSolicitado && speedPct > 0;
  }
  if (!motorLigado) desligarMotor();
}

void ajustarVelocidade() {
  static uint32_t ultimaLeitura = 0;
  uint32_t agora = millis();
  if (uint32_t(agora - ultimaLeitura) < INTERVALO_POT) return;
  ultimaLeitura = agora;
  int leituraPot = analogRead(POTENCIOMETRO);
  float pct = constrain(leituraPot * 100.0f / 4095.0f, 0.0f, 100.0f);
  LOCK;
  if (manualEnabled) {
    if (pct < 3.0f) manualArmado = true;
    speedPct = pct < 3.0f ? 0.0f : pct;
    atualizarAcionamento();
  }
  UNLOCK;
}

void controlarMotor() {
  static uint32_t ultimoPasso = 0;
  static float frequencia = 0;
  static uint32_t ultimaRampa = 0;
  uint32_t agora = micros();
  LOCK;
  atualizarAcionamento();
  if (!motorLigado) {
    frequencia = 0;
    ultimoPasso = agora;
    ultimaRampa = agora;
    UNLOCK;
    return;
  }
  float alvo = speedPct * MAX_RPM * PASSOS_VOLTA / 6000.0f;
  // Rampa de aproximadamente 800 meios-passos/s por segundo.
  float dt = min(uint32_t(agora - ultimaRampa), uint32_t(20000)) / 1000000.0f;
  ultimaRampa = agora;
  float incremento = 800.0f * dt;
  if (frequencia < alvo) frequencia = min(alvo, frequencia + incremento);
  else frequencia = max(alvo, frequencia - incremento);
  if (frequencia > 0.01f &&
      uint32_t(agora - ultimoPasso) >= uint32_t(1000000.0f / frequencia)) {
    ultimoPasso = agora;
    for (int i = 0; i < 4; i++) digitalWrite(motor[i], sequencia[passo][i]);
    passo = (passo + 1) % 8;
    passosEmitidos++;
  }
  UNLOCK;
}

// ================== SENSOR ULTRASSONICO ==================
float medirDistancia() {
  digitalWrite(TRIG, LOW); delayMicroseconds(2);
  digitalWrite(TRIG, HIGH); delayMicroseconds(10);
  digitalWrite(TRIG, LOW);
  unsigned long tempo = pulseIn(ECHO, HIGH, 25000);
  float cm = tempo * 0.0343f / 2.0f;
  return (tempo > 0 && cm >= 2 && cm <= 400) ? cm : -1.0f;
}

void tarefaSensor(void*) {
  int hits = 0, clears = 0;
  for (;;) {
    float cm = medirDistancia();
    bool novo = false;
    uint32_t total = 0;
    LOCK;
    sensorOk = cm >= 0;
    distancia = cm;
    if (!sensorOk) {
      hits = clears = 0;  // Timeout nao rearma a contagem.
    } else if (cm <= DETECCAO_CM) {
      clears = 0;
      hits = min(hits + 1, 2);
      if (hits == 2 && !objetoPresente) {
        objetoPresente = true;
        total = ++contador;
        novo = true;
      }
    } else if (cm > LIBERACAO_CM) {
      hits = 0;
      clears = min(clears + 1, 2);
      if (clears == 2) objetoPresente = false;
    } else {
      hits = clears = 0;
    }
    UNLOCK;
    if (novo) Serial.printf("Objeto detectado! Total: %lu\n", (unsigned long)total);
    vTaskDelay(pdMS_TO_TICKS(INTERVALO_SENSOR));
  }
}

// ================== RECEBIMENTO MQTT ==================
// Somente tarefaMQTT acessa PubSubClient e sessionId.
void callback(char* topic, byte* payload, unsigned int length) {
  if (topicoComando != topic) return;
  JsonDocument doc;
  if (deserializeJson(doc, payload, length)) return;
  String id = doc["id"] | "";
  String action = doc["action"] | "";
  if (id.length() == 0 || id.length() > 64) return;
  const char* result = "aplicado";

  if (String(doc["session"] | "") != sessionId) {
    result = "sessão expirada";
  } else {
    bool duplicate = false;
    for (const String& old : comandosVistos) if (old == id) duplicate = true;
    if (duplicate) {
      result = "duplicado ignorado";
    } else {
      LOCK;
      if (action == "heartbeat") {
        ultimoHeartbeat = millis();
        heartbeatValido = true;
      } else if (action == "set_manual" && doc["value"].is<bool>()) {
        manualEnabled = doc["value"].as<bool>();
        manualArmado = false;
        remotoSolicitado = false;
        speedPct = 0;
        desligarMotor();
      } else if (action == "set_speed" && doc["value"].is<float>() && !doc["value"].is<bool>()) {
        float value = doc["value"].as<float>();
        if (manualEnabled) result = "rejeitado: modo manual";
        else if (!isfinite(value) || value < 0 || value > 100) result = "valor inválido";
        else speedPct = value;
      } else if (action == "set_running" && doc["value"].is<bool>()) {
        bool value = doc["value"].as<bool>();
        if (value && manualEnabled) result = "rejeitado: modo manual";
        else if (value && !remotoDisponivel()) result = "painel sem heartbeat";
        else {
          remotoSolicitado = value;
          if (!value) { manualArmado = false; desligarMotor(); }
        }
      } else if (action == "reset_count") {
        contador = 0;  // Nao rearma um objeto que ainda esta sob o sensor.
      } else {
        result = "comando inválido";
      }
      atualizarAcionamento();
      UNLOCK;
      comandosVistos[indiceVistos] = id;
      indiceVistos = (indiceVistos + 1) % 16;
    }
  }

  // Heartbeat nao requer ACK.
  if (action == "heartbeat") return;
  JsonDocument ack;
  ack["id"] = id;
  ack["result"] = result;
  char buffer[256];
  serializeJson(ack, buffer, sizeof(buffer));
  client.publish(topicoAck.c_str(), buffer, false);
  Serial.printf("MQTT: %s -> %s\n", action.c_str(), result);
}

// ================== TELEMETRIA MQTT ==================
void publicarEstado() {
  static uint32_t anterior = millis(), passosAnteriores = 0;
  static bool primeira = true;
  uint32_t agora = millis();
  JsonDocument doc;
  LOCK;
  uint32_t dt = agora - anterior;
  float rpm = (!primeira && dt > 0) ?
    (passosEmitidos - passosAnteriores) * 60000.0f / (PASSOS_VOLTA * dt) : 0;
  primeira = false;
  anterior = agora;
  passosAnteriores = passosEmitidos;
  doc["session"] = sessionId;
  doc["speed_pct"] = speedPct;
  doc["rpm_estimated"] = rpm;
  doc["count"] = contador;
  doc["manual_enabled"] = manualEnabled;
  doc["running"] = motorLigado;
  doc["sensor_ok"] = sensorOk;
  doc["object_present"] = objetoPresente;
  if (sensorOk) doc["distance_cm"] = distancia;
  else doc["distance_cm"] = nullptr;
  UNLOCK;
  char buffer[512];
  serializeJson(doc, buffer, sizeof(buffer));
  client.publish(topicoDados.c_str(), buffer, false);
}

void marcarDesconectado() {
  LOCK;
  mqttOnline = false;
  heartbeatValido = false;
  remotoSolicitado = false;
  if (!manualEnabled) desligarMotor();
  UNLOCK;
}

void tarefaMQTT(void*) {
  WiFi.mode(WIFI_STA);
  WiFi.begin(ssid, password);
  client.setServer(mqtt_server, mqtt_port);
  client.setCallback(callback);
  client.setBufferSize(768);
  client.setKeepAlive(10);
  client.setSocketTimeout(1);
  uint32_t ultimaTentativa = 0, ultimaPublicacao = 0, ultimoWiFi = millis();
  bool primeira = true;
  char clientId[40];
  snprintf(clientId, sizeof(clientId), "esteira-%08lX-%08lX",
           (unsigned long)(ESP.getEfuseMac() & 0xffffffff), (unsigned long)esp_random());
  for (;;) {
    uint32_t agora = millis();
    if (WiFi.status() != WL_CONNECTED) {
      marcarDesconectado();
      if (uint32_t(agora - ultimoWiFi) >= 10000) {
        ultimoWiFi = agora;
        WiFi.reconnect();
      }
      vTaskDelay(pdMS_TO_TICKS(200));
      continue;
    }
    if (!client.connected()) {
      marcarDesconectado();
      if (primeira || uint32_t(agora - ultimaTentativa) >= 3000) {
        primeira = false;
        ultimaTentativa = agora;
        Serial.println("Conectando ao MQTT...");
        if (client.connect(clientId, *mqtt_user ? mqtt_user : nullptr,
                           *mqtt_user ? mqtt_pass : nullptr,
                           topicoStatus.c_str(), 0, true, "offline")) {
          sessionId = String(esp_random(), HEX) + String(esp_random(), HEX);
          for (String& id : comandosVistos) id = "";
          indiceVistos = 0;
          if (client.subscribe(topicoComando.c_str(), 0)) {
            LOCK;
            mqttOnline = true;
            heartbeatValido = false;
            UNLOCK;
            client.publish(topicoStatus.c_str(), "online", true);
            publicarEstado();
            ultimaPublicacao = millis();
            Serial.println("MQTT conectado!");
          } else {
            client.publish(topicoStatus.c_str(), "offline", true);
            client.disconnect();
          }
        } else {
          Serial.printf("Falha MQTT: %d\n", client.state());
        }
      }
    } else {
      if (!client.loop()) marcarDesconectado();
      else if (uint32_t(millis() - ultimaPublicacao) >= INTERVALO_MQTT) {
        ultimaPublicacao = millis();
        publicarEstado();
      }
    }
    vTaskDelay(pdMS_TO_TICKS(10));
  }
}

// ================== SETUP E LOOP ==================
void setup() {
  Serial.begin(115200);
  for (int p : motor) { pinMode(p, OUTPUT); digitalWrite(p, LOW); }
  pinMode(TRIG, OUTPUT); digitalWrite(TRIG, LOW);
  pinMode(ECHO, INPUT);
  pinMode(POTENCIOMETRO, INPUT);
  analogReadResolution(12);
  guard = xSemaphoreCreateMutex();
  if (!guard) {
    Serial.println("Erro ao criar mutex. Motor desativado.");
    return;
  }
  topicoDados = String(BASE_TOPIC) + "/state";
  topicoComando = String(BASE_TOPIC) + "/command";
  topicoAck = String(BASE_TOPIC) + "/ack";
  topicoStatus = String(BASE_TOPIC) + "/status";
  if (xTaskCreate(tarefaSensor, "Sensor", 4096, nullptr, 1, nullptr) != pdPASS) {
    Serial.println("Erro ao criar tarefa do sensor.");
  }
  if (xTaskCreate(tarefaMQTT, "MQTT", 8192, nullptr, 1, nullptr) != pdPASS) {
    Serial.println("Erro ao criar tarefa MQTT. Somente controle local.");
  }
  Serial.println("Esteira iniciada! Leve o potenciometro a zero para rearmar.");
}

void loop() {
  if (!guard) { delay(100); return; }
  ajustarVelocidade();
  controlarMotor();
  // Cede CPU; a temporizacao efetiva depende do simulador e do escalonador.
  delay(1);
}
