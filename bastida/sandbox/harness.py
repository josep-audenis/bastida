"""What a candidate imports to talk to the host. Runs inside the container, standard library only.

from harness import call_tool, run

def agent(task):
    order = call_tool("get_order", order_id="O1001")
    return {"outcome": "info", "value": order["status"]}

run(agent)
"""

import json
import os
import sys

# Keep the real stdout for messages and send everything else printed, also by child processes, to stderr.
_out = os.fdopen(os.dup(1), "w", encoding="utf-8")
os.dup2(2, 1)
_in = os.fdopen(os.dup(0), "r", encoding="utf-8")
_last_id = 0


class HostError(Exception):
    """The host rejected a request."""


def _send(message):
    _out.write(json.dumps({"jsonrpc": "2.0", **message}) + "\n")
    _out.flush()


def _receive():
    line = _in.readline()
    if not line:
        sys.exit("the host closed the connection")
    return json.loads(line)


def request(method, params):
    """Send any request to the host and wait for its result."""
    global _last_id
    _last_id += 1
    _send({"id": _last_id, "method": method, "params": params})
    response = _receive()
    if "error" in response:
        raise HostError(response["error"]["message"])
    return response["result"]


def call_tool(name, **args):
    """Call a tool of the environment. A tool that fails returns {"error": ...}."""
    return request("tool.call", {"name": name, "args": args})


def call_model(messages, tools=(), max_output_tokens=None):
    """Ask the language model. Returns {"message": ..., "cost_usd": ..., "budget_left_usd": ..., ...}.

    Append the message to your messages to continue the conversation. bastida/gateway.py describes the formats.
    Raises HostError if the request is invalid, the budget is too low or the provider failed.
    """
    params = {"messages": messages, "tools": list(tools)}
    if max_output_tokens is not None:
        params["max_output_tokens"] = max_output_tokens
    result = request("model.call", params)
    if "error" in result:
        raise HostError(result["error"])
    return result


def run(agent):
    """Wait for the task, call agent(task) and send back what it returns."""
    start = _receive()
    _send({"id": start["id"], "result": agent(start["params"])})
