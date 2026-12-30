"""Check decimal-to-binary64 rounding against integer-derived neighbors."""
from hashlib import sha256
import json

from ..corpus import INVENTORY
from .values import BATCH, NATIVE, evaluate


def midpoints():
    # Pick the first and last adjacent pair in each exponent field.
    # This includes zero, the subnormal/normal boundary and overflow.
    for field in range(2047):
        for fraction in (0, (1 << 52) - 1):
            lower = (field << 52) | fraction
            significand = fraction + ((1 << 52) if field else 0)
            exponent = max(field, 1) - 1023 - 53
            numerator = 2 * significand + 1
            # Express the exact midpoint in decimal using only integers.
            if exponent < 0:
                numerator *= 5 ** -exponent
            else:
                numerator <<= exponent
            for delta in (-1, 0, 1):
                upper = delta > 0 or (delta == 0 and lower % 2 == 1)
                source = f"{numerator + delta}e{min(exponent, 0)}"
                yield source, f"{lower + upper:016x}"


def main():
    unit = next(u for u in INVENTORY["units"] if u["id"] == "compare.decimal_midpoints")
    rows = list(midpoints())
    digest = sha256(json.dumps(rows, separators=(',', ':')).encode()).hexdigest()
    if len(rows) != 2047 * 2 * 3 or digest != unit["inputs_sha256"]:
        raise ValueError(f"Midpoint fixtures changed {digest}")

    failures = []
    for start in range(0, len(rows), BATCH):
        batch = rows[start:start + BATCH]
        results = evaluate(NATIVE, [source.encode() for source, _ in batch])
        for (source, expected), actual in zip(batch, results, strict=True):
            if actual != expected:
                failures.append(dict(source=source, expected=expected, actual=actual))
    counts = dict(total=len(rows), passed=len(rows) - len(failures),
                  failed=len(failures), skipped=0, unrun=0)
    print(json.dumps(dict(native=counts, differences=failures)))
    return int(bool(failures) or counts != unit["baseline"])


if __name__ == "__main__":
    raise SystemExit(main())
