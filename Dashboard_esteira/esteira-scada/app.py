import time
from pathlib import Path
import streamlit.components.v1 as components
import streamlit as st
import pandas as pd
from mqtt_service import MQTTService
from visuals import connection_badge, gauge, conveyor

speed_dial = components.declare_component('speed_dial', path=str(Path(__file__).parent / 'speed_dial'))

st.set_page_config(page_title='Esteira • Supervisório', page_icon='🏭', layout='wide')
st.markdown('''<style>
.block-container{padding-top:5rem;max-width:1450px}
[data-testid="stMetric"]{background:#ffffff;border:1px solid #d3e1ef;border-radius:14px;padding:18px;box-shadow:0 3px 14px #142d5006}
[data-testid="stMetricValue"]{color:#163556}
.mqtt-badge{position:fixed;top:12px;right:110px;z-index:999999;display:flex;align-items:center;gap:9px;padding:9px 14px;border:1px solid #dce5ef;border-radius:24px;background:#fff;color:#163556;font-size:14px;box-shadow:0 2px 10px #142d5010}
.mqtt-badge > span{width:11px;height:11px;border-radius:50%;flex-shrink:0}
.instrument{background:#ffffff;border:1px solid #d3e1ef;border-radius:16px;padding:20px;margin:16px 0;color:#163556}
.instrument svg{display:block;width:100%;height:auto}
[data-testid="stMetric"],.readout-gauge{box-sizing:border-box;width:100%;height:240px;min-height:240px;border-radius:14px;padding:18px}
.readout-gauge{margin:0;display:flex;flex-direction:column;justify-content:space-between;box-shadow:0 3px 14px #142d5006}
.readout-gauge .instrument-title{font-size:14px;font-weight:400}
.readout-gauge svg{height:130px;max-height:130px;flex-shrink:0}
.readout-gauge .instrument-note{font-size:12px}
.instrument-title{font-size:18px;font-weight:600}
.instrument-note{font-size:14px;color:#52647b;text-align:center}
.plant-heading{display:flex;justify-content:space-between;gap:15px;flex-wrap:wrap;font-size:14px}
@media(max-width:640px){.mqtt-badge{right:60px;font-size:11px;padding:8px;max-width:75vw}.instrument{padding:12px}}
</style>''', unsafe_allow_html=True)
st.caption('SUPERVISÃO INDUSTRIAL / LINHA 01')
st.title('Esteira transportadora')
st.write('Motor de passos · Sensor ultrassônico · ESP32-S3')

with st.sidebar:
    st.header('Conexão da planta')
    mode = st.radio('Fonte dos dados', ['Demonstração', 'MQTT / ESP32-S3'], key='data_source')
    st.caption('A demonstração usa dados fictícios e não aciona equipamentos.')
    with st.form('connection'):
        host = st.text_input('Broker MQTT', 'localhost')
        port = st.number_input('Porta', 1, 65535, 1883)
        base = st.text_input('Tópico base', 'planta/esteira01')
        user = st.text_input('Usuário')
        password = st.text_input('Senha', type='password')
        tls = st.checkbox('TLS (certificado confiável)', False)
        connect = st.form_submit_button('Conectar')
    if connect:
        if not host.strip() or not base.strip() or any(c in base for c in '#+'):
            st.error('Informe broker e tópico válido, sem curingas.')
        else:
            if 'service' in st.session_state:
                st.session_state.service.close()
            st.session_state.service = MQTTService(host.strip(), port, user, password, tls, base.strip())
    if st.button('Desconectar') and 'service' in st.session_state:
        st.session_state.service.close()
        del st.session_state.service
    st.divider()
    st.caption('Controle manual = potenciômetro local. Controle remoto = comandos deste painel.')

if 'demo' not in st.session_state:
    st.session_state.demo = dict(speed_pct=0, rpm_estimated=0, count=0, manual_enabled=True,
                                running=False, sensor_ok=True, object_present=False,
                                distance_cm=30.0, session='demo')
    st.session_state.demo_history = []
    st.session_state.demo_time = time.monotonic()
    st.session_state.demo_progress = 0.0
    st.session_state.demo_armed = False

@st.fragment(run_every=1)
def dashboard():
    mode = st.session_state['data_source']
    demo = mode == 'Demonstração'
    service = st.session_state.get('service')
    if demo:
        state = st.session_state.demo
        now = time.monotonic()
        elapsed = min(now - st.session_state.demo_time, 2)
        st.session_state.demo_time = now
        if state['running']:
            st.session_state.demo_progress += elapsed * state['speed_pct'] / 150
            n = int(st.session_state.demo_progress)
            state['count'] += n
            st.session_state.demo_progress -= n
        state['rpm_estimated'] = state['speed_pct'] * 8 / 100 if state['running'] else 0
        state['object_present'] = state['running'] and st.session_state.demo_progress > .65
        state['distance_cm'] = 7.0 if state['object_present'] else 30.0
        history = st.session_state.demo_history
        history.append({'hora': time.strftime('%H:%M:%S'), 'RPM estimada': state['rpm_estimated']})
        del history[:-300]
        snap = dict(fresh=True, connected=True, state=state, history=history, events=[], pending=0, error='')
        st.info('DEMONSTRAÇÃO · dados simulados')
    else:
        snap = service.snapshot() if service else dict(fresh=False, connected=False, state=None, history=[], events=[], error='', pending=0)
        if service:
            service.heartbeat()
        state = snap['state']
        if snap['fresh']:
            st.success('ESP32 online · telemetria atualizada')
        else:
            st.warning('Sem dados recentes do ESP32. Comandos bloqueados; valores anteriores podem estar desatualizados.')
        if snap['error']:
            st.error(snap['error'])
    def send(action, value=None):
        if demo:
            if action == 'set_manual':
                state['manual_enabled'] = value
                state['running'] = False
                state['speed_pct'] = 0
                st.session_state.demo_armed = False
            elif action == 'set_speed':
                state['speed_pct'] = value
            elif action == 'set_running':
                state['running'] = value
                if not value:
                    st.session_state.demo_armed = False
            elif action == 'reset_count':
                state['count'] = 0
            st.toast('Comando aplicado na demonstração')
        else:
            try:
                service.command(action, value)
                st.toast('Comando enviado; aguardando confirmação do ESP32')
            except ValueError as exc:
                st.error(str(exc))

    st.markdown(connection_badge(not demo and snap['fresh'], demo), unsafe_allow_html=True)
    now_visual = time.monotonic()
    elapsed_visual = min(2, now_visual - st.session_state.get('visual_time', now_visual))
    st.session_state.visual_time = now_visual
    visual_rpm = state['rpm_estimated'] if state and snap['fresh'] and state['running'] else 0
    st.session_state.visual_turns = st.session_state.get('visual_turns', 0.0) + visual_rpm * elapsed_visual / 60
    object_visible = bool(state and snap['fresh'] and state['sensor_ok'] and state['object_present'])
    st.session_state.box_travel = (st.session_state.get('box_travel', 0.0) + visual_rpm * elapsed_visual * 4) if object_visible else 0.0
    cols = st.columns(4)
    cols[0].metric('Velocidade estimada', f"{state['rpm_estimated']:.1f} RPM" if state else '—')
    cols[1].metric('Objetos contados', str(state['count']) if state else '—')
    with cols[2]:
        st.markdown(gauge(state['speed_pct'] if state else 0, snap['fresh']), unsafe_allow_html=True)
    cols[3].metric('Distância do sensor', f"{state['distance_cm']:.1f} cm" if state and state.get('distance_cm') is not None else '—')
    st.divider()
    st.markdown(conveyor(visual_rpm, bool(state and state['running']), object_visible,
                         snap['fresh'], bool(state and state['sensor_ok']),
                         st.session_state.visual_turns, st.session_state.box_travel), unsafe_allow_html=True)

    st.subheader('Controle da esteira')
    mode_col, speed_col = st.columns([1, 1.6])
    manual = state['manual_enabled'] if state else True
    with mode_col:
        st.write('Modo confirmado: **' + ('MANUAL / POTENCIÔMETRO' if manual else 'REMOTO / MQTT') + '**')
        unavailable = not snap['fresh']
        if st.button('Desativar manual / assumir remoto' if manual else 'Ativar controle manual', disabled=unavailable, use_container_width=True):
            send('set_manual', not manual)
            st.rerun(scope='fragment')
        st.caption('A troca de modo para o motor. No modo manual, leve o potenciômetro a zero antes de aumentar a velocidade.')
    with speed_col:
        dial_value = speed_dial(initial=30, confirmed=state['speed_pct'] if state else 0,
                                disabled=unavailable or manual, default=30,
                                key='speed_dial_' + mode)
        speed = max(0, min(100, int(dial_value)))
        if st.button('Aplicar velocidade', disabled=unavailable or manual, use_container_width=True):
            send('set_speed', speed)
        st.caption(f"Velocidade confirmada: {state['speed_pct']:.0f}%" if state else 'Aguardando dados do ESP32')
        a, b = st.columns(2)
        if a.button('Ligar motor', disabled=unavailable or manual, use_container_width=True):
            send('set_running', True)
        if b.button('Parar motor', disabled=unavailable, use_container_width=True):
            send('set_running', False)
        with st.expander('Zerar contagem'):
            confirm = st.checkbox('Confirmo zerar o contador no ESP32')
            if st.button('Zerar contador', disabled=unavailable or not confirm):
                send('reset_count')
        if demo and manual:
            local = st.slider('Potenciômetro simulado (%)', 0, 100, key='local_pot')
            state['speed_pct'] = local
            if local == 0:
                st.session_state.demo_armed = True
            state['running'] = local > 0 and st.session_state.demo_armed
    if state and not state['sensor_ok']:
        st.error('Sensor sem leitura válida.')
    if snap['pending']:
        st.caption(f"{snap['pending']} comando(s) aguardando confirmação")
    for event in snap['events'][:5]:
        st.caption(event)
    st.divider()
    st.subheader('Histórico de velocidade')
    if snap['history']:
        st.line_chart(pd.DataFrame(snap['history'])['RPM estimada'], color='#56baff', height=230)

dashboard()
