"""Reconciliation: make the cluster match the deployments.

The controller is a diff, not a script. For each deployment it compares desired replicas
with the pods that already carry its owner, creates the missing ones and deletes the surplus.
Running it with nothing to do writes nothing — which is the property a controller has to have,
because it runs constantly.

Surplus pods are removed highest-numbered first, so the choice does not depend on storage
order and a second run sees the same world.
"""

from __future__ import annotations

from dataclasses import dataclass

from miniorch.models import Deployment, Pod
from miniorch.store import Store


@dataclass(frozen=True, slots=True)
class ReconcileResult:
    created: list[str]
    deleted: list[str]


def desired_name(deployment: Deployment, index: int) -> str:
    return f"{deployment.name}-{index}"


def reconcile(store: Store) -> ReconcileResult:
    created: list[str] = []
    deleted: list[str] = []

    for deployment in store.list_deployments():
        owned = sorted(
            (pod for pod in store.list_pods() if pod.owner == deployment.name),
            key=lambda pod: pod.name,
        )

        for index in range(deployment.replicas):
            name = desired_name(deployment, index)
            if any(pod.name == name for pod in owned):
                continue
            pod = Pod(
                name=name,
                request=deployment.request,
                tolerations=deployment.tolerations,
                owner=deployment.name,
            )
            store.put_pod(pod)
            created.append(name)

        for pod in owned[deployment.replicas :]:
            store.delete_pod(pod.name, reason="Surplus")
            deleted.append(pod.name)

    return ReconcileResult(created=created, deleted=deleted)


__all__ = ["ReconcileResult", "reconcile"]
