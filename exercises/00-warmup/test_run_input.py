"""C9: `make_run_input` against the pinned schema."""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
from run_input import make_run_input

SCHEMA_PATH = Path(__file__).parents[2] / "vendor/ag-ui/spec/1.0/schema.json"


def definitions() -> dict[str, Any]:
    schema: dict[str, Any] = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    defs: dict[str, Any] = schema["$defs"]
    return defs


def build(thread_id: str = "thread-a", run_id: str = "run-b", text: str = "Hello") -> Any:
    return make_run_input(thread_id, run_id, text)


def nulls(value: object, where: str) -> Iterator[str]:
    """Every place below `value` that would go on the wire as null."""
    if value is None:
        yield where
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from nulls(item, f"{where}.{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from nulls(item, f"{where}[{index}]")


def test_result_is_valid_against_the_schema() -> None:
    result = build()
    validator = Draft202012Validator({"$ref": "#/$defs/RunAgentInput", "$defs": definitions()})
    errors = [f"{error.json_path}: {error.message}" for error in validator.iter_errors(result)]
    assert not errors, "\n".join(errors)


def test_result_survives_json() -> None:
    result = build()
    assert json.loads(json.dumps(result)) == result


def test_ids_are_passed_through() -> None:
    result = build(thread_id="thread-7f", run_id="run-9c")
    assert result["threadId"] == "thread-7f"
    assert result["runId"] == "run-9c"


def test_nothing_is_sent_as_null() -> None:
    assert list(nulls(build(), "$")) == []


def test_carries_exactly_one_message_from_the_user() -> None:
    messages = build()["messages"]
    assert len(messages) == 1
    assert messages[0]["role"] == "user"


def test_message_has_an_id_and_the_users_text() -> None:
    message = build(text="What is the weather in Lahore?")["messages"][0]
    assert isinstance(message["id"], str)
    assert message["id"]
    assert message["content"] == "What is the weather in Lahore?"


def test_is_the_smallest_valid_input() -> None:
    result = build()
    defs = definitions()
    surplus = set(result) - set(defs["RunAgentInput"]["required"])
    assert surplus == set(), "more than the smallest valid input needs"
    for message in result["messages"]:
        surplus = set(message) - set(defs["UserMessage"]["required"])
        assert surplus == set(), "more than the smallest valid message needs"
