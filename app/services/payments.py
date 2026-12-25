from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.database.models import Payment
from app.database.session import SessionLocal


def record_payment(payment: dict) -> dict:
    """Atomic business-key deduplication, also safe across different event IDs."""
    with SessionLocal.begin() as session:
        insert = pg_insert if session.bind.dialect.name == "postgresql" else sqlite_insert
        session.execute(
            insert(Payment)
            .values(**payment)
            .on_conflict_do_nothing(index_elements=[Payment.checkout_session_id])
        )
    return {"checkout_session_id": payment["checkout_session_id"]}
