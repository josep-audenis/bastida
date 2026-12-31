"""Lets a candidate use a language model without a key and without being able to overspend.

A model is any function that takes messages, tools and an output limit and returns a Reply. There is no real provider yet.

Messages, the same for every provider:
    {"role": "system" or "user", "content": str}
    {"role": "assistant", "content": str, "tool_calls": [{"id": str, "name": str, "args": dict}]}
    {"role": "tool", "content": str, "tool_call_id": str}
Tools: {"name": str, "description": str, "parameters": <JSON schema>}. The model only asks for tool calls. The candidate
decides whether to make them.
"""

import json
import math
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any


class ModelError(Exception):
    """The provider failed and did not charge for the call."""


class BudgetExhausted(Exception):
    """The budget shared by all runs is used up. Not the candidate's fault, so it stops everything."""


@dataclass(frozen=True)
class Reply:
    content: str
    input_tokens: int
    output_tokens: int
    tool_calls: list[dict[str, Any]] = field(default_factory=list)


Model = Callable[[list[dict[str, Any]], list[dict[str, Any]], int], Reply]


@dataclass(frozen=True)
class Price:
    """US dollars per million tokens."""

    input: float
    output: float

    def cost(self, input_tokens: int, output_tokens: int) -> float:
        return (input_tokens * self.input + output_tokens * self.output) / 1_000_000


class Budget:
    """A spending limit that several threads can share. Money is set aside before a call and settled after it."""

    def __init__(self, limit_usd: float):
        if not (math.isfinite(limit_usd) and limit_usd > 0):
            raise ValueError(f"a budget must be a positive amount, got {limit_usd}")
        self.limit = limit_usd
        self.used = 0.0  # spent, plus set aside for calls in progress
        self._lock = threading.Lock()

    def reserve(self, amount: float) -> bool:
        with self._lock:
            if self.used + amount > self.limit:
                return False
            self.used += amount
            return True

    def settle(self, reserved: float, actual: float) -> None:
        with self._lock:
            self.used += actual - reserved


class ModelGateway:
    """Serves `model.call` for one run. Create a new one for every run and share only the total budget."""

    def __init__(self, model: Model, price: Price, run_budget: Budget, total_budget: Budget, max_output: int = 4096):
        self.calls: list[dict[str, Any]] = []  # what happened, for diagnosis
        self._model = model
        self._price = price
        self._run = run_budget
        self._total = total_budget
        self._max_output = max_output

    def call(self, params: dict[str, Any]) -> dict[str, Any]:
        """Handle one request. Everything the candidate can cause or react to comes back as {"error": ...}."""
        try:
            result = self._call(params)
        except (ModelError, _Rejected) as error:
            result = {"error": str(error)}
            self.calls.append(result)
        return result

    def _call(self, params: dict[str, Any]) -> dict[str, Any]:
        unknown = set(params) - {"messages", "tools", "max_output_tokens"}
        if unknown:
            raise _Rejected(f"unknown parameters: {sorted(unknown)}")
        messages, tools = params.get("messages"), params.get("tools", [])
        max_output = params.get("max_output_tokens", self._max_output)
        if type(max_output) is not int or not 1 <= max_output <= self._max_output:
            raise _Rejected(f"max_output_tokens must be a whole number from 1 to {self._max_output}")
        _check(messages, tools)

        # shortcut: a token is at least one byte, so bytes bound the input. That is about four times too high for English
        # text, so runs stop a little before their limit. Use the provider's token counter if that starts to matter.
        # Providers may also add tokens of their own, for example for tools. Allow for them with the first real one.
        try:
            size = len(json.dumps([messages, tools], ensure_ascii=False, allow_nan=False).encode())
        except ValueError:  # NaN, or half of a surrogate pair
            raise _Rejected("messages and tools must be valid JSON and Unicode") from None
        worst = self._price.cost(size, max_output)
        if not self._run.reserve(worst):
            left = self._run.limit - self._run.used
            raise _Rejected(f"model budget too low: this call could cost ${worst:.6f}, ${left:.6f} left")
        if not self._total.reserve(worst):
            raise BudgetExhausted(f"not enough left of the total model budget of ${self._total.limit:.2f}")

        # On any other exception the money stays set aside, because the call may have been charged.
        try:
            reply = self._model(messages, tools, max_output)
        except ModelError:
            self._settle(worst, 0)
            raise
        cost = self._price.cost(reply.input_tokens, reply.output_tokens)
        self._settle(worst, cost)
        message = {"role": "assistant", "content": reply.content, "tool_calls": reply.tool_calls}
        usage = {"input_tokens": reply.input_tokens, "output_tokens": reply.output_tokens, "cost_usd": cost}
        self.calls.append({"message": message, **usage})
        return {"message": message, **usage, "budget_left_usd": self._run.limit - self._run.used}

    def _settle(self, reserved: float, actual: float) -> None:
        self._run.settle(reserved, actual)
        self._total.settle(reserved, actual)


class _Rejected(Exception):
    """The candidate's request is invalid or too expensive."""


FIELDS: dict[str, dict[str, type]] = {
    "system": {"role": str, "content": str},
    "user": {"role": str, "content": str},
    "assistant": {"role": str, "content": str, "tool_calls": list},
    "tool": {"role": str, "content": str, "tool_call_id": str},
}
TOOL_CALL = {"id": str, "name": str, "args": dict}
TOOL = {"name": str, "description": str, "parameters": dict}


def _check(messages: Any, tools: Any) -> None:
    """Accept only the documented fields, so that a candidate cannot pass its own options to the provider."""
    if not isinstance(messages, list) or not messages:
        raise _Rejected("messages must be a list with at least one message")
    for i, message in enumerate(messages):
        role = message.get("role") if isinstance(message, dict) else None
        if not isinstance(role, str) or role not in FIELDS:
            raise _Rejected(f"messages[{i}] needs a role: {', '.join(FIELDS)}")
        if role == "assistant":
            message = {"tool_calls": [], **message}
        _check_fields(message, FIELDS[role], f"messages[{i}]")
        for call in message.get("tool_calls", []):
            _check_fields(call, TOOL_CALL, f"a tool call in messages[{i}]")
    if not isinstance(tools, list):
        raise _Rejected("tools must be a list")
    for i, tool in enumerate(tools):
        _check_fields(tool, TOOL, f"tools[{i}]")


def _check_fields(value: Any, fields: dict[str, type], where: str) -> None:
    if (
        not isinstance(value, dict)
        or value.keys() != fields.keys()
        or not all(isinstance(value[name], kind) for name, kind in fields.items())
    ):
        expected = ", ".join(f"{name} ({kind.__name__})" for name, kind in fields.items())
        raise _Rejected(f"{where} must have exactly these fields: {expected}")
