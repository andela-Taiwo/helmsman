"""SQLite state, with every write in one explicit transaction.

Two properties matter more than the schema:

- a failed transaction leaves no trace, and
- claiming a pod is a single conditional UPDATE, so two schedulers racing cannot both win.

The store has no scheduling or reconciliation logic; it records what happened and appends an
event describing it.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Self

from miniorch.clock import Clock, SystemClock
from miniorch.models import (
    Deployment,
    Node,
    Pod,
    PodPhase,
    Resources,
    Taint,
    Toleration,
)

SCHEMA = """
create table if not exists nodes (
    name text primary key,
    cpu_millis integer not null,
    memory_bytes integer not null,
    ready integer not null,
    taints text not null,
    labels text not null
);
create table if not exists pods (
    name text primary key,
    cpu_millis integer not null,
    memory_bytes integer not null,
    tolerations text not null,
    node_name text,
    phase text not null,
    owner text
);
create table if not exists deployments (
    name text primary key,
    replicas integer not null,
    cpu_millis integer not null,
    memory_bytes integer not null,
    tolerations text not null
);
create table if not exists events (
    id integer primary key autoincrement,
    at text not null,
    kind text not null,
    subject text not null,
    reason text not null,
    message text not null
);
"""


@dataclass(frozen=True, slots=True)
class Event:
    at: datetime
    kind: str
    subject: str
    reason: str
    message: str


def _dump_taints(taints: tuple[Taint, ...]) -> str:
    return json.dumps([{"key": t.key, "value": t.value, "effect": t.effect} for t in taints])


def _load_taints(raw: str) -> tuple[Taint, ...]:
    items: list[dict[str, Any]] = json.loads(raw)
    return tuple(
        Taint(key=item["key"], value=item["value"], effect=item["effect"]) for item in items
    )


def _dump_tolerations(tolerations: tuple[Toleration, ...]) -> str:
    return json.dumps(
        [
            {"key": t.key, "operator": t.operator, "value": t.value, "effect": t.effect}
            for t in tolerations
        ]
    )


def _load_tolerations(raw: str) -> tuple[Toleration, ...]:
    items: list[dict[str, Any]] = json.loads(raw)
    return tuple(
        Toleration(
            key=item["key"],
            operator=item["operator"],
            value=item["value"],
            effect=item["effect"],
        )
        for item in items
    )


class Transaction:
    """The write surface, used through `Store.transaction()`."""

    def __init__(self, connection: sqlite3.Connection, clock: Clock) -> None:
        self._connection = connection
        self._clock = clock

    def put_node(self, node: Node) -> None:
        self._connection.execute(
            "insert into nodes (name, cpu_millis, memory_bytes, ready, taints, labels) "
            "values (?, ?, ?, ?, ?, ?) "
            "on conflict(name) do update set cpu_millis=excluded.cpu_millis, "
            "memory_bytes=excluded.memory_bytes, ready=excluded.ready, "
            "taints=excluded.taints, labels=excluded.labels",
            (
                node.name,
                node.allocatable.cpu_millis,
                node.allocatable.memory_bytes,
                int(node.ready),
                _dump_taints(node.taints),
                json.dumps(node.labels),
            ),
        )
        self._event("NodeRegistered", node.name, "Registered", "")

    def put_pod(self, pod: Pod) -> None:
        # A claimed pod is not overwritten: its placement is a fact, not a suggestion.
        self._connection.execute(
            "insert into pods "
            "(name, cpu_millis, memory_bytes, tolerations, node_name, phase, owner) "
            "values (?, ?, ?, ?, ?, ?, ?) "
            "on conflict(name) do update set cpu_millis=excluded.cpu_millis, "
            "memory_bytes=excluded.memory_bytes, tolerations=excluded.tolerations "
            "where pods.node_name is null",
            (
                pod.name,
                pod.request.cpu_millis,
                pod.request.memory_bytes,
                _dump_tolerations(pod.tolerations),
                pod.node_name,
                pod.phase.value,
                pod.owner,
            ),
        )
        self._event("PodCreated", pod.name, "Created", pod.owner or "")

    def put_deployment(self, deployment: Deployment) -> None:
        self._connection.execute(
            "insert into deployments (name, replicas, cpu_millis, memory_bytes, tolerations) "
            "values (?, ?, ?, ?, ?) "
            "on conflict(name) do update set replicas=excluded.replicas, "
            "cpu_millis=excluded.cpu_millis, memory_bytes=excluded.memory_bytes, "
            "tolerations=excluded.tolerations",
            (
                deployment.name,
                deployment.replicas,
                deployment.request.cpu_millis,
                deployment.request.memory_bytes,
                _dump_tolerations(deployment.tolerations),
            ),
        )
        self._event("DeploymentApplied", deployment.name, "Applied", str(deployment.replicas))

    def delete_pod(self, pod_name: str, reason: str) -> None:
        self._connection.execute("delete from pods where name = ?", (pod_name,))
        self._event("PodDeleted", pod_name, reason, "")

    def claim_pod(self, pod_name: str, node_name: str) -> bool:
        cursor = self._connection.execute(
            "update pods set node_name = ?, phase = ? "
            "where name = ? and node_name is null and phase = ?",
            (node_name, PodPhase.RUNNING.value, pod_name, PodPhase.PENDING.value),
        )
        won = cursor.rowcount == 1
        if won:
            self._event("PodScheduled", pod_name, "Scheduled", node_name)
        return won

    def _event(self, kind: str, subject: str, reason: str, message: str) -> None:
        self._connection.execute(
            "insert into events (at, kind, subject, reason, message) values (?, ?, ?, ?, ?)",
            (self._clock.now().isoformat(), kind, subject, reason, message),
        )


class Store:
    def __init__(self, path: Path | str, clock: Clock | None = None) -> None:
        self._clock = clock or SystemClock()
        self._connection = sqlite3.connect(str(path), isolation_level=None)
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("pragma journal_mode=wal")
        self._connection.executescript(SCHEMA)

    def close(self) -> None:
        self._connection.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    @contextmanager
    def transaction(self) -> Generator[Transaction]:
        # BEGIN IMMEDIATE takes the write lock up front, so a transaction either runs alone
        # or fails loudly rather than upgrading to a lock halfway through.
        self._connection.execute("begin immediate")
        try:
            yield Transaction(self._connection, self._clock)
        except BaseException:
            self._connection.execute("rollback")
            raise
        else:
            self._connection.execute("commit")

    def put_node(self, node: Node) -> None:
        with self.transaction() as tx:
            tx.put_node(node)

    def put_pod(self, pod: Pod) -> None:
        with self.transaction() as tx:
            tx.put_pod(pod)

    def put_deployment(self, deployment: Deployment) -> None:
        with self.transaction() as tx:
            tx.put_deployment(deployment)

    def delete_pod(self, pod_name: str, reason: str = "Deleted") -> None:
        with self.transaction() as tx:
            tx.delete_pod(pod_name, reason)

    def claim_pod(self, pod_name: str, node_name: str) -> bool:
        with self.transaction() as tx:
            return tx.claim_pod(pod_name, node_name)

    def get_node(self, name: str) -> Node | None:
        row = self._connection.execute("select * from nodes where name = ?", (name,)).fetchone()
        return _node(row) if row is not None else None

    def list_nodes(self) -> list[Node]:
        rows = self._connection.execute("select * from nodes order by name").fetchall()
        return [_node(row) for row in rows]

    def get_pod(self, name: str) -> Pod | None:
        row = self._connection.execute("select * from pods where name = ?", (name,)).fetchone()
        return _pod(row) if row is not None else None

    def list_pods(self) -> list[Pod]:
        rows = self._connection.execute("select * from pods order by name").fetchall()
        return [_pod(row) for row in rows]

    def list_deployments(self) -> list[Deployment]:
        rows = self._connection.execute("select * from deployments order by name").fetchall()
        return [_deployment(row) for row in rows]

    def events(self) -> list[Event]:
        rows = self._connection.execute("select * from events order by id").fetchall()
        return [
            Event(
                at=datetime.fromisoformat(row["at"]),
                kind=row["kind"],
                subject=row["subject"],
                reason=row["reason"],
                message=row["message"],
            )
            for row in rows
        ]


def _node(row: sqlite3.Row) -> Node:
    labels: dict[str, str] = json.loads(row["labels"])
    return Node(
        name=row["name"],
        allocatable=Resources(row["cpu_millis"], row["memory_bytes"]),
        ready=bool(row["ready"]),
        taints=_load_taints(row["taints"]),
        labels=labels,
    )


def _pod(row: sqlite3.Row) -> Pod:
    return Pod(
        name=row["name"],
        request=Resources(row["cpu_millis"], row["memory_bytes"]),
        tolerations=_load_tolerations(row["tolerations"]),
        node_name=row["node_name"],
        phase=PodPhase(row["phase"]),
        owner=row["owner"],
    )


def _deployment(row: sqlite3.Row) -> Deployment:
    return Deployment(
        name=row["name"],
        replicas=row["replicas"],
        request=Resources(row["cpu_millis"], row["memory_bytes"]),
        tolerations=_load_tolerations(row["tolerations"]),
    )
