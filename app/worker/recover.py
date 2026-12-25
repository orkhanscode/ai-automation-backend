"""Operator recovery for interrupted runs; never reset a live worker's claim."""

import argparse

from sqlalchemy import update

from app.database.models import Event
from app.database.session import SessionLocal


def recover_event(event_id: str) -> bool:
    with SessionLocal.begin() as session:
        result = session.execute(
            update(Event)
            .where(Event.id == event_id, Event.status.in_(("running", "retrying")))
            .values(status="pending", error=None)
        )
    return result.rowcount == 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("event_id")
    parser.add_argument("--workers-stopped", action="store_true")
    args = parser.parse_args()
    if not args.workers_stopped:
        parser.error("Stop all workers and inspect the external effect, then use --workers-stopped")
    if not recover_event(args.event_id):
        parser.error("Event not found, or its status is not running/retrying")
    print("Event set to pending; restart workers and Beat to resume from its checkpoint.")


if __name__ == "__main__":
    main()
