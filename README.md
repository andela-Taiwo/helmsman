# Mini-orchestrator

Declarative container orchestration on a simulated cluster: an API server, a scheduler, a
set of controllers, simulated nodes, and a CLI. "Kubernetes in a box" means the ideas —
reconciliation, scheduling, rolling updates — not API compatibility.

> **Status: scheduler and reconciler.** Resource model, tolerations, scheduling predicates, a SQLite
> state store with exclusive pod claims, a scheduling loop that is idempotent on a
> second pass, and a reconciler that creates and removes pods to match a deployment. 33 tests. The controllers, the simulator, the API and the CLI are not built
> yet. See [the plan](docs/PLAN.md), which also lists the defects found in review that
> come first.

## Run the tests

```bash
make setup
make check
```
