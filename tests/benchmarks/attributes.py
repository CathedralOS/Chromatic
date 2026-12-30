"""Compare native tags, tree and session processes on synthetic attributes (Linux x86-64)."""
import argparse
import json
from pathlib import Path
import re
from statistics import median
from subprocess import PIPE, run
from time import perf_counter_ns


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


def measure(command, data, expected):
    start = perf_counter_ns()
    result = run(command, input=data, stdout=PIPE, stderr=PIPE, check=True, timeout=60)
    elapsed = (perf_counter_ns() - start) / 1e6
    if result.stdout != expected:
        raise ValueError(f"unexpected output from {command}")
    return elapsed, result.stderr


def mappings(trace, session):
    """Count live page mappings, including overlap during buffer growth."""
    live = {}
    ready = None
    peak = 0
    count = 0
    for line in trace.decode().splitlines():
        mapped = re.fullmatch(r"mmap\(NULL, (\d+), .+\) += (0x[0-9a-f]+)", line)
        freed = re.fullmatch(r"munmap\((0x[0-9a-f]+), (\d+)\) += 0", line)
        if mapped and mapped[2] not in live:
            live[mapped[2]] = int(mapped[1])
            peak = max(peak, sum(live.values()))
            count += 1
        elif freed and live.pop(freed[1], None) == int(freed[2]):
            continue
        elif session and ready is None and re.fullmatch(r"write\(1, .+, 5\) += 5", line):
            # measure already validated the five-byte acknowledgement.
            ready = sum(live.values())
        else:
            raise ValueError(f"unexpected mapping operation {line!r}")
    if live or count == 0:
        raise ValueError(f"unbalanced or missing mapping trace {live!r}")
    result = {"allocations": count, "peak_mapped_bytes": peak}
    if session:
        if ready is None:
            raise ValueError("missing session acknowledgement")
        result["ready_mapped_bytes"] = ready
    return result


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
