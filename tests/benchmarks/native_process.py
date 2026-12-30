"""Time complete native commands and check their Linux mapping lifetimes."""
import re
from subprocess import PIPE, run
from time import perf_counter_ns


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
    total = 0
    count = 0
    for line in trace.decode().splitlines():
        mapped = re.fullmatch(r"mmap\(NULL, (\d+), .+\) += (0x[0-9a-f]+)", line)
        freed = re.fullmatch(r"munmap\((0x[0-9a-f]+), (\d+)\) += 0", line)
        if mapped and mapped[2] not in live:
            live[mapped[2]] = int(mapped[1])
            peak = max(peak, sum(live.values()))
            count += 1
            total += int(mapped[1])
        elif freed and live.pop(freed[1], None) == int(freed[2]):
            continue
        elif session and ready is None and re.fullmatch(r"write\(1, .+, 5\) += 5", line):
            # measure already validated the five-byte acknowledgement.
            ready = sum(live.values())
        else:
            raise ValueError(f"unexpected mapping operation {line!r}")
    if live or count == 0:
        raise ValueError(f"unbalanced or missing mapping trace {live!r}")
    result = {"allocations": count, "peak_mapped_bytes": peak, "total_mapped_bytes": total}
    if session:
        if ready is None:
            raise ValueError("missing session acknowledgement")
        result["ready_mapped_bytes"] = ready
    return result
