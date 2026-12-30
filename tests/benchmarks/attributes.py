"""Compare native tags, tree and session processes on synthetic attributes (Linux x86-64)."""
import argparse
import json
from pathlib import Path
from statistics import median

from native_process import mappings, measure


def fixture(pattern, size, mode):
    formats = {
        "plain": lambda i: f"attr-{i:05d}",
        "shared": lambda i: "x" * 32 + f"{i:04x}",
        "repeat": lambda i: f"v{i % 20:05d}",
    }
    keys = [formats[pattern](i).encode() for i in range(size)]
    if mode == "tree":
        keys.reverse()
    data = b"<p " + b" ".join(keys) + b">"
    if mode == "session":
        return len(data).to_bytes(4, "big") + data + b"Q", bytes(5)
    if mode == "tree":
        lines = b"".join(b'|   ' + key + b'=""\n' for key in sorted(set(keys)))
        return data, b"| <p>\n" + lines
    fields = b"".join(key + b"\0\0" for key in dict.fromkeys(keys))
    return data, b"sp\0" + fields + b"\0"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binaries", nargs="+", type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--session", action="store_true", help="measure retained storage at session readiness")
    modes.add_argument("--tree", action="store_true", help="reverse the input and check a div fragment dump")
    parser.add_argument("--mappings", action="store_true", help="collect a separate strace per sample size")
    args = parser.parse_args()
    mode = ["tree", "div"] if args.tree else ["session" if args.session else "tags"]
    for pattern in ("plain", "shared", "repeat"):
        for size in (512, 1024, 2048, 4096, 8192):
            data, expected = fixture(pattern, size, mode[0])
            for binary in args.binaries:
                command = [binary.resolve(), *mode]
                times = [measure(command, data, expected)[0] for _ in range(3)]
                report = {"binary": str(binary), "mode": mode[0], "pattern": pattern, "attributes": size,
                          "input_bytes": len(data), "ms": times, "median_ms": median(times)}
                if args.mappings:
                    events = "mmap,munmap,write" if args.session else "mmap,munmap"
                    trace = ["strace", "-qq", "-e", events, *command]
                    report.update(mappings(measure(trace, data, expected)[1], args.session))
                print(json.dumps(report), flush=True)


if __name__ == "__main__":
    main()
