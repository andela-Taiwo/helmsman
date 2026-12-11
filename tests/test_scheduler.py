from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from helmsman.models import Node, Pod, Resources, Taint, Toleration
from helmsman.scheduler import Strategy, schedule


def node(
    name: str,
    cpu: int = 1000,
    memory: int = 1000,
    ready: bool = True,
    taints: tuple[Taint, ...] = (),
) -> Node:
    return Node(name=name, allocatable=Resources(cpu, memory), ready=ready, taints=taints)


def pod(
    name: str = "p",
    cpu: int = 100,
    memory: int = 100,
    tolerations: tuple[Toleration, ...] = (),
) -> Pod:
    return Pod(name=name, request=Resources(cpu, memory), tolerations=tolerations)


def test_a_pod_is_placed_on_a_node_with_room() -> None:
    placement = schedule([node("a")], pod())

    assert placement.node_name == "a"
    assert placement.reason is None


def test_a_pod_that_fits_nowhere_is_left_pending_with_a_reason() -> None:
    placement = schedule([node("a", cpu=100)], pod(cpu=200))

    assert placement.node_name is None
    assert placement.reason == "no node has room"


def test_a_not_ready_node_is_not_used() -> None:
    placement = schedule([node("a", ready=False)], pod())

    assert placement.node_name is None
    assert placement.reason == "no node has room"


def test_a_taint_blocks_a_pod_without_a_toleration() -> None:
    tainted = node("a", taints=(Taint(key="dedicated", value="gpu"),))

    assert schedule([tainted], pod()).node_name is None
    tolerated = pod(tolerations=(Toleration(key="dedicated", operator="Equal", value="gpu"),))
    assert schedule([tainted], tolerated).node_name == "a"


def test_least_allocated_balances_across_nodes() -> None:
    nodes = [node("a"), node("b")]
    used = {"a": Resources(900, 900), "b": Resources(0, 0)}

    assert schedule(nodes, pod(), used=used).node_name == "b"


def test_first_fit_keeps_declaration_order() -> None:
    nodes = [node("a"), node("b")]

    assert schedule(nodes, pod(), used={}, strategy=Strategy.FIRST_FIT).node_name == "a"


def test_a_full_node_is_skipped() -> None:
    nodes = [node("a"), node("b")]
    used = {"a": Resources(1000, 1000)}

    assert schedule(nodes, pod(), used=used).node_name == "b"


def test_the_choice_is_deterministic_when_nodes_are_identical() -> None:
    nodes = [node("b"), node("a")]

    first = schedule(nodes, pod(), used={})
    second = schedule(list(reversed(nodes)), pod(), used={})

    assert first.node_name == second.node_name == "a"


@settings(max_examples=50, deadline=None)
@given(
    nodes=st.lists(
        st.tuples(st.integers(100, 4000), st.integers(100, 4000)),
        min_size=1,
        max_size=4,
        unique=False,
    ),
    pods=st.lists(
        st.tuples(st.integers(1, 900), st.integers(1, 900)),
        min_size=1,
        max_size=8,
    ),
)
def test_scheduling_never_exceeds_allocatable_or_places_a_pod_twice(
    nodes: list[tuple[int, int]], pods: list[tuple[int, int]]
) -> None:
    cluster = [node(f"n{i}", cpu=cpu, memory=memory) for i, (cpu, memory) in enumerate(nodes)]
    used: dict[str, Resources] = {n.name: Resources() for n in cluster}
    placed: list[str] = []

    for index, (cpu, memory) in enumerate(pods):
        candidate = Pod(name=f"p{index}", request=Resources(cpu, memory))
        placement = schedule(cluster, candidate, used=used)
        if placement.node_name is None:
            continue
        placed.append(candidate.name)
        used[placement.node_name] = used[placement.node_name] + candidate.request

    for name, total in used.items():
        allocatable = next(n.allocatable for n in cluster if n.name == name)
        assert total.fits_in(allocatable), f"{name} over-committed: {total} > {allocatable}"
    assert len(placed) == len(set(placed)), "a pod was placed twice"
