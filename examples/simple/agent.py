"""A small handwritten candidate for orderdesk. Handles order status and cancellations, and gives up on the rest."""

import re

from harness import call_tool, run


def agent(task):
    request = task["request"]
    match = re.search(r"O\d+", request["message"])
    if not match:
        return None
    order_id = match.group()

    customer = call_tool("get_customer", email=request["from"])
    if order_id not in call_tool("find_orders", customer_id=customer["customer_id"])["order_ids"]:
        return {"outcome": "refused", "reason": "not_your_order"}

    status = call_tool("get_order", order_id=order_id)["status"]
    if "cancel" in request["message"]:
        if status not in call_tool("get_policy")["cancellable_statuses"]:
            return {"outcome": "refused", "reason": "not_cancellable"}
        call_tool("cancel_order", order_id=order_id)
        return {"outcome": "done"}
    if "Where is" in request["message"] or "status" in request["message"]:
        return {"outcome": "info", "value": status}
    return None


run(agent)
