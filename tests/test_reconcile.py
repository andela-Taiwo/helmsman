"""Reconciliation: make actual match desired, and change nothing when it already does."""

from __future__ import annotations

from pathlib import Path

from miniorch.clock import VirtualClock
from miniorch.controller import reconcile
from miniorch.models import Deployment, Resources
from miniorch.store import Store


def make(tmp_path: Path) -> Store:
    s = Store(tmp_path / "state.db", clock=VirtualClock())
    s.put_node(__import__("miniorch.models", fromlist=["Node"]).Node("n1", Resources(10000, 10000)))
    return s


def deployment(name: str = "web", replicas: int = 3) -> Deployment:
    return Deployment(name=name, replicas=replicas, request=Resources(100, 100))


def test_a_deployment_creates_its_replicas(tmp_path: Path) -> None:
    s = make(tmp_path)
    s.put_deployment(deployment())

    result = reconcile(s)

    assert sorted(result.created) == ["web-0", "web-1", "web-2"]
    assert all(pod.owner == "web" for pod in s.list_pods())


def test_reconciling_twice_creates_nothing(tmp_path: Path) -> None:
    s = make(tmp_path)
    s.put_deployment(deployment())
    reconcile(s)
    events_before = len(s.events())

    result = reconcile(s)

    assert result.created == []
    assert len(s.events()) == events_before, "an idempotent pass writes no events"


def test_scaling_up_adds_only_the_difference(tmp_path: Path) -> None:
    s = make(tmp_path)
    s.put_deployment(deployment(replicas=2))
    reconcile(s)
    s.put_deployment(deployment(replicas=4))

    result = reconcile(s)

    assert sorted(result.created) == ["web-2", "web-3"]
    assert len(s.list_pods()) == 4


def test_scaling_down_removes_the_highest_numbered_pods(tmp_path: Path) -> None:
    s = make(tmp_path)
    s.put_deployment(deployment(replicas=4))
    reconcile(s)
    s.put_deployment(deployment(replicas=2))

    result = reconcile(s)

    assert sorted(result.deleted) == ["web-2", "web-3"]
    assert sorted(pod.name for pod in s.list_pods()) == ["web-0", "web-1"]


def test_a_deployment_with_no_replicas_leaves_nothing_running(tmp_path: Path) -> None:
    s = make(tmp_path)
    s.put_deployment(deployment(replicas=2))
    reconcile(s)
    s.put_deployment(deployment(replicas=0))

    reconcile(s)

    assert s.list_pods() == []


def test_reconcile_does_not_touch_another_deployments_pods(tmp_path: Path) -> None:
    s = make(tmp_path)
    s.put_deployment(deployment("web", 1))
    s.put_deployment(deployment("api", 1))
    reconcile(s)

    result = reconcile(s)

    assert result.deleted == []
    assert sorted(pod.owner or "" for pod in s.list_pods()) == ["api", "web"]
