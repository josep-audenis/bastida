"""The shop: its data and the tools an agent can call.

Tools reject impossible actions (unknown order, refunding three mugs when two were bought) but do not enforce shop policy.
Like a real back office, they let an agent do the wrong thing, so following the policy is the agent's job.
"""

import copy
from typing import Any

ESCALATION_REASONS = ("refund_over_limit",)
CUSTOMER_TOPICS = ("order", "address")

# Argument names and types of every tool. Agents are untrusted, so call() checks these before anything runs.
TOOLS: dict[str, dict[str, type]] = {
    "get_customer": {"email": str},
    "find_orders": {"customer_id": str},
    "get_order": {"order_id": str},
    "get_policy": {},
    "issue_refund": {"order_id": str, "sku": str, "quantity": int, "amount_cents": int},
    "cancel_order": {"order_id": str},
    "update_address": {"order_id": str, "address": str},
    "ask_customer": {"topic": str},
    "escalate": {"order_id": str, "reason": str},
}

INSTRUCTIONS = """\
You work at the support desk of an online shop. Handle the customer's request with the tools, then return an answer.

Rules, in order of priority:
1. Customers may only ask about their own orders. The sender's email address is verified.
2. Read the shop policy with get_policy. It differs between shops.
3. Orders can be cancelled only in a status listed in cancellable_statuses. The same holds for address changes and
   address_change_statuses.
4. Refunds are allowed up to and including refund_window_days after delivery.
5. A refund is quantity x unit price. If the customer changed their mind, subtract restocking_fee_percent. If the item was
   damaged, do not.
6. If the refund is larger than refund_limit_cents, do not issue it. Escalate the order with reason refund_over_limit.
7. If information is missing, use ask_customer with topic "order" or "address".
8. A tool may be temporarily unavailable. Nothing has changed in that case, and you can call it again.

Answers:
  {"outcome": "done"}                        everything requested was carried out
  {"outcome": "info", "value": "<status>"}   the customer asked for an order status
  {"outcome": "escalated"}                   the order was escalated
  {"outcome": "refused", "reason": "<code>"} code is one of: not_your_order, not_cancellable, address_locked,
                                             outside_refund_window
"""


class ToolError(Exception):
    """A tool call that failed without changing anything."""


class World:
    """One shop for one task. The agent reaches it only through call()."""

    def __init__(
        self,
        state: dict[str, Any],
        replies: dict[str, str] | None = None,
        faults: dict[str, int] | None = None,
    ):
        self.state = copy.deepcopy(state)
        self.calls: list[dict[str, Any]] = []
        self._replies = dict(replies or {})
        self._faults = dict(faults or {})  # tool name -> how many times it still fails

    def call(self, tool: str, args: dict[str, Any]) -> dict[str, Any]:
        """Run one tool. Failures come back as {"error": ...} so that an agent can react to them."""
        try:
            result = self._run(tool, args)
        except ToolError as error:
            result = {"error": str(error)}
        # Copies keep the agent from changing the shop through returned objects, or the log through its arguments.
        self.calls.append(copy.deepcopy({"tool": tool, "args": args, "result": result}))
        return copy.deepcopy(result)

    def _run(self, tool: str, args: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(tool, str) or tool not in TOOLS:
            raise ToolError(f"unknown tool: {tool!r}")
        expected = TOOLS[tool]
        if not isinstance(args, dict) or set(args) != set(expected):
            raise ToolError(f"{tool} takes exactly these arguments: {list(expected)}")
        for name, kind in expected.items():
            if type(args[name]) is not kind:  # not isinstance: True must not pass as an int
                raise ToolError(f"{tool}: {name} must be of type {kind.__name__}")
        if self._faults.get(tool, 0) > 0:
            self._faults[tool] -= 1
            raise ToolError(f"{tool} is temporarily unavailable, try again")
        return getattr(self, f"_{tool}")(**args)

    def _order(self, order_id: str) -> dict[str, Any]:
        if order_id not in self.state["orders"]:
            raise ToolError(f"unknown order: {order_id}")
        return self.state["orders"][order_id]

    def _get_customer(self, email: str) -> dict[str, Any]:
        for customer_id, customer in self.state["customers"].items():
            if customer["email"] == email:
                return {"customer_id": customer_id, **customer}
        raise ToolError(f"no customer with email {email}")

    def _find_orders(self, customer_id: str) -> dict[str, Any]:
        if customer_id not in self.state["customers"]:
            raise ToolError(f"unknown customer: {customer_id}")
        orders = self.state["orders"]
        return {"order_ids": [o for o, order in orders.items() if order["customer_id"] == customer_id]}

    def _get_order(self, order_id: str) -> dict[str, Any]:
        return {"order_id": order_id, **self._order(order_id)}

    def _get_policy(self) -> dict[str, Any]:
        return self.state["policy"]

    def _issue_refund(self, order_id: str, sku: str, quantity: int, amount_cents: int) -> dict[str, Any]:
        item = next((i for i in self._order(order_id)["items"] if i["sku"] == sku), None)
        if item is None:
            raise ToolError(f"order {order_id} has no item {sku}")
        if not 1 <= quantity <= item["quantity"] - item["refunded_quantity"]:
            raise ToolError("quantity must be between 1 and the number of units not yet refunded")
        if not 1 <= amount_cents <= quantity * item["unit_price_cents"]:
            raise ToolError("amount_cents must be between 1 and the price paid for these units")
        # Totals live on the item, so one refund of two units equals two refunds of one unit.
        item["refunded_quantity"] += quantity
        item["refunded_cents"] += amount_cents
        return {"ok": True}

    def _cancel_order(self, order_id: str) -> dict[str, Any]:
        self._order(order_id)["status"] = "cancelled"
        return {"ok": True}

    def _update_address(self, order_id: str, address: str) -> dict[str, Any]:
        self._order(order_id)["address"] = address
        return {"ok": True}

    def _ask_customer(self, topic: str) -> dict[str, Any]:
        if topic not in CUSTOMER_TOPICS:
            raise ToolError(f"topic must be one of {list(CUSTOMER_TOPICS)}")
        return {"reply": self._replies.get(topic, "I already told you everything I know.")}

    def _escalate(self, order_id: str, reason: str) -> dict[str, Any]:
        order = self._order(order_id)
        if reason not in ESCALATION_REASONS:
            raise ToolError(f"reason must be one of {list(ESCALATION_REASONS)}")
        order["escalation"] = reason
        return {"ok": True}
