"""Returns and refunds: FR-30 to FR-34, BR-03, BR-07.
Orders are inserted directly (make_order) because checkout crashes for every order (D-1)."""
import pytest

HOODIE = (3, 2, 42.00)        # apparel, returnable 30 days
KEYBOARD = (1, 1, 49.99)      # electronics, returnable 14 days
TEE = (4, 1, 12.00)           # final sale


def request_return(client, order, item_index=0, qty=1, reason="Too small"):
    iid = order["items"][item_index]
    return client.post(f"/orders/{order['id']}/returns", data={"reason": reason, "item_id": str(iid), f"qty_{iid}": str(qty)})


@pytest.mark.req("FR-30", "FR-31")
def test_partial_return_of_delivered_item(login, make_order, db):
    """Delivered 3 days ago, 2 hoodies: returning 1 creates a REQUESTED return with item, qty 1 and reason."""
    o = make_order(status="DELIVERED", items=[HOODIE], delivered_days_ago=3)
    request_return(login("alex"), o, qty=1)
    r = db.one("SELECT r.status, r.reason, ri.order_item_id, ri.qty FROM returns r JOIN return_items ri ON ri.return_id=r.id")
    assert r == {"status": "REQUESTED", "reason": "Too small", "order_item_id": o["items"][0], "qty": 1}


@pytest.mark.req("FR-30")
def test_return_refused_before_delivery(login, make_order, db):
    """Order still PAID (not delivered): return request refused, controlled response."""
    o = make_order(status="PAID", items=[HOODIE])
    r = request_return(login("alex"), o)
    assert r.status_code < 500 and db.count("returns") == 0


@pytest.mark.req("FR-30", "BR-03")
def test_electronics_return_window_14_days(login, make_order, db):
    """Keyboard delivered 15 days ago: return refused (electronics window is 14 days)."""
    o = make_order(status="DELIVERED", items=[KEYBOARD], delivered_days_ago=15)
    r = request_return(login("alex"), o)
    assert r.status_code < 500 and db.count("returns") == 0


@pytest.mark.req("FR-30", "BR-03")
def test_apparel_return_inside_30_days(login, make_order, db):
    """Hoodie delivered 29 days ago: return accepted."""
    o = make_order(status="DELIVERED", items=[HOODIE], delivered_days_ago=29)
    request_return(login("alex"), o)
    assert db.count("returns") == 1


@pytest.mark.req("BR-03")
def test_final_sale_not_returnable(login, make_order, db):
    """Clearance Tee (final sale) delivered yesterday: return refused."""
    o = make_order(status="DELIVERED", items=[TEE], delivered_days_ago=1)
    r = request_return(login("alex"), o)
    assert r.status_code < 500 and db.count("returns") == 0


@pytest.mark.req("FR-32")
def test_return_quantity_capped_at_delivered(login, make_order, db):
    """2 hoodies delivered: a request to return 5 is refused."""
    o = make_order(status="DELIVERED", items=[HOODIE], delivered_days_ago=1)
    r = request_return(login("alex"), o, qty=5)
    assert r.status_code < 500 and db.count("return_items") == 0


@pytest.mark.req("FR-22", "FR-30")
def test_cannot_return_another_customers_order(login, make_order, db):
    """Jamie requesting a return on Alex's delivered order is refused."""
    o = make_order(user_id=1, status="DELIVERED", items=[HOODIE], delivered_days_ago=1)
    r = request_return(login("jamie"), o)
    assert r.status_code in (403, 404) and db.count("returns") == 0


def seeded_return(db, make_order, status="REQUESTED"):
    o = make_order(status="DELIVERED", items=[HOODIE], delivered_days_ago=1)
    rid = db.ex("INSERT INTO returns(order_id,user_id,status,reason,requested_at) VALUES(?,1,?,'x','2026-11-01')", (o["id"], status))
    db.ex("INSERT INTO return_items(return_id,order_item_id,qty,disposition) VALUES(?,?,1,'PENDING')", (rid, o["items"][0]))
    return o, rid


@pytest.mark.req("FR-33")
@pytest.mark.parametrize("decision", ["APPROVED", "REJECTED", "NEEDS_INFO"])
def test_support_decisions(login, make_order, db, decision):
    """Support can approve, reject or request more information on a pending return."""
    o, rid = seeded_return(db, make_order)
    login("support").post(f"/support/returns/{rid}/decision", data={"status": decision})
    assert db.one("SELECT status FROM returns")["status"] == decision


@pytest.mark.req("FR-33")
def test_support_decision_rejects_unknown_status(login, make_order, db):
    """Decision 'BOGUS' is refused; the return stays REQUESTED."""
    o, rid = seeded_return(db, make_order)
    login("support").post(f"/support/returns/{rid}/decision", data={"status": "BOGUS"})
    assert db.one("SELECT status FROM returns")["status"] == "REQUESTED"


@pytest.mark.req("FR-33")
def test_rejected_return_cannot_be_reopened(login, make_order, db):
    """A REJECTED return cannot be changed to APPROVED."""
    o, rid = seeded_return(db, make_order, status="REJECTED")
    login("support").post(f"/support/returns/{rid}/decision", data={"status": "APPROVED"})
    assert db.one("SELECT status FROM returns")["status"] == "REJECTED"


@pytest.mark.req("FR-34")
def test_receiving_approved_return_creates_refund(login, make_order, db):
    """Approved return of 1 hoodie marked RECEIVED: one refund record is created."""
    o, rid = seeded_return(db, make_order, status="APPROVED")
    login("support").post(f"/support/returns/{rid}/decision", data={"status": "RECEIVED"})
    assert db.count("refunds", "order_id=?", (o["id"],)) == 1


@pytest.mark.req("FR-34", "BR-07")
def test_refund_amount_not_above_captured_payment(login, make_order, db):
    """Support enters a refund of $99,999 on an order paid $96.87: refund refused or capped at the captured amount."""
    o, rid = seeded_return(db, make_order, status="APPROVED")
    r = login("support").post(f"/support/returns/{rid}/decision", data={"status": "RECEIVED", "refund": "99999"})
    paid = db.one("SELECT amount FROM payments WHERE order_id=?", (o["id"],))["amount"]
    total = db.one("SELECT COALESCE(SUM(amount),0) s FROM refunds WHERE order_id=?", (o["id"],))["s"]
    assert r.status_code < 500 and total <= paid


@pytest.mark.req("FR-33", "NFR-03")
def test_customer_cannot_decide_returns(login, make_order, db):
    """A customer posting a return decision gets 403."""
    o, rid = seeded_return(db, make_order)
    assert login("alex").post(f"/support/returns/{rid}/decision", data={"status": "APPROVED"}).status_code == 403
