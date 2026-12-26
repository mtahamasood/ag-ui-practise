"""A scripted HTTP upstream on a Unix socket, for tests.

`reply(conn, request)` gets the connected socket and the whole request as received (head and
body bytes), and writes whatever it likes. The connection is closed when it returns.
"""

from __future__ import annotations

import re
import socket
import threading
from collections.abc import Callable
from types import TracebackType

TIMEOUT = 10.0  # only ever makes a broken test fail


def read_request(conn: socket.socket) -> bytes:
    """The request head, and as many body bytes as its Content-Length names."""
    data = b""
    while b"\r\n\r\n" not in data:
        piece = conn.recv(65536)
        if not piece:
            return data
        data += piece
    head, _, body = data.partition(b"\r\n\r\n")
    found = re.search(rb"(?i)\r\ncontent-length: *(\d+)", head)
    while len(body) < (int(found[1]) if found else 0):
        piece = conn.recv(65536)
        if not piece:
            break
        body += piece
    return head + b"\r\n\r\n" + body


class FakeUpstream:
    def __init__(self, path: str, reply: Callable[[socket.socket, bytes], None]) -> None:
        self.path = path
        self.requests: list[bytes] = []
        self._reply = reply
        self._listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._listener.bind(path)
        self._listener.listen()
        self._thread = threading.Thread(target=self._accept, daemon=True)

    def __enter__(self) -> FakeUpstream:
        self._thread.start()
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        value: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self._listener.shutdown(socket.SHUT_RDWR)  # wakes accept()
        self._thread.join(TIMEOUT)
        self._listener.close()

    def _accept(self) -> None:
        while True:
            try:
                conn, _ = self._listener.accept()
            except OSError:
                return
            threading.Thread(target=self._serve, args=(conn,), daemon=True).start()

    def _serve(self, conn: socket.socket) -> None:
        with conn:
            conn.settimeout(TIMEOUT)
            request = read_request(conn)
            self.requests.append(request)
            try:
                self._reply(conn, request)
            except ConnectionError:
                pass  # the other side hung up mid-reply, as some tests make the tap do
