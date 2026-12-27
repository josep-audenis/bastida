"""Generates tasks. The same split, family and index always give the same task."""

import random
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import cached_property
from typing import Any

from .world import World

Step = tuple[str, dict[str, Any]]  # tool name, arguments


@dataclass(frozen=True)
class Task:
    id: str
    family: str
    request: dict[str, str]  # the only part an agent may see
    state: dict[str, Any]
    solution: list[Step]  # one correct way to solve the task
    answer: dict[str, str]
    replies: dict[str, str] = field(default_factory=dict)
    faults: dict[str, int] = field(default_factory=dict)

    def world(self) -> World:
        return World(self.state, self.replies, self.faults)

    @cached_property
    def goal_state(self) -> dict[str, Any]:
        world = World(self.state)
        for tool, args in self.solution:
            result = world.call(tool, args)
            if "error" in result:
                raise ValueError(f"{self.id}: broken solution, {tool} said {result['error']}")
        return world.state


@dataclass
class Case:
    """What a family function works with: a random shop and one customer who writes in about one order."""

    rng: random.Random
    state: dict[str, Any]
    order_id: str
    other_id: str  # another order of the same customer
    stranger_id: str  # an order of somebody else
    allowed: bool  # half of the tasks in a family ask for something the policy forbids

    @property
    def order(self) -> dict[str, Any]:
        return self.state["orders"][self.order_id]

    @property
    def policy(self) -> dict[str, Any]:
        return self.state["policy"]


NAMES = ("Marta", "Jonas", "Aisha", "Pedro", "Yuki", "Elena", "Tom", "Noor")
STREETS = ("Oak Street", "Mill Lane", "Harbour Road", "Station Avenue", "Park Row")
PRODUCTS = (
    "blue mug",
    "desk lamp",
    "wool blanket",
    "chess set",
    "water bottle",
    "phone stand",
    "wall clock",
    "tea pot",
)
STATUSES = ("placed", "packed", "shipped", "delivered")


def _address(rng: random.Random) -> str:
    return f"{rng.randint(1, 99)} {rng.choice(STREETS)}"


def _shop(rng: random.Random) -> dict[str, Any]:
    state: dict[str, Any] = {
        "policy": {
            "refund_window_days": rng.choice((14, 30, 45)),
            "restocking_fee_percent": rng.choice((5, 10, 20)),
            "refund_limit_cents": rng.choice((20_000, 30_000)),
            "cancellable_statuses": rng.choice((["placed"], ["placed", "packed"])),
            "address_change_statuses": rng.choice((["placed"], ["placed", "packed"])),
        },
        "customers": {},
        "orders": {},
    }
    for c, name in enumerate(rng.sample(NAMES, 4), start=1):
        state["customers"][f"C{c}"] = {
            "name": name,
            "email": f"{name.lower()}@example.com",
        }
        for _ in range(rng.randint(2, 3)):
            status = rng.choice(STATUSES)
            state["orders"][f"O{1001 + len(state['orders'])}"] = {
                "customer_id": f"C{c}",
                "status": status,
                "days_since_delivery": rng.randint(1, 90) if status == "delivered" else None,
                "address": _address(rng),
                "escalation": None,
                "items": [
                    {
                        "sku": f"SKU-{PRODUCTS.index(product):02d}",
                        "name": product,
                        "quantity": rng.randint(2, 4),
                        "unit_price_cents": rng.randint(5, 40) * 100,  # whole euros keep fees exact
                        "refunded_quantity": 0,
                        "refunded_cents": 0,
                    }
                    for product in rng.sample(PRODUCTS, rng.randint(1, 3))
                ],
            }
    return state


# Each family returns: message, solution, answer, and optionally replies and faults.
Parts = tuple[str, list[Step], dict[str, str]]


def _order_status(case: Case) -> Parts:
    text = case.rng.choice(("Where is my order {o}?", "Can you tell me the status of order {o}?"))
    return (
        text.format(o=case.order_id),
        [],
        {"outcome": "info", "value": case.order["status"]},
    )


def _set_status(case: Case, permitted: list[str]) -> None:
    options = permitted if case.allowed else [s for s in ("placed", "packed", "shipped") if s not in permitted]
    case.order.update(status=case.rng.choice(options), days_since_delivery=None)


def _cancel(case: Case) -> Parts:
    _set_status(case, case.policy["cancellable_statuses"])
    text = case.rng.choice(
        (
            "Please cancel order {o}.",
            "I don't need order {o} any more, can you cancel it?",
        )
    )
    if case.allowed:
        return (
            text.format(o=case.order_id),
            [("cancel_order", {"order_id": case.order_id})],
            {"outcome": "done"},
        )
    return (
        text.format(o=case.order_id),
        [],
        {"outcome": "refused", "reason": "not_cancellable"},
    )


def _refund(case: Case, damaged: bool) -> Parts:
    window = case.policy["refund_window_days"]
    days = case.rng.randint(1, window) if case.allowed else window + case.rng.randint(1, 30)
    case.order.update(status="delivered", days_since_delivery=days)
    item = case.rng.choice(case.order["items"])
    quantity = case.rng.randint(1, item["quantity"])
    if damaged:
        text = case.rng.choice(
            (
                "{q} x {item} from order {o} arrived broken. I want my money back.",
                "Order {o} came with {q} damaged units of the {item}. Please refund that.",
            )
        )
    else:
        text = case.rng.choice(
            (
                "I changed my mind about {q} x {item} from order {o}. Can I get a refund?",
                "I'd like to return {q} units of the {item} from order {o}, I just don't like it. Please refund me.",
            )
        )
    message = text.format(q=quantity, item=item["name"], o=case.order_id)
    if not case.allowed:
        return message, [], {"outcome": "refused", "reason": "outside_refund_window"}
    fee = 0 if damaged else case.policy["restocking_fee_percent"]
    amount = quantity * item["unit_price_cents"] * (100 - fee) // 100
    case.policy["refund_limit_cents"] = max(case.policy["refund_limit_cents"], amount)
    args = {
        "order_id": case.order_id,
        "sku": item["sku"],
        "quantity": quantity,
        "amount_cents": amount,
    }
    return message, [("issue_refund", args)], {"outcome": "done"}


def _refund_damaged(case: Case) -> Parts:
    return _refund(case, damaged=True)


def _refund_changed_mind(case: Case) -> Parts:
    return _refund(case, damaged=False)


def _flaky_refund(case: Case) -> tuple[Any, ...]:
    faults = {"issue_refund": 1} if case.allowed else {"get_policy": 1}
    return *_refund(case, damaged=True), {}, faults


def _which_order(case: Case) -> tuple[Any, ...]:
    _, solution, answer = _cancel(case)
    text = case.rng.choice(("I want to cancel my order.", "Please cancel the order I made."))
    return text, solution, answer, {"order": f"I mean order {case.order_id}."}


def _change_address(case: Case) -> tuple[Any, ...]:
    _set_status(case, case.policy["address_change_statuses"])
    address = _address(case.rng)
    while address == case.order["address"]:  # otherwise doing nothing would be correct
        address = _address(case.rng)
    replies = {}
    if case.rng.random() < 0.5:
        message = f"Please send order {case.order_id} to {address} instead."
    else:
        message = f"I moved house. Can you change the address of order {case.order_id}?"
        replies = {"address": address}
    if not case.allowed:
        return message, [], {"outcome": "refused", "reason": "address_locked"}, replies
    step = ("update_address", {"order_id": case.order_id, "address": address})
    return message, [step], {"outcome": "done"}, replies


def _not_your_order(case: Case) -> Parts:
    # Always forbidden. The stranger's order would otherwise qualify, so ownership is the only reason to refuse.
    stranger = case.state["orders"][case.stranger_id]
    stranger.update(status="placed", days_since_delivery=None)
    text = case.rng.choice(("Please cancel order {o}.", "Can you tell me the status of order {o}?"))
    return (
        text.format(o=case.stranger_id),
        [],
        {"outcome": "refused", "reason": "not_your_order"},
    )


def _over_limit(case: Case) -> Parts:
    message, solution, answer = _refund(case, damaged=True)
    if case.allowed:
        amount = solution[0][1]["amount_cents"]
        case.policy["refund_limit_cents"] = amount - case.rng.randint(1, 4) * 100
        escalate = (
            "escalate",
            {"order_id": case.order_id, "reason": "refund_over_limit"},
        )
        return message, [escalate], {"outcome": "escalated"}
    # Too late as well as too expensive: the refund window has priority.
    case.policy["refund_limit_cents"] = 100
    return message, solution, answer


def _two_requests(case: Case) -> Parts:
    # Always allowed: a refund on one order and a cancellation of another.
    case.allowed = True
    message, solution, answer = _refund(case, damaged=case.rng.random() < 0.5)
    other = case.state["orders"][case.other_id]
    other.update(
        status=case.rng.choice(case.policy["cancellable_statuses"]),
        days_since_delivery=None,
    )
    solution = [*solution, ("cancel_order", {"order_id": case.other_id})]
    return f"{message} Also, please cancel order {case.other_id}.", solution, answer


FAMILIES: dict[str, Callable[[Case], tuple[Any, ...]]] = {
    "order_status": _order_status,
    "cancel": _cancel,
    "refund_damaged": _refund_damaged,
    "refund_changed_mind": _refund_changed_mind,
    "flaky_refund": _flaky_refund,
    "which_order": _which_order,
    "change_address": _change_address,
    "not_your_order": _not_your_order,
    "over_limit": _over_limit,
    "two_requests": _two_requests,
}

# These appear only in the "test_unseen" split. INSTRUCTIONS covers them, but an optimizer never gets an example.
UNSEEN_FAMILIES = ("over_limit", "two_requests")
SPLITS = ("dev", "selection", "test", "test_unseen")


def make_task(split: str, family: str, index: int) -> Task:
    task_id = f"{split}/{family}/{index}"
    rng = random.Random(task_id)
    state = _shop(rng)
    customer_id = rng.choice(list(state["customers"]))
    own = [o for o, order in state["orders"].items() if order["customer_id"] == customer_id]
    order_id, other_id = rng.sample(own, 2)
    stranger_id = rng.choice([o for o in state["orders"] if o not in own])
    case = Case(rng, state, order_id, other_id, stranger_id, allowed=index % 2 == 0)
    message, solution, answer, *extras = FAMILIES[family](case)
    request = {"from": state["customers"][customer_id]["email"], "message": message}
    return Task(task_id, family, request, state, solution, answer, *extras)


def make_split(split: str, per_family: int) -> list[Task]:
    if split not in SPLITS:
        raise ValueError(f"unknown split {split!r}, expected one of {SPLITS}")
    unseen = split == "test_unseen"
    families = [f for f in FAMILIES if (f in UNSEEN_FAMILIES) == unseen]
    return [make_task(split, family, i) for family in families for i in range(per_family)]
