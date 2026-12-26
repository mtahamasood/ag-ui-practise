"""`python3 -m tap --upstream unix:<socket> --trace <file> [--cut-after N] [--pin <sha>]`."""

from __future__ import annotations

import argparse
import signal
import sys
import threading
from pathlib import Path

from tap.http import Tap, Trace


def positive(text: str) -> int:
    number = int(text)
    if number < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return number


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python3 -m tap", description="Record a run.")
    parser.add_argument("--upstream", required=True, help="unix:<socket path>")
    parser.add_argument("--trace", required=True, type=Path, help="the JSON lines file to write")
    parser.add_argument("--cut-after", type=positive, help="end the stream after N events")
    parser.add_argument("--pin", help="the upstream commit, recorded in the first record")
    args = parser.parse_args(argv)
    if not args.upstream.startswith("unix:"):
        parser.error("--upstream must be unix:<socket path>")

    stop = threading.Event()
    for number in (signal.SIGTERM, signal.SIGINT):
        signal.signal(number, lambda *_: stop.set())
    try:
        trace = Trace(args.trace)
    except OSError as problem:
        print(f"tap: cannot write the trace: {problem}", file=sys.stderr)
        return 2
    trace.record("tap", "start", pin=args.pin, upstream="unix")
    server = Tap(args.upstream.removeprefix("unix:"), trace, args.cut_after)
    threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True).start()
    print(f"tap: listening on http://127.0.0.1:{server.server_port}", flush=True)
    stop.wait()
    server.shutdown()
    server.server_close()
    trace.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
