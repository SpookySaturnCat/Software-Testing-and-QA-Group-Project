"""Shared fixtures for the ShopRight 2.0 automated regression suite (Deliverable 4).

Every test gets its own temporary copy of the database built from schema.sql + seed.sql,
so tests are independent and never touch Project/app.db.

Each test carries @pytest.mark.req(...) with the SRS requirement IDs and the Deliverable 3 / 4
test-case IDs it verifies. Tests assert what the SRS requires, so a FAILED test is a defect.
Set RESULTS_JSON=<path> to also write a per-test results file (used for the report).
"""
import os, sys, json, sqlite3, itertools
import pytest

PROJECT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, PROJECT)

import db as db_module          # noqa: E402
import app as app_module        # noqa: E402
from app import app as flask_app  # noqa: E402

ACCOUNTS = {
    "alex": ("alex@example.com", "student"),          # customer, user 1, address 1
    "jamie": ("jamie@example.com", "student"),        # customer, user 2, address 2
    "fulfill": ("fulfill@example.com", "staff"),
    "inventory": ("inventory@example.com", "inventory"),
    "support": ("support@example.com", "support"),
    "admin": ("admin@example.com", "admin"),
}


def pytest_configure(config):
    config.addinivalue_line("markers", "req(*ids): SRS requirement and test-case IDs this test verifies")


@pytest.fixture(autouse=True)
def fresh_db(tmp_path, monkeypatch):
    """Point the app at a brand-new seeded database for this test only."""
    path = str(tmp_path / "test.db")
    monkeypatch.setattr(db_module, "DB_PATH", path)
    # app.bootstrap() re-initialises the DB whenever Project/app.db is missing; disable it so the
    # temporary database is not wiped between requests.
    funcs = flask_app.before_request_funcs.setdefault(None, [])
    monkeypatch.setattr(flask_app, "before_request_funcs", {None: [f for f in funcs if f is not app_module.bootstrap]})
    flask_app.config.update(TESTING=True, PROPAGATE_EXCEPTIONS=False)
    with flask_app.app_context():
        db_module.init_db()
    yield path


@pytest.fixture
def db(fresh_db):
    """Direct database access for setup and for checking results."""
    class DB:
        def q(self, sql, args=()):
            c = sqlite3.connect(fresh_db); c.row_factory = sqlite3.Row
            r = [dict(x) for x in c.execute(sql, args).fetchall()]; c.close(); return r

        def one(self, sql, args=()):
            r = self.q(sql, args); return r[0] if r else None

        def ex(self, sql, args=()):
            c = sqlite3.connect(fresh_db); cur = c.execute(sql, args); c.commit(); i = cur.lastrowid; c.close(); return i

        def count(self, table, where="1=1", args=()):
            return self.one(f"SELECT COUNT(*) n FROM {table} WHERE {where}", args)["n"]
    return DB()


@pytest.fixture
def login():
    """login('alex') -> a Flask test client logged in as that account."""
    def _login(who):
        c = flask_app.test_client()
        email, pw = ACCOUNTS[who]
        r = c.post("/login", data={"email": email, "password": pw})
        assert r.status_code == 302, f"could not log in as {who}"
        return c
    return _login


@pytest.fixture
def anon():
    return flask_app.test_client()


_n = itertools.count(1)


@pytest.fixture
def make_order(db):
    """Checkout crashes for every order (D-1), so downstream tests insert orders with the real schema.

    make_order(user_id=1, status='PAID', minutes_ago=5, alloc_status='RESERVED', items=[(product_id, qty, price)])
    returns dict(id, items=[order_item ids], allocs=[allocation ids]).
    """
    from datetime import datetime, timedelta

    def _make(user_id=1, status="PAID", minutes_ago=5, alloc_status="RESERVED", items=((1, 1, 49.99),),
              delivered_days_ago=None, total=None):
        created = (datetime.utcnow() - timedelta(minutes=minutes_ago)).isoformat(timespec="seconds")
        delivered = None
        if delivered_days_ago is not None:
            delivered = (datetime.utcnow() - timedelta(days=delivered_days_ago)).isoformat(timespec="seconds")
        sub = round(sum(q * p for _, q, p in items), 2)
        tax = round(sub * 0.07, 2); tot = total if total is not None else round(sub + tax + 6.99, 2)
        oid = db.ex("INSERT INTO orders(order_number,user_id,address_id,status,shipping_method,subtotal,discount,tax,"
                    "shipping,total,created_at,delivered_at,version) VALUES(?,?,?,?, 'STANDARD',?,0,?,6.99,?,?,?,1)",
                    (f"FX-{next(_n):04d}", user_id, 1 if user_id == 1 else 2, status, sub, tax, tot, created, delivered))
        db.ex("INSERT INTO payments(order_id,authorization_id,status,amount,created_at) VALUES(?,?, 'APPROVED',?,?)",
              (oid, f"PAY-FX{oid}", tot, created))
        item_ids, alloc_ids = [], []
        for pid, qty, price in items:
            p = db.one("SELECT * FROM products WHERE id=?", (pid,))
            iid = db.ex("INSERT INTO order_items(order_id,product_id,sku,name,category,unit_price,qty) VALUES(?,?,?,?,?,?,?)",
                        (oid, pid, p["sku"], p["name"], p["category"], price, qty))
            item_ids.append(iid)
            alloc_ids.append(db.ex("INSERT INTO allocations(order_item_id,warehouse_id,qty,status,created_at) VALUES(?,1,?,?,?)",
                                   (iid, qty, alloc_status, created)))
        return {"id": oid, "items": item_ids, "allocs": alloc_ids}
    return _make


@pytest.fixture
def cart_of(db):
    """cart_of(user_id, [(product_id, qty), ...]) fills that user's cart directly (no HTTP)."""
    def _cart(user_id, lines):
        db.ex("DELETE FROM cart_items WHERE cart_id IN (SELECT id FROM carts WHERE user_id=?)", (user_id,))
        cart = db.one("SELECT id FROM carts WHERE user_id=?", (user_id,))
        cid = cart["id"] if cart else db.ex("INSERT INTO carts(user_id,created_at,updated_at) VALUES(?,'x','x')", (user_id,))
        for pid, qty in lines:
            db.ex("INSERT INTO cart_items(cart_id,product_id,qty) VALUES(?,?,?)", (cid, pid, qty))
        return cid
    return _cart


@pytest.fixture
def quote(db, fresh_db):
    """quote(user_id, promos, shipping, tax_rate) -> domain.price_cart result (unit level)."""
    import domain

    def _quote(user_id=1, promos="", shipping="STANDARD", tax_rate=0.07):
        c = sqlite3.connect(fresh_db); c.row_factory = sqlite3.Row
        try:
            r = domain.price_cart(c, user_id, promos, shipping, tax_rate)
            return {k: v for k, v in r.items() if k != "rows"}
        finally:
            c.close()
    return _quote


# ---- results file for the report ----------------------------------------------------------
_results = []


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    if rep.when == "call" or (rep.when == "setup" and rep.outcome != "passed"):
        m = item.get_closest_marker("req")
        msg = ""
        if rep.failed:
            text = str(rep.longrepr)
            lines = [l for l in text.splitlines() if l.startswith("E ")]
            msg = " ".join(l[1:].strip() for l in lines[:3])[:400]
        _results.append({"test": item.nodeid, "file": item.fspath.basename, "reqs": list(m.args) if m else [],
                         "doc": (item.obj.__doc__ or "").strip().splitlines()[0] if item.obj.__doc__ else "",
                         "outcome": rep.outcome, "message": msg})


def pytest_sessionfinish(session, exitstatus):
    out = os.environ.get("RESULTS_JSON")
    if out:
        with open(out, "w") as f:
            json.dump(_results, f, indent=2)
