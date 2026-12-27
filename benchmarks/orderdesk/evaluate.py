"""Scores a finished task by looking at the shop, never at what the agent claims to have done."""

from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from bastida.gateway import ModelGateway
from bastida.runner import Limits, run_candidate

from .tasks import Task
from .world import INSTRUCTIONS, TOOLS

Call = Callable[..., dict[str, Any]]
Agent = Callable[[dict[str, str], Call], Any]  # (request, call) -> answer


@dataclass(frozen=True)
class Result:
    task_id: str
    family: str
    problems: list[str]  # empty means passed
    calls: list[dict[str, Any]]
    stderr: str = ""
    model_calls: list[dict[str, Any]] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.problems


def differences(expected: Any, actual: Any, path: str = "") -> Iterator[str]:
    if isinstance(expected, dict) and isinstance(actual, dict) and expected.keys() == actual.keys():
        for key in expected:
            yield from differences(expected[key], actual[key], f"{path}.{key}" if path else key)
    elif isinstance(expected, list) and isinstance(actual, list) and len(expected) == len(actual):
        for i, (e, a) in enumerate(zip(expected, actual)):
            yield from differences(e, a, f"{path}[{i}]")
    elif expected != actual:
        yield f"{path}: expected {expected!r}, got {actual!r}"


def score(task: Task, final_state: dict[str, Any], answer: Any) -> list[str]:
    """Return everything that is wrong. Any unrequested change to the shop counts."""
    problems = list(differences(task.goal_state, final_state))
    if answer != task.answer:
        problems.append(f"answer: expected {task.answer!r}, got {answer!r}")
    return problems


def run_task(agent: Agent, task: Task) -> Result:
    """Run a handwritten agent inside this process. Generated code must go through run_isolated."""
    world = task.world()
    try:
        answer = agent(dict(task.request), lambda tool, **args: world.call(tool, args))
    except Exception as error:
        # A crashing agent fails its task, not the whole evaluation.
        problems = [f"crashed: {type(error).__name__}: {error}"]
    else:
        problems = score(task, world.state, answer)
    return Result(task.id, task.family, problems, world.calls)


def run_isolated(directory: Path, task: Task, limits: Limits = Limits(), gateway: ModelGateway | None = None) -> Result:
    """Run the candidate in `directory` in a container. The shop and the solution stay in this process.

    Without a gateway the candidate has no language model. Pass a new gateway for every run.
    """
    world = task.world()
    visible = {
        "instructions": INSTRUCTIONS,
        "request": task.request,
        "tools": {tool: {arg: kind.__name__ for arg, kind in args.items()} for tool, args in TOOLS.items()},
    }
    handlers = {"tool.call": lambda params: world.call(params.get("name"), params.get("args"))}
    if gateway:
        handlers["model.call"] = gateway.call
    run = run_candidate(directory, visible, handlers, limits)
    problems = [run.error] if run.error else score(task, world.state, run.answer)
    return Result(task.id, task.family, problems, world.calls, run.stderr, gateway.calls if gateway else [])
