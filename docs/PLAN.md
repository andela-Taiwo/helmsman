# Plan: mini-orchestrator

## Core slice (what "built" means here)

A single-process orchestrator that can:

1. hold desired state declaratively (Deployment → ReplicaSet → Pod ideas, not the API schema),
2. reconcile until actual state matches, **idempotently** — running reconcile twice changes
   nothing the second time, and every reconcile reaches that fixed point,
3. schedule pods onto simulated nodes by resource fit, readiness and taints,
4. **reschedule** pods when a node fails or is drained, without ever placing a pod twice,
5. perform a **rolling update** honouring `maxSurge`/`maxUnavailable`,
6. expose all of it through a CLI, with an event log describing what changed and why.

Services, PDB, HPA and quotas are stretch. They are not in the core slice and the README
says so.

## How correctness is proven

An orchestrator fails in interleavings: a node dies between the scheduler's read and its
write, two controllers act on the same deployment, a rolling update is interrupted halfway, a
pod is deleted while it is being placed. Example tests only cover the interleavings someone
thought of. So the invariants in [RULES.md](RULES.md) are checked three independent ways:

- **Exhaustive exploration (the referee).** On tiny clusters (up to 3 nodes, 2 deployments,
  6 pods), every reachable state is explored breadth first, where each step is one of: a
  reconcile pass, a scheduler pass (or two racing schedulers, interleaved at the store),
  a node failing or recovering, a cordon or drain, a deployment scaled or updated, and the
  virtual clock advancing. Every invariant is checked in every state, the number of states is
  stated, and a broken invariant comes back as the shortest sequence of steps that breaks it,
  which replays. The exploration drives the real code, not a model of it.
- **An independent checker** reads only the event log and the scenario and re-derives the
  invariants (no pod on two nodes, no node over allocatable, the availability floor, every
  change with a reason), without importing the scheduler or the controllers.
- **Seeded simulation** for clusters too big to explore: 200-node scenarios from a seed, with
  failure injection, checked by the same checker, and replayable from the seed.
- **Planted bugs (canaries).** Deliberately broken versions that exploration or the checker
  must catch, each kept as a test.

Every claim is stated with its bounds: "zero violations in all N reachable states of this
scenario", never "correct".

## The numbers

- **Exploration:** zero violations of R1 to R12 in every reachable state of the standard
  scenarios (single deployment, two deployments sharing nodes, a node failure, a rolling
  update with surge 1 and unavailable 0, and with surge 0 and unavailable 1), states counted.
- **Simulation:** zero checker violations on 1,000 seeded 200-node scenarios with failures.
- **Convergence:** from any explored state with no further faults, reconcile plus scheduling
  reaches a fixed point within a bounded number of passes, stated per scenario.
- **Teeth:** at least 12 planted bugs, each caught, with its shortest trace:
  1. used resources taken from the pod list without the pods placed earlier in the same pass;
  2. a not-ready node still scored;
  3. a toleration matching on key alone, ignoring value or effect;
  4. a pod claimed without checking it is still pending (two schedulers place it twice);
  5. surplus pods chosen by storage or text order, so reconcile never settles;
  6. a reconcile that deletes and recreates an unchanged pod;
  7. a failed node's pods recreated without deleting the originals (a pod on two nodes);
  8. a pod recreated twice when the node fails during a scheduler pass;
  9. a rolling update that counts terminating pods as available;
  10. `maxSurge` exceeded when an update is interrupted and restarted;
  11. a drain that evicts pods before replacements are scheduled, dropping below the floor;
  12. a state change written without an event.

## Known defects found in review (fix first)

- **Reconcile does not converge at 10 or more replicas.** Pods are named `<deployment>-<n>`
  and sorted as text, so `web-10` sorts before `web-2`. Scaling from 11 to 10 deletes `web-9`
  instead of `web-10`; the next pass recreates `web-9`, the one after deletes it again, for
  ever. This breaks R6 and R11. Reproduce: a deployment with 11 replicas, reconcile, set
  replicas to 10, reconcile four times. Fix by ordering on the numeric index (or a stable
  ordinal stored on the pod), and keep the reproduction as a test.
- **Pending reasons lose information.** The scheduler reports "no node has room" even when
  every node was refused for a taint or for being not ready. A pod's reason must name what
  blocked it (R12).
- **Pods on a node that no longer exists are never rescheduled.** The scheduler loop ignores
  pods whose `node_name` is not a known node; milestone 5 must handle them.
- **`make run` points at an API that does not exist yet** (`uvicorn miniorch.api:app`, and
  neither uvicorn nor FastAPI is a dependency). Remove the target until milestone 9.

## Milestones

Each milestone has a success test, and no milestone starts until the one before passes it.

- [x] **0. Foundation.** Configuration, resource model, taints/tolerations, scheduling
      predicates, property test for over-commitment.
- [x] **1. State store.** SQLite with nodes, pods, deployments; every write in one
      transaction; the store has no scheduling logic.
- [x] **2. Scheduler loop.** Pending pods are placed; `used` is derived from the store, not
      passed in; a placement is a transaction, so two schedulers cannot both take a pod.
- [x] **3. Reconcile.** Deployment → Pods; idempotent by diff, no counters. (Has the first
      defect above.)
- [ ] **4. The fixes, and the explorer.** The known defects fixed test-first. The
      breadth-first explorer over reconcile, scheduler, two racing schedulers, scaling and the
      clock, with shortest traces and state counts; R1 to R6 and R10 to R12 checked in every
      state. *Success:* zero violations in every reachable state of the single and
      two-deployment scenarios; planted bugs 1 to 6 caught with their traces.
- [ ] **5. Node failure and drain.** Heartbeats on the virtual clock, NotReady after a
      timeout, pods deleted and recreated elsewhere, cordon and drain. *Success:* R7 holds in
      every reachable state with one failure; planted bugs 7, 8 and 11 caught.
- [ ] **6. Rolling update.** A new template replaces pods under `maxSurge`/`maxUnavailable`,
      including when interrupted and restarted. *Success:* R8 holds in every reachable state
      of both update scenarios; planted bugs 9 and 10 caught.
- [ ] **7. The independent checker and the simulator.** The event-log checker that imports
      nothing from the orchestrator; seeded 200-node scenarios with failures. *Success:* the
      checker agrees with exploration on every explored state, catches every planted bug, and
      passes 1,000 seeded scenarios; planted bug 12 caught.
- [ ] **8. CLI.** `apply`, `get nodes|pods|deployments`, `describe` (with the pending reason),
      `events`, and `explore SCENARIO` printing the state count or the shortest trace.
      *Success:* everything the library does is reachable from the CLI, tested end to end.
- [ ] **9. HTTP API (stretch).** Thin FastAPI layer over the same service functions the CLI
      uses.

## Invariants the tests must pin

See [RULES.md](RULES.md). Each one gets an example test, a property test where it is a
general statement, exploration where it concerns interleavings, and a canary that proves the
test fails when the invariant is broken.

## Non-goals

- Kubernetes API compatibility: different names, different schema.
- Real containers. A pod is a record; "running" is simulated.
- Authentication, tenancy, persistence beyond one SQLite file.
- Performance claims beyond the stated exploration and simulation budgets. This is a
  correctness exercise.
