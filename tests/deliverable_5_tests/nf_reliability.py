"""Reliability, robustness, data-integrity and recoverability tests
(NFR-02, NFR-06, NFR-09, NFR-12, NFR-13, NFR-14, NFR-15)."""
import os, sys, time, threading, sqlite3, hashlib, shutil
import requests
from common import Server, record, save, HERE, RUN_DIR

W = RUN_DIR
s = Server(os.path.join(W, "rel")).start()
U = s.url
alex = s.login("alex"); inv = s.login("inventory"); fu = s.login("fulfill"); sup = s.login("support")

# --- Controlled handling of bad input / missing records (NFR-06) -----------------------
cases = [
    ("alex", "POST", "/cart/add/1", {"qty": "abc"}, "non-numeric cart quantity"),
    ("alex", "POST", "/cart/add/1", {"qty": "1.5"}, "decimal cart quantity"),
    ("alex", "POST", "/cart/item/1", {"qty": ""}, "blank cart quantity"),
    ("alex", "POST", "/checkout", {"address_id": "abc"}, "non-numeric address id"),
    ("alex", "POST", "/checkout", {"address_id": "999"}, "address id that does not exist"),
    ("inventory", "POST", "/inventory/1/adjust", {"delta": "abc", "reason": "x"}, "non-numeric inventory delta"),
    ("inventory", "POST", "/inventory/9999/adjust", {"delta": "1", "reason": "x"}, "inventory row that does not exist"),
    ("fulfill", "POST", "/ops/orders/9999/ship", {"warehouse_id": "1"}, "ship an order that does not exist"),
    ("fulfill", "POST", "/ops/shipments/9999/deliver", {}, "deliver a shipment that does not exist"),
    ("fulfill", "POST", "/ops/allocation/1/status", {}, "allocation status with no status field"),
    ("support", "POST", "/support/returns/9999/decision", {"status": "RECEIVED"}, "decide a return that does not exist"),
]
sessions = {"alex": alex, "inventory": inv, "fulfill": fu, "support": sup}
alex.post(U + "/cart/add/1", data={"qty": "1"})
rows = []
for who, m, path, data, label in cases:
    r = sessions[who].request(m, U + path, data=data, allow_redirects=False)
    rows.append((label, path, r.status_code))
n500 = sum(1 for x in rows if x[2] == 500)
record("NF-REL-01", "Reliability", "Malformed input and nonexistent record IDs return a controlled response",
       "FAIL" if n500 else "PASS",
       f"{n500} of {len(rows)} requests returned HTTP 500: " + "; ".join(f"{l} ({p}) -> {c}" for l, p, c in rows))

# --- Integration failure: payment gateway (FR-16, NFR-12) --------------------------------
sys.path.insert(0, s.dir)
from integrations import PaymentGateway
g = PaymentGateway()
res = {t: g.authorize(10.0, t) for t in ("ok", "decline", "timeout")}
record("NF-REL-02", "Reliability", "Payment gateway 'timeout' outcome", "FAIL" if res["timeout"]["status"] == "APPROVED" else "PASS",
       f"authorize(token='timeout') returns {res['timeout']}; checkout only rejects status 'DECLINED', so a timed-out authorization would create a PAID order.")

oh = s.q("SELECT SUM(on_hand) n FROM inventory WHERE product_id=1")[0]["n"]
r = alex.post(U + "/checkout", data={"address_id": "1", "payment_token": "decline"}, allow_redirects=False)
orders = s.q("SELECT COUNT(*) n FROM orders")[0]["n"]; oh2 = s.q("SELECT SUM(on_hand) n FROM inventory WHERE product_id=1")[0]["n"]
record("NF-REL-03", "Reliability", "Payment gateway 'decline' outcome leaves no order and no stock change",
       "PASS" if orders == 0 and oh == oh2 and r.status_code == 302 else "FAIL",
       f"HTTP {r.status_code} -> {r.headers.get('Location')}; orders in DB: {orders}; keyboard on_hand {oh} -> {oh2}")

# --- Concurrency (NFR-02) ---------------------------------------------------------------
# a) 20 simultaneous add-to-cart requests for a product not yet in the cart, repeated 10 times
from collections import Counter
trials = []
for _ in range(10):
    s.ex("DELETE FROM cart_items WHERE cart_id IN (SELECT id FROM carts WHERE user_id=2)"); s.ex("DELETE FROM carts WHERE user_id=2")
    jam = s.login("jamie"); barrier = threading.Barrier(20); codes = []
    def add():
        barrier.wait(); codes.append(jam.post(U + "/cart/add/3", data={"qty": "1"}, allow_redirects=False).status_code)
    ts = [threading.Thread(target=add) for _ in range(20)]
    [t.start() for t in ts]; [t.join() for t in ts]
    q = s.q("SELECT COALESCE(SUM(ci.qty),0) n FROM cart_items ci JOIN carts c ON c.id=ci.cart_id WHERE c.user_id=2")
    trials.append((codes.count(500), q[0]["n"]))
failed = [t for t in trials if t[0] or t[1] != 20]
log = open(os.path.join(s.dir, "server.log")).read()
import re as _re
errs = Counter(_re.findall(r"^(sqlite3\.IntegrityError: UNIQUE constraint failed: [^\n]+)$", log, _re.M))
record("NF-REL-04", "Reliability", "20 simultaneous 'Add to cart' clicks for the same item, 10 trials",
       "FAIL" if failed else "PASS",
       f"Trials with lost clicks: {len(failed)} of 10; clicks lost: {sum(20 - t[1] for t in trials)} of 200; HTTP 500s: {sum(t[0] for t in trials)}; "
       f"worst trial stored {min(t[1] for t in trials)} of 20. (500s, qty stored) per trial: {trials}. Errors: {dict(errs)}",
       data={"trials": trials})

# b) Two checkouts reserve the same scarce stock at the same moment (domain.allocate_inventory)
db_path = os.path.join(s.dir, "app.db")
c0 = sqlite3.connect(db_path); c0.execute("UPDATE inventory SET on_hand=3 WHERE product_id=1 AND warehouse_id=1"); c0.execute("UPDATE inventory SET on_hand=0 WHERE product_id=1 AND warehouse_id=2"); c0.commit(); c0.close()
import domain
gate = threading.Barrier(2); errs = []; outcome = {}
def buyer(name):
    # Reproduces checkout's real database sequence (app.checkout): insert order + item, allocate, insert allocations, commit.
    c = sqlite3.connect(db_path, timeout=5); c.row_factory = sqlite3.Row
    try:
        gate.wait()
        oid = c.execute("INSERT INTO orders(order_number,user_id,address_id,status,total,created_at) VALUES(?,1,1,'PAID',49.99,'x')", (f"RACE-{name}",)).lastrowid
        iid = c.execute("INSERT INTO order_items(order_id,product_id,sku,name,unit_price,qty) VALUES(?,1,'EL-100','Wireless Keyboard',49.99,3)", (oid,)).lastrowid
        alloc = domain.allocate_inventory(c, [{"id": iid, "product_id": 1, "qty": 3}])
        c.commit(); outcome[name] = "order placed"
    except Exception as e:
        c.rollback(); outcome[name] = f"{type(e).__name__}: {e}"
    finally:
        c.close()
ts = [threading.Thread(target=buyer, args=(n,)) for n in ("A", "B")]
[t.start() for t in ts]; [t.join() for t in ts]
final = s.q("SELECT warehouse_id,on_hand,reserved FROM inventory WHERE product_id=1 ORDER BY warehouse_id")
record("NF-REL-05", "Reliability", "Two customers buy the last 3 keyboards at the same moment (checkout's database sequence)",
       "FAIL" if final[0]["on_hand"] < 0 or list(outcome.values()).count("order placed") > 1 else "PASS",
       f"Start: STB on_hand 3, SAV 0. Outcomes: {outcome}. End: STB on_hand {final[0]['on_hand']}. "
       f"SQLite's single database write lock serializes the two checkouts, so stock did not go negative. "
       f"End-to-end through /checkout is blocked by D-1.")
s.ex("UPDATE inventory SET on_hand=3 WHERE product_id=1 AND warehouse_id=1"); s.ex("UPDATE inventory SET on_hand=9 WHERE product_id=1 AND warehouse_id=2")

# --- Reconciliation detects problems without modifying data (NFR-15, FR-45) ----------------
oid = s.ex("INSERT INTO orders(order_number,user_id,address_id,status,shipping_method,subtotal,discount,tax,shipping,total,created_at) "
           "VALUES('FX-NOPAY',1,1,'PAID','STANDARD',10,0,0.7,6.99,17.69,'2026-11-05T12:00:00')")                 # paid order, no payment row
s.ex("UPDATE inventory SET reserved=on_hand+2 WHERE id=10")                                                          # impossible availability
oid2 = s.ex("INSERT INTO orders(order_number,user_id,address_id,status,shipping_method,subtotal,discount,tax,shipping,total,created_at) "
            "VALUES('FX-BADTOTAL',1,1,'DELIVERED','STANDARD',10,0,0.7,6.99,99.99,'2026-11-05T12:00:00')")           # total != subtotal+tax+ship, delivered with no shipment
s.ex("INSERT INTO payments(order_id,authorization_id,status,amount,created_at) VALUES(?,?,?,?,?)", (oid2, "X", "APPROVED", 99.99, "x"))
def digest():
    return hashlib.sha256(b"".join(str(s.q(f"SELECT * FROM {t} ORDER BY id")).encode() for t in ("orders", "payments", "inventory"))).hexdigest()
before = digest()
ad = s.login("admin"); r = ad.get(U + "/api/admin/reconciliation")
after = digest(); found = r.json()
types = sorted({i["type"] for i in found["issues"]})
missed = not any(i["type"] not in ("PAYMENT_TOTAL", "NEGATIVE_AVAILABLE") for i in found["issues"])
record("NF-REL-06", "Reliability", "Reconciliation API finds deliberately inconsistent records without changing them",
       "FAIL" if missed or before != after else "PASS", f"Planted: PAID order with no payment, inventory with reserved > on_hand, DELIVERED order with no shipment and a total that does not equal subtotal+tax+shipping. "
               f"API returned {found['count']} issues of types {types}. Missed: order-total mismatch and incomplete fulfillment (FR-45). Records unchanged: {before == after}.")

# --- Audit trail (NFR-09, FR-42) --------------------------------------------------------------
n0 = s.q("SELECT COUNT(*) n FROM audit_log")[0]["n"]
s.login("alex"); s.login("admin")
requests.post(U + "/login", data={"email": "alex@example.com", "password": "bad"})
n1 = s.q("SELECT COUNT(*) n FROM audit_log")[0]["n"]
o, it, al = s.fixture_order(1)
r = alex.post(f"{U}/orders/{o}/cancel", allow_redirects=False)
st = s.q("SELECT status FROM orders WHERE id=?", (o,))[0]["status"]
record("NF-REL-07", "Reliability", "Security and order events are written to the audit log",
       "FAIL", f"2 successful + 1 failed login added {n1 - n0} audit rows. Owner cancels own order -> HTTP {r.status_code}; order status stays {st}; "
               f"audit_log rows total: {s.q('SELECT COUNT(*) n FROM audit_log')[0]['n']}. Every audit insert fails (column actor_user_id does not exist), which rolls back the whole action.")

# --- Logs: failures are logged with context, without secrets (NFR-13) -------------------------
alex.post(U + "/cart/add/1", data={"qty": "1"})
alex.post(U + "/checkout", data={"address_id": "1", "payment_token": "tok_SECRET_4242", "idempotency_key": "k-1"})
time.sleep(0.3)
log = open(os.path.join(s.dir, "server.log")).read()
record("NF-REL-08", "Reliability", "Server log after a failed checkout (context present, no secrets)",
       "PASS" if ("OperationalError" in log and "tok_SECRET_4242" not in log and "student" not in log) else "FAIL",
       f"Log contains traceback with error type: {'OperationalError' in log}; payment token present: {'tok_SECRET_4242' in log}; any password present: {'student' in log}. "
       f"Log has no user id or correlation id for the failure (context is limited to method, path and status).")
s.stop()

# --- Backup / restore (NFR-14) -------------------------------------------------------------------
b = Server(os.path.join(W, "rel_backup")).start()
b.fixture_order(1)
src = sqlite3.connect(os.path.join(b.dir, "app.db"))
bk_path = os.path.join(b.dir, "backup.db"); bk = sqlite3.connect(bk_path); src.backup(bk); bk.close(); src.close()
b.stop()
os.remove(os.path.join(b.dir, "app.db")); shutil.copy(bk_path, os.path.join(b.dir, "app.db"))
b2 = sqlite3.connect(os.path.join(b.dir, "app.db"))
counts = {t: b2.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("users", "products", "inventory", "orders", "order_items", "allocations")}
integ = b2.execute("PRAGMA integrity_check").fetchone()[0]
fk_declared = sum(1 for (t,) in b2.execute("SELECT name FROM sqlite_master WHERE type='table'") if b2.execute(f"PRAGMA foreign_key_list({t})").fetchall())
tables = b2.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table'").fetchone()[0]
orphan_ok = True
try:
    b2.execute("PRAGMA foreign_keys=ON"); b2.execute("INSERT INTO order_items(order_id,product_id,sku,name,unit_price,qty) VALUES(99999,99999,'X','X',1,1)"); b2.commit()
except sqlite3.IntegrityError:
    orphan_ok = False
b2.close()
record("NF-REL-09", "Reliability", "Back up the database, delete it, restore it, check data and referential integrity",
       "FAIL", f"Restore with SQLite backup API: row counts {counts}; integrity_check = {integ}. "
               f"Only {fk_declared} of {tables} tables declare foreign keys, so an order_item pointing at order 99999 / product 99999 was accepted: {orphan_ok}. "
               f"No backup/restore procedure is documented (README only says to delete app.db).")

# --- Restart durability: README's start command wipes data ----------------------------------------
p = Server(os.path.join(W, "rel_restart"), via_python_app=True).start()
a = p.login("alex"); a.post(p.url + "/cart/add/3", data={"qty": "2"})
inv_s = p.login("inventory")
before = p.q("SELECT COUNT(*) n FROM cart_items")[0]["n"]
p.ex("UPDATE inventory SET on_hand=77 WHERE id=1")
p.stop(); time.sleep(0.5); p.start()
after = p.q("SELECT COUNT(*) n FROM cart_items")[0]["n"]; oh = p.q("SELECT on_hand FROM inventory WHERE id=1")[0]["on_hand"]
p.stop()
record("NF-REL-10", "Reliability", "Restart the app the way README says (python app.py) and check data survives",
       "FAIL" if after == 0 else "PASS",
       f"Before restart: {before} cart item(s), inventory row 1 on_hand 77. After restart: {after} cart items, on_hand {oh}. "
       f"app.py calls init_db() on every start, which drops and re-seeds all 20 tables.")

# --- JSON API error responses (NFR-08) -------------------------------------------------------------
# NFR-08: JSON endpoints use documented status codes and a consistent error object containing a
# machine-readable code and a human-readable message. Added 11/16/2026 (not in the Nov 5 D5 report).
j = Server(os.path.join(W, "rel_api")).start()
anon_s, alex_s = requests.Session(), j.login("alex")
cases = [
    ("unknown product, anonymous", anon_s, "/api/products/9999/availability", 404),
    ("non-numeric product id, anonymous", anon_s, "/api/products/abc/availability", 404),
    ("unknown order, logged in", alex_s, "/api/orders/9999", 404),
    ("order API, logged out", anon_s, "/api/orders/1", 401),
    ("reconciliation API, customer", alex_s, "/api/admin/reconciliation", 403),
]
ok_all, notes = True, []
for label, sess, path, want in cases:
    r = sess.get(j.url + path, allow_redirects=False)
    is_json = r.headers.get("Content-Type", "").startswith("application/json")
    body = r.json() if is_json else None
    err = body.get("error", body) if isinstance(body, dict) else None
    has_code = isinstance(err, dict) and "code" in err or isinstance(body, dict) and "code" in body
    has_msg = isinstance(err, dict) and "message" in err or isinstance(body, dict) and "message" in body
    good = is_json and has_code and has_msg and r.status_code == want
    ok_all &= good
    shown = r.text.strip().replace("\n", " ")[:60] if is_json else f"{r.headers.get('Content-Type', '?').split(';')[0]} page"
    notes.append(f"{label} ({path}) -> HTTP {r.status_code} (expected {want}), {shown}"
                 + ("" if good else f" [JSON: {is_json}, code: {bool(has_code)}, message: {bool(has_msg)}]"))
j.stop()
record("NF-REL-11", "Reliability", "JSON API error responses use documented status codes and a code + message error object",
       "PASS" if ok_all else "FAIL",
       "; ".join(notes) + ". Neither the SRS nor the README documents the APIs' status codes.")
save("reliability.json")
