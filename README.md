# Controle-esteira-industrial-via-MQTT-ESP32
Sistema de automação industrial baseado em ESP32 para controle e monitoramento de uma esteira transportadora, simulada por um motor de passo, com contagem de objetos por sensor ultrassônico e supervisão em tempo real por meio de um dashboard integrado ao protocolo MQTT.
# Esteira transportadora inteligente — Supervisão industrial com MQTT

![ESP32-S3](https://img.shields.io/badge/ESP32--S3-Espressif-222222?logo=espressif&logoColor=white)
![MQTT](https://img.shields.io/badge/MQTT-Publish%2FSubscribe-660066?logo=mqtt&logoColor=white)
![Python](https://img.shields.io/badge/Python-Streamlit-3776AB?logo=python&logoColor=white)
![Arduino](https://img.shields.io/badge/Firmware-Arduino-00979D?logo=arduino&logoColor=white)



O principal diferencial do projeto é a aplicação do protocolo **MQTT (Message Queuing Telemetry Transport)** para estabelecer comunicação bidirecional entre o controlador embarcado e um sistema supervisório desenvolvido em Python com Streamlit. A comunicação permite monitorar o processo, alterar a referência de velocidade, selecionar o modo de operação, enviar comandos de acionamento e receber confirmações do microcontrolador.

> **Contexto:** projeto acadêmico de Redes Industriais — UFRN. Protótipo de bancada, não destinado à operação de máquinas industriais sem validação e proteções independentes.

## Sumário

- [Objetivos](#1-objetivos)
- [Arquitetura do sistema](#2-arquitetura-do-sistema)
- [Circuito e componentes](#3-circuito-e-componentes)
- [Funcionamento do firmware](#4-funcionamento-do-firmware)
- [Protocolo MQTT e sua aplicação](#5-protocolo-mqtt-e-sua-aplicação)
- [Dashboard supervisório](#6-dashboard-supervisório)
- [Estrutura do projeto](#7-estrutura-do-projeto)
- [Instalação e execução](#8-instalação-e-execução)
- [Testes e validação](#9-testes-e-validação)
- [Segurança e limitações](#10-segurança-e-limitações)
- [Conclusão](#11-conclusão)

## 1. Objetivos

- Implementar o controle local de uma esteira por meio de um microcontrolador ESP32-S3.
- Controlar a velocidade de um motor de passo e contabilizar objetos com um sensor ultrassônico.
- Desenvolver um sistema supervisório capaz de apresentar dados da planta em intervalos periódicos.
- Aplicar MQTT como protocolo de comunicação entre o sistema embarcado e a aplicação supervisória.
- Implementar comunicação bidirecional, confirmação de comandos, detecção de perda de comunicação e alternância entre os modos manual e remoto.
- Demonstrar a integração do sistema em simulação e preparar sua utilização em uma bancada física.

## 2. Arquitetura do sistema

O sistema é dividido em três níveis: **campo**, **controle** e **supervisão**. O broker MQTT intermedeia a comunicação entre o controlador e o supervisório.

```mermaid
flowchart LR
    subgraph Campo[Dispositivos de campo]
        P[Potenciômetro 10 kΩ]
        S[HC-SR04]
        D[ULN2003A] --> M[Motor 28BYJ-48]
    end
    E[ESP32-S3\nControle embarcado]
    B[Broker MQTT\nEclipse Mosquitto]
    H[Dashboard SCADA\nPython + Streamlit]
    P -->|ADC| E
    S <-->|TRIG / ECHO| E
    E -->|Sequência de meios-passos| D
    E -->|state / ack / status| B
    B -->|command| E
    H -->|command / heartbeat| B
    B -->|state / ack / status| H
```

| Nível | Tecnologia | Responsabilidade |
| --- | --- | --- |
| Campo | HC-SR04, potenciômetro, motor e ULN2003A | Medição, referência local e atuação |
| Controle | ESP32-S3, Arduino C++ e FreeRTOS | Processamento das entradas, contagem e acionamento do motor |
| Comunicação | Wi-Fi, TCP/IP e MQTT | Transporte de telemetria e comandos por meio do broker |
| Supervisão | Python, Paho MQTT e Streamlit | Visualização, configuração e controle remoto |

O ESP32 executa a lógica de controle. O dashboard não gera diretamente os sinais das bobinas, e o broker não decide quando ligar ou desligar o motor: ambos dependem da lógica implementada no firmware.

## 3. Circuito e componentes
<img width="787" height="534" alt="image" src="https://github.com/user-attachments/assets/e482e89e-5498-4762-ae7b-8799b180eee3" />


### 3.1 Componentes utilizados

| Quantidade | Componente | Função |
| ---: | --- | --- |
| 1 | ESP32-S3 | Controlador da planta e cliente MQTT Wi-Fi |
| 1 | Motor de passo 28BYJ-48, 5 V | Representação do acionamento da esteira |
| 1 | Módulo ULN2003A | Driver de corrente das bobinas do motor |
| 1 | Sensor ultrassônico HC-SR04 | Detecção e contagem de objetos |
| 1 | Potenciômetro linear ou trimmer de 10 kΩ | Referência manual de velocidade |
| 1 | Fonte de 5 V adequada à carga | Alimentação dos periféricos |
| 1 de cada | Resistores de 1 kΩ e 2 kΩ | Divisor de tensão do sinal ECHO |
| — | Protoboard e jumpers | Interligação dos componentes |

### 3.2 Mapeamento dos GPIOs

| Componente | Terminal | ESP32-S3 / alimentação |
| --- | --- | --- |
| ULN2003A | IN1 | GPIO 4 |
| ULN2003A | IN2 | GPIO 5 |
| ULN2003A | IN3 | GPIO 6 |
| ULN2003A | IN4 | GPIO 7 |
| ULN2003A | VCC e GND | Fonte de 5 V e terra comum |
| Motor 28BYJ-48 | Conector de cinco vias | Saídas correspondentes do ULN2003A |
| Potenciômetro | Cursor | GPIO 8 (ADC1) |
| Potenciômetro | Extremidades | 3V3 e GND |
| HC-SR04 | TRIG | GPIO 15 |
| HC-SR04 | ECHO | GPIO 16, via divisor de tensão |
| HC-SR04 | VCC e GND | Fonte de 5 V e terra comum |

```text
HC-SR04 ECHO ── R1 (1 kΩ) ──┬── GPIO 16
                             │
                         R2 (2 kΩ)
                             │
                            GND

ESP32 GPIO 4–7 ──> ULN2003A ──> Motor de passo
ESP32 3V3 ──> extremo do potenciômetro
ESP32 GPIO 8 <── cursor do potenciômetro
ESP32 GND ──> outro extremo do potenciômetro
```

O ECHO do HC-SR04 pode atingir 5 V, enquanto o ESP32-S3 opera com lógica de 3,3 V. O divisor resistivo original fornece, nominalmente:

$$V_{out}=5\cdot\frac{2000}{1000+2000}\approx 3{,}33\;V$$

Para aumentar a margem elétrica, pode-se utilizar 1,2 kΩ no resistor superior e 2 kΩ no inferior (aproximadamente 3,125 V nominais), verificando a tolerância dos componentes e o nível lógico real. Não aplique 5 V diretamente ao GPIO.

O driver ULN2003A é indispensável nesta montagem, pois os GPIOs não devem fornecer a corrente das bobinas. Utilize GND comum entre controlador, driver, sensor e fonte. Evite alimentar a placa simultaneamente por USB e pelo pino 5 V sem confirmar a compatibilidade da placa.

**Evolução da montagem:** o arquivo `motor_esteira.ckt` enviado inicialmente contém motor, driver, sensor, fonte e divisor resistivo, mas ainda não possui o trimmer nem as conexões de alimentação do ULN2003A. Esses elementos foram acrescentados na montagem posterior demonstrada no Cirkit Designer. A tabela acima descreve a configuração final pretendida pelo firmware, não uma afirmação de que o arquivo inicial já foi atualizado. Confira a pinagem física antes de energizar.

## 4. Funcionamento do firmware

### 4.1 Motor de passo

O motor é acionado em **meio-passo**, utilizando oito estados sequenciais nas entradas do ULN2003A. O controle de velocidade é realizado pela frequência de avanço da sequência, e não pelo PWM de potência empregado em motores DC.

| Etapa | IN1 | IN2 | IN3 | IN4 |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 1 | 0 | 0 | 0 |
| 2 | 1 | 1 | 0 | 0 |
| 3 | 0 | 1 | 0 | 0 |
| 4 | 0 | 1 | 1 | 0 |
| 5 | 0 | 0 | 1 | 0 |
| 6 | 0 | 0 | 1 | 1 |
| 7 | 0 | 0 | 0 | 1 |
| 8 | 1 | 0 | 0 | 1 |

Quanto menor o intervalo entre os meios-passos, maior a velocidade solicitada. O firmware integrado utiliza uma rampa de aceleração e uma referência máxima inicial de 8 RPM, considerando aproximadamente 4096 meios-passos por volta do eixo de saída.

$$RPM_{ref}=\frac{speed\_pct}{100}\cdot RPM_{max}$$

$$f_{passos}=\frac{RPM_{ref}\cdot N_{passos/volta}}{60}$$

| Referência | Rotação solicitada | Frequência aproximada |
| ---: | ---: | ---: |
| 0% | 0 RPM | 0 passos/s |
| 25% | 2 RPM | 137 passos/s |
| 50% | 4 RPM | 273 passos/s |
| 75% | 6 RPM | 410 passos/s |
| 100% | 8 RPM | 546 passos/s |

A rotação exibida pelo dashboard é estimada pelos meios-passos efetivamente emitidos pelo software durante um intervalo de medição:

$$RPM_{estimada}=\frac{N_{emitidos}\cdot 60000}{4096\cdot\Delta t_{ms}}$$

Sem encoder, o sistema não mede diretamente a rotação mecânica. Perdas de passos, carga e variações da redução interna podem produzir diferenças.

### 4.2 Potenciômetro e modos de operação

O ADC de 12 bits converte a tensão do cursor em um valor entre 0 e 4095. O percentual de referência é calculado por `100 × leitura_ADC / 4095`, com zona morta abaixo de 3%.

| Recurso | Modo manual | Modo remoto |
| --- | --- | --- |
| Referência de velocidade | Potenciômetro | Dashboard MQTT |
| Comando de ligar pelo painel | Rejeitado | Permitido com heartbeat válido |
| Comando de parar pelo painel | Permitido | Permitido |
| Reset do contador pelo painel | Permitido | Permitido |
| Operação sem rede | Controle local permanece disponível | Acionamento remoto é interrompido |

Ao inicializar ou retornar ao modo manual, o operador deve levar o potenciômetro à posição mínima para rearmar o acionamento. A troca de modo para o motor e zera a referência, evitando transferência brusca de controle. No modo remoto, o potenciômetro é ignorado e a referência é recebida pelo MQTT.

### 4.3 Sensor ultrassônico e contagem

O ESP32 gera um pulso de aproximadamente 10 µs em TRIG. O HC-SR04 emite uma onda ultrassônica e informa pelo ECHO o tempo de ida e volta. A distância é calculada por:

$$d_{cm}=\frac{t_{\mu s}\cdot 0{,}0343}{2}$$

No firmware adaptado, duas leituras válidas consecutivas de até 10 cm confirmam a presença e incrementam o contador uma única vez. Duas leituras acima de 14 cm liberam a próxima contagem. A faixa entre os limites implementa histerese, evitando contagens repetidas por pequenas oscilações. O firmware original do ZIP utiliza comparação estrita abaixo de 10 cm.

```mermaid
flowchart TD
    A[Medir distância] --> B{Leitura válida?}
    B -->|Não| C[Informar sensor inválido\nManter estado de presença]
    B -->|Sim| D{Duas leituras até 10 cm?}
    D -->|Sim| E{Objeto já registrado?}
    E -->|Não| F[Incrementar contador\nMarcar presença]
    E -->|Sim| A
    D -->|Não| G{Duas leituras acima de 14 cm?}
    G -->|Sim| H[Liberar próxima contagem]
    G -->|Não| A
    C --> A
    F --> A
    H --> A
```

O HC-SR04 possui faixa nominal aproximada de 2 a 400 cm. Leituras inválidas não rearmam o detector; a telemetria sinaliza `sensor_ok: false` e `distance_cm: null`. A contagem permanece no ESP32 e não depende do dashboard. O reset não faz um objeto que continua sob o sensor ser contado novamente.

### 4.4 Organização concorrente com FreeRTOS

A versão adaptada mantém o controle do motor e a leitura do potenciômetro no `loop()`, enquanto `tarefaSensor()` e `tarefaMQTT()` executam separadamente. O firmware original do ZIP organiza motor e sensor em tarefas próprias e processa MQTT no `loop()`.

A separação reduz a interferência de leituras bloqueantes do ultrassom e de tentativas de conexão MQTT sobre a geração dos passos. Um mutex protege o estado compartilhado entre tarefas. A temporização ainda depende do escalonador, da placa e do simulador: não constitui garantia de tempo real rígido.

## 5. Protocolo MQTT e sua aplicação

### 5.1 O que é MQTT?

MQTT é um protocolo de mensagens leve, padronizado pela OASIS, concebido para comunicação entre dispositivos e aplicações, especialmente em cenários com recursos e largura de banda limitados. Normalmente opera sobre TCP/IP. Diferentemente de um modelo de consulta direta entre dispositivos, utiliza o paradigma **Publish/Subscribe** (publicação e inscrição).

- **Publisher (publicador):** envia uma mensagem associada a um tópico.
- **Subscriber (assinante):** manifesta interesse em um tópico e recebe as mensagens correspondentes.
- **Broker:** recebe as publicações e encaminha as mensagens aos clientes inscritos.
- **Topic (tópico):** endereço lógico hierárquico que identifica o canal da mensagem.
- **Payload:** conteúdo da mensagem. MQTT não obriga um formato específico; neste projeto, utiliza-se JSON para dados e comandos, e texto simples para o status.

Um cliente pode publicar e assinar tópicos simultaneamente. O ESP32 e o dashboard não precisam abrir uma conexão direta entre si: ambos estabelecem conexões com o broker. Isso desacopla a produção e o consumo dos dados, permitindo, por exemplo, acrescentar outro consumidor de telemetria sem alterar a lógica do sensor.

### 5.2 Por que MQTT foi escolhido para a esteira?

| Característica | Aplicação no projeto |
| --- | --- |
| Cabeçalho leve | Comunicação com um microcontrolador e mensagens pequenas |
| Conexão persistente | Publicação periódica sem criar uma conexão a cada leitura |
| Comunicação bidirecional | Telemetria ESP32 → painel e comandos painel → ESP32 |
| Publish/Subscribe | Separação entre aquisição, controle e supervisão |
| Tópicos hierárquicos | Organização por planta, equipamento e finalidade |
| QoS configurável | Escolha do nível de entrega de acordo com a aplicação |
| Last Will | Sinalização de desconexão inesperada |
| Autenticação, ACL e TLS | Controle de acesso e proteção, quando configurados |

MQTT não é um barramento de campo determinístico nem um mecanismo de segurança funcional. No trabalho, é utilizado na camada de supervisão, enquanto o controle de baixo nível permanece no ESP32.

### 5.3 Broker Mosquitto

O Eclipse Mosquitto é o software responsável por implementar o serviço de broker. Durante a simulação, foi utilizado o servidor público `test.mosquitto.org`, na porta 1883. Para a montagem física, foi configurado um broker no computador Ubuntu conectado à rede local.

```mermaid
flowchart LR
    E[ESP32-S3] <-->|Wi-Fi / TCP / MQTT| R[Roteador da rede local]
    R <-->|TCP 1883| B[Mosquitto no computador]
    B <-->|MQTT via Paho| D[Streamlit no computador]
    D <-->|HTTP local| W[Navegador]
```

O endereço do broker é o IP do computador que executa o Mosquitto. `localhost` no ESP32 não representa o computador: aponta para o próprio dispositivo. Na bancada, foi utilizado um endereço IPv4 privado; cada instalação deve substituir esse endereço pelo IP real da máquina hospedeira.

A autenticação da rede Wi-Fi é independente da autenticação do MQTT. O SSID e a senha Wi-Fi dão acesso à rede; o usuário e a senha MQTT identificam o cliente perante o broker.

### 5.4 Estabelecimento da comunicação MQTT

```mermaid
sequenceDiagram
    participant E as ESP32-S3
    participant B as Broker MQTT
    participant D as Dashboard
    E->>B: CONNECT + Client ID + credenciais + Last Will
    B-->>E: CONNACK
    E->>B: SUBSCRIBE /command
    B-->>E: SUBACK
    D->>B: CONNECT
    B-->>D: CONNACK
    D->>B: SUBSCRIBE /state, /ack, /status
    B-->>D: SUBACK
    E->>B: PUBLISH /status online
    E->>B: PUBLISH /state
    B->>D: Telemetria
    D->>B: PUBLISH /command
    B->>E: Comando JSON
    E->>B: PUBLISH /ack
    B->>D: Resultado do comando
```

O pacote `CONNECT` inicia a sessão MQTT; `CONNACK` informa se foi aceita. `SUBSCRIBE` e `SUBACK` estabelecem as inscrições. `PUBLISH` transporta as mensagens. O mecanismo Keep Alive utiliza `PINGREQ` e `PINGRESP` quando necessário para manter/verificar a conexão. `DISCONNECT` permite seu encerramento normal.

No firmware, `PubSubClient` implementa o cliente MQTT e `WiFiClient` fornece o transporte TCP. No dashboard, a biblioteca Paho MQTT mantém a comunicação em uma thread de rede, independente das atualizações da interface Streamlit.

### 5.5 Organização dos tópicos

O tópico base padrão é `planta/esteira01`. Ele deve ser idêntico nos dois clientes.

| Tópico | Publicador | Assinante | QoS | Retido? |
| --- | --- | --- | ---: | --- |
| `planta/esteira01/state` | ESP32 | Dashboard | 0 | Não |
| `planta/esteira01/command` | Dashboard | ESP32 | 0 | Não |
| `planta/esteira01/ack` | ESP32 | Dashboard | 0 | Não |
| `planta/esteira01/status` | ESP32 / broker (Last Will) | Dashboard | 0 | Sim |

O tópico `state` envia a condição da planta; `command` envia solicitações do operador; `ack` confirma o processamento dessas solicitações; `status` informa a disponibilidade da comunicação.

A hierarquia permite ampliar a arquitetura para outros equipamentos usando, por exemplo, `planta/esteira02/state`. O curinga `#` pode ser utilizado por um cliente autorizado para acompanhar todos os subtópicos de uma esteira durante o diagnóstico.

### 5.6 Telemetria: ESP32 → dashboard

A cada 500 ms, o firmware publica um objeto JSON no tópico `/state`.

```json
{
  "session": "abc123",
  "speed_pct": 50,
  "rpm_estimated": 4.0,
  "count": 12,
  "manual_enabled": true,
  "running": true,
  "sensor_ok": true,
  "object_present": false,
  "distance_cm": 30.5
}
```

| Campo | Tipo | Descrição |
| --- | --- | --- |
| `session` | String | Identificador de sessão criado pelo firmware a cada conexão MQTT |
| `speed_pct` | Número de 0 a 100 | Referência de velocidade confirmada |
| `rpm_estimated` | Número não negativo | Rotação estimada pelos passos emitidos |
| `count` | Inteiro não negativo | Total de objetos detectados |
| `manual_enabled` | Booleano | Seleção do modo manual |
| `running` | Booleano | Estado lógico de acionamento |
| `sensor_ok` | Booleano | Existência de leitura ultrassônica válida |
| `object_present` | Booleano | Estado de presença confirmado |
| `distance_cm` | Número ou `null` | Distância medida em centímetros; campo opcional no validador |

O arquivo `mqtt_service.py` valida os tipos, limites e a sessão das mensagens antes de atualizar os indicadores. Mensagens de estado retidas são descartadas para impedir que telemetria antiga habilite comandos.

### 5.7 Comandos: dashboard → ESP32

Quando o operador solicita uma alteração, o dashboard publica em `/command`. O JSON contém um ID único, a sessão da telemetria recente, a ação e seu valor.

```json
{
  "id": "cmd-001",
  "session": "abc123",
  "action": "set_manual",
  "value": false
}
```

| Ação | Valor | Efeito |
| --- | --- | --- |
| `set_manual` | `true` / `false` | Alterna a fonte de controle local/remota |
| `set_speed` | Número de 0 a 100 | Altera a referência no modo remoto |
| `set_running` | `true` / `false` | Solicita acionamento remoto ou parada em ambos os modos |
| `reset_count` | `null` | Zera a contagem |
| `heartbeat` | Não necessário | Informa que o painel continua ativo |

Para acionar remotamente a esteira, o operador desativa o modo manual, aplica uma velocidade e solicita `set_running: true`. O firmware verifica as condições de operação antes de acionar o motor.

### 5.8 Confirmação de comandos (ACK) e identificação de sessão

O ESP32 valida a sessão, verifica os IDs recentes e interpreta a ação. Em seguida publica uma resposta em `/ack`, associada ao ID original:

```json
{
  "id": "cmd-001",
  "result": "aplicado"
}
```

Entre os resultados possíveis estão `aplicado`, `sessão expirada`, `duplicado ignorado`, `rejeitado: modo manual`, `valor inválido`, `painel sem heartbeat` e `comando inválido`.

A identificação de sessão impede que comandos destinados a uma conexão anterior sejam aceitos como comandos atuais. Uma janela dos últimos 16 IDs reduz a execução repetida de mensagens recentes; não representa um histórico permanente ou garantia de entrega exatamente uma vez.

O ACK do projeto é uma confirmação **na camada da aplicação**, diferente dos pacotes de confirmação definidos pelo próprio MQTT. Um ACK positivo informa que o firmware aceitou/processou a solicitação, não que o motor tenha fisicamente girado. O dashboard aguarda até 5 segundos e informa a ausência de confirmação; não realiza retransmissão automática de comandos.

### 5.9 Qualidade de serviço (QoS)

| QoS | Semântica MQTT | Característica |
| ---: | --- | --- |
| 0 | No máximo uma vez | Sem confirmação de entrega MQTT; mensagem pode ser perdida |
| 1 | Pelo menos uma vez | Usa confirmação e pode entregar duplicatas |
| 2 | Exatamente uma vez, na troca MQTT correspondente | Usa um fluxo adicional de confirmação, com maior overhead |

O protótipo utiliza **QoS 0** em todos os tópicos, inclusive os comandos. A telemetria é publicada repetidamente; a perda de uma amostra pode ser compensada por uma atualização posterior. Para comandos, o ACK de aplicação permite identificar a ausência de uma confirmação, mas não elimina a possibilidade de perda. Nem QoS 1 nem QoS 2, isoladamente, garantem a execução física de um comando.

### 5.10 Mensagens retidas, Last Will e disponibilidade

Uma publicação com `retain=true` fica armazenada no broker como a última mensagem retida daquele tópico, sendo entregue a novos assinantes. No projeto, somente o status é retido. Não se retêm comandos, evitando a reentrega de uma ordem antiga de acionamento a um cliente recém-conectado.

Ao conectar, o ESP32 registra um **Last Will and Testament (LWT)** de conteúdo `offline` em `/status`. Após estabelecer a comunicação e a inscrição, publica `online`. Se o broker detectar uma desconexão inesperada, pode publicar o Last Will para informar aos assinantes que o dispositivo perdeu a conexão.

O dashboard também exige telemetria recente: receber um `online` retido, por si só, não prova que a planta está operando.

### 5.11 Heartbeat e comportamento na perda de comunicação

O heartbeat é uma mensagem específica da aplicação, publicada pelo dashboard aproximadamente a cada segundo quando existe telemetria recente. Ele não é o mesmo mecanismo que o Keep Alive do MQTT: o primeiro confirma a atividade do supervisório, enquanto o segundo está relacionado à conexão cliente-broker.

No firmware adaptado, quando o controle é remoto, ausência de heartbeat por mais de 6 segundos ou perda de conexão detectada pelo cliente provoca parada do motor. Reconectar não autoriza automaticamente novo acionamento. O controle manual pode continuar sem a rede.

| Parâmetro | Intervalo configurado |
| --- | ---: |
| Leitura do potenciômetro (firmware adaptado) | 20 ms |
| Pausa entre ciclos do sensor | 65 ms, além do tempo de medição |
| Publicação de telemetria | 500 ms |
| Atualização do dashboard e heartbeat | Aproximadamente 1 s |
| Limite de idade da telemetria | 4 s |
| Prazo de confirmação dos comandos | 5 s |
| Timeout de heartbeat remoto | 6 s |
| Tentativa de reconexão MQTT | Aproximadamente 3 s |
| Keep Alive do cliente embarcado | 10 s |

Esses são parâmetros de software, não garantias de latência ou tempo máximo de parada física. A proteção por heartbeat não substitui uma parada de emergência independente da comunicação.

## 6. Dashboard supervisório
<img width="1914" height="958" alt="image" src="https://github.com/user-attachments/assets/d92d1de3-95bf-4fa3-8fee-c3a15805b0ab" />
<img width="1925" height="899" alt="image" src="https://github.com/user-attachments/assets/ed31c0f4-3ca8-4c24-b792-c5743e26875c" />



O dashboard foi desenvolvido em **Python com Streamlit**, utilizando Paho MQTT para a troca de mensagens, Pandas para organizar o histórico e um componente HTML/JavaScript local para o velocímetro interativo.

A interface apresenta:

- **Velocidade estimada:** rotação em RPM calculada pelo firmware.
- **Objetos contados:** total acumulado no ESP32.
- **Potência de velocidade:** nome adotado no painel para o percentual de referência, não uma medição de potência elétrica em watts.
- **Distância do sensor:** leitura em centímetros e aviso de falha quando inválida.
- **Representação da esteira:** correia e roletes animados conforme a RPM estimada; objeto ilustrativo quando detectado.
- **Controles de operação:** alternância manual/remoto, velocímetro de ajuste, aplicação da velocidade, ligar, parar e reset com confirmação.
- **Histórico:** gráfico das amostras recentes de velocidade (até 300 registros em memória).
- **Estado da comunicação:** indicador de conexão, alertas de telemetria desatualizada e resultados dos comandos.

O painel dispõe de um modo **Demonstração**, com dados fictícios e sem acionamento de equipamentos, e um modo **MQTT / ESP32-S3**, com dados provenientes do broker. O velocímetro de leitura exibe o percentual confirmado pelo ESP32; o velocímetro de controle permite selecionar uma nova referência no modo remoto.

A aplicação bloqueia os controles quando não há telemetria recente, evitando a impressão de que a planta está disponível durante uma interrupção da comunicação. A animação é ilustrativa: um único HC-SR04 não rastreia a posição de objetos ao longo da correia.

## 7. Estrutura do projeto

Estrutura do ZIP do supervisório:

```text
esteira-scada/
├── app.py                       # Interface Streamlit
├── mqtt_service.py              # Cliente MQTT, validação, comandos e ACK
├── visuals.py                   # Indicadores e representação da esteira
├── requirements.txt             # Dependências da aplicação
├── requirements-test.txt        # Dependências de teste
├── mosquitto-bancada.conf        # Exemplo para bancada isolada
├── LEIA-ME.txt                   # Instruções originais
├── VALIDACAO.txt                 # Registro de validações anteriores
├── .streamlit/
│   └── config.toml
├── speed_dial/
│   └── index.html                # Velocímetro interativo
├── firmware/
│   └── esteira/
│       ├── esteira.ino           # Firmware original
│       └── config.h              # Wi-Fi, MQTT e parâmetros
└── tests/
    └── test_dashboard.py
```

Além do ZIP, o trabalho possui o circuito `motor_esteira.ckt` e a variante `esteira_mqtt_cirkit.ino`, adaptada para o Cirkit Designer. Recomenda-se adicionar esses arquivos ao repositório, mantendo a versão original e a variante identificadas separadamente. Este README pode ser colocado na raiz do repositório.

## 8. Instalação e execução

### 8.1 Pré-requisitos

- Python 3.11 ou superior (recomendação da documentação original).
- Arduino IDE com pacote de placas ESP32 da Espressif.
- Bibliotecas Arduino `PubSubClient` 2.8 e `ArduinoJson` 7.x.
- Cirkit Designer para simulação ou ESP32-S3 físico e componentes da bancada.
- Broker MQTT acessível aos dois clientes.

### 8.2 Executar o dashboard

No terminal, dentro da pasta `esteira-scada` (ajuste o caminho conforme a organização do repositório):

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Acesse <http://localhost:8501>. O modo demonstração permite conhecer a interface antes de conectar o hardware.

### 8.3 Simulação no Cirkit Designer

1. Abra o circuito e complete as conexões de alimentação e do trimmer.
2. Copie a variante `esteira_mqtt_cirkit.ino` para o editor de código e configure as bibliotecas necessárias.
3. Utilize as configurações abaixo, com um tópico base exclusivo para evitar colisões com outros usuários do broker público.
4. Inicie a simulação, abra o monitor serial (115200 baud) e confirme a conexão MQTT.
5. No dashboard, selecione `MQTT / ESP32-S3`, preencha os mesmos parâmetros do broker e clique em Conectar.
6. Leve o potenciômetro ao mínimo para rearmar. Aumente a velocidade, aproxime o alvo virtual do sensor para menos de 10 cm, aguarde a detecção e afaste-o para mais de 14 cm.

| Parâmetro | Simulação |
| --- | --- |
| SSID | `CirkitWifi` |
| Senha Wi-Fi | Vazia |
| Broker | `test.mosquitto.org` |
| Porta | `1883` |
| Usuário e senha MQTT | Vazios |
| TLS | Desativado nessa configuração de teste |
| Tópico base | `planta/esteira01` (padrão; alterar nos dois clientes para uso público) |

**O broker público deve ser usado somente para simulação.** Qualquer pessoa pode tentar publicar nos tópicos desse ambiente não autenticado.

### 8.4 Broker local no Ubuntu para a bancada física

Instale o Mosquitto e os clientes de linha de comando:

```bash
sudo apt update
sudo apt install mosquitto mosquitto-clients
hostname -I
```

Crie um usuário MQTT. Utilize `-c` apenas na primeira criação do arquivo, pois sobrescreve o conteúdo existente:

```bash
sudo mosquitto_passwd -c /etc/mosquitto/passwd esteira
```

Para atualizar um usuário existente, execute sem `-c`. Escolha uma senha exclusiva e não a inclua no GitHub.

Crie `/etc/mosquitto/conf.d/esteira.conf`, substituindo o IP ilustrativo pelo IPv4 local do computador:

```conf
listener 1883 192.168.1.100
allow_anonymous false
password_file /etc/mosquitto/passwd
```

Garanta que o serviço Mosquitto consiga ler o arquivo de senhas sem torná-lo público. Ajuste o proprietário/grupo e as permissões de acordo com a versão e o usuário do serviço. Reinicie e verifique:

```bash
sudo systemctl restart mosquitto
sudo systemctl status mosquitto
sudo ss -ltnp | grep 1883
```

O listener deve estar disponível no IP local, e não apenas em `127.0.0.1`. Se necessário, verifique o firewall e o isolamento entre clientes Wi-Fi. Não encaminhe a porta 1883 para a internet. Esta configuração sem TLS destina-se apenas a uma rede de bancada privada e isolada.

### 8.5 Configurar o firmware físico

Abra `firmware/esteira/esteira.ino` e edite `config.h`, ou edite o bloco inicial da variante adaptada. Exemplo para a variante:

```cpp
const char* ssid = "NOME_DA_REDE_2G";
const char* password = "SENHA_DO_WIFI";
const char* mqtt_server = "192.168.1.100"; // Substituir pelo IP do broker
const uint16_t mqtt_port = 1883;
const char* BASE_TOPIC = "planta/esteira01";
const char* mqtt_user = "esteira";
const char* mqtt_pass = "SENHA_MQTT";
```

Selecione `ESP32S3 Dev Module` ou a variante correspondente à placa, grave o firmware e abra o monitor serial em 115200 baud. O ESP32-S3 deve estar em uma rede Wi-Fi de 2,4 GHz com acesso ao broker. O computador pode usar outra banda desde que exista conectividade entre os clientes da rede local.

No dashboard, informe o mesmo host, porta e tópico base, além de credenciais MQTT válidas. Para o exemplo TCP/1883, mantenha TLS desmarcado. Não confunda a senha do Wi-Fi com a senha do broker.

### 8.6 Testar a comunicação pelo terminal

Em um terminal Bash, leia a senha sem gravá-la literalmente no comando:

```bash
read -r -s -p "Senha MQTT: " MQTT_PASS; echo
mosquitto_sub -h 192.168.1.100 -p 1883 \
  -u esteira -P "$MQTT_PASS" \
  -t 'planta/esteira01/#' -v -d
```

Substitua o IP pelo endereço real. A senha pode ficar visível a processos locais autorizados durante a execução do cliente; a porta 1883 também não criptografa a transmissão. Após terminar, use `unset MQTT_PASS`.

Com o firmware conectado, o terminal deverá receber o status e os JSONs de telemetria. O diagnóstico pode ser feito sem o dashboard:

| Resultado | Interpretação |
| --- | --- |
| `CONNACK (0)` e `SUBACK` | Broker aceitou a conexão e respondeu à inscrição |
| `CONNACK (5)` | Conexão não autorizada; verificar credenciais e política do broker |
| `Connection refused` | Serviço/listener indisponível ou conexão rejeitada |
| Conectado, mas sem mensagens | Verificar tópico, publicação do ESP32, rede Wi-Fi e permissões |
| Terminal recebe `/state`, painel não | Verificar host, TLS, credenciais, tópico base e validação JSON no painel |

Para o broker público de simulação, remova os argumentos de autenticação e use o host público e o tópico exclusivo escolhido. Não publique comandos de teste sobre uma máquina física em operação.

## 9. Testes e validação

### 9.1 Testes automatizados do supervisório

```bash
python -m pip install -r requirements-test.txt
python -m pytest tests -q
```

O registro `VALIDACAO.txt` do ZIP informa nove testes aprovados em execuções anteriores, abrangendo seis casos de rejeição de telemetria inválida, fluxo de controle em demonstração, bloqueio dos comandos offline e comunicação com um broker de teste real por meio de clientes Python. Os testes incluem confirmação de comandos, timeout e rejeição de estado retido.

O teste automatizado MQTT utiliza um broker AMQTT e um cliente Python que representa o dispositivo. Portanto, não comprova a temporização do motor ou o funcionamento do firmware na placa física.

### 9.2 Roteiro de validação integrada

| Teste | Resultado esperado |
| --- | --- |
| Potenciômetro mínimo e depois 50% | Motor rearma e recebe referência manual |
| Alvo próximo de 5 cm, mantido imóvel | Contador aumenta apenas uma vez |
| Alvo retirado para mais de 14 cm e aproximado novamente | Nova contagem após confirmação |
| Seleção do modo remoto e aplicação de velocidade | Potenciômetro deixa de definir a referência |
| Acionamento remoto com heartbeat válido | Motor é autorizado a girar |
| Parada remota | Bobinas desenergizadas; ACK e estado atualizados |
| Reset do contador | Contagem retorna a zero sem recontar objeto ainda presente |
| Perda de comunicação em modo remoto | Acionamento interrompido pelo mecanismo local |
| Telemetria inválida ou ausente | Painel sinaliza o problema e bloqueia quando os dados deixam de ser recentes |

### 9.3 Evidências e estado da validação

- A simulação no Cirkit Designer apresentou o motor em movimento e a mensagem `MQTT conectado!` no console.
- O terminal Ubuntu recebeu publicações periódicas de `planta/esteira01/state` provenientes da simulação, evidenciando o fluxo de telemetria pelo broker público.
- Na migração para a bancada física, o Mosquitto foi configurado para escutar no IPv4 local e houve autenticação bem-sucedida no terminal (`CONNACK (0)` e `SUBACK`) antes de uma redefinição de credenciais. A autenticação após a redefinição ainda precisava ser corrigida nos últimos registros da conversa.
- A gravação do firmware no ESP32-S3 físico foi apresentada como concluída na Arduino IDE. A operação física completa, a comunicação bidirecional com o painel e o comportamento mecânico ainda precisam de confirmação experimental.

Os testes registrados acima não foram reexecutados para a elaboração deste README. Não se declara validação física completa nem certificação industrial.

## 10. Segurança e limitações

O sistema representa um protótipo acadêmico. A comunicação MQTT e a parada por software são mecanismos de controle supervisório, não mecanismos certificados de segurança de máquinas.

- Utilize broker privado, credenciais fortes, ACL por tópico e TLS com certificado validado em uma implantação que necessite proteção. Configure permissões de publicação e assinatura de acordo com o papel de cada cliente.
- O firmware atual usa `WiFiClient` sem TLS. Para TLS no ESP32, é necessário adaptar para `WiFiClientSecure`, validar a autoridade certificadora e configurar o listener TLS do broker (normalmente porta 8883). O dashboard já oferece a opção TLS.
- Não publique senhas reais no código ou nos logs do GitHub. Separe credenciais em arquivo local ignorado pelo Git ou use placeholders. Troque qualquer senha que tenha sido exposta.
- Use uma parada de emergência física independente do ESP32, do Wi-Fi, do MQTT e do dashboard para equipamentos que possam causar riscos.
- A velocidade máxima de 8 RPM é uma referência inicial; não é uma especificação universal nem uma medição do eixo.
- A contagem é volátil e depende da geometria, do espaçamento dos objetos e do intervalo de medição; objetos muito próximos ou rápidos podem não ser distinguidos.
- A falha do sensor gera indicação no painel, mas não provoca parada automática na versão atual.
- O sistema não implementa arbitragem entre múltiplos operadores; utilize uma sessão de controle por vez.

**Trabalhos futuros:** integrar o alarme sonoro e a parada automática após o limite de objetos, publicar o motivo do bloqueio via MQTT, adicionar reset físico com rearme seguro, calibrar a velocidade com encoder, persistir contagens e histórico, e ampliar o supervisório para múltiplas esteiras. O alarme e a parada no 20º/21º objeto foram discutidos em versões experimentais, mas não fazem parte do firmware integrado e do contrato atual do dashboard.

## 11. Conclusão

O projeto demonstra como integrar dispositivos de campo, controle embarcado e supervisão por meio de uma arquitetura baseada em MQTT. O ESP32-S3 realiza a aquisição e o acionamento local; o Mosquitto distribui as mensagens; e o Streamlit transforma a telemetria em informações operacionais e disponibiliza comandos remotos.

O protocolo MQTT é o elemento central da integração: permite separar o controle físico da visualização, organizar mensagens por tópicos, estabelecer comunicação bidirecional e detectar problemas de disponibilidade. A utilização de JSON, identificação de sessão, ACK de aplicação, Last Will e heartbeat complementa a comunicação e permite ao operador acompanhar o estado lógico da planta.

A arquitetura pode ser ampliada para outros dispositivos de uma rede industrial, preservando a responsabilidade do controlador local e acrescentando novos assinantes, indicadores ou equipamentos de forma modular.

## Referências técnicas

- [MQTT — especificação OASIS 3.1.1](https://docs.oasis-open.org/mqtt/mqtt/v3.1.1/os/mqtt-v3.1.1-os.html)
- [Eclipse Mosquitto — documentação](https://mosquitto.org/documentation/)
- [Mosquitto — broker público de testes](https://test.mosquitto.org/)
- [PubSubClient — referência da biblioteca](https://pubsubclient.knolleary.net/api)
- [Eclipse Paho MQTT Python — documentação](https://eclipse.dev/paho/files/paho.mqtt.python/html/client.html)
- [Streamlit — atualização por fragmentos](https://docs.streamlit.io/develop/api-reference/execution-flow/st.fragment)
- [Espressif — ESP32-S3-DevKitC-1](https://docs.espressif.com/projects/esp-idf/en/v5.2.1/esp32s3/hw-reference/esp32s3/user-guide-devkitc-1.html)
- [ArduinoJson](https://arduinojson.org/)
- Documentação original do projeto: `LEIA-ME.txt`, `VALIDACAO.txt` e código-fonte do supervisório e dos firmwares.
