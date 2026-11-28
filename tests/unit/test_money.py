from decimal import Decimal

from pares.domain.money import from_micro, to_micro


def test_one_micro_is_the_smallest_unit() -> None:
    assert to_micro("0.000001") == 1


def test_string_input_keeps_precision() -> None:
    assert to_micro("1234.567891") == 1_234_567_891


def test_roundtrip_is_lossless_for_six_decimals() -> None:
    amount = Decimal("19999.999999")
    assert from_micro(to_micro(amount)) == amount


def test_negative_amounts_are_supported() -> None:
    assert to_micro("-6.5") == -6_500_000
