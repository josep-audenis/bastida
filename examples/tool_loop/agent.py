"""The smallest useful agent with a language model: ask it, run the tools it wants, repeat until it answers."""

import json
import re

from harness import call_model, request, run

MAX_TURNS = 15
JSON_TYPES = {"str": "string", "int": "integer"}


def describe(name, args):
    properties = {arg: {"type": JSON_TYPES[kind]} for arg, kind in args.items()}
    parameters = {"type": "object", "properties": properties, "required": list(args)}
    return {"name": name, "description": name.replace("_", " "), "parameters": parameters}


def agent(task):
    tools = [describe(name, args) for name, args in task["tools"].items()]
    messages = [
        {
            "role": "system",
            "content": task["instructions"] + "\nWhen you are finished, reply with the JSON answer only.",
        },
        {"role": "user", "content": f"From: {task['request']['from']}\n\n{task['request']['message']}"},
    ]
    for _ in range(MAX_TURNS):
        reply = call_model(messages, tools)["message"]
        messages.append(reply)
        if not reply["tool_calls"]:
            answer = re.search(r"\{.*\}", reply["content"], re.DOTALL)
            return json.loads(answer.group()) if answer else None
        for call in reply["tool_calls"]:
            result = request("tool.call", {"name": call["name"], "args": call["args"]})
            messages.append({"role": "tool", "content": json.dumps(result), "tool_call_id": call["id"]})
    return None


run(agent)
