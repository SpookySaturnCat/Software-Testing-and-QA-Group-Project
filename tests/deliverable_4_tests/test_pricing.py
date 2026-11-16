"""Pricing, promotions, tax and shipping (domain.price_cart): FR-09 to FR-14, BR-01,
D3 TC-EP-01/02, TC-BVA-01/02, DU-DISC-01/02, DU-SHIP-01/02, D4 TC-09.

Products: 1 Wireless Keyboard $49.99 (electronics), 3 Campus Hoodie $42.00 (apparel),
5 Notebook Pack $8.75 (supplies). Promotions: SAVE10 10% min $25, APPAREL5 5% apparel min $20,
TAKE5 $5 off, FREESHIP free shipping min $40. None of them are stackable except APPAREL5.
"""
import pytest


def price(db, pid, value):
    db.ex("UPDATE products SET price=? WHERE id=?", (value, pid))


@pytest.mark.req("FR-09", "FR-13", "TC-EP-01", "DU-DISC-02")
def test_percent_promo_and_tax_after_discount(db, cart_of, quote):
    """$100 cart + SAVE10: discount 10.00, tax 6.30 (7% of 90), shipping 6.99, total 103.29."""
    price(db, 5, 100); cart_of(1, [(5, 1)])
    assert quote(promos="SAVE10") == {"subtotal": 100.0, "discount": 10.0, "tax": 6.3, "shipping": 6.99, "total": 103.29}


@pytest.mark.req("FR-10", "TC-EP-02")
def test_promo_ignored_below_minimum(db, cart_of, quote):
    """$20 cart + SAVE10 (minimum $25): no discount."""
    price(db, 5, 20); cart_of(1, [(5, 1)])
    assert quote(promos="SAVE10")["discount"] == 0


@pytest.mark.req("FR-10", "TC-BVA-01")
def test_promo_applies_exactly_at_minimum(db, cart_of, quote):
    """$25.00 cart + SAVE10: discount 2.50."""
    price(db, 5, 25); cart_of(1, [(5, 1)])
    assert quote(promos="SAVE10")["discount"] == 2.5


@pytest.mark.req("FR-10", "TC-BVA-02")
def test_promo_ignored_one_cent_below_minimum(db, cart_of, quote):
    """$24.99 cart + SAVE10: no discount."""
    price(db, 5, 24.99); cart_of(1, [(5, 1)])
    assert quote(promos="SAVE10")["discount"] == 0


@pytest.mark.req("FR-10", "DU-DISC-01")
def test_unknown_promo_code(db, cart_of, quote):
    """An unknown code gives no discount."""
    cart_of(1, [(1, 1)])
    assert quote(promos="NOPE")["discount"] == 0


@pytest.mark.req("FR-10")
def test_expired_promo_not_applied(db, cart_of, quote):
    """SAVE10 whose end date has passed gives no discount."""
    db.ex("UPDATE promotions SET end_at='2020-01-01' WHERE code='SAVE10'"); cart_of(1, [(1, 1)])
    assert quote(promos="SAVE10")["discount"] == 0


@pytest.mark.req("FR-10")
def test_future_promo_not_applied(db, cart_of, quote):
    """SAVE10 that has not started yet gives no discount."""
    db.ex("UPDATE promotions SET start_at='2099-01-01', end_at='2099-12-31' WHERE code='SAVE10'"); cart_of(1, [(1, 1)])
    assert quote(promos="SAVE10")["discount"] == 0


@pytest.mark.req("FR-09", "FR-10")
def test_category_promo_only_discounts_its_category(cart_of, quote):
    """APPAREL5 on 1 hoodie ($42) + 1 keyboard ($49.99): 5% of the hoodie only = 2.10."""
    cart_of(1, [(3, 1), (1, 1)])
    assert quote(promos="APPAREL5")["discount"] == 2.1


@pytest.mark.req("FR-09", "FR-10")
def test_category_promo_ignored_without_that_category(cart_of, quote):
    """APPAREL5 on a cart with no apparel: no discount."""
    cart_of(1, [(5, 4)])
    assert quote(promos="APPAREL5")["discount"] == 0


@pytest.mark.req("FR-09")
def test_fixed_promo(cart_of, quote):
    """TAKE5 on one keyboard: discount 5.00."""
    cart_of(1, [(1, 1)])
    assert quote(promos="TAKE5")["discount"] == 5


@pytest.mark.req("FR-09", "BR-01", "DU-SHIP-02")
def test_free_shipping_promo(cart_of, quote):
    """FREESHIP on a $49.99 cart: shipping 0.00."""
    cart_of(1, [(1, 1)])
    assert quote(promos="FREESHIP")["shipping"] == 0


@pytest.mark.req("BR-01")
def test_standard_shipping_fee(cart_of, quote):
    """STANDARD shipping costs 6.99."""
    cart_of(1, [(1, 1)])
    assert quote(shipping="STANDARD")["shipping"] == 6.99


@pytest.mark.req("BR-01", "DU-SHIP-01")
def test_expedited_shipping_fee(cart_of, quote):
    """EXPEDITED shipping costs 14.99."""
    cart_of(1, [(1, 1)])
    assert quote(shipping="EXPEDITED")["shipping"] == 14.99


@pytest.mark.req("FR-09", "FR-13", "BR-01", "D4 TC-09")
def test_d4_tc09_hoodie_save10_expedited(cart_of, quote):
    """1 hoodie + SAVE10 + EXPEDITED: discount 4.20, tax 2.65, shipping 14.99, total 55.44."""
    cart_of(1, [(3, 1)])
    assert quote(promos="SAVE10", shipping="EXPEDITED") == {"subtotal": 42.0, "discount": 4.2, "tax": 2.65, "shipping": 14.99, "total": 55.44}


@pytest.mark.req("FR-11")
def test_two_order_level_promos_do_not_stack(cart_of, quote):
    """SAVE10 + TAKE5 (neither stackable) on $49.99: only one applies (discount 5.00 at most)."""
    cart_of(1, [(1, 1)])
    assert quote(promos="SAVE10,TAKE5")["discount"] <= 5.0


@pytest.mark.req("FR-11")
def test_same_code_twice_counts_once(cart_of, quote):
    """TAKE5,TAKE5 gives 5.00, not 10.00."""
    cart_of(1, [(1, 1)])
    assert quote(promos="TAKE5,TAKE5")["discount"] == 5


@pytest.mark.req("FR-12")
def test_discount_never_exceeds_subtotal(cart_of, quote):
    """TAKE5 three times on $8.75: discount at most 8.75, tax not negative."""
    cart_of(1, [(5, 1)])
    q = quote(promos="TAKE5,TAKE5,TAKE5")
    assert q["discount"] <= 8.75 and q["tax"] >= 0


@pytest.mark.req("FR-12")
def test_fixed_promo_on_small_cart(db, cart_of, quote):
    """TAKE5 on a $4.00 cart: discount capped at 4.00."""
    price(db, 5, 4); cart_of(1, [(5, 1)])
    q = quote(promos="TAKE5")
    assert q["discount"] <= q["subtotal"]


@pytest.mark.req("FR-13")
def test_tax_uses_destination_rate(db, cart_of, quote):
    """Same $100 cart taxed at 0.05 gives 5.00 and at 0.09 gives 9.00."""
    price(db, 5, 100); cart_of(1, [(5, 1)])
    assert quote(tax_rate=0.05)["tax"] == 5.0 and quote(tax_rate=0.09)["tax"] == 9.0


@pytest.mark.req("FR-14")
@pytest.mark.parametrize("value,expected", [(7.5, 0.53), (0.5, 0.04), (2.5, 0.18)])
def test_half_up_rounding_of_tax(db, cart_of, quote, value, expected):
    """Tax at 7% rounds half-up: 0.525 -> 0.53, 0.035 -> 0.04, 0.175 -> 0.18."""
    price(db, 5, value); cart_of(1, [(5, 1)])
    assert quote()["tax"] == expected


@pytest.mark.req("FR-14")
def test_money_helper_half_up():
    """domain.money rounds 2.675 -> 2.68 and 1.005 -> 1.01."""
    from domain import money
    assert money(2.675) == 2.68 and money(1.005) == 1.01
