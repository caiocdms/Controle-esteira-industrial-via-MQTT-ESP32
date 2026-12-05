import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mqtt_service import validate_state, MQTTService
from streamlit.testing.v1 import AppTest


def state():
    return dict(session='boot1', speed_pct=30, rpm_estimated=2.4, count=4,
                manual_enabled=False, running=True, sensor_ok=True,
                object_present=False, distance_cm=30)

@pytest.mark.parametrize('key,value', [('count',-1),('count',True),('rpm_estimated',float('nan')),('speed_pct',101),('manual_enabled','false'),('distance_cm',-2)])
def test_reject_bad_state(key,value):
    data=state(); data[key]=value
    with pytest.raises(ValueError): validate_state(data)


def test_demo_controls():
    app=AppTest.from_file(str(Path(__file__).resolve().parents[1] / 'app.py')).run()
    assert not app.exception
    next(b for b in app.button if b.label.startswith('Desativar manual')).click().run()
    assert not app.session_state.demo['manual_enabled']
    next(b for b in app.button if b.label=='Aplicar velocidade').click().run()
    next(b for b in app.button if b.label=='Ligar motor').click().run()
    assert app.session_state.demo['running']
    next(b for b in app.button if b.label=='Parar motor').click().run()
    assert not app.session_state.demo['running']
    app.session_state.demo['count']=42
    next(c for c in app.checkbox if c.label.startswith('Confirmo')).check().run()
    next(b for b in app.button if b.label=='Zerar contador').click().run()
    assert app.session_state.demo['count']==0
    assert not app.exception


def test_offline_controls():
    app=AppTest.from_file(str(Path(__file__).resolve().parents[1] / 'app.py')).run()
    app.radio[0].set_value('MQTT / ESP32-S3').run()
    assert not app.exception
    for label in ['Ligar motor','Parar motor','Aplicar velocidade','Zerar contador']:
        assert next(b for b in app.button if b.label==label).disabled


def test_mqtt_local_roundtrip():
    # Broker real embutido, sem depender de internet ou de hardware.
    import asyncio
    import threading
    import socket
    from amqtt.broker import Broker
    import paho.mqtt.client as mqtt
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0)); port=sock.getsockname()[1]
    ready=threading.Event(); stop=threading.Event()
    async def broker_main():
        broker=Broker({'listeners':{'default':{'type':'tcp','bind':f'127.0.0.1:{port}'}},
                       'plugins':{'amqtt.plugins.authentication.AnonymousAuthPlugin':{'allow_anonymous':True}}})
        await broker.start(); ready.set()
        while not stop.is_set(): await asyncio.sleep(.05)
        await broker.shutdown()
    thread=threading.Thread(target=lambda:asyncio.run(broker_main()),daemon=True)
    thread.start(); assert ready.wait(5)
    device=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    got=[]
    def on_message(client, userdata, msg):
        body=json.loads(msg.payload); got.append(body)
        client.publish('test/ack',json.dumps({'id':body['id'],'result':'aplicado'}))
    device.on_message=on_message
    service=None
    def wait_for(check):
        until=time.monotonic()+5
        while time.monotonic()<until:
            if check(): return
            time.sleep(.05)
        raise AssertionError('Timeout no teste MQTT')
    try:
        device.connect('127.0.0.1',port); device.loop_start()
        device.subscribe('test/command')
        service=MQTTService('127.0.0.1',port,base='test')
        wait_for(lambda:service.snapshot()['connected'])
        time.sleep(.1)
        device.publish('test/state',json.dumps(state()))
        wait_for(lambda:service.snapshot()['fresh'])
        cid=service.command('set_speed',40)
        wait_for(lambda:bool(service.snapshot()['events']))
        assert got[0]['id']==cid and got[0]['value']==40 and got[0]['session']=='boot1'
        assert service.snapshot()['pending']==0
        service._message(None,None,SimpleNamespace(topic='test/state',payload=b'{bad',retain=False))
        assert 'inválida' in service.snapshot()['error']
        service.received=time.monotonic()-5
        with pytest.raises(ValueError): service.command('set_running',True)
        service._message(None,None,SimpleNamespace(topic='test/state',payload=json.dumps(state()).encode(),retain=True))
        assert not service.snapshot()['fresh']
    finally:
        if service: service.close()
        device.disconnect(); device.loop_stop(); stop.set(); thread.join(5)


def test_badge_follows_mode_and_device_connection():
    class FakeService:
        def __init__(self):
            self.connected = False
            self.fresh = False
        def snapshot(self):
            return dict(connected=self.connected, fresh=self.fresh,
                        state=state() if self.connected else None,
                        history=[], events=[], error='', pending=0)
        def heartbeat(self):
            pass
        def close(self):
            self.connected = self.fresh = False

    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / 'app.py')).run()
    def badge():
        entries = [m.value for m in app.markdown if 'class="mqtt-badge ' in m.value]
        assert len(entries) == 1
        return entries[0]
    assert 'data-status="demo"' in badge()
    service = FakeService()
    app.session_state['service'] = service
    app.radio[0].set_value('MQTT / ESP32-S3').run()
    assert 'Desconectado MQTT / ESP32' in badge() and '#dc2626' in badge()
    assert 'Demonstração' not in badge()
    service.connected = service.fresh = True
    app.run()
    assert 'Conectado MQTT / ESP32' in badge() and '#16a34a' in badge()
    assert 'translate="no"' in badge()
    service.fresh = False  # Broker ativo, porém ESP32 sem telemetria recente.
    app.run()
    assert 'Desconectado MQTT / ESP32' in badge() and '#dc2626' in badge()
    next(b for b in app.button if b.label == 'Desconectar').click().run()
    assert 'Desconectado MQTT / ESP32' in badge()
    app.radio[0].set_value('Demonstração').run()
    assert 'data-status="demo"' in badge() and '#64748b' in badge()
    assert not app.exception
