"""Exercise 00: build the request that opens an AG-UI exchange. See README.md."""


def make_run_input(thread_id: str, run_id: str, user_text: str) -> dict[str, object]:
    """Return the smallest valid RunAgentInput that carries one user message."""
    return {
        "threadId": thread_id,
        "runId": run_id,
        "messages": [{"id": f"{run_id}-user", "role": "user", "content": user_text}],
    }
