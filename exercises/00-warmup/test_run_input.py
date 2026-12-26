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
    __tracebackhide__ = True
    return make_run_input(thread_id, run_id, text)


def member(value: object, key: str, where: str) -> Any:
    """value[key], failing with the name of what is missing."""
    assert isinstance(value, dict), f"{where} is a {type(value).__name__}, not a JSON object"
    assert key in value, f"{where} has no member '{key}'"
    return value[key]


def only_message(result: object) -> Any:
    messages = member(result, "messages", "the result")
    assert isinstance(messages, list), f"messages is a {type(messages).__name__}, not a list"
    assert len(messages) == 1, f"messages holds {len(messages)} entries, not one"
    return messages[0]


def schema_errors(value: object, name: str, where: str) -> list[str]:
    validator = Draft202012Validator({"$ref": f"#/$defs/{name}", "$defs": definitions()})
    errors = (f"{where}{e.json_path[1:]}: {e.message}" for e in validator.iter_errors(value))
    return list(dict.fromkeys(errors))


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
    errors = schema_errors(result, "RunAgentInput", "$")
    messages = result.get("messages") if isinstance(result, dict) else None
    if isinstance(messages, list):
        # The schema offers several kinds of message, so its own error cannot say which member a
        # message lacks. Check each against the user message definition and report that instead.
        detail = [
            error
            for index, message in enumerate(messages)
            for error in schema_errors(message, "UserMessage", f"$.messages[{index}]")
        ]
        if detail:
            errors = [e for e in errors if not e.startswith("$.messages[")] + detail
    assert not errors, "\n".join(errors)


def test_result_survives_json() -> None:
    result = build()
    assert json.loads(json.dumps(result)) == result, "the result changes on a trip through JSON"


def test_ids_are_passed_through() -> None:
    result = build(thread_id="thread-7f", run_id="run-9c")
    for key, given in (("threadId", "thread-7f"), ("runId", "run-9c")):
        got = member(result, key, "the result")
        assert got == given, f"{key} is {got!r}, not the {given!r} you were given"


def test_nothing_is_sent_as_null() -> None:
    found = list(nulls(build(), "$"))
    assert not found, f"sent as null: {', '.join(found)}"


def test_carries_exactly_one_message_from_the_user() -> None:
    role = member(only_message(build()), "role", "the message")
    assert role == "user", f"the message's role is {role!r}, but it should be from the user"


def test_message_has_an_id_and_the_users_text() -> None:
    text = "What is the weather in Lahore?"
    message = only_message(build(text=text))
    message_id = member(message, "id", "the message")
    assert isinstance(message_id, str), f"the message's id is {message_id!r}, not a string"
    assert message_id, "the message's id is empty"
    content = member(message, "content", "the message")
    assert content == text, f"the message's content is {content!r}, not the text {text!r}"


def test_is_the_smallest_valid_input() -> None:
    result = build()
    defs = definitions()
    assert isinstance(result, dict), f"the result is a {type(result).__name__}, not a JSON object"
    surplus = sorted(set(result) - set(defs["RunAgentInput"]["required"]))
    assert not surplus, f"the smallest valid input does not need: {', '.join(surplus)}"
    message = only_message(result)
    assert isinstance(message, dict), f"the message is a {type(message).__name__}, not an object"
    surplus = sorted(set(message) - set(defs["UserMessage"]["required"]))
    assert not surplus, f"the smallest valid message does not need: {', '.join(surplus)}"
