# Decisions

Record the choice, date and reason here when a decision is settled. Background:
[architecture proposal](../architecture/proposal.md), [related work](../research/related-work.md).

Decisions 2 and 3 affect Phase 1. The rest can wait until the phase named.

## 1. What is this project? **Settled 2026-12-27**

- **Choice:** the owner's own harness optimizer, built as a portfolio project.
- **Reason:** the purpose is to experiment and learn, not to beat or adjudicate published work. Existing results are enough
  evidence that the approach can work.
- **Rejected:** a large controlled study of edit scope against budget. It stays an optional later experiment.

## 2. Does the name stay?

- **Problem:** a February 2026 paper on the same topic is called AutoHarness. The PyPI name `autoharness` is taken by an
  unrelated developer tool. `neosigmaai/auto-harness` has the same repository name and purpose. `auto-harness` returned 404
  on PyPI, but PyPI may reject it as too similar; this was not tested.
- **Recommendation:** rename before publishing anything. Search results, citations and `pip install` would all point
  elsewhere.
- **Cost of waiting:** low now, high after the first article or release.

## 3. Build the evaluation kernel or use Inspect AI?

- **Recommendation:** build a small one. Budget and edit-scope rules are the core of the optimizer, and understanding them
  is a stated goal.
- **Main counter-argument:** Inspect already provides much of the boundary and has far more users testing it.
- **Revisit if:** isolation and accounting are not working by the end of Phase 1.

## 4. What is the first benchmark? **Settled 2026-12-27**

- **Choice:** `orderdesk`, our own simulated shop. More sophisticated benchmarks follow later, to be chosen then.
- **Reason:** cheap, deterministic, easy to debug and to demonstrate.
- **Accepted limit:** results on a home-made benchmark show that the optimizer works, not how it compares with others.

## 5. Which budget unit is primary? (Phase 2)

- **Recommendation:** dollars at a recorded price list, including proposer calls. Tokens are logged as well.

## 6. Which models, and how much money? (Phase 2)

- **Needs the owner:** a spending ceiling for the first optimizer run.
- **Recommendation:** a pinned open-weight model as runtime, for cost and reproducibility, and a strong hosted model as
  meta-agent. Choose exact models in Phase 2 from current documentation and prices.

## 7. Is Docker isolation enough? (Phase 2)

- **Recommendation:** hardened Docker for attended runs; a disposable machine or microVM for unattended ones.
- **Accepted risk:** a container escape would reach the developer's machine.

## 8. How free is the meta-agent? (Phase 2)

- **Options:** (a) model calls that return a file tree; (b) an existing coding agent with a shell.
- **Recommendation:** (a) first. It is cheaper to account for and gives injected text nothing to execute. Checks run in the
  same sandbox as candidates.
- **Main counter-argument:** Meta-Harness credits rich agentic access to past traces for its results. Compare (b) later as a
  separate proposer.

## 9. Does the optimizer show full history to the meta-agent? (Phase 2)

- **Evidence conflicts:** Meta-Harness benefits from it; El et al. found that it hurt.
- **Recommendation:** start with the parent and its failures only, and treat history as an ablation.

## 10. When does evolutionary search start?

- **Recommendation:** Phase 3, once the sequential optimizer works end to end. It needs the same archive, runner and
  meta-agent, and the sequential version is its natural comparison.
