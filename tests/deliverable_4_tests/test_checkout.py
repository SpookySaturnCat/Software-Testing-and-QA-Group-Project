"""Checkout, payment and idempotency through the real /checkout route:
FR-08, FR-15 to FR-19, FR-21, BR-05, BR-09, D3 TC-DT-01..05, TC-PW-01..04, TC-IDEM-01, D4 TC-07, TC-08, TC-17."""
import pytest


def checkout(client, **form):
    data = {"address_id": "1", "shipping": "STANDARD", "payment_token": "ok"}
    data.update(form)
    return client.post("/checkout", data=data)


@pytest.fixture
def alex_with_keyboard(login):
    c = login("alex"); c.post("/cart/add/1", data={"qty": "1"}); return c


@pytest.mark.req("FR-15", "FR-21", "TC-DT-01", "D4 TC-07")
def test_happy_path_creates_paid_order(alex_with_keyboard, db):
    """Valid cart, address, payment 'ok', stock available -> one PAID order and a redirect to it."""
    r = checkout(alex_with_keyboard)
    assert r.status_code == 302 and "/orders/" in r.headers.get("Location", "")
    assert db.count("orders", "status='PAID'") == 1


@pytest.mark.req("FR-21", "FR-44")
def test_order_snapshots_item_name_sku_price_qty(alex_with_keyboard, db):
    """The new order item stores name, SKU, unit price and quantity."""
    checkout(alex_with_keyboard)
    item = db.one("SELECT sku,name,unit_price,qty FROM order_items")
    assert item == {"sku": "EL-100", "name": "Wireless Keyboard", "unit_price": 49.99, "qty": 1}


@pytest.mark.req("FR-17")
def test_checkout_writes_all_records_together(alex_with_keyboard, db):
    """A successful checkout writes order, payment, item, allocation and idempotency key, and empties the cart."""
    checkout(alex_with_keyboard, idempotency_key="k-1")
    counts = {t: db.count(t) for t in ("orders", "payments", "order_items", "allocations", "idempotency_keys")}
    assert counts == {"orders": 1, "payments": 1, "order_items": 1, "allocations": 1, "idempotency_keys": 1}
    assert db.count("cart_items") == 0


@pytest.mark.req("FR-08", "TC-PW-04")
def test_expedited_method_saved_on_order(alex_with_keyboard, db):
    """EXPEDITED checkout: order shipping_method EXPEDITED and shipping 14.99."""
    checkout(alex_with_keyboard, shipping="EXPEDITED")
    assert db.one("SELECT shipping_method, shipping FROM orders") == {"shipping_method": "EXPEDITED", "shipping": 14.99}


@pytest.mark.req("FR-09", "TC-PW-01")
def test_promo_checkout(login, db):
    """SAVE10 + STANDARD on 1 keyboard ($49.99): order discount 5.00, total 55.13."""
    c = login("alex"); c.post("/cart/add/1", data={"qty": "1"})
    checkout(c, promos="SAVE10")
    o = db.one("SELECT discount,total FROM orders")
    assert o == {"discount": 5.0, "total": 55.13}


@pytest.mark.req("BR-09")
def test_promotion_redemption_recorded(login, db):
    """An order that used SAVE10 records the redemption for later audit."""
    c = login("alex"); c.post("/cart/add/1", data={"qty": "1"})
    checkout(c, promos="SAVE10")
    assert db.count("promotion_redemptions") == 1


@pytest.mark.req("FR-16", "TC-DT-03", "TC-PW-02")
def test_declined_payment_creates_nothing(login, db):
    """Payment 'decline' (EXPEDITED, TAKE5): redirect to cart, no order, stock unchanged."""
    c = login("alex"); c.post("/cart/add/1", data={"qty": "1"})
    before = db.one("SELECT SUM(on_hand) n FROM inventory WHERE product_id=1")["n"]
    r = checkout(c, payment_token="decline", shipping="EXPEDITED", promos="TAKE5")
    assert r.status_code == 302 and r.headers["Location"].endswith("/cart")
    assert db.count("orders") == 0 and db.one("SELECT SUM(on_hand) n FROM inventory WHERE product_id=1")["n"] == before


@pytest.mark.req("FR-16", "NFR-12", "TC-PW-03")
def test_timed_out_payment_creates_nothing(alex_with_keyboard, db):
    """Payment 'timeout': controlled response (no 500) and no order (D3 TC-PW-03 oracle corrected to FR-16)."""
    r = checkout(alex_with_keyboard, payment_token="timeout", promos="FREESHIP")
    assert r.status_code < 500 and db.count("orders") == 0


@pytest.mark.req("FR-16", "BR-05")
def test_gateway_timeout_is_not_approved():
    """PaymentGateway.authorize(token='timeout') does not return APPROVED."""
    from integrations import PaymentGateway
    assert PaymentGateway().authorize(10.0, "timeout")["status"] != "APPROVED"


@pytest.mark.req("BR-05")
def test_gateway_references_unique():
    """Two successful authorizations get different references."""
    from integrations import PaymentGateway
    g = PaymentGateway()
    a, b = g.authorize(10.0, "ok"), g.authorize(10.0, "ok")
    assert a["status"] == b["status"] == "APPROVED" and a["authorization_id"] != b["authorization_id"]


@pytest.mark.req("BR-05")
def test_order_payment_stores_gateway_reference(alex_with_keyboard, db):
    """The payment row stores the gateway's authorization reference (not empty)."""
    checkout(alex_with_keyboard)
    p = db.one("SELECT authorization_id FROM payments")
    assert p is not None and p["authorization_id"]


@pytest.mark.req("FR-17", "FR-19", "TC-DT-04")
def test_insufficient_stock_rolls_back(login, db):
    """Cart of 50 keyboards (12 in stock): controlled response, no order or payment, stock unchanged."""
    c = login("alex"); c.post("/cart/add/1", data={"qty": "1"})
    db.ex("UPDATE cart_items SET qty=50")
    r = checkout(c)
    assert r.status_code < 500
    assert db.count("orders") == 0 and db.count("payments") == 0
    assert db.one("SELECT SUM(on_hand) n FROM inventory WHERE product_id=1")["n"] == 12


@pytest.mark.req("TC-DT-05")
def test_empty_cart_checkout(login, db):
    """Checkout with an empty cart: redirect back to the cart, no order."""
    r = checkout(login("alex"))
    assert r.status_code == 302 and r.headers["Location"].endswith("/cart") and db.count("orders") == 0


@pytest.mark.req("FR-07", "TC-DT-02", "TC-SEC-04", "D4 TC-17")
def test_checkout_without_address_is_controlled(login, db):
    """Staff account with no address presses Place order: redirect with a message, not a raw 400/500 page."""
    c = login("fulfill"); c.post("/cart/add/1", data={"qty": "1"})
    r = c.post("/checkout", data={"shipping": "STANDARD", "payment_token": "ok"})
    assert r.status_code == 302 and db.count("orders") == 0


@pytest.mark.req("FR-05", "D4 TC-08")
def test_negative_quantity_cannot_be_ordered(login, db):
    """Cart line forced to -1 then Place order: no order is created and the response is controlled."""
    c = login("alex"); c.post("/cart/add/3", data={"qty": "1"}); c.post("/cart/item/1", data={"qty": "-1"})
    r = checkout(c)
    assert r.status_code < 500 and db.count("orders") == 0


@pytest.mark.req("FR-18", "NFR-12", "TC-IDEM-01")
def test_same_idempotency_key_one_order(login, db):
    """Submitting checkout twice with key 'k-1' creates one order; the retry redirects to the same order."""
    c = login("alex"); c.post("/cart/add/1", data={"qty": "1"})
    r1 = checkout(c, idempotency_key="k-1")
    c.post("/cart/add/1", data={"qty": "1"})
    r2 = checkout(c, idempotency_key="k-1")
    assert db.count("orders") == 1 and r1.status_code == r2.status_code == 302
    assert r1.headers["Location"] == r2.headers["Location"]


@pytest.mark.req("FR-18")
def test_idempotency_key_scoped_per_customer(login, db):
    """Alex and Jamie using the same key each get their own order."""
    for who in ("alex", "jamie"):
        c = login(who); c.post("/cart/add/1", data={"qty": "1"})
        checkout(c, idempotency_key="shared", address_id="1" if who == "alex" else "2")
    assert db.count("orders") == 2


@pytest.mark.req("FR-07")
def test_cannot_check_out_to_someone_elses_address(login, db):
    """Alex submitting Jamie's address id (2) is refused."""
    c = login("alex"); c.post("/cart/add/1", data={"qty": "1"})
    r = checkout(c, address_id="2")
    assert r.status_code in (400, 403, 404) and db.count("orders") == 0
