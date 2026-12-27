"""Tests the model gateway offline with fake models. The last test also needs Docker."""

import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from bastida.gateway import Budget, BudgetExhausted, ModelError, ModelGateway, Price, Reply
from bastida.runner import Limits
from benchmarks.orderdesk.evaluate import run_isolated
from benchmarks.orderdesk.scripted import FAKE_PRICE, scripted_model
from benchmarks.orderdesk.tasks import make_task

from test_runner import needs_docker

DOLLAR_PER_TOKEN = Price(input=1_000_000, output=1_000_000)
HELLO = [{"role": "user", "content": "hello"}]
TOOL = {"name": "get", "description": "", "parameters": {}}


def small_reply(messages, tools, max_output):
    return Reply("hi", input_tokens=5, output_tokens=2)


def gateway(model=small_reply, run=1000.0, total=1000.0, max_output=10):
    budgets = Budget(run), Budget(total)
    return ModelGateway(model, DOLLAR_PER_TOKEN, *budgets, max_output), *budgets


def test_a_call_returns_the_message_and_charges_what_was_used():
    model, run, total = gateway()
    result = model.call({"messages": HELLO})
    assert result == {
        "message": {"role": "assistant", "content": "hi", "tool_calls": []},
        "input_tokens": 5,
        "output_tokens": 2,
        "cost_usd": 7,
        "budget_left_usd": 993,
    }
    assert run.used == total.used == 7
    assert len(model.calls) == 1


def test_the_reply_can_be_sent_back_with_a_tool_result():
    call = {"id": "1", "name": "get", "args": {"n": 1}}
    model, *_ = gateway(lambda *_: Reply("", 5, 2, [call]))
    reply = model.call({"messages": HELLO, "tools": [TOOL]})["message"]
    messages = [*HELLO, reply, {"role": "tool", "content": "{}", "tool_call_id": "1"}]
    assert "error" not in model.call({"messages": messages, "tools": [TOOL]})


def test_a_call_that_could_exceed_the_run_budget_never_reaches_the_model():
    reached = []
    model, run, total = gateway(lambda *_: reached.append(1), run=40)
    assert "model budget too low" in model.call({"messages": HELLO})["error"]
    assert reached == [] and run.used == total.used == 0


def test_a_smaller_output_limit_makes_a_call_affordable():
    limits = []

    def record(messages, tools, max_output):
        limits.append(max_output)
        return small_reply(messages, tools, max_output)

    # The input is 44 bytes, so with 10 output tokens a call could cost $54.
    model, *_ = gateway(record, run=50)
    assert "error" in model.call({"messages": HELLO})
    assert "error" not in model.call({"messages": HELLO, "max_output_tokens": 2})
    assert limits == [2]


def test_an_exhausted_total_budget_stops_everything():
    model, *_ = gateway(total=40)
    with pytest.raises(BudgetExhausted):
        model.call({"messages": HELLO})


def test_parallel_runs_cannot_overspend_the_total_budget():
    total = Budget(500)
    together = threading.Barrier(4)
    used = []

    def expensive(messages, tools, max_output):
        used.append(total.used)
        return Reply("", input_tokens=40, output_tokens=max_output)

    def one_run(_):
        together.wait(timeout=10)
        model = ModelGateway(expensive, DOLLAR_PER_TOKEN, Budget(10_000), total, max_output=10)
        for _ in range(100):
            try:
                model.call({"messages": HELLO})
            except BudgetExhausted:
                return len(model.calls)

    with ThreadPoolExecutor(4) as pool:
        calls = sum(pool.map(one_run, range(4)))
    assert max(used) <= 500
    assert total.used == 50 * calls <= 500


def test_a_failed_call_costs_nothing_and_the_candidate_is_told():
    def fail(*_):
        raise ModelError("overloaded")

    model, run, total = gateway(fail)
    assert model.call({"messages": HELLO}) == {"error": "overloaded"}
    assert run.used == total.used == 0


def test_after_an_unknown_failure_the_money_stays_set_aside():
    def crash(*_):
        raise RuntimeError("connection lost after sending")

    model, run, total = gateway(crash)
    with pytest.raises(RuntimeError):
        model.call({"messages": HELLO})
    assert run.used == total.used > 0


@pytest.mark.parametrize(
    ("params", "error"),
    [
        ({}, "messages must be a list"),
        ({"messages": []}, "messages must be a list"),
        ({"messages": ["hello"]}, "needs a role"),
        ({"messages": [{"role": "developer", "content": "x"}]}, "needs a role"),
        ({"messages": [{"role": ["user"], "content": "x"}]}, "needs a role"),
        ({"messages": [{"role": "user", "content": None}]}, "exactly these fields"),
        ({"messages": [{"role": "user", "content": "x", "cache_control": {}}]}, "exactly these fields"),
        ({"messages": [{"role": "assistant", "content": "", "tool_calls": ["x"]}]}, "a tool call in messages[0]"),
        ({"messages": [{"role": "user", "content": "\ud800"}]}, "valid JSON and Unicode"),
        ({"messages": HELLO, "tools": {}}, "tools must be a list"),
        ({"messages": HELLO, "tools": [{**TOOL, "type": "web_search"}]}, "tools[0] must have exactly"),
        ({"messages": HELLO, "tools": [{**TOOL, "parameters": {"x": float("nan")}}]}, "valid JSON and Unicode"),
        ({"messages": HELLO, "model": "expensive"}, "unknown parameters: ['model']"),
        ({"messages": HELLO, "max_output_tokens": 11}, "from 1 to 10"),
        ({"messages": HELLO, "max_output_tokens": 0}, "from 1 to 10"),
        ({"messages": HELLO, "max_output_tokens": True}, "from 1 to 10"),
    ],
)
def test_invalid_requests_are_rejected_without_cost(params, error):
    reached = []
    model, run, _ = gateway(lambda *_: reached.append(1))
    assert error in model.call(params)["error"]
    assert reached == [] and run.used == 0


@pytest.mark.parametrize("limit", [0, -1, float("nan"), float("inf")])
def test_a_budget_must_be_a_real_limit(limit):
    with pytest.raises(ValueError):
        Budget(limit)


@needs_docker
def test_an_agent_in_a_container_uses_the_model_until_its_budget_is_too_low():
    example = Path(__file__).parent.parent / "examples" / "tool_loop"
    task = make_task("dev", "order_status", 0)

    def attempt(dollars):
        model = ModelGateway(scripted_model, FAKE_PRICE, Budget(dollars), Budget(1))
        return run_isolated(example, task, Limits(), model)

    with ThreadPoolExecutor(2) as pool:
        rich, poor = pool.map(attempt, [0.10, 0.001])
    assert rich.passed, rich
    assert [call["tool"] for call in rich.calls] == ["get_order"] and len(rich.model_calls) == 2
    assert not poor.passed and poor.calls == []
    assert "HostError: model budget too low" in poor.stderr
