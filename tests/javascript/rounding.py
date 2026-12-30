"""Check decimal-to-binary64 rounding against integer-derived neighbors."""
from .values import check_native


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


if __name__ == "__main__":
    raise SystemExit(check_native("compare.decimal_midpoints", midpoints(), 2047 * 2 * 3))
