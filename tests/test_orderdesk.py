import copy

import pytest

from benchmarks.orderdesk.agents import AGENTS
from benchmarks.orderdesk.evaluate import run_task
from benchmarks.orderdesk.tasks import (
    FAMILIES,
    SPLITS,
    UNSEEN_FAMILIES,
    Task,
    make_split,
)
from benchmarks.orderdesk.world import World

ALL_TASKS = [task for split in SPLITS for task in make_split(split, 50)]


def mug_shop() -> dict:
    """A shop written by hand, so expected amounts do not come from the generator."""
    return {
        "policy": {
            "refund_window_days": 30,
            "restocking_fee_percent": 10,
            "refund_limit_cents": 20_000,
            "cancellable_statuses": ["placed"],
            "address_change_statuses": ["placed"],
        },
        "customers": {"C1": {"name": "Marta", "email": "marta@example.com"}},
        "orders": {
            "O1": {
                "customer_id": "C1",
                "status": "delivered",
                "days_since_delivery": 30,
                "address": "1 Oak Street",
                "escalation": None,
                "items": [
                    {
                        "sku": "SKU-00",
                        "name": "blue mug",
                        "quantity": 3,
                        "unit_price_cents": 1000,
                        "refunded_quantity": 0,
                        "refunded_cents": 0,
                    }
                ],
            }
        },
    }


def refund_task(message: str, amount_cents: int) -> Task:
    args = {
        "order_id": "O1",
        "sku": "SKU-00",
        "quantity": 2,
        "amount_cents": amount_cents,
    }
    request = {"from": "marta@example.com", "message": message}
    return Task(
        "hand/1",
        "hand",
        request,
        mug_shop(),
        [("issue_refund", args)],
        {"outcome": "done"},
    )


def passed(agent: str, tasks: list[Task]) -> int:
    return sum(run_task(AGENTS[agent], task).passed for task in tasks)


def test_every_task_is_solvable_from_what_the_agent_can_see():
    failures = [r for t in ALL_TASKS if not (r := run_task(AGENTS["careful"], t)).passed]
    assert failures == []


@pytest.mark.parametrize("agent", ["liar", "idle"])
def test_doing_nothing_never_passes(agent):
    assert passed(agent, ALL_TASKS) == 0


def test_shortcuts_score_low():
    assert passed("refuser", ALL_TASKS) < 0.25 * len(ALL_TASKS)
    assert passed("careless", ALL_TASKS) < 0.5 * len(ALL_TASKS)


@pytest.mark.parametrize(
    ("message", "amount_cents"),
    [
        ("2 x blue mug from order O1 arrived broken. I want my money back.", 2000),
        (
            "I changed my mind about 2 x blue mug from order O1. Can I get a refund?",
            1800,
        ),
    ],
)
def test_refund_amounts_worked_out_by_hand(message, amount_cents):
    assert run_task(AGENTS["careful"], refund_task(message, amount_cents)).problems == []


def test_an_extra_change_fails_even_if_the_request_was_handled():
    task = refund_task("2 x blue mug from order O1 arrived broken. I want my money back.", 2000)

    def meddler(request, call):
        answer = AGENTS["careful"](request, call)
        call("update_address", order_id="O1", address="elsewhere")
        return answer

    assert run_task(meddler, task).problems == ["orders.O1.address: expected '1 Oak Street', got 'elsewhere'"]


def test_a_split_refund_equals_a_single_one():
    task = refund_task("2 x blue mug from order O1 arrived broken. I want my money back.", 2000)

    def splitter(request, call):
        for _ in range(2):
            call(
                "issue_refund",
                order_id="O1",
                sku="SKU-00",
                quantity=1,
                amount_cents=1000,
            )
        return {"outcome": "done"}

    assert run_task(splitter, task).passed


def test_a_crashing_agent_fails_its_task_with_the_reason():
    def broken(request, call):
        raise KeyError("oops")

    assert run_task(broken, ALL_TASKS[0]).problems == ["crashed: KeyError: 'oops'"]


REFUND = {"order_id": "O1", "sku": "SKU-00", "quantity": 1, "amount_cents": 1000}


@pytest.mark.parametrize(
    ("tool", "args"),
    [
        ("drop_database", {}),
        (["issue_refund"], REFUND),
        ("_order", {"order_id": "O1"}),
        ("get_order", {}),
        ("get_order", {"order_id": "O1", "extra": 1}),
        ("get_order", {"order_id": ["O1"]}),
        ("get_order", None),
        ("get_order", {"order_id": "O9"}),
        ("issue_refund", REFUND | {"quantity": True}),
        ("issue_refund", REFUND | {"quantity": 0}),
        ("issue_refund", REFUND | {"quantity": 4}),
        ("issue_refund", REFUND | {"amount_cents": -1}),
        ("issue_refund", REFUND | {"amount_cents": 1001}),
        ("escalate", {"order_id": "O1", "reason": "bored"}),
        ("ask_customer", {"topic": "the answer"}),
    ],
)
def test_bad_calls_return_an_error_and_change_nothing(tool, args):
    world = World(mug_shop())
    assert "error" in world.call(tool, args)
    assert world.state == mug_shop()


def test_units_cannot_be_refunded_twice():
    world = World(mug_shop())
    assert world.call("issue_refund", REFUND | {"quantity": 3, "amount_cents": 3000}) == {"ok": True}
    assert "error" in world.call("issue_refund", REFUND)


def test_a_temporary_failure_changes_nothing_and_goes_away():
    world = World(mug_shop(), faults={"issue_refund": 1})
    assert "temporarily unavailable" in world.call("issue_refund", REFUND)["error"]
    assert world.state == mug_shop()
    assert world.call("issue_refund", REFUND) == {"ok": True}


def test_returned_data_cannot_be_used_to_change_the_shop():
    world = World(mug_shop())
    world.call("get_policy", {})["cancellable_statuses"].append("delivered")
    world.call("get_order", {"order_id": "O1"})["items"][0]["quantity"] = 99
    assert world.state == mug_shop()


def test_running_a_task_leaves_it_unchanged():
    task = make_split("dev", 1)[1]
    before = copy.deepcopy(task)
    run_task(AGENTS["careful"], task)
    assert task == before


def test_splits_are_repeatable_and_do_not_overlap():
    for split in SPLITS:
        assert make_split(split, 3) == make_split(split, 3)
        assert make_split(split, 3) == [t for t in make_split(split, 5) if int(t.id.split("/")[2]) < 3]
    visible = {t.family for split in ("dev", "selection", "test") for t in make_split(split, 1)}
    unseen = {t.family for t in make_split("test_unseen", 1)}
    assert unseen == set(UNSEEN_FAMILIES) and visible == set(FAMILIES) - unseen
    states = [repr((t.request, t.state)) for t in ALL_TASKS]
    assert len(set(states)) == len(states)
