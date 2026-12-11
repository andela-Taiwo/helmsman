"""The scheduling loop: read the cluster, place what is pending, record it.

It is deliberately not a daemon. `run_once` performs one pass and returns what it placed,
so a test can call it twice and see the second pass do nothing.
"""

from __future__ import annotations

from dataclasses import dataclass

from miniorch.models import Resources
from miniorch.scheduler import Strategy, schedule
from miniorch.store import Store


@dataclass
class SchedulerLoop:
    store: Store
    strategy: Strategy = Strategy.LEAST_ALLOCATED

    def run_once(self) -> list[str]:
        nodes = self.store.list_nodes()
        pods = self.store.list_pods()

        used: dict[str, Resources] = {node.name: Resources() for node in nodes}
        for pod in pods:
            if pod.node_name is not None and pod.node_name in used:
                used[pod.node_name] = used[pod.node_name] + pod.request

        placed: list[str] = []
        # Sorted, so the order pods are considered does not depend on storage order.
        for pod in sorted((p for p in pods if p.node_name is None), key=lambda p: p.name):
            placement = schedule(nodes, pod, used=used, strategy=self.strategy)
            if placement.node_name is None:
                continue
            if not self.store.claim_pod(pod.name, placement.node_name):
                # Another scheduler claimed it between the read and the write.
                continue
            used[placement.node_name] = used[placement.node_name] + pod.request
            placed.append(pod.name)
        return placed
