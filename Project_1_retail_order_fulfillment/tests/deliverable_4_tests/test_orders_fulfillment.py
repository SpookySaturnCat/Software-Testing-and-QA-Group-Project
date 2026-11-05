"""Order viewing, cancellation, shipping and delivery:
FR-22 to FR-24, FR-27 to FR-29, FR-41, BR-02, BR-06, D3 TC-BVA-05, TC-SEC-01..02.
Orders are inserted directly (make_order) because checkout crashes for every order (D-1)."""
import pytest


@pytest.mark.req("FR-22")
def test_customer_sees_own_orders_list(login, make_order):
    """Alex's My Orders lists Alex's order and not Jamie's."""
    a = make_order(user_id=1); j = make_order(user_id=2)
    html = login("alex").get("/orders").get_data(as_text=True)
    assert f"FX-" in html and f"/orders/{a['id']}" in html and f"/orders/{j['id']}" not in html


@pytest.mark.req("FR-22", "NFR-03")
def test_customer_cannot_open_another_customers_order(login, make_order):
    """Jamie opening Alex's order page gets 403 or 404."""
    o = make_order(user_id=1)
    assert login("jamie").get(f"/orders/{o['id']}").status_code in (403, 404)


@pytest.mark.req("FR-41", "FR-39")
def test_order_api_returns_own_order(login, make_order):
    """Alex reading his own order through /api/orders/<id> gets 200 JSON with its items."""
    o = make_order(user_id=1)
    j = login("alex").get(f"/api/orders/{o['id']}").get_json()
    assert j["order"]["id"] == o["id"] and j["items"][0]["sku"] == "EL-100"


@pytest.mark.req("FR-41", "NFR-03")
def test_order_api_enforces_ownership(login, make_order):
    """Jamie reading Alex's order through the API gets 403 or 404."""
    o = make_order(user_id=1)
    assert login("jamie").get(f"/api/orders/{o['id']}").status_code in (403, 404)


@pytest.mark.req("FR-41")
def test_order_api_allows_support_staff(login, make_order):
    """Support staff can read any order through the API."""
    o = make_order(user_id=1)
    assert login("support").get(f"/api/orders/{o['id']}").status_code == 200


@pytest.mark.req("FR-39", "TC-SEC-01")
def test_order_api_requires_login(anon, make_order):
    """Logged-out request to /api/orders/<id> does not return the order."""
    o = make_order(user_id=1)
    r = anon.get(f"/api/orders/{o['id']}")
    assert r.status_code in (302, 401, 403)


@pytest.mark.req("FR-23", "BR-02", "TC-BVA-05")
def test_cancel_within_window(login, make_order, db):
    """Order placed 19 minutes ago, allocation RESERVED: owner cancels, status CANCELLED."""
    o = make_order(minutes_ago=19)
    login("alex").post(f"/orders/{o['id']}/cancel")
    assert db.one("SELECT status FROM orders")["status"] == "CANCELLED"


@pytest.mark.req("FR-23", "BR-02", "TC-BVA-05")
def test_cancel_after_window_refused(login, make_order, db):
    """Order placed 21 minutes ago: cancel refused with a controlled response; still PAID."""
    o = make_order(minutes_ago=21)
    r = login("alex").post(f"/orders/{o['id']}/cancel")
    assert r.status_code < 500 and db.one("SELECT status FROM orders")["status"] == "PAID"


@pytest.mark.req("FR-23")
def test_cancel_refused_once_picking_started(login, make_order, db):
    """Order 5 minutes old but allocation already PICKING: cancel refused; still PAID."""
    o = make_order(minutes_ago=5, alloc_status="PICKING")
    r = login("alex").post(f"/orders/{o['id']}/cancel")
    assert r.status_code < 500 and db.one("SELECT status FROM orders")["status"] == "PAID"


@pytest.mark.req("FR-22", "FR-23", "NFR-03")
def test_cannot_cancel_another_customers_order(login, make_order, db):
    """Jamie cancelling Alex's order gets 403/404; order stays PAID."""
    o = make_order(user_id=1)
    r = login("jamie").post(f"/orders/{o['id']}/cancel")
    assert r.status_code in (403, 404) and db.one("SELECT status FROM orders")["status"] == "PAID"


@pytest.mark.req("FR-24")
def test_cancel_records_refund(login, make_order, db):
    """A successful cancellation records a refund (or payment reversal) for the order total."""
    o = make_order(minutes_ago=2)
    login("alex").post(f"/orders/{o['id']}/cancel")
    assert db.count("refunds", "order_id=?", (o["id"],)) == 1


@pytest.mark.req("FR-27", "FR-28")
def test_create_shipment(login, make_order, db):
    """Fulfillment ships an order from warehouse 1: one shipment with carrier, tracking number, status, time."""
    o = make_order(alloc_status="PACKED")
    r = login("fulfill").post(f"/ops/orders/{o['id']}/ship", data={"warehouse_id": "1"})
    s = db.one("SELECT * FROM shipments")
    assert r.status_code == 302 and s and s["carrier"] and s["tracking_number"] and s["status"] == "SHIPPED" and s["created_at"]


@pytest.mark.req("FR-28")
def test_tracking_numbers_unique(login, make_order, db):
    """Two shipments get different tracking numbers."""
    f = login("fulfill")
    for _ in range(2):
        o = make_order(alloc_status="PACKED"); f.post(f"/ops/orders/{o['id']}/ship", data={"warehouse_id": "1"})
    t = [r["tracking_number"] for r in db.q("SELECT tracking_number FROM shipments")]
    assert len(t) == 2 and len(set(t)) == 2


@pytest.mark.req("FR-28")
def test_ship_unknown_order_controlled(login):
    """Shipping order 9999 (does not exist) returns 404, not a server error."""
    assert login("fulfill").post("/ops/orders/9999/ship", data={"warehouse_id": "1"}).status_code == 404


@pytest.mark.req("FR-29")
def test_deliver_single_shipment(login, make_order, db):
    """Order with one shipment: delivering it marks shipment and order DELIVERED."""
    o = make_order(status="SHIPPED")
    sid = db.ex("INSERT INTO shipments(order_id,warehouse_id,carrier,tracking_number,status) VALUES(?,1,'C','T1','SHIPPED')", (o["id"],))
    login("fulfill").post(f"/ops/shipments/{sid}/deliver")
    assert db.one("SELECT status FROM shipments")["status"] == "DELIVERED" and db.one("SELECT status FROM orders")["status"] == "DELIVERED"


@pytest.mark.req("FR-29", "BR-06")
def test_order_not_delivered_until_all_shipments_delivered(login, make_order, db):
    """Order with two shipments: delivering one leaves the order not DELIVERED."""
    o = make_order(status="SHIPPED")
    s1 = db.ex("INSERT INTO shipments(order_id,warehouse_id,carrier,tracking_number,status) VALUES(?,1,'C','T1','SHIPPED')", (o["id"],))
    db.ex("INSERT INTO shipments(order_id,warehouse_id,carrier,tracking_number,status) VALUES(?,2,'C','T2','SHIPPED')", (o["id"],))
    login("fulfill").post(f"/ops/shipments/{s1}/deliver")
    assert db.one("SELECT status FROM orders")["status"] != "DELIVERED"


@pytest.mark.req("FR-29")
def test_deliver_unknown_shipment_controlled(login):
    """Delivering shipment 9999 (does not exist) returns 404, not a server error."""
    assert login("fulfill").post("/ops/shipments/9999/deliver").status_code == 404
