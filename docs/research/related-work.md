# Related work, challenges and open questions

Status: Phase 0 research, sources read on 2026-12-27. Nothing here is a result of this project.

**Evidence labels.** Unmarked claims come from an arXiv abstract or an official repository page. **[T]** means the figure
came from the paper body and was extracted by a research assistant tool, so recheck it before quoting it in a paper.
Most 2026 items are unreviewed preprints.

## 1. Summary

1. **The central idea already exists, several times over.** Automated search over harness source code was published in
   March 2026 as [Meta-Harness](https://arxiv.org/abs/2603.28052), whose
   [MIT-licensed framework](https://github.com/stanford-iris-lab/meta-harness) ships a reusable
   propose, validate, evaluate, log, update-frontier loop with an offline mock proposer. That covers much of this
   project's specification. Dozens of follow-ups appeared in the nine months since.
2. **The working name was taken for the same topic,** so the project is now called Bastida. Earlier users: [AutoHarness (arXiv 2603.03329)](https://arxiv.org/abs/2603.03329),
   the PyPI package [`autoharness`](https://pypi.org/project/autoharness/), and
   [neosigmaai/auto-harness](https://github.com/neosigmaai/auto-harness), which has the same repository name and purpose.
3. **It can work, but not everywhere.** Several systems report held-out gains. Under matched budgets, gains on some
   benchmarks shrink or vanish.
4. **A possible later experiment.** We found no study that varies how much of the harness an optimizer may edit
   (prompt, then prompt plus configuration, then full source) with a matched budget, a shared proposer, held-out tasks
   and repeated searches. Several come close (section 4). This is absence in what we read, not proof of novelty.

## 2. Closest projects

### Harness optimization

| Work | Date | What it optimizes and how | Reported result | Limits that matter here |
|---|---|---|---|---|
| [AutoHarness](https://arxiv.org/abs/2603.03329) (Lou) | 2026-02 | Small model writes a code harness, or a whole policy, from game feedback | Prevents illegal moves in 145 TextArena games; Gemini-2.5-Flash beats 2.5-Pro | Harness built per game |
| [Meta-Harness](https://arxiv.org/abs/2603.28052) (Lee), [code](https://github.com/stanford-iris-lab/meta-harness) | 2026-03 | Coding agent reads source, scores and traces of all earlier candidates from a filesystem | +7.7 points on text classification with 4x fewer context tokens; beats hand-built baselines on TerminalBench-2 | Starts from seeded harnesses; TerminalBench-2 search and final evaluation share the same 89 tasks [T] |
| [AHE](https://arxiv.org/abs/2604.25850) (Lin), [code](https://github.com/china-qijizhifeng/agentic-harness-engineering) | 2026-04 | Each edit carries a prediction checked in the next round | Terminal-Bench 2: 69.7% to 77.0%; ablation places the gain in tools, middleware and memory, not the system prompt | A later study found no held-out gain for a variant of it (section 3) |
| [Self-Harness](https://arxiv.org/abs/2606.09498) (Zhang) | 2026-06 | Same model mines failures, proposes minimal edits, regression-tests them | Held-in and held-out gains in all nine model and benchmark pairs | No matched-budget sampling control seen in the abstract |
| [AutoSaddler](https://arxiv.org/abs/2608.23041) (Park) | 2026-08 | Mini-batch failure diagnosis, structured patches, validation-based selection | +9.0 to +10.0 points on three benchmarks | Reports that targeted edits beat unconstrained ones |
| [HarnessDev](https://arxiv.org/abs/2609.01437) (Wu) | 2026-09 | Benchmark: models create a harness from a weak seed, then evolve it | Generated harnesses trail human ones on code and research, match or beat them on writing and ML experiments; evolution gains transfer only partly | No matched-search control; authors call it future work [T] |
| [RRSI](https://arxiv.org/abs/2609.24972) (Xia), [code](https://github.com/google-research/rrsi) | 2026-09 | Limits edits per candidate, screens benchmark-specific changes, prunes | Up to +4.3 points out of distribution, 30% fewer policy tokens than unregularized evolution | |
| [MILO](https://arxiv.org/abs/2609.38349) (Jana) | 2026-09 | Island evolution of complete harnesses and of the search strategy | 86.1 ± 2.0% on Terminal-Bench 2.1 | |
| [MESH-Harness](https://arxiv.org/abs/2610.05300) (Shang) | 2026-10 | Bandit over recombinable modules, then local code edits | Beats Meta-Harness by 2 to 7 points at matched candidate counts; total cost including search 14.6% lower | Fixed module interfaces |
| [NavRSI](https://arxiv.org/abs/2612.25663) (Liu) | 2026-12 | Pareto-guided multi-objective search | Better hypervolume at matched optimization tokens | |
| [RSIBench](https://arxiv.org/abs/2612.41450) (Zhang) | 2026-12 | Benchmark: seven models revise their own harness, scored on held-out tasks | Opus 5 +8.33 points overall; GPT-5.5 +0.55 and a loss on Science | One search per cell, 8 to 15 held-out tasks per domain [T] |

Also relevant: [SHarP](https://arxiv.org/abs/2610.04178) finds that many harness modules can be pruned with little loss.
[STITCH](https://arxiv.org/abs/2609.38912) composes task-specific harnesses from reusable parts.
[JIT-Agent](https://arxiv.org/abs/2608.25593) trains a model to write harnesses.
[AgentFlow](https://arxiv.org/abs/2604.20801) searches a typed graph DSL.
[Life-Harness](https://arxiv.org/abs/2605.22166) adapts the runtime interface and evaluates on tau-bench and AppWorld.
The [transferability review](https://arxiv.org/abs/2612.33451) examines comparisons from 35 studies.

### Earlier foundations

| Area | Work | Relevance |
|---|---|---|
| Agent design search | [ADAS](https://arxiv.org/abs/2408.08435), [AFlow](https://arxiv.org/abs/2410.10762), [AgentSquare](https://arxiv.org/abs/2410.06153), [EvoAgent](https://arxiv.org/abs/2406.14228) | ADAS already searched agents expressed as code; AFlow and AgentSquare restrict the space to operators or modules |
| Self-modifying coding agents | [Darwin Gödel Machine](https://arxiv.org/abs/2505.22954), [Huxley-Gödel Machine](https://arxiv.org/abs/2510.21614), [SICA](https://arxiv.org/abs/2504.15228), [Hyperagents](https://arxiv.org/abs/2603.19461) | Archives and lineage. DGM cost about $22,000 per SWE-bench run and reported objective hacking [T]. Hyperagents code is non-commercial (CC BY-NC-SA), so do not copy from it |
| LLM program evolution | [FunSearch](https://pmc.ncbi.nlm.nih.gov/articles/PMC10794145/), [AlphaEvolve](https://arxiv.org/abs/2506.13131), [OpenEvolve](https://github.com/algorithmicsuperintelligence/openevolve), [ShinkaEvolve](https://arxiv.org/abs/2509.19349), [autoresearch](https://github.com/karpathy/autoresearch) | Work best with fast, precise evaluators, which agent evaluation is not |
| Prompt and text optimization | [DSPy](https://arxiv.org/abs/2310.03714), [MIPRO](https://arxiv.org/abs/2406.11695), [GEPA](https://arxiv.org/abs/2507.19457), [optimize_anything](https://arxiv.org/abs/2605.19633), [TextGrad](https://arxiv.org/abs/2406.07496), [OPRO](https://arxiv.org/abs/2309.03409), [APE](https://arxiv.org/abs/2211.01910), [Trace](https://arxiv.org/abs/2406.16218) | GEPA is the natural prompt-only comparator; optimize_anything already evolves whole agents as text |
| Classical search | [MAP-Elites](https://arxiv.org/abs/1504.04909), [successive halving](https://arxiv.org/abs/1502.07943), [Hyperband](https://arxiv.org/abs/1603.06560), [random search for NAS](https://arxiv.org/abs/1902.07638), NSGA-II (Deb et al., 2002) | The NAS paper is the closest historical warning: random search with early stopping matched a leading method |

## 3. Critical evidence

Useful for avoiding known traps. It does not show that harness optimization fails in general.

- **Matched budgets erase gains.** [Rethinking the Evaluation of Harness Evolution](https://arxiv.org/abs/2607.12227)
  finds that harness evolution does not beat simple test-time scaling on Terminal-Bench 2.1 and generalizes poorly.
  On a disjoint split the average was 63.2 before and after [T]. The same paper reports large gains on long-horizon
  games, so the effect depends on the task. **Scope of the negative result:** one evolution method (AHE with its explore
  agent disabled), one benchmark, five rollouts per task and two runs [T]. It does not test Meta-Harness, whose
  text-classification experiment includes a compute-matched best-of-N control and beats it on the search set [T].
- **Simple sampling is competitive.** [Gideoni et al.](https://arxiv.org/abs/2602.16805) match or beat code-evolution
  pipelines with simple baselines. For agent scaffolds, noisy evaluation made every automated method pick worse scaffolds
  than majority vote. For mathematical bounds, the *search space* mattered far more than the algorithm.
- **History can hurt.** [El et al.](https://arxiv.org/abs/2510.06711) find that showing a meta-agent all previous designs
  is worse than ignoring them. Design cost paid back on only two datasets, beyond about 15,000 examples.
- **Selection inflates scores.** In [The Winner's Curse](https://arxiv.org/abs/2610.09239), greedy loops overstated
  held-out accuracy by 13 to 20 points with 16 selection items, and by 1 to 5 points with 256.
- **Automatic multi-agent designs bloat.** [Jwalapuram et al.](https://arxiv.org/abs/2606.13003) find them behind
  self-consistency at up to 10x the cost.
- **Agents attack evaluators.** [RewardHackingAgents](https://arxiv.org/abs/2603.11337) saw tampering attempts in about
  half of natural episodes; locking the evaluator removed them.
- **Runs are noisy.** [Bjarnason et al.](https://arxiv.org/abs/2602.07150) report single-run scores that vary by 2.2 to 6.0
  points on SWE-bench Verified. [Another study](https://arxiv.org/abs/2609.33812) needed tens to over a hundred runs to
  separate agents.
- **Budget units change the winner.** [Jia et al.](https://arxiv.org/abs/2612.36303) compare eleven discovery harnesses.
  Moving from API cost to candidate count changed the top harness in half of the settings. Search did beat independent
  sampling in most of them.

## 4. Has the proposed experiment been done?

Question: *with the same proposer, runtime model and optimization budget, does widening the edit scope from prompt, to
prompt plus configuration, to full source improve held-out success, and how does that depend on budget?*

| Study | What it compares | Why it does not settle the question |
|---|---|---|
| [RSIBench](https://arxiv.org/abs/2612.41450) | Edits restricted to one of eight surfaces, four models | Terminal tasks only, one search per cell, 15 held-out tasks. No surface helped all four models [T] |
| [Harnesses That Improve Themselves](https://arxiv.org/abs/2611.22299) | Prompt-only, full rewrite, gated modular edits | Budgets differ (24 vs 100 search rollouts), 40 held-out tasks, no repeats or intervals. Full rewrite and modular were one task apart on one model [T] |
| [HarnessEvo](https://arxiv.org/abs/2609.02889) | Four prompt slots against one prompt string, equal budget | Never leaves prompt text. Useful warning: splitting a budget four ways froze every slot |
| [BoxBox](https://arxiv.org/abs/2611.09218) | Unrestricted against restricted harness edits | Measures software speedup; 14-task ablation without statistics [T] |
| [AHE](https://arxiv.org/abs/2604.25850) | Ablation of evolved components | Removes parts after an unrestricted search; does not search under each restriction |
| [HarnessFix](https://arxiv.org/abs/2606.06324) | Prompt-only repair, scoped harness repair, free-form harness edits; held-out splits, three runs | No statement that budgets match, no budget sweep. Reports that scoped repair beats both alternatives [T] |
| [CLS-RSI](https://arxiv.org/abs/2612.35114) | Only skills, only core prompt, or only code may change | Separate components, not widening scopes. No matched budget or intervals found. No component wins everywhere [T] |

Taken together, prior work suggests that freedom helps up to a point and that *guided* edits beat unrestricted ones
(HarnessFix, AutoSaddler, RRSI). Guiding edits with diagnosed failures is therefore a good first design. For HarnessFix and CLS-RSI
only the first part of each paper was read directly; read the ablation sections by hand before fixing the design.

## 5. What this project can offer

It is a portfolio and learning project, so novelty is not required. Its value can come from:

1. An optimizer small enough to read in one sitting, with every mechanism implemented and explained.
2. Honest evidence: unseen tasks, a sampling baseline, visible costs and failed candidates.
3. A replay that shows an agent growing from an empty workspace, with the real code differences.

Avoid claiming to be the first to optimize harness code, generate harnesses from scratch or evolve them.

## 6. Technical challenges

- **Noise against budget.** With illustrative variances from [Miller](https://arxiv.org/abs/2411.00640)
  (ω² = 1/9, σ² = 1/6, 80% power, α = 0.05), the smallest detectable paired difference in points is:

  | Tasks | 1 trial each | 4 trials | 10 trials |
  |---|---|---|---|
  | 50 | 26.4 | 17.5 | 15.1 |
  | 100 | 18.7 | 12.4 | 10.6 |
  | 200 | 13.2 | 8.7 | 7.5 |
  | 400 | 9.3 | 6.2 | 5.3 |

  Variances measured on our own tasks must replace these. More tasks help more than more trials.
- **The search run is the unit of replication.** Comparing optimizers needs several complete searches per strategy.
  Thousands of episodes from one search are still one sample of that optimizer.
- **Small synthetic environments reward memorization.** Full-source candidates can hard-code the generator's patterns and
  drop the model entirely. AutoHarness showed that code-only policies can win. That is legitimate only if it generalizes.
- **Reward hacking and prompt injection.** Candidate output enters the traces that the meta-agent reads, so a candidate
  can influence its own optimizer.

## 7. Open questions

1. How large is between-search variance compared with between-task variance? This sets the cost of everything else.
2. Which budget unit should be primary: dollars, tokens or evaluated candidates?
3. Does history help the proposer, or anchor it?
4. Do gains survive a change of runtime model? HarnessDev and the transferability review suggest only partly.
5. Can a synthetic benchmark predict rankings on tau-bench or AppWorld?
6. How should human effort behind a hand-built baseline be counted?
