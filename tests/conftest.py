import os

# Set these before importing any application modules. Never use the developer's DB or AI key.
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["AI_PROVIDER"] = "demo"
os.environ["API_KEY"] = "test-key"
os.environ["NOTIFICATION_PROVIDER"] = "log"
os.environ["SENTRY_DSN"] = ""
os.environ["STRIPE_WEBHOOK_SECRET"] = "whsec_test_only"

import pytest  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.database import session as database  # noqa: E402
from app.database.models import Base  # noqa: E402


@pytest.fixture(autouse=True)
def isolated_database(tmp_path, monkeypatch):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'test.db'}", connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    # Modules imported the factory by name, so replace every consumer consistently.
    from app import observability
    from app.api import routes
    from app.core import events, runner
    from app.services import crm, payments
    from app.worker import recover, tasks

    for module in (database, routes, events, runner, crm, payments, tasks, recover, observability):
        monkeypatch.setattr(module, "SessionLocal", factory)
    yield factory
    engine.dispose()
