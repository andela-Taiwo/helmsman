"""Choosing a node for a pod.

The scheduler is a pure function of the cluster: given nodes, the resources already used on
each, and a pod, it returns a placement or a reason. No clock, no randomness, no mutation.
That is what makes rescheduling testable: run it again after a node disappears.

Predicates, in order: the node is ready, the pod tolerates its taints, and the pod's request
fits in what is left. Among the nodes that pass, `least-allocated` picks the emptiest by
fraction of capacity used, and `first-fit` keeps declaration order.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum

from miniorch.models import Node, Pod, Resources, tolerates


class Strategy(StrEnum):
    LEAST_ALLOCATED = "least-allocated"
    FIRST_FIT = "first-fit"


@dataclass(frozen=True, slots=True)
class Placement:
    node_name: str | None
    reason: str | None = None

    @property
    def scheduled(self) -> bool:
        return self.node_name is not None


def _fits(node: Node, pod: Pod, used: Resources) -> bool:
    if not node.ready:
        return False
    if any(not tolerates(pod.tolerations, taint) for taint in node.taints):
        return False
    return (used + pod.request).fits_in(node.allocatable)


def _fraction(used: Resources, pod: Pod, node: Node) -> float:
    """How full the node would be after placing, as the mean of the two dimensions."""
    after = used + pod.request
    cpu = after.cpu_millis / node.allocatable.cpu_millis if node.allocatable.cpu_millis else 0.0
    memory = (
        after.memory_bytes / node.allocatable.memory_bytes if node.allocatable.memory_bytes else 0.0
    )
    return (cpu + memory) / 2


def schedule(
    nodes: Sequence[Node],
    pod: Pod,
    *,
    used: Mapping[str, Resources] | None = None,
    strategy: Strategy = Strategy.LEAST_ALLOCATED,
) -> Placement:
    allocated = used or {}
    candidates: list[tuple[Node, Resources]] = []
    for node in nodes:
        current = allocated.get(node.name, Resources())
        if _fits(node, pod, current):
            candidates.append((node, current))

    if not candidates:
        return Placement(None, "no node has room")

    if strategy is Strategy.FIRST_FIT:
        return Placement(candidates[0][0].name)

    # Deterministic: score, then name. Identical nodes always resolve the same way.
    best = min(candidates, key=lambda pair: (_fraction(pair[1], pod, pair[0]), pair[0].name))
    return Placement(best[0].name)
