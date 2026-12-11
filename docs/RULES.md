# Invariants

These are the properties that make the system correct. Every one is pinned by a test, checked
in every reachable state by the explorer where it concerns interleavings, and guarded by a
canary that breaks the implementation and shows the test failing.

| # | Invariant | Where |
|---|---|---|
| R1 | A pod's request never exceeds the allocatable of the node it is placed on | `test_scheduling_never_exceeds_allocatable_or_places_a_pod_twice` |
| R2 | No pod is placed on two nodes | same property test |
| R3 | Scheduling is deterministic: the same cluster and pod give the same node | `test_the_choice_is_deterministic_when_nodes_are_identical` |
| R4 | A not-ready node is never chosen | `test_a_not_ready_node_is_not_used` |
| R5 | A taint blocks a pod unless a toleration covers it | `test_a_taint_blocks_a_pod_without_a_toleration` |
| R6 | Reconcile is idempotent: a second run with unchanged desired state writes nothing | milestone 3 (broken at 10+ replicas, see PLAN) |
| R7 | A pod is rescheduled exactly once when its node is lost | milestone 4 |
| R8 | A rolling update never drops below the availability floor | milestone 5 |
| R9 | Every state change appends an event with a reason | `test_every_change_appends_an_event` |
| R10 | Two schedulers racing cannot both claim the same pod | `test_claiming_a_pod_is_exclusive` |
| R11 | Reconcile converges: with no further faults, it reaches a state where the next pass writes nothing, within a bounded number of passes | milestone 4 (exploration) |
| R12 | A pending pod's reason names what blocked it (no room, a taint, a not-ready node) | milestone 4 |

## Rules of the codebase

- No wall clock: time comes from an injected clock, so a test can advance it.
- No unseeded randomness: simulations take a seed.
- No unordered iteration where order affects the outcome (sets of nodes, dict iteration in
  scoring). Sort explicitly.
- A test that sleeps, retries, or depends on timing is a bug in the test or the simulator.
