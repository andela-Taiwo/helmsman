"""The loop turns pending pods into scheduled ones, and does nothing on a second pass."""

from __future__ import annotations

from pathlib import Path

from miniorch.clock import VirtualClock
from miniorch.loop import SchedulerLoop
from miniorch.models import Node, Pod, PodPhase, Resources
from miniorch.store import Store


def make(tmp_path: Path) -> Store:
    s = Store(tmp_path / "state.db", clock=VirtualClock())
    s.put_node(Node("a", Resources(1000, 1000)))
    s.put_node(Node("b", Resources(1000, 1000)))
    return s


def test_pending_pods_are_placed(tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    s = make(tmp_path)
    s.put_pod(Pod(name="p1", request=Resources(100, 100)))
    s.put_pod(Pod(name="p2", request=Resources(100, 100)))

    placed = SchedulerLoop(s).run_once()

    assert sorted(placed) == ["p1", "p2"]
    assert all(p.phase is PodPhase.RUNNING for p in s.list_pods())


def test_a_second_pass_places_nothing(tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    s = make(tmp_path)
    s.put_pod(Pod(name="p1", request=Resources(100, 100)))
    loop = SchedulerLoop(s)
    loop.run_once()

    assert loop.run_once() == []


def test_placement_respects_what_is_already_running(tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    s = make(tmp_path)
    s.put_pod(Pod(name="p1", request=Resources(900, 900)))
    loop = SchedulerLoop(s)
    loop.run_once()
    s.put_pod(Pod(name="p2", request=Resources(900, 900)))

    placed = loop.run_once()

    assert placed == ["p2"]
    nodes = {pod.name: pod.node_name for pod in s.list_pods()}
    assert nodes["p1"] != nodes["p2"], "two 900-unit pods cannot share a 1000-unit node"


def test_two_schedulers_cannot_claim_the_same_pod(tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    s = make(tmp_path)
    s.put_pod(Pod(name="p1", request=Resources(100, 100)))
    # Two loops on separate connections, as two processes would be.
    first = SchedulerLoop(Store(tmp_path / "state.db", clock=VirtualClock()))
    second = SchedulerLoop(Store(tmp_path / "state.db", clock=VirtualClock()))

    placed_first = first.run_once()
    placed_second = second.run_once()

    assert placed_first == ["p1"]
    assert placed_second == []
