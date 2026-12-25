from sqlalchemy import func, select

from app.database.models import Contact
from app.database.session import SessionLocal


def upsert_contact(email: str, name: str, category: str) -> dict:
    """A real, credential-free integration backed by the local business database."""
    with SessionLocal.begin() as session:
        session.merge(Contact(email=email, name=name, category=category))
    return {"email": email, "category": category}


def contact_summary() -> dict:
    with SessionLocal() as session:
        rows = session.execute(select(Contact.category, func.count()).group_by(Contact.category))
        counts = dict(rows.all())
    return {"contacts": sum(counts.values()), "by_category": counts}
