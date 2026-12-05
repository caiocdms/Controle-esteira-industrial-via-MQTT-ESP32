"""Cliente compartilhado por configuração; callbacks nunca acessam Streamlit."""
import json
import math
import threading
import time
import uuid
from collections import deque
import paho.mqtt.client as mqtt


def validate_state(data):
    if not isinstance(data, dict):
        raise ValueError('Telemetria deve ser um objeto JSON')
    for key in ('speed_pct', 'rpm_estimated'):
        value = data[key]
        if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
            raise ValueError(f'{key} inválido')
    if data['speed_pct'] > 100:
        raise ValueError('Percentual fora da faixa')
    if type(data['count']) is not int or data['count'] < 0:
        raise ValueError('Contador inválido')
    for key in ('manual_enabled', 'running', 'sensor_ok', 'object_present'):
        if type(data[key]) is not bool:
            raise ValueError(f'{key} inválido')
    if not isinstance(data['session'], str) or not data['session']:
        raise ValueError('Sessão ausente')
    distance = data.get('distance_cm')
    if distance is not None and (type(distance) not in (int, float) or not math.isfinite(distance) or distance < 0):
        raise ValueError('Distância inválida')
    return data


class MQTTService:
    def __init__(self, host, port, username='', password='', tls=False, base='planta/esteira01'):
        self.base = base.rstrip('/')
        self.lock = threading.RLock()
        self.connected = False
        self.state = None
        self.received = 0
        self.error = ''
        self.history = deque(maxlen=300)
        self.events = deque(maxlen=30)
        self.pending = {}
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id='scada-' + uuid.uuid4().hex[:12])
        if username:
            self.client.username_pw_set(username, password)
        if tls:
            self.client.tls_set()
        self.client.on_connect = self._connect
        self.client.on_connect_fail = self._connect_fail
        self.client.on_disconnect = self._disconnect
        self.client.on_message = self._message
        self.client.reconnect_delay_set(1, 15)
        self.client.connect_async(host, int(port), 15)
        self.client.loop_start()

    def _connect(self, client, userdata, flags, reason, props):
        with self.lock:
            self.connected = not reason.is_failure
            self.error = str(reason) if reason.is_failure else ''
            self.received = 0
        if not reason.is_failure:
            client.subscribe([(self.base + '/state', 0), (self.base + '/ack', 0), (self.base + '/status', 0)])

    def _connect_fail(self, client, userdata):
        with self.lock:
            self.error = 'Broker inacessível; tentando reconectar.'

    def _disconnect(self, client, userdata, flags, reason, props):
        with self.lock:
            self.connected = False
            self.received = 0

    def _message(self, client, userdata, msg):
        try:
            if msg.topic.endswith('/status'):
                if msg.payload == b'offline':
                    with self.lock:
                        self.received = 0
                return
            data = json.loads(msg.payload)
            with self.lock:
                if msg.topic == self.base + '/state':
                    if msg.retain:  # Estado antigo não habilita comandos.
                        return
                    self.state = validate_state(data)
                    self.received = time.monotonic()
                    self.history.append({'hora': time.strftime('%H:%M:%S'), 'RPM estimada': data['rpm_estimated']})
                    self.error = ''
                elif msg.topic == self.base + '/ack' and isinstance(data, dict):
                    command = self.pending.pop(data.get('id'), None)
                    if command:
                        self.events.appendleft(f"{command[1]}: {data.get('result', 'resposta inválida')}")
        except (ValueError, KeyError, TypeError, UnicodeDecodeError) as exc:
            with self.lock:
                self.error = 'Telemetria inválida: ' + str(exc)

    def snapshot(self):
        with self.lock:
            for cid, (created, action) in list(self.pending.items()):
                if time.monotonic() - created > 5:
                    self.events.appendleft(f'{action}: sem confirmação do ESP32')
                    del self.pending[cid]
            return {'connected': self.connected, 'fresh': self.connected and time.monotonic() - self.received < 4,
                    'state': dict(self.state) if self.state else None, 'error': self.error,
                    'history': list(self.history), 'events': list(self.events), 'pending': len(self.pending)}

    def command(self, action, value=None):
        with self.lock:
            if not self.snapshot()['fresh']:
                raise ValueError('ESP32 sem telemetria recente.')
            cid = uuid.uuid4().hex
            body = {'id': cid, 'session': self.state['session'], 'action': action, 'value': value}
            # QoS 0, sem retenção: comando não fica em fila para uma reconexão.
            self.pending[cid] = (time.monotonic(), action)
            info = self.client.publish(self.base + '/command', json.dumps(body), qos=0, retain=False)
            if info.rc != mqtt.MQTT_ERR_SUCCESS:
                del self.pending[cid]
                raise ValueError('Falha ao publicar comando.')
            return cid

    def heartbeat(self):
        with self.lock:
            if self.snapshot()['fresh']:
                self.client.publish(self.base + '/command', json.dumps({
                    'id': uuid.uuid4().hex, 'session': self.state['session'], 'action': 'heartbeat'
                }), qos=0, retain=False)

    def close(self):
        self.client.disconnect()
        self.client.loop_stop()
