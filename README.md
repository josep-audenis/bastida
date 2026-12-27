# AutoHarness

### What if AI agents could engineer better AI agents?

AutoHarness is a harness optimizer built from first principles. Give it a task environment and a budget, and it writes an
agent, watches it fail, rewrites it and keeps what works.

A *harness* is the software around a language model: what the model sees, which tools it can use, how it recovers from
errors and when it stops. Think of AutoML, applied to that software instead of to the model.

> **Status: early.** The first test environment and the isolated runner work. The optimizer does not exist yet, and no
> result is claimed. The name is provisional: a separate paper, [AutoHarness (Lou et al., 2026)](https://arxiv.org/abs/2603.03329), and several other
> projects already use it.

## How it will work

```mermaid
flowchart LR
  S[Empty workspace] --> P[Meta-agent writes or changes an agent]
  P --> C[Isolated candidate]
  C --> E[Independent evaluation]
  E -->|failures and costs| O[Optimizer picks what to try next]
  O --> P
  E --> F[Export the best agent]
```

- **Real programs.** A candidate is source code, so the optimizer can change prompts, control flow, tool use or
  verification, or delete parts that do not help.
- **Isolated.** Candidates run without network access or API keys. The host measures and enforces the budget.
- **Honest scores.** Final results come from tasks the optimizer never saw, next to a plain sampling baseline.
- **Full history.** Every candidate, including the failed ones, keeps its code, parents, traces and cost.

## Try the test environment

`orderdesk` is a simulated support desk of an online shop. Agents get a customer's message and a set of tools, and are
scored on what they actually changed in the shop. With Python 3.12 or newer, and nothing to install:

```text
python -m benchmarks.orderdesk
```

This runs a few handwritten agents, without a language model, and shows which kinds of task each one passes.

To run an agent the way generated ones will run, in a locked-down container, you need Docker and this image once:

```text
docker pull python:3.14-slim@sha256:6d1ef73b35eb9aa9e2e268517bc82e2e8ec7a74dbac397b46c70b020331084d0
python -m benchmarks.orderdesk --candidate examples/simple
```

[`examples/simple/agent.py`](examples/simple/agent.py) shows what such an agent looks like. The container limits accidents
and simple misbehaviour. It is not a safe place for deliberately hostile code.

## Roadmap

| Phase | Goal | State |
|---|---|---|
| 0 | Research and architecture | Done, open to revision |
| 1 | Reference environment, runner and evaluator with handwritten agents | Done, except for the model gateway |
| 2 | First optimizer: from an empty workspace to a working, improving agent | Not started |
| 3 | Evolutionary optimizer: populations, recombination, quality against cost | Not started |
| 4 | Interactive replay of real optimization runs | Not started |
| 5 | Evaluation on more sophisticated benchmarks | Not started |

## Read more

- [Architecture proposal](docs/architecture/proposal.md)
- [Decisions](docs/decisions/open-decisions.md)
- [Related work and known traps](docs/research/related-work.md)

This project builds on ideas from [Meta-Harness](https://arxiv.org/abs/2603.28052),
[ADAS](https://arxiv.org/abs/2408.08435), the [Darwin Gödel Machine](https://arxiv.org/abs/2505.22954) and others.

## Contributing

Ideas, criticism and missing related work are welcome in the issues. Coding agents should read [AGENTS.md](AGENTS.md) first.

## License

[MIT](LICENSE)
