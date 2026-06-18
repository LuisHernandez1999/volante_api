# Arquitetura — Volante Háptico (API Django)

API Django + DRF que simula um **atuador do carro: a vibração do volante**.
Recebe os eventos de fadiga do
[driver-fatigue-detector](https://github.com/LuisHernandez1999/driver-fatigue-detector)
(via webhook HTTP) e os traduz em estado de vibração, exibido num cockpit web
em tempo real (polling).

Este documento descreve a organização **em pacotes por camada** (Clean
Architecture), a **regra de dependência** que a sustenta, e o fluxo de uma
requisição.

---

## 1. Princípio: dependências apontam para dentro

A ideia central de Clean Architecture é uma só: **as dependências apontam para
dentro, em direção às regras de negócio puras.** O framework, o banco e o HTTP
são detalhes na borda que dependem do núcleo — nunca o contrário.

Cada camada virou um **pacote Python** dentro do app `steering`:

```
                ┌──────────────────────────────────────────────┐
   mais         │  interfaces/   (Interface Adapters)           │
   externo      │  serializers · views · urls                  │   HTTP / JSON / DRF
                │      │ depende de                             │
                │      ▼                                        │
                │  application/  (Use Cases)                    │
                │  services (escrita) · selectors (leitura)     │   orquestração
                │      │ depende de                             │
                │      ▼                                        │
                │  infrastructure/  (Frameworks & Drivers)      │
                │  models · admin   (Django ORM)                │   persistência
                │      │ depende de                             │
                │      ▼                                        │
   mais         │  domain/   (Enterprise Business Rules)        │
   interno      │  enums · vibration       ◄───────────────────┼── NÚCLEO PURO
                │  (sem Django, sem I/O)                        │   (não depende de nada)
                └──────────────────────────────────────────────┘
                  shared/  (utils puros) — transversal, usável por qualquer camada
```

**Regra de dependência (resumo dos imports reais):**

```
domain/         ──►  (nada)                       # núcleo puro: só Python stdlib
shared/         ──►  (nada)                       # helpers puros
infrastructure/ ──►  domain                       # ORM consome enums/regras do domínio
application/    ──►  domain, infrastructure, shared
interfaces/     ──►  application, infrastructure(models), shared
config/urls     ──►  interfaces
```

> **Nota honesta sobre Django.** Na Clean Architecture "de manual", a camada de
> aplicação não dependeria da infraestrutura: ela falaria com um *repositório*
> abstrato (porta), implementado fora. Em Django é idiomático os casos de uso
> usarem o ORM diretamente (`models`), então `application` e `interfaces`
> referenciam `infrastructure.models`. O ganho de pureza total não compensa a
> cerimônia de um repositório aqui — mas o que **importa de verdade** está
> preservado: o `domain/` é 100% puro e não conhece Django, banco nem HTTP.

---

## 2. As camadas, uma a uma

### `domain/` — núcleo puro (Enterprise Business Rules)

O coração testável. Não importa Django, ORM nem HTTP.

| Arquivo | Conteúdo |
|---------|----------|
| `domain/enums.py` | `Severity`, `VibrationPattern`, `EventType` como `StrEnum` — **fonte da verdade** dos valores. |
| `domain/vibration.py` | Regras puras: `build_profile`, `intensity_for`, `frequency_for`, `pattern_for`, `message_for`, `normalize_severity`, `coerce_event_type`, `cooled_down` (TTL), e o value object `VibrationProfile`. |
| `domain/__init__.py` | Reexporta a API pública (`from steering import domain; domain.build_profile(...)`). |

### `infrastructure/` — Frameworks & Drivers (persistência)

Detalhes técnicos substituíveis. Depende do `domain`.

| Arquivo | Conteúdo |
|---------|----------|
| `infrastructure/models.py` | `FatigueEvent` (histórico) e `SteeringDeviceState` (singleton). Consome as enums do domínio; adiciona rótulos pt-BR e colunas. As propriedades `is_stale`/`effective_*` **delegam** a regra a `domain.cooled_down`. |
| `infrastructure/admin.py` | Registro no Django admin. |

### `application/` — Use Cases (regras da aplicação)

Orquestra domínio + persistência. Não conhece HTTP.

| Arquivo | Conteúdo |
|---------|----------|
| `application/services.py` | **Escrita** (`@transaction.atomic`): `process_fatigue_event`, `simulate_event`, `reset_device`. Única camada que muda estado. |
| `application/selectors.py` | **Leitura**: `get_device_state`, `recent_events`. |

### `interfaces/` — Interface Adapters (HTTP)

Traduz HTTP/JSON ↔ casos de uso. Sem regra de negócio.

| Arquivo | Conteúdo |
|---------|----------|
| `interfaces/serializers.py` | Validação/formato (DRF): `IncomingEventSerializer`, `SteeringDeviceStateSerializer`, `FatigueEventSerializer`, `SimulateSerializer`. |
| `interfaces/views.py` | Controllers finos (DRF) + `DashboardView` + `ApiKeyMixin`. |
| `interfaces/urls.py` | Roteamento (`app_name = "steering"`). |

### `shared/` — transversal

`shared/utils.py`: coerção defensiva de tipos (`coerce_float`, `coerce_int`,
`clamp`). Puro, sem domínio nem Django.

### Shims na raiz (exigência do Django)

O Django auto-importa `<app>.models` e `<app>.admin`. Como as definições reais
foram para `infrastructure/`, mantemos dois shims finos que apenas reexportam:

- `steering/models.py` → `from steering.infrastructure.models import *`
- `steering/admin.py` → `from steering.infrastructure.admin import *`

Isso registra os modelos e os admins, e mantém `from steering.models import X`
funcionando. As migrações continuam em `steering/migrations/` (o `app_label`
permanece `steering`).

---

## 3. Fluxo de uma requisição

### (a) Detector envia um evento de fadiga

```
POST /api/events  {event, severity, ear, mar, consecutive_frames, ...}
   │
   ▼  interfaces/
views.IngestEventView
   ├─ ApiKeyMixin._check_api_key()              # 401 se X-API-Key inválida
   ├─ IncomingEventSerializer(...).is_valid()   # 400 se tipo inválido
   │
   ▼  application/
services.process_fatigue_event(payload)         # @transaction.atomic
   │      ▼  domain/
   │   coerce_event_type · normalize_severity · build_profile()  → VibrationProfile (PURO)
   │      ▼  infrastructure/
   │   FatigueEvent.objects.create(...)          # histórico
   │   SteeringDeviceState.load().save(...)      # singleton + total_alerts
   ▼  interfaces/
SteeringDeviceStateSerializer(state).data        # valores efetivos
   ▼
202 Accepted  {status, device:{severity, intensity, frequency_hz, pattern, ...}}
```

### (b) Frontend faz polling para animar

```
GET /api/device/state  (a cada ~700ms)
   ▼  interfaces/  →  application/selectors.get_device_state()  →  infrastructure/models
   ▼  interfaces/serializers
        └─ se is_stale (sem eventos > TTL): severity→normal, intensity→0  (decaimento)
   ▼
200 OK → o JS seta --amp / --glow / animation-duration → 🛞 volante treme
```

---

## 4. O modelo de vibração (regra de domínio)

`severity` (do detector) → parâmetros físicos do atuador:

| Severidade | Intensidade | Padrão | Frequência do motor |
|------------|-------------|--------|---------------------|
| `normal`   | 0.0 | desligado | 0 Hz |
| `warning`  | 0.35 → 0.55 | pulsado | ~24–35 Hz |
| `alert`    | 0.75 → 1.0 | contínuo | ~49–55 Hz |

Dentro de *warning/alert*, a intensidade **escala com `consecutive_frames`**
(quanto mais tempo o motorista está mal, mais forte o volante treme), saturando
em `SATURATION_FRAMES = 40`. A frequência é interpolada entre `FREQ_MIN_HZ` e
`FREQ_MAX_HZ` pela intensidade.

**Regra de TTL (`cooled_down`).** Se o volante está vibrando mas o detector
parou de enviar eventos por mais de `STEERING_EVENT_TTL_SECONDS` (default 6s), o
estado *efetivo* volta a repouso — tolerância a falhas, sem job de background.

---

## 5. Decisões de arquitetura (mini-ADRs)

1. **Uma camada = um pacote.** `domain`, `application`, `infrastructure`,
   `interfaces`, `shared`. A estrutura de pastas comunica a arquitetura.
2. **Núcleo puro isolado em `domain/`.** Testável com `SimpleTestCase` (sem
   banco) e reusável fora de uma request.
3. **`StrEnum` como fonte da verdade; rótulos pt-BR na infraestrutura.**
4. **services (escrita) × selectors (leitura).** Efeitos colaterais explícitos.
5. **Estado efetivo (pós-TTL) calculado na leitura.** O frontend nunca vê estado travado.
6. **Shims de `models`/`admin`.** Conciliam Clean Architecture com a convenção
   de auto-discovery do Django, sem duplicar lógica.
7. **Pragmatismo sobre dogma.** Sem repositório abstrato: os casos de uso usam o
   ORM direto (idiomático em Django), enquanto a pureza fica onde rende mais — no domínio.

---

## 6. Estratégia de testes (espelha as camadas)

```
steering/tests/
├── test_domain.py        SimpleTestCase — regras puras, sem banco (rápido)
├── test_application.py   TestCase — services, selectors, TTL
└── test_interfaces.py    APITestCase — fluxo HTTP fim-a-fim (DRF)
```

```bash
python manage.py test steering        # 21 testes
```

---

## 7. Estrutura de arquivos

```
volante_api/
├── config/                       projeto Django (settings, urls → interfaces.urls)
└── steering/
    ├── domain/                   ◄── NÚCLEO PURO (sem Django)
    │   ├── enums.py              Severity, VibrationPattern, EventType (StrEnum)
    │   └── vibration.py          regras puras + VibrationProfile + TTL
    ├── application/              ◄── USE CASES
    │   ├── services.py           escrita (@transaction.atomic)
    │   └── selectors.py          leitura
    ├── infrastructure/           ◄── FRAMEWORKS & DRIVERS
    │   ├── models.py             FatigueEvent, SteeringDeviceState + rótulos/choices
    │   └── admin.py              Django admin
    ├── interfaces/               ◄── INTERFACE ADAPTERS
    │   ├── serializers.py        DRF I/O
    │   ├── views.py              APIViews finas + DashboardView
    │   └── urls.py               rotas (app_name = "steering")
    ├── shared/
    │   └── utils.py              helpers genéricos (coerção de tipos)
    ├── models.py                 shim → infrastructure.models (convenção Django)
    ├── admin.py                  shim → infrastructure.admin (convenção Django)
    ├── apps.py
    ├── migrations/
    ├── tests/                    testes por camada
    └── templates/steering/dashboard.html   frontend (preto + neon, volante animado)
```
