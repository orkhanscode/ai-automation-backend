# AI Automation Backend

**One backend. Many workflows. A shared record of what happened.**

An event-driven Python foundation for connecting business systems through webhooks,
scheduled jobs, background workers, and optional AI steps. The examples handle
payments, lead intake, and daily reporting using the same execution infrastructure.

![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?style=flat&logo=python&logoColor=white) ![uv](https://img.shields.io/badge/uv-DE5FE9?style=flat&logo=uv&logoColor=white) ![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat&logo=fastapi&logoColor=white) ![Celery](https://img.shields.io/badge/Celery-37814A?style=flat&logo=celery&logoColor=white) ![Redis](https://img.shields.io/badge/Redis-DC382D?style=flat&logo=redis&logoColor=white) ![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?style=flat&logo=postgresql&logoColor=white) ![Supabase](https://img.shields.io/badge/Supabase-18181B?style=flat&logo=supabase&logoColor=3FCF8E) ![Docker](https://img.shields.io/badge/Docker-2496ED?style=flat&logo=docker&logoColor=white)

| ⚡ React to an event | 🕒 Run on a schedule | 🔎 Inspect the outcome |
| :--- | :--- | :--- |
| A payment arrives or a lead submits a form. | A daily reporting job becomes due. | Follow its status, node outputs, and retries. |

[Architecture](#architecture-at-a-glance) · [Workflow examples](#triggered-and-scheduled-workflows) · [Repository map](#understand-the-repository) · [Run locally](#run-it-locally)

## Why I built this

I spent a long time researching how to build an automation backend that could be
applied across different systems: a structure I could keep using as new integrations
and business processes came along. I wanted the recurring infrastructure—validation,
queues, persistence, retries, and visibility—to become a foundation I could build on.

This project is what I arrived at: a framework-style application foundation where
each workflow describes its business steps and reuses the backend around it. I see
it as a practical balance between simplicity, extensibility, and operational control
for the use cases explored here. It will keep improving as I test that balance
against more integrations and more demanding requirements.

> **Record the event. Execute the workflow. Track the outcome.**

## Architecture at a glance

A webhook arrives. The API validates it, saves an event, and attempts to queue its
ID. A worker picks up that ID and runs the workflow. The caller receives an
acceptance response while processing continues in the background.

```mermaid
flowchart LR
    Source("⚡ Webhooks<br/>Internal callers") --> API("INTAKE<br/>FastAPI")
    API -->|"1 · Commit event"| DB[("SHARED STATE<br/>Ledger + business records")]
    API -->|"2 · Publish ID"| Queue("DISPATCH<br/>Redis queue")
    Beat("🕒 Celery Beat<br/>Scheduled triggers") -->|"Intake task"| Queue
    Queue --> Workers("EXECUTE<br/>Celery workers")
    Workers <-->|"Claim + checkpoint"| DB
    Workers --> Workflow("BUSINESS LOGIC<br/>Workflow nodes")
    Workflow --> Services("CONNECT<br/>Service adapters")
    Services -->|"Business records"| DB
    Services --> Logs("Log notifications<br/>Default local mode")
    Services -.-> Systems("Slack / OpenAI<br/>Optional connections")

    classDef input fill:#f0f5fa,stroke:#9fb3ca,color:#19344d,stroke-width:1.5px,rx:12px,ry:12px;
    classDef intake fill:#e6eeff,stroke:#7d9fd2,color:#19344d,stroke-width:1.5px,rx:12px,ry:12px;
    classDef dispatch fill:#f0e7ff,stroke:#a783cf,color:#19344d,stroke-width:1.5px,rx:12px,ry:12px;
    classDef business fill:#fff1d6,stroke:#d9a14a,color:#19344d,stroke-width:1.5px,rx:12px,ry:12px;
    classDef data fill:#e0f3e9,stroke:#63b18c,color:#19344d,stroke-width:1.5px,rx:12px,ry:12px;
    classDef integration fill:#e4f3f6,stroke:#7caeb8,color:#19344d,stroke-width:1.5px,rx:12px,ry:12px;
    class Source,Logs input;
    class API,Beat intake;
    class Queue,Workers dispatch;
    class Workflow business;
    class DB data;
    class Services,Systems integration;
    linkStyle default stroke:#7389a4,stroke-width:1.5px;
```

For a webhook, SQL persistence happens **before** queue publication. Beat initially
queues a scheduled intake task; a worker records its event and queues the workflow's
execution. Both paths converge on the same ledger and runner.

| Color | Architectural role | The question it answers |
| --- | --- | --- |
| 🟦 **Intake** | Authenticate, validate, and record incoming work. | Is this event allowed, and what needs to run? |
| 🟪 **Dispatch & execution** | Queue tasks, claim events, and manage execution. | Who runs it, and what happens if it fails? |
| 🟨 **Business logic** | Define the ordered steps for each automation. | What should this workflow do? |
| 🟩 **State** | Persist events, checkpoints, contacts, and payments. | What happened, and what data changed? |
| 🩵 **Integrations** | Reuse provider calls and database operations. | How do we interact with another system? |
| 🟥 **Operations** | Collect logs, metrics, and error reports. | How do we inspect and recover the work? |

The ledger is the shared record of execution. Redis carries messages between
processes. Workers use SQL checkpoints to pick up where a previous attempt stopped.

## Triggered and scheduled workflows

There are **two ways work begins**. Both use the same ledger, queue, runner, and
service adapters. The repository includes two triggered examples and one scheduled
example.

### ⚡ Triggered example — a payment arrives

**Use case:** record a paid Stripe Checkout Session and notify the team.

```mermaid
flowchart LR
    Stripe("⚡ Stripe<br/>Checkout event") --> API("Verify signature<br/>Filter paid events")
    API -->|"Commit first"| Ledger[("Event ledger")]
    API -->|"Publish event ID"| Queue("Redis queue")
    Queue --> Normalize("Worker<br/>Normalize payment")
    Normalize --> Save("Save payment<br/>Checkout Session key")
    Save --> Notify("Notify team<br/>Slack or logs")
    Save --> Payments[("Payments table")]

    classDef source fill:#f0e7ff,stroke:#a783cf,color:#19344d,stroke-width:1.5px,rx:12px,ry:12px;
    classDef intake fill:#e6eeff,stroke:#7d9fd2,color:#19344d,stroke-width:1.5px,rx:12px,ry:12px;
    classDef queue fill:#f0e7ff,stroke:#a783cf,color:#19344d,stroke-width:1.5px,rx:12px,ry:12px;
    classDef step fill:#fff1d6,stroke:#d9a14a,color:#19344d,stroke-width:1.5px,rx:12px,ry:12px;
    classDef data fill:#e0f3e9,stroke:#63b18c,color:#19344d,stroke-width:1.5px,rx:12px,ry:12px;
    classDef integration fill:#e4f3f6,stroke:#7caeb8,color:#19344d,stroke-width:1.5px,rx:12px,ry:12px;
    class Stripe source;
    class API intake;
    class Queue queue;
    class Normalize,Save step;
    class Ledger,Payments data;
    class Notify integration;
    linkStyle default stroke:#7389a4,stroke-width:1.5px;
```

| Step | What happens |
| --- | --- |
| **Receive** | FastAPI verifies the original body using `Stripe-Signature`. |
| **Accept** | Supported Checkout events enter the ledger only when `payment_status=paid`. |
| **Process** | A worker normalizes the payload and stores the payment in SQL. |
| **Notify** | The shared adapter sends a Slack message or writes a local log. |

The fixture represents a **$49 USD test purchase**. Stripe event IDs deduplicate
deliveries; Checkout Session IDs deduplicate payment records. An unpaid Checkout
completion is ignored until an asynchronous payment-success event arrives.
Different events for one Session can still produce separate notifications.

**Another triggered workflow: lead intake.** A website lead follows
**validate → normalize → classify → upsert CRM contact → notify**. Classification
uses demo rules by default, or optional OpenAI structured output for `sales`,
`support`, or `other`. Only the lead message is supplied for model classification;
name and email fields are not sent separately.

### 🕒 Scheduled example — the daily CRM digest

**Use case:** report how many CRM contacts belong to each category at 09:00 UTC.

```mermaid
flowchart LR
    Beat("🕒 09:00 UTC<br/>Celery Beat") --> Q1("Redis<br/>Scheduled intake task")
    Q1 --> Intake("Worker<br/>Record digest event")
    Intake --> Ledger[("Shared SQL state")]
    Intake --> Q2("Redis<br/>Process event ID")
    Q2 --> Summary("Digest workflow<br/>Summarize contacts")
    Summary -->|"Read contacts"| Ledger
    Summary --> Notify("Send summary<br/>Slack or logs")

    classDef clock fill:#e6eeff,stroke:#7d9fd2,color:#19344d,stroke-width:1.5px,rx:12px,ry:12px;
    classDef queue fill:#f0e7ff,stroke:#a783cf,color:#19344d,stroke-width:1.5px,rx:12px,ry:12px;
    classDef step fill:#fff1d6,stroke:#d9a14a,color:#19344d,stroke-width:1.5px,rx:12px,ry:12px;
    classDef data fill:#e0f3e9,stroke:#63b18c,color:#19344d,stroke-width:1.5px,rx:12px,ry:12px;
    classDef integration fill:#e4f3f6,stroke:#7caeb8,color:#19344d,stroke-width:1.5px,rx:12px,ry:12px;
    class Beat clock;
    class Q1,Q2 queue;
    class Intake,Summary step;
    class Ledger data;
    class Notify integration;
    linkStyle default stroke:#7389a4,stroke-width:1.5px;
```

The two Redis boxes show **two task messages using the same broker**. Beat queues
scheduled intake; a worker records the event, then queues workflow execution.
From that point onward, the digest uses the same execution path as a webhook.
It can also be triggered manually for testing.

| Triggered | Scheduled |
| --- | --- |
| Something happens in another system. | A configured time becomes due. |
| Stripe payment or website lead. | Daily CRM summary. |
| Intake begins through HTTP. | Intake begins through a Beat-scheduled task. |
| **Same ledger, checkpoints, and retries.** | **Same ledger, checkpoints, and retries.** |

These examples can be extended into onboarding, internal alerts, or recurring
syncs by adding the relevant workflow logic and provider adapters.

## Technology choices and their jobs

| Part of the system | Technology | Why it is here |
| --- | --- | --- |
| 🐍 **Application** | Python 3.12+, uv | Write typed Python; reproduce the environment from `uv.lock`. |
| 🟦 **Intake** | FastAPI, Uvicorn, Pydantic | Accept HTTP requests, validate inputs, and expose API docs. |
| 🟪 **Execution** | Celery, Redis, Celery Beat | Queue work, run it in workers, and start scheduled jobs. |
| 🟩 **Persistence** | SQLAlchemy, psycopg, Alembic | Store shared state, manage transactions, and evolve the schema. |
| 🗄️ **Database** | SQLite / PostgreSQL / Supabase | Use SQLite locally, Postgres in Docker, or managed Postgres on Supabase. |
| 🩵 **Connections** | Stripe SDK, HTTPX, Slack | Verify payment events and send reusable notifications. |
| ✨ **Optional AI** | OpenAI SDK, Pydantic | Classify lead messages and validate the model's output. |
| 🌐 **Optional edge** | Caddy | Provide HTTPS and route public requests to FastAPI. |
| 🟥 **Optional visibility** | Sentry, Prometheus, Grafana, Loki, Alloy | Inspect errors, ledger metrics, and container logs. |
| 🛠️ **Delivery & checks** | Docker Compose, GitHub Actions, pytest, Ruff | Run separate services and check changes consistently. |

The default demo uses database-backed CRM storage, rule-based classification, and
log notifications. It requires **no paid integration accounts or model calls**.
Supabase is used as Postgres through SQLAlchemy; these database operations do not
require a separate Supabase SDK.

## What the ledger remembers

Every accepted event gets a row in `events`: its original input, current status,
attempt count, latest error, completed node outputs, and timestamps. Contacts and
payments have their own business tables.

**The practical benefit:** you can ask “Did it run, where did it stop, and what can
be resumed?” without reconstructing the answer from scattered logs.

```mermaid
flowchart LR
    Pending("PENDING<br/>Recorded") -->|"Claim"| Running("RUNNING<br/>Worker owns event")
    Running -->|"All nodes complete"| Done("DONE<br/>Results stored")
    Running -->|"Failure; retries left"| Retrying("RETRYING<br/>10 / 20 / 40 seconds")
    Retrying -->|"Resume"| Running
    Running -->|"Retries exhausted"| Failed("FAILED<br/>Needs inspection")
    Failed -->|"Manual retry"| Pending

    classDef pending fill:#e6eeff,stroke:#7d9fd2,color:#19344d,stroke-width:1.5px,rx:12px,ry:12px;
    classDef active fill:#f0e7ff,stroke:#a783cf,color:#19344d,stroke-width:1.5px,rx:12px,ry:12px;
    classDef success fill:#e0f3e9,stroke:#63b18c,color:#19344d,stroke-width:1.5px,rx:12px,ry:12px;
    classDef retry fill:#fff1d6,stroke:#d9a14a,color:#19344d,stroke-width:1.5px,rx:12px,ry:12px;
    classDef error fill:#f9e7eb,stroke:#ca94a3,color:#19344d,stroke-width:1.5px,rx:12px,ry:12px;
    class Pending pending;
    class Running active;
    class Done success;
    class Retrying retry;
    class Failed error;
    linkStyle default stroke:#7389a4,stroke-width:1.5px;
```

| Failure or repeated input | Current behavior |
| --- | --- |
| Same workflow, source, and external ID arrive again | Return the existing event; a changed payload returns HTTP 409. |
| Duplicate tasks reach workers together | A conditional SQL update permits one active claim for the event. |
| A node fails | Up to three automatic retries after the initial attempt, with 10/20/40-second delays. |
| Earlier nodes have completed | Their committed outputs are reused; execution resumes at the unfinished node. |
| Broker publication fails after the SQL commit | Return `queued=false`; a Beat-scheduled worker task redispatches pending records every 30 seconds. |
| Automatic retries are exhausted | Mark the event `failed`; inspect it and retry through the API. |
| A worker dies mid-run, or a retry task is lost | Stop workers, inspect external effects, and use the operator recovery command. |

**Example: the notification fails after three completed steps.**

> 🟩 Normalize ✓ → 🟩 Classify ✓ → 🟩 Save contact ✓ → 🟥 Notify failed
>
> **On retry:** resume at Notify using the three saved outputs.

A checkpoint cannot commit atomically with a remote Slack message or another
provider's API call. A crash between the remote effect and the checkpoint can
repeat that effect. `Context.idempotency_key()` supplies a stable key for providers
that support one; Slack incoming webhooks do not promise exactly-once delivery.
Automatic stale-run leases and missed-schedule backfill are outside the current
implementation. Recovery instructions are in the [operations guide](docs/operations.md#interrupted-run-recovery).

## Understand the repository

Think of the folders as the **parts of the architecture you just saw**. Everything
under `app/` belongs to the application; the root-level files package and operate it.

```mermaid
flowchart LR
    API("🟦 INTAKE<br/>app/api/") --> Worker("🟪 DISPATCH<br/>app/worker/")
    Worker --> Core("🟪 EXECUTION ENGINE<br/>app/core/")
    Core --> Workflows("🟨 BUSINESS STEPS<br/>app/workflows/")
    Workflows --> Services("🩵 INTEGRATIONS<br/>app/services/")
    API --> DB[("🟩 SHARED STATE<br/>app/database/")]
    Core <-->|"Checkpoints"| DB
    Services --> DB
    Core -.-> Ops("🟥 OPERATIONS<br/>app/observability.py")

    classDef intake fill:#e6eeff,stroke:#7d9fd2,color:#19344d,stroke-width:1.5px,rx:12px,ry:12px;
    classDef execution fill:#f0e7ff,stroke:#a783cf,color:#19344d,stroke-width:1.5px,rx:12px,ry:12px;
    classDef business fill:#fff1d6,stroke:#d9a14a,color:#19344d,stroke-width:1.5px,rx:12px,ry:12px;
    classDef data fill:#e0f3e9,stroke:#63b18c,color:#19344d,stroke-width:1.5px,rx:12px,ry:12px;
    classDef integration fill:#e4f3f6,stroke:#7caeb8,color:#19344d,stroke-width:1.5px,rx:12px,ry:12px;
    classDef operations fill:#f9e7eb,stroke:#ca94a3,color:#19344d,stroke-width:1.5px,rx:12px,ry:12px;
    class API intake;
    class Worker,Core execution;
    class Workflows business;
    class DB data;
    class Services integration;
    class Ops operations;
    linkStyle default stroke:#7389a4,stroke-width:1.5px;
```

*This maps responsibilities along the execution path. Intake also uses `core/events.py`
to record events; both API and workers share the database and observability modules.*

| Architecture part | Folder or file | Open this to understand it |
| --- | --- | --- |
| 🟦 **Front door** | `app/api/` | [`stripe.py`](app/api/stripe.py) verifies Stripe; [`routes.py`](app/api/routes.py) exposes generic triggers and inspection. |
| 🟪 **Task delivery** | `app/worker/` | [`tasks.py`](app/worker/tasks.py) connects Celery messages to workflow execution and scheduled intake. |
| 🟪 **Execution rules** | `app/core/` | [`runner.py`](app/core/runner.py) claims an event, runs nodes, and saves checkpoints. |
| 🟨 **Business behavior** | `app/workflows/` | [`stripe_payment/nodes.py`](app/workflows/stripe_payment/nodes.py) describes what a payment automation does. |
| 🩵 **Connections** | `app/services/` | [`notifier.py`](app/services/notifier.py) switches between local logs and Slack for every workflow. |
| 🟩 **Memory** | `app/database/`, `migrations/` | [`models.py`](app/database/models.py) defines events, contacts, and payments; Alembic evolves those tables. |
| 🟥 **Visibility** | `app/observability.py`, `docker/monitoring/` | Shared logs, Sentry, Prometheus metrics, and provisioned Grafana views. |
| ⚙️ **Assembly & delivery** | `app/main.py`, `app/config.py`, `Dockerfile`, `compose*.yaml` | Build the app, load settings, and run its separate processes. |

**Follow one payment:** `api/stripe.py` accepts it → `core/events.py` records it →
`worker/tasks.py` picks it up → `core/runner.py` executes
`workflows/stripe_payment/nodes.py` → `services/` saves and notifies.

<details>
<summary><strong>📂 File tree</strong></summary>

```text
ai-automation-backend/
├── app/
│   ├── api/
│   │   ├── routes.py
│   │   └── stripe.py
│   ├── core/
│   │   ├── events.py
│   │   ├── runner.py
│   │   └── workflow.py
│   ├── database/
│   │   ├── init.py
│   │   ├── models.py
│   │   └── session.py
│   ├── services/
│   │   ├── ai.py
│   │   ├── crm.py
│   │   ├── notifier.py
│   │   ├── payments.py
│   │   └── stripe.py
│   ├── worker/
│   │   ├── config.py
│   │   ├── recover.py
│   │   └── tasks.py
│   ├── workflows/
│   │   ├── __init__.py
│   │   ├── daily_digest/
│   │   ├── lead_intake/
│   │   └── stripe_payment/
│   ├── config.py
│   ├── main.py
│   └── observability.py
├── docker/
├── docs/
├── examples/
├── migrations/
├── tests/
├── .github/workflows/ci.yml
├── .env.example
├── alembic.ini
├── compose.yaml
├── compose.supabase.yaml
├── Dockerfile
├── pyproject.toml
└── uv.lock
```

</details>

## Add another workflow

**Your next automation plugs into the same foundation.**

| Build | Where | What you define |
| --- | --- | --- |
| **1 · Input** | `app/workflows/your_workflow/schema.py` | A Pydantic model for the incoming data. |
| **2 · Steps** | `app/workflows/your_workflow/nodes.py` | Python functions that receive context and return JSON dictionaries. |
| **3 · Definition** | `app/workflows/your_workflow/__init__.py` | A `Workflow` with its schema and ordered nodes. |
| **4 · Register** | `app/workflows/__init__.py` | Add the definition, test it, and restart the processes. |

The shared endpoint, ledger, worker, checkpoints, and retries are then available.
Reusable provider calls go in `services/`; business decisions stay in the workflow.

<details>
<summary><strong>🐍 See a real workflow definition</strong></summary>

```python
from app.core.workflow import Node, Workflow
from app.workflows.lead_intake import nodes
from app.workflows.lead_intake.schema import LeadEvent

workflow = Workflow(
    name="lead_intake",
    description="Normalize a lead, classify it, save it to the CRM, and notify the team.",
    event_schema=LeadEvent,
    nodes=(
        Node("normalize", nodes.normalize),
        Node("classify", nodes.classify),
        Node("save_contact", nodes.save_contact),
        Node("notify", nodes.notify),
    ),
)
```

Nodes read earlier outputs through `ctx.results["node_name"]`. They execute in
sequence; branching can be ordinary Python inside a node.

For a schedule, set `schedule="0 9 * * *"` and a `scheduled_payload` factory.
A new webhook provider also needs its own signature-verification intake adapter.

</details>

## Run it locally

### 🚀 1 · Start the stack

With Docker running, execute these commands from the project root:

```bash
cp .env.example .env  # Skip if you already have a configured .env
docker compose up --build
```

This starts **API + worker + scheduler + Redis + Postgres**, with migrations applied
by a one-off initializer. No paid accounts are needed in default demo mode.

### ⚡ 2 · Send a sample payment

```bash
curl -sS http://localhost:8000/webhooks/stripe_payment \
  -H 'Content-Type: application/json' \
  -H 'X-API-Key: local-demo-key' \
  --data @examples/stripe_payment.json
```

This is synthetic input: **no card is charged**. HTTP `202` returns an `event_id`
and `status_url`; `queued` indicates whether immediate queue submission succeeded.

### 🔎 3 · See what happened

```bash
curl -sS http://localhost:8000/events \
  -H 'X-API-Key: local-demo-key'
```

| Try this | What to look for |
| --- | --- |
| Inspect the processed event | `status=done`, node outputs under `result`, and a log notification. |
| Send the same fixture again | The existing event ID is returned. |
| Open [Swagger UI](http://localhost:8000/docs) | Authorize with your `API_KEY` and explore workflows and events. |
| Send `examples/lead.json` to `/webhooks/lead_intake` | A classified lead saved to the CRM table. |

The example key is `local-demo-key`; use your configured key if you changed it.
Stop with `docker compose down`. Stop local API/worker/Beat processes before
switching to the Docker stack.

<details>
<summary><strong>🐍 Prefer uv? Run the Python processes yourself</strong></summary>

Requires Python 3.12+, uv, and Redis. The default Python setup uses SQLite.

```bash
cp .env.example .env  # Skip if already configured
uv sync --frozen
uv run python -m app.database.init
docker compose up -d redis
```

Run each command below in a **separate terminal**:

```bash
# API
uv run uvicorn app.main:app --reload
```

```bash
# Worker
uv run celery -A app.worker.config:celery_app worker --loglevel=INFO --pool=solo
```

```bash
# Scheduler; run exactly one Beat instance
uv run celery -A app.worker.config:celery_app beat --loglevel=INFO
```

Use WSL2 for Celery on Windows. For a database created before Alembic was added,
follow the [migration adoption steps](docs/operations.md#migrations).

</details>

<details>
<summary><strong>🔌 API reference and manual digest trigger</strong></summary>

| Endpoint | Access | Purpose |
| --- | --- | --- |
| `GET /health` | Public | Liveness only. |
| `GET /workflows` | API key | Definitions and input schemas. |
| `POST /webhooks/{workflow_name}` | API key | Submit an event envelope. |
| `POST /webhooks/stripe` | Stripe signature | Receive the provider's original body. |
| `GET /events` and `GET /events/{id}` | API key | Inspect execution state. |
| `POST /events/{id}/retry` | API key | Retry a failed event, keeping completed outputs. |
| `GET /metrics/` | Internal | Ledger metrics; blocked at the public Caddy edge. |

For an immediate digest, send this envelope to `POST /webhooks/daily_digest` with
your `X-API-Key` header:

```json
{"source": "manual", "external_id": "digest-demo-001", "payload": {}}
```

</details>

## Connect real systems

**Start with the local demo; enable connections as you need them.**

| Connection | Turn it on with |
| --- | --- |
| 💳 **Stripe** | `STRIPE_WEBHOOK_SECRET` for signed provider events. |
| 💬 **Slack** | `NOTIFICATION_PROVIDER=slack` and `SLACK_WEBHOOK_URL`. |
| ✨ **OpenAI** | `AI_PROVIDER=openai`, `OPENAI_API_KEY`, and `OPENAI_MODEL`. |
| 🟩 **Supabase** | `DATABASE_URL` for uv; `SUPABASE_DATABASE_URL` plus the override file for Docker. |
| 🟥 **Sentry** | `SENTRY_DSN` and `ENVIRONMENT`. |
| 🌐 **HTTPS** | `DOMAIN` and the Compose `edge` profile. |

Set values in `.env`, then restart processes or recreate containers. Keep credentials
out of Git. Postgres tables live in the `automation` schema; leave it outside
Supabase's exposed Data API schemas.

👉 [Provider setup and connection examples](docs/operations.md)

## Deployment topology and observability

**Same application, optional infrastructure around it.** This is a deployment
blueprint; a live VPS deployment is not claimed. Cloudflare and the firewall are
configured separately.

```mermaid
flowchart LR
    Callers("Stripe webhooks<br/>and API callers") --> CF("Cloudflare<br/>DNS / proxy")
    CF --> FW("VPS firewall<br/>Public 80 / 443")

    subgraph VPS["VPS / Docker Compose"]
        Caddy("Caddy<br/>Optional HTTPS edge") --> API("FastAPI")
        API -->|"Event IDs"| Redis("Redis queue")
        Beat("Celery Beat") --> Redis
        Redis --> Worker("Celery workers")
        subgraph Monitoring["Optional monitoring profile"]
            Prom("Prometheus") -->|"Query metrics"| API
            Alloy("Alloy<br/>Container log collector") --> Loki("Loki")
            Grafana("Grafana") --> Prom
            Grafana --> Loki
        end
        API -. "stdout / stderr" .-> Alloy
        Worker -. "stdout / stderr" .-> Alloy
        Beat -. "stdout / stderr" .-> Alloy
    end

    FW --> Caddy
    API <-->|"Ledger"| DB[("Supabase Postgres<br/>automation schema")]
    Worker <-->|"Ledger + business data"| DB
    Worker --> External("Slack / OpenAI<br/>Configured adapters")
    API -. "Errors" .-> Sentry("Sentry<br/>Optional hosted service")
    Worker -. "Errors" .-> Sentry

    classDef input fill:#f0f5fa,stroke:#9fb3ca,color:#19344d,stroke-width:1.5px,rx:12px,ry:12px;
    classDef edge fill:#fff1d6,stroke:#d9a14a,color:#19344d,stroke-width:1.5px,rx:12px,ry:12px;
    classDef intake fill:#e6eeff,stroke:#7d9fd2,color:#19344d,stroke-width:1.5px,rx:12px,ry:12px;
    classDef execution fill:#f0e7ff,stroke:#a783cf,color:#19344d,stroke-width:1.5px,rx:12px,ry:12px;
    classDef data fill:#e0f3e9,stroke:#63b18c,color:#19344d,stroke-width:1.5px,rx:12px,ry:12px;
    classDef integration fill:#e4f3f6,stroke:#7caeb8,color:#19344d,stroke-width:1.5px,rx:12px,ry:12px;
    classDef operations fill:#f9e7eb,stroke:#ca94a3,color:#19344d,stroke-width:1.5px,rx:12px,ry:12px;
    class Callers input;
    class CF,FW,Caddy edge;
    class API,Beat intake;
    class Redis,Worker execution;
    class DB data;
    class External integration;
    class Prom,Alloy,Loki,Grafana,Sentry operations;
    style VPS fill:#f8fbff,stroke:#a6b9d2,stroke-width:1.5px,stroke-dasharray:6 4,color:#506b89,rx:16px,ry:16px;
    style Monitoring fill:#fdf7f9,stroke:#d7b5c0,stroke-width:1.5px,stroke-dasharray:6 4,color:#7b5261,rx:16px,ry:16px;
    linkStyle default stroke:#7389a4,stroke-width:1.5px;
```

| Want to know… | Look here |
| --- | --- |
| **How much work is waiting or failing?** | Prometheus metrics and the Grafana Overview dashboard. |
| **What did the worker do?** | Container logs collected by Alloy and stored in Loki. |
| **Which error needs attention?** | Sentry, tagged with event and node information. |

<details>
<summary><strong>📊 Enable monitoring or hosted deployment</strong></summary>

```bash
# Local Postgres + monitoring
docker compose --profile monitoring up --build

# Supabase + HTTPS edge + monitoring; configure .env first
docker compose -f compose.yaml -f compose.supabase.yaml \
  --profile edge --profile monitoring up --build
```

Grafana: `http://localhost:3000`, user `admin`, password `GRAFANA_ADMIN_PASSWORD`.
Metrics read shared SQL state, so they include all worker processes.

Caddy blocks public metrics and Swagger. API, Redis, and Grafana bind to loopback;
Prometheus and Loki have no published ports. Alloy's Docker socket access requires
a trusted host. See the [monitoring notes](docs/operations.md#monitoring-and-errors).

</details>

## What is checked

```bash
uv run ruff check .
uv run ruff format --check .
uv run pytest
```

| 🧪 Intake | 🔁 Reliability | 🔌 Integrations |
| --- | --- | --- |
| Validation and original payloads | Duplicate events and parallel claims | Stripe signature verification |
| CRM and payment records | Checkpoints and retry exhaustion | Unpaid-event filtering |
| Migrations match models | Broker outage and interrupted recovery | Slack failures, metrics, Sentry scrubbing |

**Verified in development:** real HTTP → Redis → Celery → SQLite, including payment
processing, scheduled intake, metrics, and pending-event recovery.

**Still to verify live:** the full Docker monitoring stack and hosted integrations.
Automated tests use temporary databases and mocked provider/queue boundaries;
GitHub Actions runs Ruff and pytest.

## Where this goes next

The foundation will evolve with the systems it connects to.

| When this becomes necessary… | The next improvement |
| --- | --- |
| 🛟 Frequent worker interruptions | Leased claims, heartbeats, and automated recovery. |
| 📈 More incoming work | Explicit publication state, batched dispatch, load tests, and backpressure. |
| 🚦 Strict provider quotas | Shared rate limits, jittered retries, and dedicated queues. |
| 🤝 Human approvals | Persisted approval state or a durable workflow engine. |
| 🏢 Multiple customers | Tenant isolation, scoped credentials, and access policies. |
| ✨ More AI decisions | Evaluation datasets and decision gates for sensitive actions. |

These are future directions. The current payment example handles paid Checkout
Sessions; refunds and subscriptions need additional workflows. Automatic stale-run
recovery and tenant isolation are not implemented, and no throughput benchmark is
claimed. [Recovery procedures](docs/operations.md#interrupted-run-recovery) remain
explicit so the foundation can be improved without hiding its current limits.
