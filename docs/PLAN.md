# Plan: mini-orchestrator

## Core slice (what "built" means here)

A single-process orchestrator that can:

1. hold desired state declaratively (Deployment → ReplicaSet → Pod ideas, not the API schema),
2. reconcile until actual state matches, **idempotently** — running reconcile twice changes
   nothing the second time,
3. schedule pods onto simulated nodes by resource fit, readiness and taints,
4. **reschedule** pods when a node fails or is drained, without ever placing a pod twice,
5. perform a **rolling update** honouring `maxSurge`/`maxUnavailable`,
6. expose all of it through a CLI, with an event log describing what changed and why.

Services, PDB, HPA and quotas are stretch. They are not in the core slice and the README
says so.

## Milestones

- [x] **0. Foundation.** Configuration, resource model, taints/tolerations, scheduling
      predicates, property test for over-commitment. 18 tests.
- [x] **1. State store.** SQLite with nodes, pods, deployments; every write in one
      transaction; the store has no scheduling logic.
- [x] **2. Scheduler loop.** Pending pods are placed; `used` is derived from the store, not
      passed in; a placement is a transaction, so two schedulers cannot both take a node.
- [ ] **3. Reconcile.** Deployment → ReplicaSet → Pods; idempotent by construction (desired
      vs observed diff, no counters).
- [ ] **4. Node failure.** A node that stops heartbeating is marked NotReady, its pods are
      deleted and recreated elsewhere; a test kills a node and asserts every pod lands once.
- [ ] **5. Rolling update.** maxSurge/maxUnavailable respected at every step, including when
      the update is interrupted; a test asserts the availability floor never drops.
- [ ] **6. CLI.** `apply`, `get nodes|pods|deployments`, `describe`, `events`.
- [ ] **7. Simulator.** Virtual clock, node failure injection, resource pressure, cordon and
      drain; scenario file drives a run deterministically from a seed.
- [ ] **8. HTTP API.** Thin FastAPI layer over the same service functions the CLI uses.

## Invariants the tests must pin

See [RULES.md](RULES.md). Each one gets an example test, a property test where it is a
general statement, and a canary that proves the test fails when the invariant is broken.

## Non-goals

- Kubernetes API compatibility: different names, different schema.
- Real containers. A pod is a record; "running" is simulated.
- Authentication, tenancy, persistence beyond one SQLite file.
- Performance claims. This is a correctness exercise.
