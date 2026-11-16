"""Inventory allocation and the allocation state machine:
FR-19, FR-20, FR-25, FR-26, BR-04, BR-08, D3 TC-CF-01..03, TC-ST-01..06.

Seed stock for product 1 (Wireless Keyboard): STB (warehouse 1, priority 2) = 3, SAV (warehouse 2, priority 1) = 9.
"""
import sqlite3
import pytest
import domain


@pytest.fixture
def conn(fresh_db):
    c = sqlite3.connect(fresh_db); c.row_factory = sqlite3.Row
    yield c
    c.close()


def stock(conn, product_id, stb, sav):
    conn.execute("UPDATE inventory SET on_hand=? WHERE product_id=? AND warehouse_id=1", (stb, product_id))
    conn.execute("UPDATE inventory SET on_hand=? WHERE product_id=? AND warehouse_id=2", (sav, product_id))


def alloc(conn, qty, product_id=1):
    return [(a[1], a[2]) for a in domain.allocate_inventory(conn, [{"id": 1, "product_id": product_id, "qty": qty}])]


@pytest.mark.req("FR-19", "TC-CF-01")
def test_single_warehouse_fill(conn):
    """STB 10, order 2: both units from STB."""
    stock(conn, 1, 10, 9)
    assert alloc(conn, 2) == [(1, 2)]


@pytest.mark.req("FR-27", "TC-CF-02")
def test_split_when_no_single_warehouse_can_fill(conn):
    """STB 2, SAV 3, order 5: no single warehouse can fill it, so it splits 2 + 3.
    (D3 used SAV 5, where SAV alone can fill the order and FR-20 forbids a split.)"""
    stock(conn, 1, 2, 3)
    assert sorted(alloc(conn, 5)) == [(1, 2), (2, 3)]


@pytest.mark.req("FR-19", "TC-CF-03")
def test_insufficient_stock_raises(conn):
    """No stock anywhere, order 1: ValueError('insufficient inventory')."""
    stock(conn, 1, 0, 0)
    with pytest.raises(ValueError):
        alloc(conn, 1)


@pytest.mark.req("FR-19", "BR-04")
def test_allocation_never_makes_available_negative(conn):
    """Order 12 of 12 keyboards: allowed; afterwards no warehouse has negative availability."""
    alloc(conn, 12)
    rows = conn.execute("SELECT on_hand-reserved a FROM inventory WHERE product_id=1").fetchall()
    assert all(r["a"] >= 0 for r in rows)


@pytest.mark.req("FR-20", "BR-08")
def test_prefers_single_warehouse_over_split(conn):
    """STB 3, SAV 9, order 5: all 5 from SAV (it can fill alone), not 3 + 2."""
    assert alloc(conn, 5) == [(2, 5)]


@pytest.mark.req("FR-20", "BR-08")
def test_prefers_higher_priority_warehouse(conn):
    """Both warehouses can fill 2 keyboards: SAV (priority 1) is chosen over STB (priority 2)."""
    stock(conn, 1, 10, 10)
    assert alloc(conn, 2) == [(2, 2)]


@pytest.mark.req("FR-19", "BR-04")
def test_reservation_recorded_in_reserved_column(conn):
    """Allocating 2 keyboards from SAV increases SAV's reserved quantity by 2 (on-hand unchanged until shipment)."""
    stock(conn, 1, 0, 9)
    alloc(conn, 2)
    r = conn.execute("SELECT on_hand,reserved FROM inventory WHERE product_id=1 AND warehouse_id=2").fetchone()
    assert (r["on_hand"], r["reserved"]) == (9, 2)


@pytest.mark.req("BR-04")
def test_orderable_quantity_never_below_zero(db):
    """Reserved greater than on-hand: product_orderable and the availability API report 0, not negative."""
    db.ex("UPDATE inventory SET reserved=on_hand+5 WHERE product_id=2")
    from app import app
    j = app.test_client().get("/api/products/2/availability").get_json()
    assert j["available"] == 0


# ---- state machine (domain.valid_next) -------------------------------------------------------
@pytest.mark.req("FR-25", "TC-ST-01", "TC-ST-02", "TC-ST-03")
@pytest.mark.parametrize("cur,new", [("RESERVED", "PICKING"), ("PICKING", "PACKED"), ("PACKED", "SHIPPED")])
def test_forward_transitions_allowed(cur, new):
    """Each next step in RESERVED > PICKING > PACKED > SHIPPED is allowed."""
    assert domain.valid_next(cur, new)


@pytest.mark.req("FR-26", "TC-ST-04", "TC-ST-05", "TC-ST-06")
@pytest.mark.parametrize("cur,new", [("PACKED", "PICKING"), ("SHIPPED", "RESERVED"), ("RESERVED", "UNKNOWN_STAGE")])
def test_reverse_and_unknown_transitions_rejected(cur, new):
    """Backward moves and unknown states are rejected."""
    assert not domain.valid_next(cur, new)


@pytest.mark.req("FR-26")
@pytest.mark.parametrize("cur,new", [("RESERVED", "PACKED"), ("RESERVED", "SHIPPED"), ("PICKING", "SHIPPED")])
def test_skipped_transitions_rejected(cur, new):
    """Skipping a step (e.g. RESERVED > SHIPPED) is rejected."""
    assert not domain.valid_next(cur, new)


@pytest.mark.req("FR-26")
@pytest.mark.parametrize("state", ["RESERVED", "PICKING", "PACKED", "SHIPPED"])
def test_duplicate_transitions_rejected(state):
    """Moving to the state it is already in is rejected."""
    assert not domain.valid_next(state, state)


# ---- state machine through the route ------------------------------------------------------------
@pytest.mark.req("FR-25", "TC-ST-01")
def test_staff_advances_allocation(login, make_order, db):
    """Fulfillment staff move an allocation RESERVED > PICKING; the database shows PICKING."""
    o = make_order()
    r = login("fulfill").post(f"/ops/allocation/{o['allocs'][0]}/status", data={"status": "PICKING"})
    assert r.status_code == 302 and db.one("SELECT status FROM allocations")["status"] == "PICKING"


@pytest.mark.req("FR-26", "TC-ST-04")
def test_route_rejects_reverse_transition(login, make_order, db):
    """PACKED > PICKING through the route: status stays PACKED, response is controlled."""
    o = make_order(alloc_status="PACKED")
    r = login("fulfill").post(f"/ops/allocation/{o['allocs'][0]}/status", data={"status": "PICKING"})
    assert r.status_code < 500 and db.one("SELECT status FROM allocations")["status"] == "PACKED"


@pytest.mark.req("FR-26")
def test_customer_cannot_change_allocation(login, make_order, db):
    """A customer posting an allocation status change gets 403."""
    o = make_order()
    assert login("alex").post(f"/ops/allocation/{o['allocs'][0]}/status", data={"status": "PICKING"}).status_code == 403
