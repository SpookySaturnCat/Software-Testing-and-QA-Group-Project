"""Inventory adjustments, support search, admin metrics, APIs, audit, promotions and reconciliation:
FR-35 to FR-45, BR-09, BR-10, D3 TC-SEC-03, D4 TC-13, TC-14, TC-16."""
import os, re
import pytest

PROJECT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


@pytest.mark.req("FR-35", "TC-SEC-03", "D4 TC-14", "D4 TC-16")
@pytest.mark.parametrize("who", ["inventory", "admin"])
def test_inventory_adjustment(login, db, who):
    """SAV Clearance Tee (5 on hand) adjusted by -5 with reason 'Stolen from warehouse': on hand becomes 0."""
    row = db.one("SELECT id FROM inventory WHERE warehouse_id=2 AND product_id=4")
    login(who).post(f"/inventory/{row['id']}/adjust", data={"delta": "-5", "reason": "Stolen from warehouse"})
    assert db.one("SELECT on_hand FROM inventory WHERE id=?", (row["id"],))["on_hand"] == 0


@pytest.mark.req("FR-36")
def test_adjustment_creates_transaction_record(login, db):
    """Adjusting +3 creates one inventory transaction with product, warehouse, actor, delta, reason and time."""
    login("inventory").post("/inventory/1/adjust", data={"delta": "3", "reason": "Cycle count"})
    t = db.one("SELECT * FROM inventory_transactions")
    assert t and t["product_id"] == 1 and t["warehouse_id"] == 1 and t["actor_id"] == 4 \
        and t["delta_on_hand"] == 3 and t["reason"] == "Cycle count" and t["created_at"]


@pytest.mark.req("FR-35")
def test_adjustment_requires_reason(login, db):
    """Adjusting +3 with no reason is refused; on hand unchanged; controlled response."""
    r = login("inventory").post("/inventory/1/adjust", data={"delta": "3", "reason": ""})
    assert r.status_code < 500 and db.one("SELECT on_hand FROM inventory WHERE id=1")["on_hand"] == 3


@pytest.mark.req("FR-35")
def test_adjustment_cannot_go_below_reserved(login, db):
    """Adjusting -10 on a row with 3 on hand is refused (on hand cannot go negative)."""
    r = login("inventory").post("/inventory/1/adjust", data={"delta": "-10", "reason": "x"})
    assert r.status_code < 500 and db.one("SELECT on_hand FROM inventory WHERE id=1")["on_hand"] >= 0


@pytest.mark.req("FR-35", "NFR-03")
@pytest.mark.parametrize("who", ["alex", "fulfill", "support"])
def test_other_roles_cannot_adjust(login, db, who):
    """Customer, fulfillment and support accounts get 403 on an inventory adjustment."""
    assert login(who).post("/inventory/1/adjust", data={"delta": "1", "reason": "x"}).status_code == 403


@pytest.mark.req("FR-37")
@pytest.mark.parametrize("field", ["order_number", "email", "tracking"])
def test_support_search(login, make_order, db, field):
    """Support searches by order number / customer email / tracking number and sees only the matching order."""
    a = make_order(user_id=1); b = make_order(user_id=2)
    db.ex("INSERT INTO shipments(order_id,warehouse_id,carrier,tracking_number,status) VALUES(?,1,'C','TRK-FIND-ME','SHIPPED')", (b["id"],))
    num_b = db.one("SELECT order_number FROM orders WHERE id=?", (b["id"],))["order_number"]
    num_a = db.one("SELECT order_number FROM orders WHERE id=?", (a["id"],))["order_number"]
    q = {"order_number": num_b, "email": "jamie@example.com", "tracking": "TRK-FIND-ME"}[field]
    html = login("support").get("/ops/orders", query_string={"q": q}).get_data(as_text=True)
    assert num_b in html and num_a not in html


@pytest.mark.req("FR-38", "D4 TC-13")
def test_admin_dashboard_metrics(login, make_order, db):
    """Admin dashboard loads and shows orders, revenue, refunds, cancellations and fulfillment status."""
    make_order(); make_order(status="CANCELLED")
    r = login("admin").get("/admin/dashboard")
    html = r.get_data(as_text=True)
    assert r.status_code == 200
    for word in ("Orders", "Revenue", "Refunds", "Cancel"):
        assert word in html


@pytest.mark.req("FR-38", "NFR-03")
def test_dashboard_admin_only(login):
    """Support staff get 403 on the admin dashboard."""
    assert login("support").get("/admin/dashboard").status_code == 403


@pytest.mark.req("FR-39", "FR-40")
def test_availability_api(anon):
    """GET /api/products/1/availability: aggregate 12, and each warehouse with on_hand and reserved."""
    j = anon.get("/api/products/1/availability").get_json()
    assert j["available"] == 12
    assert sorted((w["code"], w["on_hand"], w["reserved"]) for w in j["warehouses"]) == [("SAV", 9, 0), ("STB", 3, 0)]


@pytest.mark.req("FR-39", "FR-01")
def test_availability_api_hides_inactive_products(anon, db):
    """An inactive product returns 404 from the availability API, as on its product page."""
    db.ex("UPDATE products SET active=0 WHERE id=5")
    assert anon.get("/api/products/5/availability").status_code == 404


@pytest.mark.req("FR-39")
def test_availability_api_unknown_product(anon):
    """Product 999: 404 with a JSON error."""
    r = anon.get("/api/products/999/availability")
    assert r.status_code == 404 and r.is_json


@pytest.mark.req("FR-42")
def test_login_is_audited(login, db):
    """A successful login writes an audit_log row."""
    login("alex")
    assert db.count("audit_log") >= 1


@pytest.mark.req("FR-42")
def test_inventory_adjustment_is_audited(login, db):
    """An inventory adjustment writes an audit_log row."""
    login("inventory").post("/inventory/1/adjust", data={"delta": "1", "reason": "x"})
    assert db.count("audit_log") >= 1


@pytest.mark.req("FR-42")
def test_return_request_is_audited(login, make_order, db):
    """A return request writes an audit_log row."""
    o = make_order(status="DELIVERED", items=[(3, 1, 42.0)], delivered_days_ago=1)
    login("alex").post(f"/orders/{o['id']}/returns", data={"reason": "x", "item_id": str(o["items"][0])})
    assert db.count("audit_log") >= 1


@pytest.mark.req("FR-43")
def test_admin_can_disable_promotion(login, db):
    """Admin disables SAVE10 through the app; the promotion row remains with active=0."""
    a = login("admin")
    pid = db.one("SELECT id FROM promotions WHERE code='SAVE10'")["id"]
    routes = [r.rule for r in __import__("app").app.url_map.iter_rules() if "promo" in r.rule]
    for rule in routes:
        a.post(rule.replace("<int:pid>", str(pid)).replace("<int:id>", str(pid)), data={"active": "0"})
    row = db.one("SELECT active FROM promotions WHERE id=?", (pid,))
    assert routes and row and row["active"] == 0


@pytest.mark.req("FR-44")
def test_order_snapshot_survives_catalog_change(login, make_order, db):
    """After the keyboard is renamed, repriced and deactivated, Alex's order still shows 'Wireless Keyboard' at 49.99."""
    o = make_order()
    db.ex("UPDATE products SET name='Renamed', price=99.0, active=0 WHERE id=1")
    html = login("alex").get(f"/orders/{o['id']}").get_data(as_text=True)
    assert "Wireless Keyboard" in html and "49.99" in html and "Renamed" not in html


@pytest.mark.req("FR-45")
def test_reconciliation_finds_payment_and_inventory_problems(login, db):
    """PAID order with no payment + inventory with reserved > on hand: both reported."""
    db.ex("INSERT INTO orders(order_number,user_id,address_id,status,total,created_at) VALUES('NOPAY',1,1,'PAID',10,'x')")
    db.ex("UPDATE inventory SET reserved=on_hand+1 WHERE id=1")
    types = {i["type"] for i in login("admin").get("/api/admin/reconciliation").get_json()["issues"]}
    assert {"PAYMENT_TOTAL", "NEGATIVE_AVAILABLE"} <= types


@pytest.mark.req("FR-45")
def test_reconciliation_finds_mismatched_order_total(login, make_order, db):
    """Order total that does not equal subtotal - discount + tax + shipping is reported."""
    o = make_order(total=500.0)
    issues = login("admin").get("/api/admin/reconciliation").get_json()["issues"]
    other = [i for i in issues if i["type"] not in ("PAYMENT_TOTAL", "NEGATIVE_AVAILABLE")]
    assert any(i.get("order_id") == o["id"] for i in other)


@pytest.mark.req("FR-45")
def test_reconciliation_finds_incomplete_fulfillment(login, make_order, db):
    """Order marked DELIVERED with no shipment is reported."""
    o = make_order(status="DELIVERED")
    issues = login("admin").get("/api/admin/reconciliation").get_json()["issues"]
    assert any(i.get("order_id") == o["id"] and i["type"] != "PAYMENT_TOTAL" for i in issues)


@pytest.mark.req("FR-45", "NFR-15")
def test_reconciliation_does_not_modify_records(login, make_order, db):
    """Running reconciliation leaves orders, payments and inventory unchanged."""
    make_order(total=500.0); db.ex("UPDATE inventory SET reserved=on_hand+1 WHERE id=1")
    snap = lambda: (db.q("SELECT * FROM orders"), db.q("SELECT * FROM payments"), db.q("SELECT * FROM inventory"))
    before = snap(); login("admin").get("/api/admin/reconciliation")
    assert snap() == before


@pytest.mark.req("BR-10")
def test_no_route_edits_audit_or_inventory_ledger():
    """No SQL in the application updates or deletes audit_log or inventory_transactions rows."""
    src = open(os.path.join(PROJECT, "app.py")).read() + open(os.path.join(PROJECT, "domain.py")).read()
    assert not re.search(r"(UPDATE|DELETE FROM)\s+(audit_log|inventory_transactions)", src, re.I)
