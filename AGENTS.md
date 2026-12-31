# Instructions for coding agents

## Current status

Phase 1. The `orderdesk` environment (`benchmarks/orderdesk`), the isolated runner (`bastida/runner.py`) and the model
gateway (`bastida/gateway.py`) exist. The only model is a script, `benchmarks/orderdesk/scripted.py`. A real provider, the
meta-agent and the optimizer do not exist.

```text
python -m benchmarks.orderdesk           demo with handwritten agents
python -m benchmarks.orderdesk --candidate examples/simple    one candidate in Docker
python -m pytest                         tests, need pytest; container tests are skipped without Docker and the image
ruff check . && ruff format --check .    lint and format, need ruff
```

`run_task` runs agents inside the host process. Use it only for handwritten agents. Generated code goes through
`run_isolated`. Whatever a handler passed to `run_candidate` allows is what a candidate can do, so keep handlers narrow.
Every model call goes through a `ModelGateway`: a new one for each run, all sharing one total `Budget`.

The direction is settled; the design in [the proposal](docs/architecture/proposal.md) is not fully approved. Check
[decisions](docs/decisions/open-decisions.md) and get the owner's go-ahead before starting a phase.

## Purpose

Build a harness optimizer from first principles, as a portfolio project through which its owner experiments and learns agent
engineering. It does not have to beat the state of the art. It has to work, be understandable and show honest evidence.

## Working with the owner

- The owner is an experienced AI engineer. Explain mechanisms and trade-offs, not basics.
- For a consequential choice, state the problem, the alternatives, a recommendation and what would change it. Then wait.
- Disagree when the evidence does. Point to prior work when an idea already exists.
- Deliver small vertical slices that can be reviewed in one sitting. Never build several phases at once.
- Ask before spending money, calling a paid API, deploying anything or adding a dependency.

## Boundaries that must hold

- Generated code is untrusted. Never import or run it in the host process; run it only through the isolated runner.
- Candidates never receive API keys, evaluator code, expected answers, test tasks or the Docker socket.
- The host measures and enforces budgets. Scores come from state the host holds, not from what a candidate reports.
- Meta-agent and optimizer never see test tasks or test results. Neither may change the evaluator.
- Treat traces as untrusted input: a candidate can write text that targets the meta-agent.
- Optimizer (chooses what to evaluate and keep) and meta-agent (writes changes) stay separate.
- The core stays free of any specific product or domain. Environments live outside it.

Do not describe containers as sufficient isolation for hostile code.

## Research integrity

- Never invent, estimate or tidy up a result. Label scripted-model output as scripted wherever it appears.
- Report final scores on tasks the optimizer never saw, next to the seed and an independent-sampling baseline.
- State the number of searches, tasks and trials, and the optimization cost, next to every score.
- Keep failed candidates and null results.
- Cite primary sources. Say when a claim was not checked. Do not claim novelty without a fresh search.

## Code

- Python 3.12 or newer, with type annotations. Must work on Windows and Linux.
- Implement execution loops, search, accounting and evaluation here. Use libraries for commodity work. Do not build the core
  on an agent framework.
- Prefer the smallest design that works. Add an abstraction when a second real use exists.
- Test failure paths: timeouts, malformed messages, exhausted budgets, crashed candidates. Tests run offline without keys.
- Do not swallow exceptions, hide network calls or leave placeholders that look finished.

## Documentation

- Update documentation in the same change as the behaviour it describes. Separate what exists from what is planned.
- `docs/research/` holds evidence, `docs/architecture/` design, `docs/decisions/` choices and reasons.
- Write no documentation for features that do not exist, apart from proposals marked as such.
