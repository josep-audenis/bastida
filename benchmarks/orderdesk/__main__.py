"""Demo: python -m benchmarks.orderdesk [--candidate DIR]"""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from bastida.gateway import Budget, ModelGateway
from bastida.runner import Limits

from .agents import AGENTS
from .evaluate import Result, run_isolated, run_task
from .scripted import FAKE_PRICE, scripted_model
from .tasks import SPLITS, Task, make_split


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m benchmarks.orderdesk")
    parser.add_argument("--split", choices=SPLITS, default="dev")
    parser.add_argument("--per-family", type=int, default=None, help="default: 20, or 2 with --candidate")
    parser.add_argument("--candidate", type=Path, help="directory with an agent.py, run in Docker")
    parser.add_argument("--workers", type=int, default=4, help="containers at the same time")
    args = parser.parse_args()
    per_family = args.per_family if args.per_family is not None else 2 if args.candidate else 20
    if per_family < 1 or args.workers < 1:
        parser.error("--per-family and --workers must be at least 1")
    tasks = make_split(args.split, per_family)

    results: dict[str, list[Result]]
    if args.candidate:
        print("The language model is a script, so scores and costs say nothing about real models.")
        total = Budget(1.00)

        def run(task: Task) -> Result:
            gateway = ModelGateway(scripted_model, FAKE_PRICE, Budget(0.10), total)
            return run_isolated(args.candidate, task, Limits(), gateway)

        with ThreadPoolExecutor(args.workers) as pool:
            results = {args.candidate.name: list(pool.map(run, tasks))}
        calls = sum(len(result.model_calls) for result in results[args.candidate.name])
        print(f"{calls} model calls, made-up cost ${total.used:.4f}")
    else:
        print("Handwritten agents, no language model involved.")
        results = {name: [run_task(agent, task) for task in tasks] for name, agent in AGENTS.items()}

    print(f"Example request from {tasks[0].request['from']}: {tasks[0].request['message']}\n")
    print(f"{args.split + ', passed':<22}" + "".join(f"{name:>10}" for name in results))
    for family in dict.fromkeys(task.family for task in tasks):
        passed = [sum(r.passed for r in rs if r.family == family) for rs in results.values()]
        print(f"{family:<22}" + "".join(f"{p:>10}" for p in passed))
    print(f"{f'total of {len(tasks)}':<22}" + "".join(f"{sum(r.passed for r in rs):>10}" for rs in results.values()))

    shown = args.candidate.name if args.candidate else "careless"
    failure = next((r for r in results[shown] if not r.passed), None)
    if failure:
        print(f"\nExample failure, {shown} on {failure.task_id}:")
        for problem in failure.problems:
            print(f"  {problem}")
        if failure.stderr:
            print(failure.stderr.rstrip())


if __name__ == "__main__":
    main()
