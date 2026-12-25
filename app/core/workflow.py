from collections.abc import Callable
from dataclasses import dataclass

from pydantic import BaseModel


@dataclass(frozen=True)
class Context:
    event_id: str
    payload: dict
    results: dict

    def idempotency_key(self, node: str) -> str:
        """Pass this stable key to external APIs that support deduplication."""
        return f"{self.event_id}:{node}"


@dataclass(frozen=True)
class Node:
    name: str
    run: Callable[[Context], dict]


@dataclass(frozen=True)
class Workflow:
    name: str
    description: str
    event_schema: type[BaseModel]
    nodes: tuple[Node, ...]
    # Optional UTC cron expression. Scheduling belongs to the workflow definition.
    schedule: str | None = None
    scheduled_payload: Callable[[], dict] | None = None

    def __post_init__(self):
        names = [node.name for node in self.nodes]
        if not names or len(names) != len(set(names)):
            raise ValueError("Workflow nodes need unique names and at least one node")
        if self.schedule and self.scheduled_payload is None:
            raise ValueError("Scheduled workflows need a payload factory")
