"""Check shortest decimal output for six significands per binary64 exponent."""
from decimal import Decimal
from struct import unpack

from .values import check_native


def spelling(number):
    # CPython supplies independent shortest round-trip digits. Adapt
    # only the zero sign, decimal point and exponent style for JS.
    if not number:
        return "0"
    value = Decimal(repr(number))
    if -6 <= value.adjusted() <= 20:
        return format(value, "f").removesuffix(".0")
    mantissa, exponent = format(value, "e").split("e")
    return f"{mantissa.removesuffix('.0')}e{int(exponent):+d}"


def cases():
    fractions = (0, 1, 0x123456789abcd, 1 << 51, (1 << 52) - 2, (1 << 52) - 1)
    for field in range(2047):
        for i, fraction in enumerate(fractions):
            bits = ((i % 2) << 63) | (field << 52) | fraction
            number = unpack(">d", bits.to_bytes(8, "big"))[0]
            # Give the evaluator a longer spelling than the expected output.
            source = f"'' + ({number:.30e})"
            yield source, "s:" + spelling(number).encode("utf-16be").hex()


if __name__ == "__main__":
    raise SystemExit(check_native("compare.number_format", cases(), 2047 * 6))
