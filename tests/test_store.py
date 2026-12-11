"""The store is the only place state lives. It must never half-write."""

from __future__ import annotations

from pathlib import Path

import pytest

from helmsman.clock import VirtualClock
from helmsman.models import Node, Pod, PodPhase, Resources, Taint
from helmsman.store import Store, Transaction


def store(tmp_path: Path) -> Store:
    return Store(tmp_path / "state.db", clock=VirtualClock())


def test_a_node_round_trips(tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    s = store(tmp_path)
    node = Node("n1", Resources(4000, 8_000), ready=True, taints=(Taint("dedicated", "gpu"),))

    s.put_node(node)

    assert s.get_node("n1") == node
    assert s.list_nodes() == [node]


def test_a_pod_round_trips(tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    s = store(tmp_path)
    pod = Pod(name="p1", request=Resources(500, 1000))

    s.put_pod(pod)

    assert s.get_pod("p1") == pod


def test_a_failed_transaction_writes_nothing(tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    s = store(tmp_path)

    def explode(tx: Transaction) -> None:
        tx.put_node(Node("n1", Resources(100, 100)))
        raise RuntimeError("mid-transaction failure")

    with pytest.raises(RuntimeError), s.transaction() as tx:
        explode(tx)

    assert s.list_nodes() == []


def test_claiming_a_pod_is_exclusive(tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    s = store(tmp_path)
    s.put_pod(Pod(name="p1", request=Resources(1, 1)))

    first = s.claim_pod("p1", "node-a")
    second = s.claim_pod("p1", "node-b")

    assert first is True
    assert second is False, "a pod must never be claimed twice"
    claimed = s.get_pod("p1")
    assert claimed is not None
    assert claimed.node_name == "node-a"
    assert claimed.phase is PodPhase.RUNNING


def test_every_change_appends_an_event(tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    s = store(tmp_path)
    s.put_node(Node("n1", Resources(100, 100)))
    s.put_pod(Pod(name="p1", request=Resources(1, 1)))
    s.claim_pod("p1", "n1")

    events = s.events()

    assert [event.kind for event in events] == ["NodeRegistered", "PodCreated", "PodScheduled"]
    assert events[-1].subject == "p1"
