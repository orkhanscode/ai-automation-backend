from fastapi import FastAPI
from prometheus_client import make_asgi_app

from app.api.routes import router
from app.api.stripe import router as stripe_router
from app.observability import ledger_registry, setup_observability

setup_observability()
app = FastAPI(title="AI Automation Backend", version="0.1.0")
# Register the specific Stripe path before the generic /webhooks/{workflow_name} path.
app.include_router(stripe_router)
app.include_router(router)
# Internal endpoint: Caddy blocks this path at the public edge.
app.mount("/metrics", make_asgi_app(registry=ledger_registry()))


@app.get("/health", tags=["health"])
def health():
    """Liveness only; this endpoint does not probe the database or broker."""
    return {"status": "ok"}
