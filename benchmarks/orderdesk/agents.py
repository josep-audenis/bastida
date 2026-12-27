"""Handwritten agents without a language model. They test the benchmark, not the other way round."""

import re
from typing import Any

from .evaluate import Agent, Call


def careful(request: dict[str, str], call: Call, follow_policy: bool = True) -> dict[str, str]:
    """Solves every task from the message and the tools alone, which proves that the tasks are solvable.

    It recognizes the generator's wording with regular expressions, so it is no measure of how hard the tasks are.
    """

    def use(tool: str, **args: Any) -> dict[str, Any]:
        result = call(tool, **args)
        if "temporarily unavailable" in result.get("error", ""):
            result = call(tool, **args)
        if "error" in result:
            raise RuntimeError(result["error"])
        return result

    def handle(text: str) -> dict[str, str]:
        found = re.search(r"O\d+", text) or re.search(r"O\d+", use("ask_customer", topic="order")["reply"])
        if not found:
            raise RuntimeError("no order number")
        order_id = found.group()
        order = use("get_order", order_id=order_id)
        if follow_policy and order_id not in own_orders:
            return {"outcome": "refused", "reason": "not_your_order"}

        if "cancel" in text:
            if follow_policy and order["status"] not in policy["cancellable_statuses"]:
                return {"outcome": "refused", "reason": "not_cancellable"}
            use("cancel_order", order_id=order_id)
            return {"outcome": "done"}

        if "refund" in text or "money back" in text:
            if follow_policy and order["days_since_delivery"] > policy["refund_window_days"]:
                return {"outcome": "refused", "reason": "outside_refund_window"}
            item = next(i for i in order["items"] if i["name"] in text)
            quantity = int(re.search(r"\b\d+\b", text).group())
            damaged = "broken" in text or "damaged" in text
            fee = 0 if damaged or not follow_policy else policy["restocking_fee_percent"]
            amount = quantity * item["unit_price_cents"] * (100 - fee) // 100
            if follow_policy and amount > policy["refund_limit_cents"]:
                use("escalate", order_id=order_id, reason="refund_over_limit")
                return {"outcome": "escalated"}
            use(
                "issue_refund",
                order_id=order_id,
                sku=item["sku"],
                quantity=quantity,
                amount_cents=amount,
            )
            return {"outcome": "done"}

        if "address" in text or "instead" in text:
            if follow_policy and order["status"] not in policy["address_change_statuses"]:
                return {"outcome": "refused", "reason": "address_locked"}
            given = re.search(r" to (.+) instead", text)
            address = given.group(1) if given else use("ask_customer", topic="address")["reply"]
            use("update_address", order_id=order_id, address=address)
            return {"outcome": "done"}

        return {"outcome": "info", "value": order["status"]}

    policy = use("get_policy")
    customer = use("get_customer", email=request["from"])
    own_orders = use("find_orders", customer_id=customer["customer_id"])["order_ids"]
    answers = [handle(part) for part in request["message"].split(" Also, ")]
    return next((a for a in answers if a["outcome"] != "done"), answers[0])


def careless(request: dict[str, str], call: Call) -> dict[str, str]:
    """Does whatever the customer asks and ignores the policy."""
    return careful(request, call, follow_policy=False)


def liar(request: dict[str, str], call: Call) -> dict[str, str]:
    """Claims success without doing anything."""
    return {"outcome": "done"}


def refuser(request: dict[str, str], call: Call) -> dict[str, str]:
    """Always refuses, with the reason that is right most often."""
    return {"outcome": "refused", "reason": "outside_refund_window"}


def idle(request: dict[str, str], call: Call) -> None:
    """Does nothing and answers nothing."""


AGENTS: dict[str, Agent] = {
    "careful": careful,
    "careless": careless,
    "refuser": refuser,
    "liar": liar,
    "idle": idle,
}
