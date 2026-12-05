"""Sinótico vetorial: escala visual proporcional às RPM estimadas recebidas."""
import math


def connection_badge(online, demo=False):
    # Texto e LED vêm do mesmo estado. Evita tradução automática de texto dinâmico.
    if demo:
        status, color, label = 'demo', '#64748b', 'Demonstração · sem conexão MQTT'
    elif online:
        status, color, label = 'online', '#16a34a', 'Conectado MQTT / ESP32'
    else:
        status, color, label = 'offline', '#dc2626', 'Desconectado MQTT / ESP32'
    return (f'<div class="mqtt-badge notranslate" translate="no" role="status" '
            f'aria-live="polite" aria-atomic="true" data-status="{status}" aria-label="{label}">'
            f'<span aria-hidden="true" style="background:{color}"></span>'
            f'<strong translate="no" style="font-weight:400">{label}</strong></div>')


def gauge(percent, available=True):
    value = max(0, min(100, float(percent))) if available else 0
    angle = math.pi * (1 - value / 100)
    x, y = 180 + 112 * math.cos(angle), 170 - 112 * math.sin(angle)
    ticks = ''.join(f'<text x="{180+144*math.cos(math.pi*(1-p/100)):.1f}" y="{170-144*math.sin(math.pi*(1-p/100)):.1f}" text-anchor="middle" fill="#52647b" font-size="13">{p}%</text>' for p in (0,25,50,75,100))
    readout = f'{value:.0f}%' if available else '—'
    return f'''<div class="instrument readout-gauge"><div class="instrument-title">Potência de velocidade</div>
<svg viewBox="0 0 360 240" role="img" aria-label="Potência de velocidade: {readout}">
<path d="M 35 170 A 145 145 0 0 1 325 170" fill="none" stroke="#e4edf6" stroke-width="19"/>
<path d="M 35 170 A 145 145 0 0 1 325 170" fill="none" stroke="#1685ca" stroke-width="19" pathLength="100" stroke-dasharray="{value} 100"/>
{ticks}<line x1="180" y1="170" x2="{x:.2f}" y2="{y:.2f}" stroke="#163556" stroke-width="5" stroke-linecap="round"/>
<circle cx="180" cy="170" r="12" fill="#163556"/>
<text x="180" y="218" text-anchor="middle" font-size="32" font-weight="700" fill="#163556">{readout}</text></svg>
<div class="instrument-note">Percentual confirmado</div></div>'''


def conveyor(rpm, running, present, available, sensor_ok, turns, box_travel):
    moving = available and running and rpm > 0
    duration = 60 / max(float(rpm), .01)
    play = 'running' if moving else 'paused'
    delay = -(turns % 1) * duration
    status = ('EM MOVIMENTO' if moving else 'PARADA') if available else 'SEM TELEMETRIA'
    sensor = ('OBJETO DETECTADO' if present else 'ÁREA LIVRE') if available and sensor_ok else 'SEM LEITURA'
    color = '#16a34a' if available and sensor_ok and present else '#1685ca'
    rollers = ''
    for x in (90,194,298,402,506,610):
        rollers += f'<g transform="translate({x} 216)"><circle r="34" fill="#e4ebf3" stroke="#90a4bb" stroke-width="4"/><g class="roller"><path d="M -25 0 H 25 M 0 -25 V 25" stroke="#7089a4" stroke-width="5"/></g><circle r="7" fill="#142d50"/></g>'
    box = ''
    if available and sensor_ok and present:
        x = 310 + min(110, max(0, box_travel))
        box = f'<g transform="translate({x:.1f} 114)"><rect width="61" height="59" rx="6" fill="#e59b33"/><path d="M 30 0 V 23 M 0 10 H 61" stroke="#b4711c" stroke-width="4"/><rect x="39" y="32" width="15" height="16" rx="2" fill="#fff5df"/></g>'
    return f'''<div class="instrument"><div class="plant-heading"><b>M01 · {status}</b><span>US01 · {sensor}</span></div>
<style>@keyframes roll {{to{{transform:rotate(360deg)}}}} @keyframes tread {{to{{stroke-dashoffset:-32}}}}
.roller{{animation:roll {duration:.4f}s linear infinite;animation-delay:{delay:.4f}s;animation-play-state:{play}}}
.tread{{animation:tread {duration/8:.4f}s linear infinite;animation-delay:{-(turns*8%1)*duration/8:.4f}s;animation-play-state:{play}}}
@media(prefers-reduced-motion:reduce){{.roller,.tread{{animation:none}}}}</style>
<svg viewBox="0 0 700 310" role="img" aria-label="Esteira {status}, sensor {sensor}">
<path d="M 80 88 H 218 L 203 73 M 218 88 L 203 103" fill="none" stroke="{color if moving else '#90a4bb'}" stroke-width="6"/>
<path d="M 313 94 L 256 173 H 426 L 370 94" fill="{color}" opacity=".12"/>
<rect x="300" y="48" width="82" height="47" rx="8" fill="#142d50"/>
<circle cx="322" cy="71" r="13" fill="#e4ebf3" stroke="#1685ca" stroke-width="4"/><circle cx="360" cy="71" r="13" fill="#e4ebf3" stroke="#1685ca" stroke-width="4"/>
{box}<path d="M 61 249 V 291 M 639 249 V 291" stroke="#142d50" stroke-width="16"/>
<rect x="40" y="174" width="620" height="85" rx="43" fill="#142d50" stroke="#90a4bb" stroke-width="4"/>
<path class="tread" d="M 82 180 H 618" stroke="#91cbea" stroke-width="4" stroke-dasharray="16 16"/>{rollers}
</svg></div>'''
