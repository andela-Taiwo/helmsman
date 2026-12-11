"""The objects the cluster manipulates: resources, nodes, pods, taints.

Kept as plain dataclasses: the simulator must be able to construct, copy and compare them
cheaply, and nothing here should touch a database or the clock.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Literal


@dataclass(frozen=True, slots=True)
class Resources:
    """CPU in millicores, memory in bytes. Both are non-negative integers."""

    cpu_millis: int = 0
    memory_bytes: int = 0

    def __post_init__(self) -> None:
        if self.cpu_millis < 0:
            raise ValueError("cpu_millis must not be negative")
        if self.memory_bytes < 0:
            raise ValueError("memory_bytes must not be negative")

    def __add__(self, other: Resources) -> Resources:
        return Resources(self.cpu_millis + other.cpu_millis, self.memory_bytes + other.memory_bytes)

    def minus(self, other: Resources) -> Resources:
        """Subtract, refusing to go negative: a negative remainder is a bug, not a number."""
        if other.cpu_millis > self.cpu_millis or other.memory_bytes > self.memory_bytes:
            raise ValueError(f"{other} does not fit in {self}")
        return Resources(self.cpu_millis - other.cpu_millis, self.memory_bytes - other.memory_bytes)

    def fits_in(self, other: Resources) -> bool:
        return self.cpu_millis <= other.cpu_millis and self.memory_bytes <= other.memory_bytes


@dataclass(frozen=True, slots=True)
class Taint:
    key: str
    value: str = ""
    effect: Literal["NoSchedule", "NoExecute", "PreferNoSchedule"] = "NoSchedule"


@dataclass(frozen=True, slots=True)
class Toleration:
    key: str = ""
    operator: Literal["Equal", "Exists"] = "Equal"
    value: str = ""
    effect: Literal["NoSchedule", "NoExecute", "PreferNoSchedule"] | None = None


def tolerates(tolerations: tuple[Toleration, ...], taint: Taint) -> bool:
    """Whether any toleration covers this taint."""
    for toleration in tolerations:
        if toleration.effect is not None and toleration.effect != taint.effect:
            continue
        if toleration.operator == "Exists":
            if toleration.key == taint.key:
                return True
            continue
        if toleration.key == taint.key and toleration.value == taint.value:
            return True
    return False


class PodPhase(StrEnum):
    PENDING = "Pending"
    RUNNING = "Running"
    SUCCEEDED = "Succeeded"
    FAILED = "Failed"


@dataclass(frozen=True, slots=True)
class Node:
    name: str
    allocatable: Resources
    ready: bool = True
    taints: tuple[Taint, ...] = ()
    labels: dict[str, str] = field(default_factory=dict[str, str])


@dataclass(frozen=True, slots=True)
class Pod:
    name: str
    request: Resources
    tolerations: tuple[Toleration, ...] = ()
    node_name: str | None = None
    phase: PodPhase = PodPhase.PENDING
    owner: str | None = None


@dataclass(frozen=True, slots=True)
class Deployment:
    """Desired state: N pods with this shape. The controller owns the difference."""

    name: str
    replicas: int
    request: Resources
    tolerations: tuple[Toleration, ...] = ()

    def __post_init__(self) -> None:
        if self.replicas < 0:
            raise ValueError("replicas must not be negative")
