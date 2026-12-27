"""Runs small hostile and broken candidates in real containers. Skipped if Docker or the image is missing."""

import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from autoharness import runner
from autoharness.runner import IMAGE, Limits, Run, RunnerError, run_candidate
from benchmarks.orderdesk.evaluate import run_isolated
from benchmarks.orderdesk.tasks import make_task


def docker_ready() -> bool:
    try:
        return subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True, timeout=60).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


needs_docker = pytest.mark.skipif(not docker_ready(), reason=f"needs Docker and: docker pull {IMAGE}")

AGENT = "from harness import call_tool, request, run, HostError\n"
RAW = "import json, os, sys\nsys.stdin.readline()\n"  # talks to the host without the helper

CANDIDATES = {
    "echo": AGENT + "run(lambda task: [task['n'], call_tool('double', n=task['n'])])",
    "prints": AGENT
    + """
import os
def agent(task):
    print("just a print")
    os.system("echo from a child process")
    return "ok"
run(agent)""",
    "unknown_method": AGENT
    + """
def agent(task):
    try:
        request("evaluator.solution", {})
    except HostError as error:
        return str(error)
run(agent)""",
    "look_around": AGENT
    + """
import os, socket
def attempt(action):
    try:
        action()
        return "allowed"
    except OSError as error:
        return type(error).__name__
def agent(task):
    status = dict(line.split(":", 1) for line in open("/proc/self/status") if ":" in line)
    return {
        "uid": os.getuid(),
        "capabilities": int(status["CapEff"], 16),
        "no_new_privileges": status["NoNewPrivs"].strip(),
        "files": sorted(os.listdir(".")),
        "docker_socket": os.path.exists("/var/run/docker.sock"),
        "host_secret": "HOST_SECRET" in os.environ,
        "network": attempt(lambda: socket.create_connection(("1.1.1.1", 443), timeout=3)),
        "write_candidate": attempt(lambda: open("agent.py", "a")),
        "write_helper": attempt(lambda: open("/opt/autoharness/harness.py", "a")),
        "write_root": attempt(lambda: open("/etc/x", "w")),
        "write_tmp": attempt(lambda: open("/tmp/x", "w")),
    }
run(agent)""",
    "many_processes": AGENT
    + """
import subprocess
def agent(task):
    started = []
    try:
        for _ in range(200):
            started.append(subprocess.Popen(["sleep", "30"]))
    except OSError:
        pass
    return len(started)
run(agent)""",
    "crash": AGENT + "def agent(task):\n    raise ValueError('my bug')\nrun(agent)",
    "syntax_error": "def broken(:",
    "silent_exit": "pass",
    "endless_loop": "while True: pass",
    "out_of_memory": "data = []\nwhile True: data.append(bytearray(10_000_000))",
    "garbage": RAW + "print('hello', flush=True)\nsys.stdin.readline()",
    "deep_nesting": RAW + "print('{\"id\": 0, \"result\": ' + '[' * 500 + ']' * 500 + '}', flush=True)",
    "wrong_id": RAW + 'print(\'{"id": 7, "result": "done"}\', flush=True)',
    "huge_line": RAW + "while True: os.write(1, b'x' * 65536)",
    "request_flood": RAW
    + """
line = json.dumps({"id": 1, "method": "tool.call", "params": {}}) + chr(10)
while True:
    sys.stdout.write(line)""",
    "stderr_flood": AGENT
    + """
import sys
def agent(task):
    for _ in range(200):
        sys.stderr.write("x" * 10_000)
    sys.stderr.write("the end")
    return "ok"
run(agent)""",
}


@pytest.fixture(scope="module")
def runs(tmp_path_factory) -> dict[str, Run]:
    """All candidates, a few at a time, because starting a container takes seconds."""
    root = tmp_path_factory.mktemp("candidates")
    handlers = {"tool.call": lambda params: 2 * params["args"]["n"] if params else None}

    def start(name: str) -> Run:
        (root / name).mkdir()
        (root / name / "agent.py").write_text(CANDIDATES[name], encoding="utf-8")
        limits = Limits(seconds=8 if name == "endless_loop" else 45, memory_mb=128)
        return run_candidate(root / name, {"n": 21}, handlers, limits)

    os.environ["HOST_SECRET"] = "x"
    try:
        with ThreadPoolExecutor(4) as pool:
            return dict(zip(CANDIDATES, pool.map(start, CANDIDATES)))
    finally:
        del os.environ["HOST_SECRET"]


@needs_docker
def test_a_candidate_gets_the_task_calls_tools_and_answers(runs):
    run = runs["echo"]
    assert (run.answer, run.error, run.requests) == ([21, 42], None, 1)


@needs_docker
def test_printing_does_not_disturb_the_protocol(runs):
    assert runs["prints"].answer == "ok"
    assert "just a print" in runs["prints"].stderr and "from a child process" in runs["prints"].stderr


@needs_docker
def test_only_offered_methods_exist(runs):
    assert runs["unknown_method"].answer == "unknown method 'evaluator.solution'"


@needs_docker
def test_the_container_is_locked_down(runs):
    assert runs["look_around"].error is None, runs["look_around"].stderr
    assert runs["look_around"].answer == {
        "uid": 65534,
        "capabilities": 0,
        "no_new_privileges": "1",
        "files": ["agent.py"],
        "docker_socket": False,
        "host_secret": False,
        "network": "OSError",
        "write_candidate": "OSError",
        "write_helper": "OSError",
        "write_root": "OSError",
        "write_tmp": "allowed",
    }


@needs_docker
def test_the_number_of_processes_is_limited(runs):
    assert 0 < runs["many_processes"].answer < 64


@needs_docker
@pytest.mark.parametrize(
    ("name", "error"),
    [
        ("crash", "stopped without an answer, exit code 1"),
        ("syntax_error", "stopped without an answer, exit code 1"),
        ("silent_exit", "stopped without an answer, exit code 0"),
        ("endless_loop", "time limit of 8 seconds reached"),
        ("out_of_memory", "out of memory"),
        ("garbage", "invalid message: b'hello\\n'"),
        ("deep_nesting", "invalid message"),
        ("wrong_id", "invalid message"),
        ("huge_line", "message larger than 262144 bytes"),
        ("request_flood", "more than 100 requests"),
    ],
)
def test_failures_are_reported_with_their_reason(runs, name, error):
    assert runs[name].answer is None
    assert runs[name].error.startswith(error), runs[name]


@needs_docker
def test_the_time_limit_is_kept(runs):
    assert 8 <= runs["endless_loop"].seconds < 11


@needs_docker
def test_error_output_is_kept_but_bounded(runs):
    assert "ValueError: my bug" in runs["crash"].stderr
    assert runs["stderr_flood"].answer == "ok"
    assert len(runs["stderr_flood"].stderr) == runner.STDERR_BYTES
    assert runs["stderr_flood"].stderr.endswith("the end")


@needs_docker
def test_a_bug_in_a_handler_is_not_blamed_on_the_candidate(tmp_path):
    (tmp_path / "agent.py").write_text(CANDIDATES["echo"], encoding="utf-8")

    def broken(params):
        raise OSError("host bug")

    with pytest.raises(OSError, match="host bug"):
        run_candidate(tmp_path, {"n": 1}, {"tool.call": broken})


@needs_docker
def test_the_example_candidate_works_on_the_shop():
    example = Path(__file__).parent.parent / "examples" / "simple"
    tasks = [make_task("dev", "cancel", 0), make_task("dev", "cancel", 1), make_task("dev", "refund_damaged", 0)]
    with ThreadPoolExecutor(3) as pool:
        results = list(pool.map(lambda task: run_isolated(example, task), tasks))
    assert [r.passed for r in results] == [True, True, False]
    assert results[0].calls[-1]["tool"] == "cancel_order"


@needs_docker
def test_no_container_is_left_behind(runs):
    label = f"label=autoharness={os.getpid()}"
    left = subprocess.run(["docker", "ps", "-aq", "--filter", label], capture_output=True, text=True, check=True)
    assert left.stdout == ""


def test_a_missing_agent_is_a_runner_error(tmp_path):
    with pytest.raises(RunnerError, match="has no agent.py"):
        run_candidate(tmp_path, {}, {})


def test_missing_docker_is_a_runner_error(tmp_path, monkeypatch):
    (tmp_path / "agent.py").touch()
    monkeypatch.setenv("PATH", "")
    monkeypatch.setattr(runner.subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(FileNotFoundError()))
    with pytest.raises(RunnerError, match="not installed"):
        run_candidate(tmp_path, {}, {})
