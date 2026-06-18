# Volante Háptico — Simulador de Atuador

API **Django + DRF** que simula um **dispositivo do carro: a vibração do
volante**. Faz par com o
[driver-fatigue-detector](https://github.com/LuisHernandez1999/driver-fatigue-detector):
quando o detector captura um evento de fadiga, ele publica o evento (webhook
HTTP) apontando para esta API, que traduz a **severidade** em
**intensidade / padrão / frequência de vibração** e exibe tudo num cockpit web
com o ícone do volante tremendo em tempo real.

---

## O que faz

- Recebe eventos de fadiga (`POST /api/events`) — exatamente o payload que o
  `HttpWebhookSink` do detector já envia.
- Converte `severity` → parâmetros físicos do atuador por **regra de domínio
  pura** (`domain/vibration.py`).
- Mantém um **estado de dispositivo singleton** + histórico de eventos.
- Aplica **TTL**: se o detector parar de enviar, o volante "esfria" sozinho e
  volta ao repouso (tolerância a falhas, sem job de background).
- Serve um **cockpit web** (preto + neon, volante animado) que faz polling
  (~700 ms) e treme conforme a intensidade.

```mermaid
flowchart LR
    DET["Detector de fadiga<br/>HttpWebhookSink"] -- "POST /api/events<br/>(severity, ear, mar, frames…)" --> SVC["services.process_fatigue_event"]
    SVC -- "severidade → intensidade<br/>+ padrão + frequência" --> ST[("SteeringDeviceState<br/>(singleton)")]
    FE["Frontend (cockpit)"] -- "GET /api/device/state<br/>polling ~700ms" --> ST
    ST --> VIB["🛞 volante vibra<br/>(preto + neon azul/vermelho)"]
```

---

## Arquitetura — Clean Architecture em pacotes por camada

A regra de dependência aponta sempre **para dentro**: `interfaces → application
→ infrastructure → domain`. O `domain/` é o núcleo puro (testável sem banco, sem
Django, sem HTTP).

```mermaid
flowchart TD
    subgraph IF["interfaces/ — Interface Adapters (HTTP/JSON/DRF)"]
        SER["serializers"]
        VIEW["views (APIViews finas + DashboardView)"]
        URL["urls (app_name = steering)"]
    end
    subgraph APP["application/ — Use Cases"]
        SVC["services (ESCRITA · @transaction.atomic)"]
        SEL["selectors (LEITURA)"]
    end
    subgraph INF["infrastructure/ — Frameworks & Drivers"]
        MOD["models (FatigueEvent + SteeringDeviceState)"]
        ADM["admin"]
    end
    subgraph DOM["domain/ — núcleo puro (só stdlib)"]
        EN["enums (Severity · VibrationPattern · EventType)"]
        VIB["vibration (intensity/freq/pattern + TTL + VibrationProfile)"]
    end
    SHA["shared/ — utils puros (coerção de tipos)"]

    IF --> APP
    IF --> MOD
    APP --> INF
    APP --> DOM
    INF --> DOM
    SHA -.transversal.-> APP
```

> **Nota sobre Django.** Em Clean Architecture "de manual" a aplicação falaria
> com um repositório abstrato. Aqui é idiomático os casos de uso usarem o ORM
> direto, então `application` e `interfaces` referenciam `infrastructure.models`.
> O que **importa de verdade** está preservado: o `domain/` é 100% puro. ADRs e
> detalhes em **[ARCHITECTURE.md](ARCHITECTURE.md)**.

---

## Fluxo de uma requisição

### (a) Detector envia um evento

```mermaid
sequenceDiagram
    participant D as Detector
    participant V as views.IngestEventView
    participant S as services.process_fatigue_event
    participant Dom as domain.vibration
    participant DB as infrastructure.models
    D->>V: POST /api/events {severity, ear, mar, frames…}
    V->>V: ApiKeyMixin (401 se X-API-Key inválida)
    V->>V: IncomingEventSerializer (400 se inválido)
    V->>S: payload validado
    S->>Dom: build_profile() → VibrationProfile (PURO)
    S->>DB: FatigueEvent.create() + SteeringDeviceState.save()
    S-->>V: estado atualizado
    V-->>D: 202 Accepted {device: {severity, intensity, frequency_hz, pattern…}}
```

### (b) Frontend faz polling para animar

```mermaid
flowchart LR
    JS["cockpit (JS, ~700ms)"] --> GET["GET /api/device/state"]
    GET --> SEL["selectors.get_device_state"]
    SEL --> TTL{"is_stale?<br/>(sem evento > TTL)"}
    TTL -- sim --> DECAY["severity→normal · intensity→0<br/>(decaimento)"]
    TTL -- não --> EFF["valores efetivos"]
    DECAY --> OUT["200 OK"]
    EFF --> OUT
    OUT --> ANIM["JS seta --amp / --glow / animation-duration → 🛞 treme"]
```

---

## Modelo de vibração (`domain/vibration.py`)

| Severidade | Intensidade | Padrão | Frequência do motor |
|------------|-------------|--------|---------------------|
| `normal`   | 0.0 | desligado | 0 Hz |
| `warning`  | 0.35 → 0.55 | pulsado | ~24–35 Hz |
| `alert`    | 0.75 → 1.0 | contínuo | ~49–55 Hz |

Dentro de *warning/alert*, a intensidade **escala com `consecutive_frames`**
(quanto mais tempo o motorista está mal, mais forte o volante treme), saturando
em `SATURATION_FRAMES = 40`. A frequência é interpolada pela intensidade.

---

## Como rodar

```bash
cd volante_api
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver 8001
```

Abra **http://127.0.0.1:8001/** para o cockpit. Os botões *Normal / Atenção /
Alerta / Reset* simulam eventos sem precisar do detector.

---

## Rodar os dois juntos (end-to-end, de verdade)

Aqui a câmera detecta a fadiga e o **volante vibra no cockpit** sem nenhum
mock — o detector posta cada evento real nesta API. São **dois processos**, cada
um num terminal:

```mermaid
flowchart LR
    CAM([webcam]) --> DET["Terminal 1 · driver-fatigue<br/>(detecção facial)"]
    DET -- "POST /api/events<br/>X-API-Key" --> API["Terminal 2 · volante_api<br/>:8001"]
    API --> COCK["Browser · cockpit :8001<br/>🛞 vibra em tempo real"]
```

### Pré-requisitos

- Os **dois repositórios** clonados lado a lado:
  - [`driver-fatigue-detector`](https://github.com/LuisHernandez1999/driver-fatigue-detector)
  - [`volante_api`](https://github.com/LuisHernandez1999/volante_api) (este)
- Detector instalado: dentro dele, `pip install -e ".[dev,fuzzy]"`.
- Volante instalado: dentro dele, `pip install -r requirements.txt`.

### Passo 1 — suba o volante (Terminal 1)

Use a **mesma chave** nos dois lados pra autenticar o webhook (opcional em dev,
mas é assim que funciona de verdade):

```bash
cd volante_api
export STEERING_API_KEY=segredo123        # Windows PowerShell: $env:STEERING_API_KEY="segredo123"
python manage.py migrate
python manage.py runserver 8001
```

Abra **http://127.0.0.1:8001/** — o cockpit fica em repouso, esperando eventos.

### Passo 2 — suba o detector apontando pro volante (Terminal 2)

```bash
cd driver-fatigue-detector
export DRIVER_FATIGUE_WEB__API_KEY=segredo123    # MESMA chave do volante
driver-fatigue run --dashboard http://127.0.0.1:8001
```

O detector passa a postar cada evento em `http://127.0.0.1:8001/api/events` com o
header `X-API-Key`, que o volante valida contra `STEERING_API_KEY`.

> **Sem câmera agora?** Use um vídeo:
> `driver-fatigue run --dashboard http://127.0.0.1:8001 --source file:tests/fixtures/test_sonolency.mp4`

### Passo 3 — teste

Fique com o cockpit (`:8001`) aberto e **feche os olhos / boceje** na frente da
câmera por ~2 s. Quando o detector confirma a fadiga, ele dispara o evento e o
🛞 **começa a tremer** (azul em *warning*, vermelho em *alert*); a intensidade
sobe quanto mais tempo você fica de olho fechado. Ao voltar ao normal — ou se o
detector parar de enviar por mais de `STEERING_EVENT_TTL_SECONDS` (6 s) — o
volante esfria sozinho.

### Caminho alternativo (webhook genérico via YAML)

Se preferir não usar o modo `--dashboard`, configure o `HttpWebhookSink` do
detector direto:

```yaml
# config do detector
sinks: [sound, log, http]
http_webhook:
  url: http://127.0.0.1:8001/api/events
```

### Não funcionou? Checklist rápido

| Sintoma | Causa provável |
|---------|----------------|
| Cockpit não treme | Detector não está postando — confira a URL `:8001/api/events` |
| `401` no log do detector | `STEERING_API_KEY` ≠ `DRIVER_FATIGUE_WEB__API_KEY` |
| `400` no volante | Payload sem `severity`/`event` válido |
| Treme e trava | Normal: depois do TTL (6 s sem eventos) ele volta ao repouso |

Para inspecionar sem a câmera, simule um evento e leia o estado:

```bash
curl -X POST http://127.0.0.1:8001/api/device/simulate \
  -H "X-API-Key: segredo123" -H "Content-Type: application/json" \
  -d '{"severity":"alert","consecutive_frames":35}'

curl http://127.0.0.1:8001/api/device/state        # deve mostrar intensity > 0
```

---

## Endpoints

| Método | Rota | Descrição |
|--------|------|-----------|
| `POST` | `/api/events` | Recebe um evento do detector e aciona o volante. |
| `GET`  | `/api/device/state` | Estado atual do volante (alvo do polling, valores efetivos pós-TTL). |
| `GET`  | `/api/events/history?limit=N` | Últimos eventos recebidos. |
| `POST` | `/api/device/simulate` | Gera evento sintético (`{severity, consecutive_frames}`). |
| `POST` | `/api/device/reset` | Força o volante para repouso. |
| `GET`  | `/api/health` | Liveness. |
| `GET`  | `/` | Cockpit (dashboard). |

### Payload aceito em `POST /api/events`

```json
{
  "event": "fatigue_alert",
  "severity": "alert",
  "ear": 0.14, "mar": 0.72,
  "consecutive_frames": 35,
  "frame_index": 1200,
  "timestamp": 42.5
}
```

`event` pode ser `fatigue_alert`, `fatigue_recovery` ou `state`. Campos extras
(ex.: `quality_ok`, `calibrating`) são preservados em `raw` para auditoria.

---

## Estrutura

```
volante_api/
├── config/                     projeto Django (settings, urls → interfaces.urls)
├── steering/                   app organizado em pacotes por camada
│   ├── domain/                 ◄── NÚCLEO PURO (sem Django)
│   │   ├── enums.py            Severity, VibrationPattern, EventType (StrEnum)
│   │   └── vibration.py        regras puras: severidade → intensidade/freq/padrão + TTL
│   ├── application/            ◄── USE CASES
│   │   ├── services.py         ESCRITA (process_fatigue_event, simulate, reset)
│   │   └── selectors.py        LEITURA (get_device_state, recent_events)
│   ├── infrastructure/         ◄── FRAMEWORKS & DRIVERS
│   │   ├── models.py           FatigueEvent (histórico) + SteeringDeviceState (singleton)
│   │   └── admin.py            Django admin
│   ├── interfaces/             ◄── INTERFACE ADAPTERS
│   │   ├── serializers.py      fronteira de I/O (DRF)
│   │   ├── views.py            APIViews finas + DashboardView + ApiKeyMixin
│   │   └── urls.py             rotas (app_name = "steering")
│   ├── shared/utils.py         helpers genéricos de coerção (puros)
│   ├── models.py / admin.py    shims (convenção Django → infrastructure)
│   ├── tests/                  testes por camada (domain/application/interfaces)
│   └── templates/steering/dashboard.html   cockpit (preto + neon, volante animado)
├── ARCHITECTURE.md             documentação detalhada da arquitetura
├── requirements.txt            Django 5.2 + DRF 3.16
└── .env.example
```

---

## Segurança

Defina `STEERING_API_KEY` (env) para exigir o header `X-API-Key` nos POSTs
sensíveis — compatível com o `DRIVER_FATIGUE_WEB__API_KEY` do detector. Sem a
variável, a API fica aberta (modo dev). `STEERING_EVENT_TTL_SECONDS` (default 6 s)
controla o decaimento do volante.

## Testes

```bash
python manage.py test steering        # testes por camada (domain/application/interfaces)
```
