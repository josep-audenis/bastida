# Architecture proposal

Status: **proposal, partly built**. The isolated runner and model gateway (section 4) and the first benchmark (section 5)
exist, with a scripted model only. A real provider, the meta-agent, optimizer and archive do not. Evidence is in
[related work](../research/related-work.md); choices that need the owner are in
[open decisions](../decisions/open-decisions.md).

## 1. Feasibility and direction

**Decided by the owner on 2026-12-27:** build our own harness optimizer, as a portfolio project. It does not need to beat
the state of the art or settle a research question.

This is feasible. Meta-Harness, AHE and others show that a model can improve harness code. The goal is a small optimizer
that we understand completely, that produces real improvements on a real task environment, and that shows its evidence.

## 2. Problems in the specification

| # | Issue | Consequence | Proposed change |
|---|---|---|---|
| 1 | The field is treated as mostly open | Novelty claims would be wrong | Claim a working, well-understood optimizer, and credit prior work |
| 2 | "Start from an empty workspace" and "compare edit scopes" are one story | A prompt-only optimizer cannot start from nothing, so the comparison would be unfair | Build generation from empty first; comparing scopes from one shared seed is an optional later experiment |
| 3 | "Equivalent budget" is undefined | The unit can change the winner | Cap dollars; also report tokens, candidates and episodes |
| 4 | Twelve hypotheses | Not testable with one project's budget | Treat them as ideas. Pick one when the optimizer works |
| 5 | A small deterministic benchmark is assumed to be enough | Full-source candidates may hard-code its patterns | Policies vary per task, held-out task families, report model-free solutions separately |
| 6 | Validation is reused during search | Selection bias, 13 to 20 points in one study with 16 items | Separate selection set, logged access, sealed test |
| 7 | Only candidate code is treated as untrusted | The meta-agent reads candidate-written traces, so it can be prompt-injected | Meta-agent has no host shell, credentials or evaluator access; its only output is a file tree |
| 8 | Exported agents run "without the framework", but calls go through its gateway | The export would not run | Export includes a small standalone host for the same protocol |
| 9 | Language independence, multiple providers, robustness partitions, web UI | Work before the first result | Defer; the replay UI follows the first real run. A stdio protocol keeps the language option open at no cost |
| 10 | AutoML analogy | AutoML evaluations are usually cheaper and less noisy | Keep it as motivation, not as a promise |

## 3. Three core architectures

### A. Own evaluation kernel, thin search on top

A small host process owns budgets, tools, state, scoring and traces. Candidates run in containers and reach the host
through one pipe. Search strategies are plain Python functions over an archive of candidates.

- **For:** full control of budget and scope rules; the owner learns the parts that matter; few dependencies.
- **Against:** we must build and test the isolation and accounting ourselves.

### B. Search layer on Inspect AI

[Inspect](https://inspect.aisi.org.uk/) (MIT) already offers sandboxes, limits, logs, scorers and a
[bridge](https://inspect.aisi.org.uk/agent-bridge.html) that runs an agent inside a sandbox while keys stay on the host.

- **For:** least infrastructure; credible in the evaluation community.
- **Against:** fast-moving dependency. By default the bridge drops client settings such as temperature, and host tools
  run only for calls the model proposed. Both would silently distort harness search unless overridden. It also hides the
  mechanisms the owner wants to understand.

### C. Coding agent as the optimizer

The Meta-Harness pattern: keep every candidate, score and trace in a directory and let a coding agent decide what to
inspect and change.

- **For:** little code; strong published results.
- **Against:** proposer and optimizer merge, so search strategies cannot be compared separately. Cost and behaviour
  depend on an external product that changes.

### Comparison and recommendation

| | A. Own kernel | B. Inspect | C. Coding agent |
|---|---|---|---|
| Matched-budget control | Strong | Medium, needs overrides | Weak |
| Edit-scope enforcement | Direct | Must be added | Must be added |
| Infrastructure to build | Most | Least | Little |
| Learning value | High | Low | Medium |
| Optimizer and meta-agent separable | Yes | Yes | No |

**Recommendation: A, with C's filesystem archive.** The archive is easy to inspect and lets a coding agent plug in later as
one proposer among several. **Revisit if** isolation and accounting are not working within the Phase 1 slice; then move the
runner to B and keep the environment and search code.

A distributed service with queues and a database was rejected: one developer machine is enough for the first experiments.

## 4. Proposed design

```mermaid
flowchart LR
  subgraph Host["Trusted host process"]
    O[Optimizer<br/>plain Python] -->|parent + evidence| M[Meta-agent<br/>model calls only]
    M -->|file tree| V[Scope and format check]
    V --> A[(Candidate archive)]
    A --> R[Runner]
    R <--> G[Gateway<br/>budget ledger]
    G --> T[Tools and world state]
    T --> E[Evaluator]
    E --> L[(Event log)]
    G --> L
    L -->|dev evidence only| O
  end
  subgraph Box["Container, no network"]
    C[Candidate process]
  end
  R -->|start, stop| C
  C <-->|JSON-RPC over stdin/stdout| G
  G --> P[Model provider or scripted model]
  X[(Sealed test tasks)] -.->|final evaluation only| R
```

### Candidate representation

| Representation | Expressive | Easy to mutate safely | Easy to analyse | Verdict |
|---|---|---|---|---|
| Arbitrary source | Highest | Low, many broken candidates | Low | Required: the optimizer must be able to change logic |
| Structured configuration | Low | High | High | Included as `config.json` |
| Graph or DSL | Medium | Medium | High | Reject as the format; it bounds what can be found |
| Hybrid: source tree with prompts and settings in their own files | Highest | Adjustable | Medium | **Recommended** |

A candidate is a directory, identified by the hash of its contents:

```text
candidate/
  prompts/*.md      prompts
  config.json       model settings, limits, switches
  agent.py          control flow and tool use; the runner starts this file
```

A manifest with an entry command can follow when candidates in other languages are needed.

**Edit scope is a list of writable paths.** The host rejects any proposal that changes another path. The default is the
whole directory; narrowing the list gives a prompt-only optimizer for free. Candidates use only the Python standard library at first, which removes
dependency installation from the problem. Descriptors such as model calls per task and lines of code are measured from
runs and files, never declared by the candidate.

### Execution protocol

| Option | Works with networking off | Portable | Main cost |
|---|---|---|---|
| **JSON-RPC lines over stdio** | Yes | Windows, Linux, macOS | A stray `print` corrupts the stream |
| Unix socket | Yes | Windows host to Linux container not confirmed | Portability |
| Local HTTP with a proxy | No | Yes | A network path to lock down |
| MCP over stdio | Yes | Yes | Roles inverted: the client launches the server, and servers must not send requests |

**Recommendation:** [JSON-RPC 2.0](https://www.jsonrpc.org/specification), one message per line, over container stdio.
The host sends `run` with the task. The candidate may send `tool.call` and `model.call`. Its response to `run` is
the final answer. The runner handles one request at a time for now; request ids allow parallel calls later. The helper
module `harness.py` redirects ordinary output to stderr. A loopback HTTP adapter can come later so that
standard provider SDKs work; Inspect shows that this pattern is viable.

```mermaid
sequenceDiagram
  participant H as Host gateway
  participant C as Candidate
  H->>C: run(task)
  C->>H: model.call(messages, tools, max_output_tokens)
  H->>H: reserve worst-case cost, or refuse
  H-->>C: response and remaining budget
  C->>H: tool.call(name, arguments)
  H->>H: check permission, change state, log
  H-->>C: observation
  C-->>H: answer, as the response to run
  H->>H: score host-held state, destroy container
```

Reserving the worst-case cost before each call makes the budget a real cap. LiteLLM's documentation says its own budget
reservation is [not a hard ceiling](https://docs.litellm.ai/docs/proxy/budgets), and its PyPI package was
[compromised in March 2026](https://docs.litellm.ai/blog/security-update-march-2026). The gateway is therefore a thin
internal interface.

**Built** in [`bastida/gateway.py`](../../bastida/gateway.py), with a scripted model. One budget covers a run
and a second one covers all runs together. A call that could exceed the run budget is refused and the candidate is told, so it can finish
without the model. An empty total budget stops everything, because that is not the candidate's fault. The candidate cannot
choose the model or pass options other than messages, tools and an output limit.

Open until the first real provider: the worst case counts one token per byte of input, which is too high for English text
and ignores tokens that a provider adds itself. Time spent waiting for the model counts towards the run's time limit.

### Isolation

| Option | Boundary | Fit |
|---|---|---|
| Subprocess | None | Trusted handwritten agents and tests only |
| **Hardened Docker** | Shared kernel | Default for generated code on a developer machine |
| [gVisor](https://gvisor.dev/docs/) | User-space kernel | Opt-in on Linux; Docker Desktop support not confirmed |
| MicroVM ([Firecracker](https://github.com/firecracker-microvm/firecracker), [Docker Sandboxes](https://docs.docker.com/sandboxes/security/isolation/)) | Separate kernel | Later. Firecracker needs Linux KVM; Docker Sandboxes needs a Docker sign-in |

**Built** in [`bastida/runner.py`](../../bastida/runner.py), with hostile candidates as tests. Flags: no network, non-root user, read-only root, temporary work directory, all capabilities dropped,
`no-new-privileges`, default seccomp profile, and limits on memory, CPU, processes, time and output size. One container per
trial. No host mounts beyond the candidate files, read-only, and no Docker socket.

**This is not a boundary against a determined attacker.** A kernel or Docker flaw could expose the host. Unattended runs
should use a disposable machine or a microVM.

**Cost of a container per trial.** On the development machine a run without a model takes about 2.5 to 3.5 seconds, longer
when the machine is busy. A plain `docker run` took about 3 seconds there, so this is mostly Docker. Startup counts towards
the time limit. Only Docker Desktop on Windows has been tested; on native Linux the container user must be able to read
the candidate's directory.

Rules that do not depend on the container: keys, tools, world state, evaluator and test tasks stay in the host process.
Scores come only from state the host holds. Generated code is never imported into the host.

### Storage

One directory per experiment: candidate trees by hash, an append-only JSONL event log, and a configuration file with model
ids, prices, seeds and image digest. Lineage is a list of parent hashes. SQLite can index these files once scanning them
becomes slow. It should not be the source of truth.

## 5. First benchmark: `orderdesk`

**Built.** Code in [`benchmarks/orderdesk`](../../benchmarks/orderdesk). It is a simulated support desk of an online shop,
held in memory. An agent receives a customer's message, uses tools and returns an answer. It is where the optimizer is
developed and debugged. More sophisticated benchmarks will be evaluated later; which ones is still open.

It follows [tau-bench](https://arxiv.org/abs/2406.12045) in scoring the final state, and
[AppWorld](https://arxiv.org/abs/2407.18901) in penalizing changes nobody asked for.

- **Tools:** `get_customer`, `find_orders`, `get_order`, `get_policy`, `issue_refund`, `cancel_order`, `update_address`,
  `ask_customer`, `escalate`. They reject impossible actions but not forbidden ones: following the policy is the agent's job.
- **Ten task families**, among them cancellations, full and partial refunds, a missing order number, a tool that fails
  temporarily, somebody else's order and two requests in one message. In most families half of the requests must be refused.
- **Policies differ per task**, so an agent must read them.
- **Success:** the final state equals the goal state exactly and the answer is right. Refusals need the correct reason.
  Otherwise an agent that does nothing would pass every task that must be refused.
- **Splits:** `dev`, `selection`, `test`, and `test_unseen` with two families that appear nowhere else. Report the two test
  results separately.

**Checks before any search:**

| Check | State |
|---|---|
| A handwritten agent that sees only the message and the tools solves every task | Passes |
| Agents that do nothing or only claim success score zero | Passes |
| Always refusing scores low | About a fifth of `dev`, because some refusals are correct |
| Broken and hostile candidates are stopped with a clear reason and reach nothing on the host | Passes for the cases in `tests/test_runner.py` |
| A minimal agent with a language model scores between roughly 20% and 80% | Needs a real model |

**Known limits:** messages come from a few fixed templates, so code with regular expressions can solve everything, as the
handwritten agent shows. If generated agents do the same, the wording needs more variety. The generator is public, so test
tasks are hidden from the optimizer only as long as the host does not pass them on.

## 6. The optimizer

One interface, several strategies. A strategy sees the archive and returns what to try next; the meta-agent writes the
change; the host evaluates it.

```text
archive -> strategy picks parent(s) and evidence -> meta-agent returns a file tree
        -> scope and format check -> smoke test -> evaluate -> archive
```

Build in this order, each on top of the previous one:

1. **Sequential improvement.** Take the best candidate, show its failures, change it, keep it if better.
2. **Independent sampling.** The same machinery without feedback. It is a few lines and is the baseline for everything else.
3. **Evolutionary search.** A population, parent selection, mutation, recombination and a quality against cost archive.
   This is where the owner's own ideas go.

Three evaluation habits stay, because they are cheap and make the result believable:

- Report the final score on tasks the optimizer never saw.
- Show the independent-sampling baseline next to every result.
- Repeat a search three times before claiming that it works.

**Scale for one strategy** (planning assumptions, not measurements):

| Stage | Calculation | Episodes |
|---|---|---|
| Development | 3 searches x 10 candidates x 30 tasks | 900 |
| Selection | 3 x top 3 x 40 tasks | 360 |
| Final test | (3 winners + seed + handwritten agent) x 60 tasks x 3 trials | 900 |
| **Total** | | **2,160** |

At an assumed 20,000 input tokens per episode that is about 43 million input tokens, before output and the meta-agent.
At this size only large improvements are distinguishable from noise: with the illustrative variances in the related work,
60 tasks with 3 trials detect differences of about 17 points. That suits a demonstration on a task with plenty of headroom.

## 7. Roadmap

Each phase ends with something that runs and can be shown.

| Phase | Deliverable |
|---|---|
| 0. Research | These documents |
| 1. Evaluation | `orderdesk`, runner, gateway, scripted model, handwritten agents, offline tests |
| 2. First optimizer | Empty workspace to working agent, sequential improvement, sampling baseline, export |
| 3. Evolutionary optimizer | Populations, recombination, quality against cost archive, comparison with Phase 2 |
| 4. Replay and visualization | Lineage, code differences, traces and scores from real recorded runs |
| 5. Harder benchmarks | Evaluation on more sophisticated benchmarks, to be chosen later |

Phase 1 layout, to grow only when needed:

```text
bastida/           runner and gateway, later the optimizer; needs no installation
benchmarks/orderdesk/
examples/          handwritten candidates
tests/
```

## 8. Main risks

| Risk | Early signal | Response |
|---|---|---|
| No room to improve | Minimal agent scores above 80% | Harder tasks or a smaller runtime model |
| Benchmark rewards memorization | Large gap between the two test splits | More families and policy variation |
| Most generated candidates crash | Smoke-test failure rate | Repair loop, better protocol helper and examples |
| Runaway cost | Ledger | Hard caps per call, run and experiment |
| Scope creep | A phase without a demo | Cut the phase |
