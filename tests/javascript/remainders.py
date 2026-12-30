"""Check Number remainder using integer multiples of the least subnormal."""
from struct import unpack

from .values import check_native


def units(bits):
    field, fraction = divmod(bits, 1 << 52)
    return ((fraction + (1 << 52)) << (field - 1)) if field else fraction


def spelling(bits):
    return repr(unpack(">d", bits.to_bytes(8, "big"))[0])


def cases():
    # Distinct significands keep the three divisors distinct even
    # when all the exponent fields are zero.
    for field in range(2047):
        for sign, fraction in [(0, (1 << 52) - 1), (1 << 63, 0x123456789abcd)]:
            left = (field << 52) | fraction
            for right in [3, (max(0, field - 53) << 52) | 0xabcdef1234567,
                          (field << 52) | 0x1000000000000]:
                residual = units(left) % units(right)
                # The high bit of a normal significand supplies the
                # first exponent unit. Keep the dividend sign at zero.
                shift = max(0, residual.bit_length() - 53)
                bits = (shift << 52) + (residual >> shift)
                assert units(bits) == residual
                yield f"{spelling(sign | left)} % {spelling(right)}", f"{sign | bits:016x}"


if __name__ == "__main__":
    raise SystemExit(check_native("compare.number_remainders", cases(), 2047 * 2 * 3))
