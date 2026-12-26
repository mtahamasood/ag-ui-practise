"""Exercise 01: find what makes a stream of events fatal. See README.md."""


def first_fatal(events: list[dict[str, object]]) -> str | None:
    """Return a one-line reason for the first fatal event, or None for a legal stream."""
    run: str | None = None  # None before any run, then "active", "finished" or "failed"
    open_messages: set[object] = set()
    for index, event in enumerate(events):
        kind = str(event.get("type"))
        message = event.get("messageId")
        at = f"event {index} ({kind})"
        if kind == "RUN_STARTED":
            if run == "active":
                return f"{at}: a run is still active"
            run = "active"
            open_messages = set()
        elif kind == "RUN_ERROR":
            if run == "failed":
                return f"{at}: only RUN_STARTED may follow RUN_ERROR"
            run = "failed"
            open_messages = set()
        elif kind in (
            "RUN_FINISHED",
            "TEXT_MESSAGE_START",
            "TEXT_MESSAGE_CONTENT",
            "TEXT_MESSAGE_END",
        ):
            if run is None:
                return f"{at}: the stream must open with RUN_STARTED or RUN_ERROR"
            if run != "active":
                return f"{at}: the run has already closed"
            if kind == "RUN_FINISHED":
                if open_messages:
                    return f"{at}: a message is still open"
                run = "finished"
            elif kind == "TEXT_MESSAGE_START":
                if message in open_messages:
                    return f"{at}: message {message!r} is already open"
                open_messages.add(message)
            else:
                if message not in open_messages:
                    return f"{at}: message {message!r} is not open"
                if kind == "TEXT_MESSAGE_END":
                    open_messages.remove(message)
    return None
