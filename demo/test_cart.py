import pytest

from demo.cart import Cart


def test_total_without_discount():
    cart = Cart()
    cart.add("book", 20.0, 2)
    assert cart.total() == 40.0


def test_total_with_discount():
    cart = Cart()
    cart.add("book", 20.0, 2)
    cart.apply_discount(0.10)
    assert cart.total() == 36.0


def test_rejects_bad_discount():
    with pytest.raises(ValueError):
        Cart().apply_discount(1.5)
