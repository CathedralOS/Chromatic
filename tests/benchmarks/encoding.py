"""Paired process timings for Windows-1252 decoding on Linux."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from resource import RUSAGE_CHILDREN, getrusage
from statistics import median
from subprocess import PIPE, run
from time import perf_counter_ns


def fixtures():
    yield "ascii", b"A" * 65536
    for gap in (0, 1, 15, 16, 64, 127, 128, 256):
        pattern = b"A" * gap + b"\x80"
        yield f"gap-{gap}", (pattern * (8192 // len(pattern) + 1))[:8192]


def sample(executable, data, expected):
    cpu = getrusage(RUSAGE_CHILDREN)
    start = perf_counter_ns()
    result = run([executable, "decode", "windows-1252"], input=data,
                 stdout=PIPE, check=True, timeout=60)
    elapsed = perf_counter_ns() - start
    end = getrusage(RUSAGE_CHILDREN)
    if result.stdout != expected:
        raise ValueError(f"incorrect Windows-1252 result from {executable}")
    return {"wall_ns": elapsed,
            "user_ns": round((end.ru_utime - cpu.ru_utime) * 1e9),
            "system_ns": round((end.ru_stime - cpu.ru_stime) * 1e9)}


def compare(binaries, repeats):
    for name, data in fixtures():
        expected = data.decode("cp1252").encode("utf-8")
        trials = {key: [] for key in binaries}
        for i in range(repeats + 1):
            for key in (reversed(binaries) if i % 2 else binaries):
                timing = sample(binaries[key], data, expected)
                if i:
                    trials[key].append(timing)
        medians = {key: median(t["wall_ns"] for t in values)
                   for key, values in trials.items()}
        yield {"name": name, "input_bytes": len(data), "output_bytes": len(expected),
               "median_wall_ns": medians, "trials": trials}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--repeats", type=int, default=5)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("expected a positive repeat count")
    binaries = {"before": args.before.resolve(), "after": args.after.resolve()}
    hashes = {key: sha256(path.read_bytes()).hexdigest() for key, path in binaries.items()}
    print(json.dumps({"sha256": hashes, "warmups": 1,
                      "fixtures": list(compare(binaries, args.repeats))}, indent=2))


if __name__ == "__main__":
    main()
