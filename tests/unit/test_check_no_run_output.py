"""C3: G6 names each kind of leak, and passes a clean tree."""

import json
import os
import subprocess
from pathlib import Path

import pytest

from tools.check_no_run_output import check_file, check_tracked, main

ROOT = Path(__file__).resolve().parents[2]

# Samples are assembled from parts so this file does not itself match the patterns.
KEYS = {
    "classic": "gh" + "p_" + "a1B2" * 9,
    "fine-grained": "github" + "_pat_" + "A1b2C3d4" * 4,
    "openai": "sk" + "-" + "abcDEF123_" * 3,
    "anthropic": "sk" + "-ant-api03-" + "abcDEF123_-" * 3,
    "aws": "AK" + "IA" + "ABCDEFGHIJKLMNOP",
    "slack": "xo" + "xb-" + "1234567890-abc",
    "private-key": "-----BEGIN " + "RSA PRIVATE KEY-----",
}
HOME = "/ho" + "me/someone/project"
ENV = {name: "x" for name in ("PA" + "TH", "HO" + "ME", "US" + "ER")}
MARKER = json.dumps({"dir": "tap", "event": "synthetic"})


def record(direction: str) -> str:
    return json.dumps({"seq": 1, "t_ns": 2, "dir": direction})


def event(kind: str) -> str:
    return "data: " + json.dumps({"type": kind, "threadId": "t1"})


SSE = "\n\n".join([event("RUN_STARTED"), ": ping", event("RUN_FINISHED")]) + "\n\n"


def git_env() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    return env | {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, env=git_env())


def repo_with(tmp_path: Path, files: dict[str, str]) -> Path:
    git(tmp_path, "init", "-q")
    for name, content in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(content)
    git(tmp_path, "add", "-f", ".")
    return tmp_path


@pytest.mark.parametrize("direction", ["c2s", "s2c", "tap"])
def test_trace_shaped_file_is_flagged_outside_fixtures(direction: str) -> None:
    data = (record(direction) + "\n").encode()
    for path in ("docs/trace.jsonl", "docs/renamed.md"):
        assert any("trace-shaped" in p for p in check_file(path, data)), path


def test_fixture_trace_needs_the_synthetic_marker() -> None:
    good = f"{MARKER}\n{record('c2s')}\n".encode()
    assert check_file("tests/fixtures/ok.jsonl", good) == []
    assert check_file("tests/fixtures/real.jsonl", record("c2s").encode())


def test_raw_sse_capture_is_flagged_outside_fixtures() -> None:
    for text in (SSE, SSE.replace("\n", "\r\n")):
        assert any("SSE" in p for p in check_file("docs/capture.txt", text.encode()))
    assert check_file("tests/fixtures/stream.txt", SSE.encode()) == []


def test_prose_with_a_short_sse_example_passes() -> None:
    prose = "".join(f"Sentence {i} explains the stream.\n" for i in range(8))
    doc = f"# Events\n\n{prose}\n```text\n{SSE}```\n"
    assert check_file("docs/lessons/01.md", doc.encode()) == []


@pytest.mark.parametrize("kind", sorted(KEYS))
def test_each_key_pattern_is_flagged(kind: str) -> None:
    problems = check_file("docs/a.md", f"key: {KEYS[kind]}\n".encode())
    assert len(problems) == 1 and problems[0].startswith("docs/a.md: contains a"), problems


def test_home_path_and_env_dump_are_flagged() -> None:
    assert check_file("docs/a.md", f"run in {HOME}\n".encode()) == [
        "docs/a.md: contains a home-directory path"
    ]
    for text in (json.dumps(ENV), "".join(f"{k}=x\n" for k in ENV)):
        assert check_file("docs/b.log", text.encode()) == [
            "docs/b.log: contains an environment dump"
        ]


@pytest.mark.parametrize(
    "path",
    ["runs/x/notes.txt", ".env", "sub/.env.local", "weights/tiny.gguf", "models/card.md"],
)
def test_forbidden_paths_are_flagged(path: str) -> None:
    problems = check_file(path, b"x\n")
    assert len(problems) == 1 and problems[0].startswith(f"{path}: tracked"), problems


def test_tracked_tree_reports_each_bad_file_and_skips_gitlinks(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = repo_with(tmp_path, {"ok.md": "fine\n", "bad.jsonl": record("s2c") + "\n"})
    git(repo, "update-index", "--add", "--cacheinfo", f"160000,{'1' * 40},vendor/sub")
    problems = check_tracked(repo)
    assert problems and all(p.startswith("bad.jsonl: ") for p in problems), problems
    assert main(["tool", str(repo)]) == 1
    assert capsys.readouterr().err.splitlines() == [f"no-run-output: {p}" for p in problems]


def test_clean_tree_and_this_repo_pass(tmp_path: Path) -> None:
    assert main(["tool", str(repo_with(tmp_path, {"ok.md": "fine\n"}))]) == 0
    assert check_tracked(ROOT) == []


def test_usage_errors_exit_2(tmp_path: Path) -> None:
    for args in (["--bogus"], [str(tmp_path / "missing")], [str(tmp_path), "extra"]):
        assert main(["tool", *args]) == 2, args


EVENTS = [{"type": "RUN_STARTED", "runId": "r1"}, {"type": "RUN_FINISHED", "runId": "r1"}]
ENVELOPES = [json.loads(record("c2s")), json.loads(record("s2c"))]
JSONL = "".join(json.dumps(e) + "\n" for e in EVENTS)


@pytest.mark.parametrize(
    "data",
    [
        JSONL.encode(),
        json.dumps(EVENTS, indent=2).encode(),
        json.dumps(ENVELOPES).encode(),
        json.dumps(ENVELOPES, indent=2).encode(),
        (record("s2c") + "\n").encode("utf-16"),
        (record("s2c") + "\n").encode("utf-8-sig"),
        JSONL.encode("utf-16"),
        SSE.encode("utf-16"),
    ],
    ids=["jsonl", "events", "array", "pretty", "utf16", "bom", "utf16-events", "utf16-sse"],
)
def test_other_forms_of_run_output_are_flagged(data: bytes) -> None:
    assert check_file("docs/out.txt", data)


def test_utf16_key_is_flagged() -> None:
    assert check_file("docs/a.txt", KEYS["anthropic"].encode("utf-16"))


def test_run_input_fixtures_and_a_single_event_stay_clean() -> None:
    body = {"runId": "r1", "messages": [{"id": "m1", "role": "user", "content": "hi"}]}
    run = {"path": "/agentic_chat", "headers": {}, "body": body}
    for path in ("tests/fixtures/runs/hello.json", "docs/hello.json"):
        assert check_file(path, json.dumps({"runs": [run, run]}, indent=2).encode()) == []
    assert check_file("docs/one.json", json.dumps(EVENTS[0]).encode()) == []
    assert check_file("tests/fixtures/events.jsonl", JSONL.encode()) == []


@pytest.mark.parametrize(
    "token", ["gh" + "r_" + "a1B2" * 9, "h" + "f_" + "a1B2" * 9], ids=["refresh", "hugging-face"]
)
def test_more_token_shapes_are_flagged(token: str) -> None:
    assert check_file("docs/a.md", token.encode())


@pytest.mark.parametrize("path", [".envrc", "sub/local.env"])
def test_more_env_files_are_flagged(path: str) -> None:
    assert check_file(path, b"x\n") == [f"{path}: tracked environment file"]


def test_sk_inside_a_word_is_not_a_key() -> None:
    assert check_file("docs/a.md", b"see risk-assessment-of-the-pinned-upstream\n") == []
    for before in ("=", '"', "\\n"):
        assert check_file("docs/a.md", f"k{before}{KEYS['openai']}".encode()), before
