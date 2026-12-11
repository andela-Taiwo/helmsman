# 0001: Invariants are proven by exhaustive exploration

## Status

Accepted

## Context

An orchestrator is a set of loops acting on shared state. Its bugs live in interleavings: a
node failing between a scheduler's read and its write, two schedulers claiming one pod, a
rolling update interrupted halfway, a reconcile pass that undoes the previous one. Example
tests cover only the orders someone wrote down, and there is no small reference orchestrator
to compare against: Kubernetes is too large to run in a test and is not what this mimics.

## Decision

- On tiny clusters, every reachable state of the real code is explored breadth first, where a
  step is one loop pass, a fault, a user action or the clock advancing. Every invariant in
  RULES.md is checked in every state; the first violation found is a shortest trace.
- An independent checker re-derives the invariants from the event log alone and never
  imports the orchestrator, so a mistake shared by the code and its own tests is still seen.
- Bigger clusters are covered by seeded simulation checked by the same checker, stated
  separately from the exhaustive claims.
- Every invariant has a canary: a planted bug that exploration or the checker must catch.

## Consequences

- Correctness claims are bounded and checkable: "zero violations in all N states of this
  scenario".
- The code must be deterministic (injected clock, seeded randomness, sorted iteration) so
  that a state and a trace mean the same thing every run; RULES.md already requires this.
- State spaces grow fast, so scenarios stay small; the state count is reported with every
  claim.
