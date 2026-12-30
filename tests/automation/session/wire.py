"""Common request and response framing for the native process."""
from struct import pack

from ...corpus import ROOT

COMMAND = [ROOT / "build/chromatic", "session"]
READY = bytes(5)
UNSUPPORTED = pack(">BI", 65, 0)


def opening(document):
    return pack(">I", len(document)) + document
