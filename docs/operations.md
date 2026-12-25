# Integration and operations notes

These are setup notes for the implementation. The polished README and architecture
diagram can be written once the project shape is settled.

## Boundaries and folders

| Location | Responsibility |
| --- | --- |
| `app/api/` | Accept authenticated requests or signed provider webhooks; record and queue events. |
| `app/core/` | Workflow contracts, durable intake, atomic claiming, sequential execution, checkpoints. |
| `app/workflows/` | Business-specific schemas and nodes; definitions are registered in `__init__.py`. |
| `app/services/` | Reusable adapters for Stripe verification, payment persistence, CRM, AI, notifications. |
| `app/database/` | SQLAlchemy models and sessions, shared by the API and workers. |
| `app/worker/` | Celery, Beat schedules, task retries, pending dispatch and operator recovery. |
| `app/observability.py` | JSON logs, optional Sentry, shared-ledger Prometheus metrics. |
| `migrations/` | Alembic revisions: ledger/CRM first, payments second. |
| `docker/` | Caddy and monitoring configuration; deployment concerns stay out of workflows. |

An API request never runs business workflow nodes. It commits the event before
publishing its ID. Beat also creates events; workers consume IDs and execute the
registered nodes. Services do not decide when a workflow runs. Postgres holds both
the ledger and business data; Redis is the transport, not the source of truth.

## Stripe payment example

For an entirely local demonstration, send the example through the API-key endpoint:

```bash
curl http://localhost:8000/webhooks/stripe_payment \
  -H 'Content-Type: application/json' \
  -H 'X-API-Key: local-demo-key' \
  --data @examples/stripe_payment.json
```

For real Stripe test events, set `STRIPE_WEBHOOK_SECRET` in `.env`, restart the API,
and use Stripe CLI to forward events:

```bash
stripe listen \
  --events checkout.session.completed,checkout.session.async_payment_succeeded \
  --forward-to localhost:8000/webhooks/stripe
```

Use the `whsec_...` signing secret printed by that listener. To send the first test
event, run `stripe trigger checkout.session.completed` in another terminal.
The provider endpoint accepts Stripe's original body and `Stripe-Signature` header;
it does not expect our JSON envelope or an API key. Only supported events with
`payment_status=paid` enter the workflow. Delayed payment methods wait for the
`async_payment_succeeded` event. This sample handles Checkout payments, not refunds,
subscriptions, dispute reconciliation, or every Stripe event type.

The workflow normalizes the payment, inserts a business record, and notifies the
team. Amounts are stored in the currency's minor units. Stripe event IDs dedupe
delivery, and Checkout Session IDs dedupe payment records. A distinct event for
the same Session can still notify again; Slack incoming webhooks do not provide
an exactly-once delivery guarantee.

## Slack

Create a Slack app with an incoming webhook for your chosen channel, then set:

```dotenv
NOTIFICATION_PROVIDER=slack
SLACK_WEBHOOK_URL=https://hooks.slack.com/services/...
```

Restart API/workers (recreate containers if using Compose). All workflows reuse
the notification adapter. HTTP failures and timeouts fail the node and use the
worker's bounded retries. The webhook URL is a secret; keep it in `.env`. The
default `NOTIFICATION_PROVIDER=log` makes no Slack calls.

## Supabase

Use Supabase as managed Postgres, accessed by SQLAlchemy/psycopg. A separate
Supabase SDK and service-role API key are unnecessary for these database operations.

Copy the direct connection or **session pooler** URL from the project's Connect
panel. Direct connections require working IPv6 unless your project supports IPv4;
the session pooler is an option for IPv4-only hosts. Use port 5432 and replace the
URL scheme with `postgresql+psycopg://`. URL-encode special characters in passwords.
Require TLS with `?sslmode=require`. Avoid the transaction pooler for this sample.

For local Python processes, set `DATABASE_URL` to that connection string. For
Docker, set `SUPABASE_DATABASE_URL` and run (Compose 2.24.4+):

```bash
docker compose -f compose.yaml -f compose.supabase.yaml up --build
```

The override removes the local database dependency and gives API, worker, Beat,
and migrations the same Supabase URL. On Postgres, all application tables and the
Alembic version table live in an `automation` schema. Keep that schema out of
Supabase's exposed Data API schemas. Use a dedicated database role that owns that
schema for this backend. SQLite keeps its normal default namespace for local tests.

Supabase network restrictions should allow the server's egress IP and development
IPs as needed. These are database restrictions; third-party SaaS APIs such as
Stripe and Slack remain external services accessed with their own credentials.

## Migrations

Fresh databases and Docker startup run migrations with:

```bash
uv run python -m app.database.init
# Equivalent: uv run alembic upgrade head
```

An old SQLite database from the initial `create_all` sample, containing only
`events` and `contacts`, can be adopted without deleting its data:

```bash
uv run alembic stamp 0001
uv run alembic upgrade head
```

Only stamp that known baseline; do not stamp a fresh or unrelated database.
For future model changes, generate and review a revision with
`uv run alembic revision --autogenerate -m "describe change"`. Autogenerate is
restricted to the application schema, so Supabase's other schemas are excluded.

## Monitoring and errors

```bash
docker compose --profile monitoring up --build
```

Grafana is at `http://localhost:3000`, with user `admin` and the password from
`GRAFANA_ADMIN_PASSWORD` (local default: `local-grafana-password`). Datasources
and an Automation Overview dashboard are provisioned automatically.

Prometheus scrapes `/metrics/` for ledger counts by workflow/state and retained
execution attempts. These gauges reflect all workers because they query shared
SQL state. They are current state, not an immutable event-count time series.
Alloy discovers labelled application containers and sends their stdout/stderr
to Loki; Grafana displays those logs. Allow roughly a minute for log discovery.
Alloy needs access to the host Docker socket, which is privileged even with a
read-only mount; use this local monitoring example only on a trusted Docker host.

Set `SENTRY_DSN` and `ENVIRONMENT` to enable Sentry for the API and Celery processes.
Empty DSN disables Sentry. Node failures report event ID, node, and error type.
Request bodies/headers, exception messages, and local variable capture are excluded
from Sentry events. The example enables error tracking, not model tracing or profiling.

## Edge and deployment

Set `DOMAIN` to a domain pointing at the VPS, then enable the edge profile:

```bash
docker compose --profile edge --profile monitoring up --build
```

Combine the same profiles with the Supabase override when using a hosted database.
Caddy terminates HTTPS and proxies requests to the API; public metrics and Swagger
paths are blocked. Prometheus and Loki have no published ports; Grafana, the local
API, and Redis bind only to loopback. Access Grafana remotely through an SSH tunnel.
For local `DOMAIN=localhost`, Caddy uses its local CA rather than a publicly trusted
certificate; the ordinary local API remains available at port 8000.

Cloudflare DNS/proxy configuration and the Hetzner firewall live outside the
repository. Allow public 80/443, restrict SSH to your IPs, and keep database/queue
ports private. Configure Cloudflare's origin TLS mode to match the origin certificate.
This repository supplies the application and Compose wiring; it does not provision
the VPS, DNS, firewall, accounts, or provider secrets.

## Interrupted-run recovery

Pending events are redispatched by Beat. For a killed worker leaving a `running`
record, or lost broker data leaving a `retrying` record, stop **all** workers and
inspect any external effect before resetting ownership:

```bash
uv run python -m app.worker.recover EVENT_ID --workers-stopped
```

Restart worker and Beat afterward. The command preserves checkpoints and attempt
counts. In Docker, run it with `docker compose run --rm --no-deps worker python -m
app.worker.recover EVENT_ID --workers-stopped` after stopping the worker service.
Automatic lease expiry and missed-schedule backfill are intentionally omitted.

Provider references: [Stripe webhooks](https://docs.stripe.com/webhooks),
[Slack incoming webhooks](https://docs.slack.dev/messaging/sending-messages-using-incoming-webhooks/),
[Supabase connections](https://supabase.com/docs/guides/database/connecting-to-postgres),
[Sentry FastAPI](https://docs.sentry.io/platforms/python/integrations/fastapi/),
and [Alloy Docker logs](https://grafana.com/docs/alloy/latest/reference/components/loki/loki.source.docker/).
