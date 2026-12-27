"""A fake language model for offline tests and demos. It follows a fixed script and says nothing about real models."""

import json
import re
from typing import Any

from bastida.gateway import Price, Reply

FAKE_PRICE = Price(input=1.0, output=5.0)


def scripted_model(messages: list[dict[str, Any]], tools: list[dict[str, Any]], max_output: int) -> Reply:
    """Look up the order named by the customer, then report its status, whatever the customer wanted."""
    last = messages[-1]
    content, tool_calls = "", []
    if last["role"] == "tool":
        status = re.search(r'"status": "(\w+)"', last["content"])
        content = json.dumps({"outcome": "info", "value": status and status.group(1)})
    elif order := re.search(r"O\d+", last["content"]):
        tool_calls = [{"id": "call-1", "name": "get_order", "args": {"order_id": order.group()}}]
    else:
        content = "I do not know which order you mean."
    # Made-up token counts, about four characters per token, so that budgets have something to count.
    return Reply(
        content, len(json.dumps([messages, tools])) // 4, len(content + json.dumps(tool_calls)) // 4, tool_calls
    )
