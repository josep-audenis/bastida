"""Runs one untrusted candidate on one task inside a locked-down Docker container.

Host and candidate exchange JSON-RPC 2.0 messages, one per line, over the container's stdin and stdout:

    host       {"id": 0, "method": "run", "params": <task>}
    candidate  {"id": 1, "method": "tool.call", "params": {...}}    any number of requests
    host       {"id": 1, "result": ...}  or  {"id": 1, "error": {...}}
    candidate  {"id": 0, "result": <answer>}                        ends the run

Docker shares the kernel with its host. This stops accidents and simple misbehaviour, not a determined attacker.
"""

import json
import os
import subprocess
import threading
import time
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Any

IMAGE = "python:3.14-slim@sha256:6d1ef73b35eb9aa9e2e268517bc82e2e8ec7a74dbac397b46c70b020331084d0"
HELPER = Path(__file__).parent / "sandbox"  # holds harness.py, the module candidates import
RUN_ID = 0
MAX_NESTING = 20
STDERR_BYTES = 16_384

Handler = Callable[[dict[str, Any]], Any]


class RunnerError(Exception):
    """The runner itself failed. Says nothing about the candidate, so it must not count as a failed task."""


@dataclass(frozen=True)
class Limits:
    seconds: int = 60
    requests: int = 100
    message_bytes: int = 256 * 1024
    memory_mb: int = 512
    cpus: float = 1.0
    processes: int = 64


@dataclass(frozen=True)
class Run:
    answer: Any
    error: str | None  # why there is no answer; None if the candidate answered
    stderr: str  # the last part of what the candidate printed
    requests: int
    seconds: float


def run_candidate(
    directory: Path,
    task: dict[str, Any],
    handlers: dict[str, Handler],
    limits: Limits = Limits(),
) -> Run:
    """Start `python agent.py` from `directory` and serve its requests until it answers, fails or hits a limit.

    `handlers` maps method names to functions. They run on the host, so whatever they allow is all a candidate can do.
    An exception in a handler is a bug on our side: it stops the run and propagates.
    """
    container = _create(directory, limits)
    try:
        return _serve(container, task, handlers, limits)
    finally:
        _docker("rm", "--force", container)


def _docker(*args: str) -> str:
    try:
        done = subprocess.run(
            ["docker", *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=60,
        )
    except FileNotFoundError:
        raise RunnerError("Docker is not installed or not on the PATH") from None
    except subprocess.TimeoutExpired:
        raise RunnerError(f"docker {args[0]} did not finish within 60 seconds") from None
    if done.returncode != 0:
        raise RunnerError(f"docker {args[0]} failed: {done.stderr.strip()}")
    return done.stdout.strip()


def _mount(source: Path, target: str) -> str:
    path = str(source.resolve(strict=True))
    if "," in path or '"' in path:  # both have a meaning in Docker's mount syntax
        raise RunnerError(f"path must not contain commas or quotes: {path}")
    return f"type=bind,source={path},target={target},readonly"


def _create(directory: Path, limits: Limits) -> str:
    if not (directory / "agent.py").is_file():
        raise RunnerError(f"{directory} has no agent.py")
    memory = f"{limits.memory_mb}m"
    options = [
        "--interactive",
        "--init",
        "--pull=never",  # running a candidate must never download anything
        "--network=none",
        "--read-only",
        "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=64m",
        "--user=65534:65534",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        f"--memory={memory}",
        f"--memory-swap={memory}",  # same value as memory: no swap
        f"--cpus={limits.cpus}",
        f"--pids-limit={limits.processes}",
        "--ulimit=nofile=256",
        "--log-driver=none",  # otherwise Docker writes everything a candidate prints to the host's disk
        f"--label=autoharness={os.getpid()}",
        f"--mount={_mount(directory, '/candidate')}",
        f"--mount={_mount(HELPER, '/opt/autoharness')}",
        "--workdir=/candidate",
        "--env=PYTHONPATH=/opt/autoharness",
        "--env=PYTHONDONTWRITEBYTECODE=1",
    ]
    # The host enforces the time limit. `timeout` is the backup that ends the container if the host process dies.
    command = [
        "timeout",
        "--signal=KILL",
        str(limits.seconds + 30),
        "python",
        "agent.py",
    ]
    try:
        return _docker("create", *options, IMAGE, *command)
    except RunnerError as error:
        if "No such image" in str(error):
            raise RunnerError(f"image missing, download it once with: docker pull {IMAGE}") from None
        raise


def _serve(container: str, task: dict[str, Any], handlers: dict[str, Handler], limits: Limits) -> Run:
    started = time.monotonic()
    timed_out = threading.Event()
    stderr = bytearray()
    pipe = subprocess.PIPE
    process = subprocess.Popen(
        ["docker", "start", "--attach", "--interactive", container],
        stdin=pipe,
        stdout=pipe,
        stderr=pipe,
    )

    def stop() -> None:
        # Ends only the Docker client, which unblocks every read and write below at once. run_candidate then removes the
        # container.
        timed_out.set()
        process.kill()

    def collect_stderr() -> None:
        while chunk := process.stderr.read1(4096):
            stderr.extend(chunk)
            del stderr[:-STDERR_BYTES]

    timer = threading.Timer(limits.seconds, stop)
    reader = threading.Thread(target=collect_stderr, daemon=True)
    timer.start()
    reader.start()
    answer, error, requests = None, None, 0
    answered = gone = False
    try:
        gone = not _send(process, {"id": RUN_ID, "method": "run", "params": task})
        # shortcut: one request at a time, make this concurrent when candidates need parallel model calls
        while not gone:
            line = process.stdout.readline(limits.message_bytes + 1)
            if not line:
                gone = True
                break
            if len(line) > limits.message_bytes:
                error = f"message larger than {limits.message_bytes} bytes"
                break
            message = _parse(line)
            if message is None:
                error = f"invalid message: {line[:200]!r}"
                break
            if "method" not in message:
                answer, answered = message["result"], True
                break
            requests += 1
            if requests > limits.requests:
                error = f"more than {limits.requests} requests"
                break
            gone = not _send(process, _respond(message, handlers))
    finally:
        timer.cancel()
        if answered or gone:
            reader.join(timeout=2)  # the candidate is about to exit, so let its last error output arrive
        process.kill()
        process.wait()
        reader.join(timeout=5)
        for stream in (process.stdin, process.stdout, process.stderr):
            with suppress(OSError):
                stream.close()
    if gone:
        error = f"time limit of {limits.seconds} seconds reached" if timed_out.is_set() else _why_stopped(container)
    return Run(answer, error, stderr.decode("utf-8", "replace"), requests, time.monotonic() - started)


def _send(process: subprocess.Popen, message: dict[str, Any]) -> bool:
    """Return False if the candidate is gone."""
    line = json.dumps({"jsonrpc": "2.0", **message}).encode() + b"\n"
    try:
        process.stdin.write(line)
        process.stdin.flush()
    except OSError:
        return False
    return True


def _parse(line: bytes) -> dict[str, Any] | None:
    """Return a valid request or the final answer, or None."""
    try:
        message = json.loads(line)
    except (ValueError, RecursionError):
        return None
    if not isinstance(message, dict) or not _shallow(message, MAX_NESTING):
        return None
    if "method" in message:
        valid = isinstance(message["method"], str) and type(message.get("id")) in (
            int,
            str,
        )
        return message if valid and isinstance(message.get("params"), dict) else None
    return message if message.get("id") == RUN_ID and "result" in message else None


def _shallow(value: Any, depth: int) -> bool:
    """Deeply nested data could exceed the recursion limit in host code that copies or compares it."""
    children = value.values() if isinstance(value, dict) else value if isinstance(value, list) else ()
    return depth > 0 and all(_shallow(child, depth - 1) for child in children)


def _respond(request: dict[str, Any], handlers: dict[str, Handler]) -> dict[str, Any]:
    handler = handlers.get(request["method"])
    if handler is None:
        return {
            "id": request["id"],
            "error": {
                "code": -32601,
                "message": f"unknown method {request['method']!r}",
            },
        }
    return {"id": request["id"], "result": handler(request["params"])}


def _why_stopped(container: str) -> str:
    # Output can end shortly before Docker records the exit.
    with suppress(RunnerError):
        _docker("stop", "--time=2", container)
    state = json.loads(_docker("inspect", "--format={{json .State}}", container))
    if state["Status"] == "created":
        raise RunnerError(f"container did not start: {state['Error']}")
    if state["OOMKilled"]:
        return "out of memory"
    return f"stopped without an answer, exit code {state['ExitCode']}"
