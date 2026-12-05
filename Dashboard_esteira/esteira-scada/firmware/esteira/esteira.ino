#include <Arduino.h>
#include <WiFi.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <esp_system.h>
#include "config.h"

WiFiClient net;
PubSubClient mqtt(net);
SemaphoreHandle_t guard;
String sessionId, stateTopic, commandTopic, ackTopic, statusTopic;
String seen[16];
int seenIndex = 0;
bool manualEnabled = true, running = false, armed = false;
bool sensorOk = false, objectPresent = false;
float speedPct = 0, distanceCm = -1, rpmEstimated = 0;
uint32_t objectCount = 0, pulses = 0, lastHeartbeat = 0;
const uint8_t phases[8][4] = {
  {1,0,0,0},{1,1,0,0},{0,1,0,0},{0,1,1,0},
  {0,0,1,0},{0,0,1,1},{0,0,0,1},{1,0,0,1}
};
#define LOCK xSemaphoreTake(guard, portMAX_DELAY)
#define UNLOCK xSemaphoreGive(guard)

void motorTask(void*) {
  uint32_t lastStep = micros();
  int phase = 0;
  float currentHz = 0;
  for (;;) {
    LOCK;
    if (!manualEnabled && uint32_t(millis() - lastHeartbeat) > REMOTE_TIMEOUT_MS) running = false;
    float targetHz = running ? speedPct * MAX_RPM * STEPS_PER_REV / 6000.0f : 0;
    // Rampa de aceleração; parada imediata por comando ou perda de comunicação.
    if (targetHz == 0) currentHz = 0;
    else if (currentHz < targetHz) currentHz = min(targetHz, currentHz + 0.8f);
    else currentHz = max(targetHz, currentHz - 0.8f);
    if (currentHz > 0 && uint32_t(micros() - lastStep) >= uint32_t(1000000.0f / currentHz)) {
      lastStep = micros();
      phase = (phase + 1) % 8;
      for (int i=0; i<4; ++i) digitalWrite(IN_PINS[i], phases[phase][i]);
      ++pulses;
    }
    if (currentHz == 0) for (int pin : IN_PINS) digitalWrite(pin, LOW);
    UNLOCK;
    vTaskDelay(1);
  }
}

void sensorTask(void*) {
  int hits=0, clears=0;
  for (;;) {
    digitalWrite(TRIG_PIN, LOW); delayMicroseconds(2);
    digitalWrite(TRIG_PIN, HIGH); delayMicroseconds(10);
    digitalWrite(TRIG_PIN, LOW);
    unsigned long duration = pulseIn(ECHO_PIN, HIGH, 25000);
    float cm = duration * 0.0343f / 2.0f;
    LOCK;
    sensorOk = duration > 0 && cm >= 2 && cm <= 400;
    distanceCm = sensorOk ? cm : -1;
    if (sensorOk) {
      if (cm < DETECT_CM) {
        clears = 0;
        if (++hits >= 2 && !objectPresent) { objectPresent = true; ++objectCount; }
        hits = min(hits, 2);
      } else if (cm > RELEASE_CM) {
        hits = 0;
        if (++clears >= 2) objectPresent = false;
        clears = min(clears, 2);
      } else { hits=0; clears=0; }
    } else { hits=0; clears=0; } // Timeout não rearma: evita recontar o mesmo objeto.
    UNLOCK;
    vTaskDelay(pdMS_TO_TICKS(65));
  }
}

void callback(char*, byte* payload, unsigned int length) {
  JsonDocument doc;
  if (deserializeJson(doc, payload, length)) return;
  String id = doc["id"] | "";
  String action = doc["action"] | "";
  if (id.length()==0 || id.length()>64) return;
  String result = "aplicado";
  if (String(doc["session"] | "") != sessionId) result = "sessão expirada";
  else {
    bool duplicate = false;
    for (const String& old : seen) if (old == id) duplicate=true;
    if (duplicate) result="duplicado ignorado";
    else {
      LOCK;
      if (action == "heartbeat") lastHeartbeat = millis();
      else if (action == "set_manual" && doc["value"].is<bool>()) {
        manualEnabled = doc["value"].as<bool>();
        running=false; armed=false; speedPct=0; lastHeartbeat=millis();
      } else if (action == "set_speed" && doc["value"].is<float>()) {
        float value=doc["value"].as<float>();
        if (manualEnabled) result="rejeitado: modo manual";
        else if (!isfinite(value) || value<0 || value>100) result="valor inválido";
        else speedPct=value;
      } else if (action == "set_running" && doc["value"].is<bool>()) {
        bool value=doc["value"].as<bool>();
        if (value && manualEnabled) result="rejeitado: modo manual";
        else if (value && uint32_t(millis()-lastHeartbeat)>REMOTE_TIMEOUT_MS) result="painel sem heartbeat";
        else { running=value; if (!value) armed=false; }
      } else if (action == "reset_count") objectCount=0;
      else result="comando inválido";
      UNLOCK;
      seen[seenIndex]=id; seenIndex=(seenIndex+1)%16;
    }
  }
  if (action == "heartbeat") return;
  JsonDocument ack; ack["id"]=id; ack["result"]=result;
  char buffer[256]; serializeJson(ack,buffer,sizeof(buffer)); mqtt.publish(ackTopic.c_str(),buffer,false);
}

void publishState() {
  static uint32_t previous=millis(), previousPulses=0;
  uint32_t now=millis();
  JsonDocument doc;
  LOCK;
  rpmEstimated = now==previous ? 0 : (pulses-previousPulses)*60000.0f/(STEPS_PER_REV*(now-previous));
  previousPulses=pulses; previous=now;
  doc["session"]=sessionId;
  doc["speed_pct"]=speedPct;
  doc["rpm_estimated"]=rpmEstimated;
  doc["count"]=objectCount;
  doc["manual_enabled"]=manualEnabled;
  doc["running"]=running;
  doc["sensor_ok"]=sensorOk;
  doc["object_present"]=objectPresent;
  if (sensorOk) doc["distance_cm"]=distanceCm; else doc["distance_cm"]=nullptr;
  UNLOCK;
  char buffer[512]; serializeJson(doc,buffer,sizeof(buffer));
  mqtt.publish(stateTopic.c_str(),buffer,false);
}

void setup() {
  Serial.begin(115200);
  guard=xSemaphoreCreateMutex();
  for (int pin : IN_PINS) { pinMode(pin,OUTPUT); digitalWrite(pin,LOW); }
  pinMode(TRIG_PIN,OUTPUT); pinMode(ECHO_PIN,INPUT); pinMode(POT_PIN,INPUT);
  analogReadResolution(12);
  stateTopic=String(BASE_TOPIC)+"/state"; commandTopic=String(BASE_TOPIC)+"/command";
  ackTopic=String(BASE_TOPIC)+"/ack"; statusTopic=String(BASE_TOPIC)+"/status";
  WiFi.mode(WIFI_STA); WiFi.begin(WIFI_SSID,WIFI_PASS);
  mqtt.setServer(MQTT_HOST,MQTT_PORT); mqtt.setCallback(callback);
  mqtt.setBufferSize(768); mqtt.setKeepAlive(10); mqtt.setSocketTimeout(1);
  xTaskCreatePinnedToCore(motorTask,"motor",4096,nullptr,2,nullptr,1);
  xTaskCreatePinnedToCore(sensorTask,"sensor",4096,nullptr,1,nullptr,1);
}

void loop() {
  static uint32_t retry=0, report=0, potTimer=0;
  uint32_t now=millis();
  if (!mqtt.connected()) {
    LOCK; if (!manualEnabled) running=false; UNLOCK;
    if (WiFi.status()==WL_CONNECTED && uint32_t(now-retry)>3000) {
      retry=now;
      String clientId="esteira-"+WiFi.macAddress();
      if (mqtt.connect(clientId.c_str(),MQTT_USER,MQTT_PASS,statusTopic.c_str(),0,true,"offline")) {
        sessionId=String(esp_random(),HEX)+String(esp_random(),HEX);
        for (String& id : seen) id="";
        mqtt.subscribe(commandTopic.c_str(),0);
        mqtt.publish(statusTopic.c_str(),"online",true);
      }
    }
  } else mqtt.loop();
  if (uint32_t(now-potTimer)>50) {
    potTimer=now;
    float pot=analogRead(POT_PIN)*100.0f/4095.0f;
    LOCK;
    if (manualEnabled) {
      if (pot<3) armed=true;
      speedPct=pot<3 ? 0 : pot;
      running=armed && speedPct>0;
    }
    UNLOCK;
  }
  if (mqtt.connected() && uint32_t(now-report)>500) { report=now; publishState(); }
  delay(2);
}
