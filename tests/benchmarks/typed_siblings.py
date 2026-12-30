"""Compare typed sibling queries on repeated and distinct local names."""
import argparse
import json
from pathlib import Path
from statistics import median

from native_process import mappings, measure


def fixture(count, distinct):
    # The first element is the sole match in either shape. Verify that
    # positive answer without timing thousands of individual writes.
    tags = (f"x-{i if distinct else i % 4:05d}" for i in range(count))
    return ("<!doctype html><body><main hidden></main>" +
            "".join(f"<{tag}></{tag}>" for tag in tags)).encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binaries", type=Path, nargs="+")
    parser.add_argument("--mappings", action="store_true", help="measure page mappings separately")
    parser.add_argument("--positions", action="store_true", help="also query reverse child positions")
    args = parser.parse_args()
    for distinct in (False, True):
        for n in (256, 512, 1024, 2048, 4096):
            data = fixture(n, distinct)
            selectors = [":first-child[hidden]", ":only-of-type[hidden]"]
            if args.positions:
                selectors.extend([f":nth-last-child({n + 1})", ":nth-last-of-type(1)[hidden]",
                                  f":nth-last-child({n + 1}):nth-of-type(1)"])
            controls = {}
            for selector in selectors:
                for binary in args.binaries:
                    command = [binary.resolve(), "query", selector]
                    times = [measure(command, data, b"3\n")[0] for _ in range(3)]
                    report = dict(binary=str(binary), selector=selector, siblings=n + 1,
                                  types=n + 1 if distinct else 5, input_bytes=len(data),
                                  ms=times, median_ms=median(times))
                    if args.mappings:
                        trace = ["strace", "-qq", "-e", "mmap,munmap", *command]
                        report.update(mappings(measure(trace, data, b"3\n")[1], False))
                        # All queries parse the same document and return one hit.
                        # The first query needs no numeric or typed positions.
                        control = controls.setdefault(binary, report["total_mapped_bytes"])
                        report["extra_mapped_bytes"] = report["total_mapped_bytes"] - control
                    print(json.dumps(report), flush=True)


if __name__ == "__main__":
    main()
