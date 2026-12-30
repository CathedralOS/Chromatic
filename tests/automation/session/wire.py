"""Common request and response framing for the native process."""
import os
from select import select
from struct import pack
import time

from ...corpus import ROOT

COMMAND = [ROOT / "build/chromatic", "session"]
READY = bytes(5)
UNSUPPORTED = pack(">BI", 65, 0)


def opening(document):
    return pack(">I", len(document)) + document


def exact(stream, length):
    deadline = time.monotonic() + 15
    data = bytearray()
    while len(data) < length:
        if not select([stream], [], [], max(0, deadline - time.monotonic()))[0]:
            raise TimeoutError("No session response")
        part = os.read(stream.fileno(), length - len(data))
        if not part:
            raise EOFError("Truncated response")
        data.extend(part)
    return bytes(data)
