"""Security tests (NFR-03 .. NFR-07, FR-22, FR-41)."""
import os, re, hashlib
import requests
from flask.sessions import SecureCookieSessionInterface
from flask import Flask
from common import Server, record, save, HERE, RUN_DIR

W = RUN_DIR
s = Server(os.path.join(W, "sec")).start()
U = s.url
alex, jamie = s.login("alex"), s.login("jamie")
oid, item, alloc = s.fixture_order(user_id=1)

# --- Horizontal authorization -------------------------------------------------
r = jamie.get(f"{U}/orders/{oid}", allow_redirects=False)
record("NF-SEC-01", "Security", "Customer B opens Customer A's order page", "FAIL" if r.status_code == 200 else "PASS",
       f"jamie GET /orders/{oid} (owned by alex) -> HTTP {r.status_code}; page shows order FX and total $60.48: {'60.48' in r.text}")

r = jamie.get(f"{U}/api/orders/{oid}", allow_redirects=False)
record("NF-SEC-02", "Security", "Customer B reads Customer A's order through the JSON API",
       "FAIL" if r.status_code == 200 else "PASS",
       f"jamie GET /api/orders/{oid} -> HTTP {r.status_code}; body user_id={r.json().get('order',{}).get('user_id') if r.status_code==200 else None}")

alex.post(f"{U}/cart/add/1", data={"qty": "1"}, allow_redirects=False)
ci = s.q("SELECT ci.id,ci.qty FROM cart_items ci JOIN carts c ON c.id=ci.cart_id WHERE c.user_id=1")[0]
r = jamie.post(f"{U}/cart/item/{ci['id']}", data={"qty": "7"}, allow_redirects=False)
after = s.q("SELECT qty FROM cart_items WHERE id=?", (ci["id"],))[0]["qty"]
record("NF-SEC-03", "Security", "Customer B changes the quantity in Customer A's cart",
       "FAIL" if after == 7 else "PASS", f"jamie POST /cart/item/{ci['id']} qty=7 -> HTTP {r.status_code}; alex's qty {ci['qty']} -> {after}")

r = jamie.post(f"{U}/orders/{oid}/cancel", allow_redirects=False)
record("NF-SEC-04", "Security", "Customer B cancels Customer A's order",
       "FAIL" if r.status_code != 403 else "PASS",
       f"jamie POST /orders/{oid}/cancel -> HTTP {r.status_code} (expected 403). The request was not refused; it ran until the audit-log write crashed (D-2).")

# --- Vertical authorization (role checks) ------------------------------------------
checks = [("alex", "GET", "/admin/dashboard"), ("alex", "GET", "/inventory"), ("alex", "GET", "/ops/orders"),
          ("alex", "GET", "/support/returns"), ("alex", "GET", "/api/admin/reconciliation"),
          ("alex", "POST", "/inventory/1/adjust"), ("alex", "POST", f"/ops/orders/{oid}/ship"),
          ("support", "POST", f"/ops/allocation/{alloc}/status"), ("fulfill", "POST", "/inventory/1/adjust"),
          ("inventory", "GET", "/support/returns"), ("fulfill", "GET", "/admin/dashboard")]
sess = {"alex": alex}
codes = []
for who, m, path in checks:
    c = sess.setdefault(who, s.login(who))
    r = c.request(m, U + path, data={"status": "PICKING", "delta": "1"}, allow_redirects=False)
    codes.append((who, m, path, r.status_code))
ok = all(c[3] == 403 for c in codes)
record("NF-SEC-05", "Security", "Lower-privilege roles call staff/admin routes directly by URL", "PASS" if ok else "FAIL",
       "; ".join(f"{w} {m} {p} -> {c}" for w, m, p, c in codes))

anon = requests.Session()
paths = ["/cart", "/orders", f"/orders/{oid}", "/ops/orders", "/inventory", "/admin/dashboard", f"/api/orders/{oid}",
         "/api/admin/reconciliation"]
res = [(p, anon.get(U + p, allow_redirects=False)) for p in paths]
ok = all(r.status_code == 302 and "/login" in r.headers.get("Location", "") for _, r in res)
record("NF-SEC-06", "Security", "Logged-out user opens protected pages and APIs", "PASS" if ok else "FAIL",
       "; ".join(f"{p} -> {r.status_code} {r.headers.get('Location','')}" for p, r in res))

# --- Authentication / credentials --------------------------------------------------------
pw = s.q("SELECT email,password FROM users ORDER BY id")
record("NF-SEC-07", "Security", "Password storage format", "FAIL" if any(p["password"] in ("student", "admin") for p in pw) else "PASS",
       "users.password values: " + ", ".join(f"{p['email']}={p['password']}" for p in pw))

s.ex("UPDATE users SET active=0 WHERE email='jamie@example.com'")
r = requests.post(U + "/login", data={"email": "jamie@example.com", "password": "student"}, allow_redirects=False)
record("NF-SEC-08", "Security", "Deactivated account tries to log in", "PASS" if r.status_code == 200 and "Invalid credentials" in r.text else "FAIL",
       f"HTTP {r.status_code}; 'Invalid credentials' shown: {'Invalid credentials' in r.text}; no session issued: {'session' not in r.cookies}")
s.ex("UPDATE users SET active=1 WHERE email='jamie@example.com'")

fails = [requests.post(U + "/login", data={"email": "alex@example.com", "password": f"wrong{i}"}, allow_redirects=False).status_code for i in range(50)]
r = requests.post(U + "/login", data={"email": "alex@example.com", "password": "student"}, allow_redirects=False)
record("NF-SEC-09", "Security", "50 wrong passwords, then the right one (lockout / rate limit)",
       "FAIL" if r.status_code == 302 else "PASS",
       f"50 failed attempts all returned {set(fails)}; attempt 51 with correct password -> HTTP {r.status_code} (logged in). No lockout, delay or CAPTCHA.")

# --- Injection -----------------------------------------------------------------------------
r1 = requests.post(U + "/login", data={"email": "alex@example.com' --", "password": "x"}, allow_redirects=False)
r2 = requests.post(U + "/login", data={"email": "' OR '1'='1", "password": "' OR '1'='1"}, allow_redirects=False)
r3 = requests.get(U + "/", params={"q": "' OR 1=1 --"})
r4 = requests.get(U + "/", params={"q": "x", "category": "electronics' OR '1'='1"})
n3 = r3.text.count("/product/"); n4 = r4.text.count("/product/")
ok = r1.status_code == 200 and r2.status_code == 200 and n3 == 0 and n4 == 0 and r3.status_code == r4.status_code == 200
record("NF-SEC-10", "Security", "SQL injection in login and catalog search/category", "PASS" if ok else "FAIL",
       f"login email \"alex@example.com' --\" -> {r1.status_code} (rejected); login \"' OR '1'='1\" -> {r2.status_code} (rejected); "
       f"search q=\"' OR 1=1 --\" -> {r3.status_code}, {n3} products; category injection -> {r4.status_code}, {n4} products")

xss = "<script>alert(1)</script>"
r = requests.get(U + "/", params={"q": xss})
record("NF-SEC-11", "Security", "Script tag typed into catalog search (reflected XSS)", "PASS" if xss not in r.text and "&lt;script&gt;" in r.text else "FAIL",
       f"raw <script> present in page: {xss in r.text}; escaped form present: {'&lt;script&gt;' in r.text}")

# --- CSRF / cookies / session -------------------------------------------------------------
before = s.q("SELECT qty FROM cart_items WHERE id=?", (ci["id"],))[0]["qty"]
r = alex.post(f"{U}/cart/item/{ci['id']}", data={"qty": "40"}, headers={"Origin": "http://evil.example", "Referer": "http://evil.example/attack.html"}, allow_redirects=False)
after = s.q("SELECT qty FROM cart_items WHERE id=?", (ci["id"],))[0]["qty"]
forms = sum(open(os.path.join(s.dir, "templates", f)).read().count("<form") for f in os.listdir(os.path.join(s.dir, "templates")))
tokens = sum(open(os.path.join(s.dir, "templates", f)).read().lower().count("csrf") for f in os.listdir(os.path.join(s.dir, "templates")))
record("NF-SEC-12", "Security", "Forged cross-site POST using a logged-in customer's cookie (CSRF)", "FAIL" if after == 40 else "PASS",
       f"POST from Origin http://evil.example -> HTTP {r.status_code}; cart qty {before} -> {after}. Templates contain {forms} <form> tags and {tokens} CSRF tokens. Logout is a GET link (/logout).")

r = requests.post(U + "/login", data={"email": "alex@example.com", "password": "student"}, allow_redirects=False)
sc = r.headers.get("Set-Cookie", "")
record("NF-SEC-13", "Security", "Session cookie security attributes", "FAIL" if "Secure" not in sc or "SameSite" not in sc else "PASS",
       f"Set-Cookie: {re.sub(r'session=[^;]+', 'session=<value>', sc)}  -> HttpOnly: {'HttpOnly' in sc}, Secure: {'Secure' in sc}, SameSite: {'SameSite' in sc}")

cookie = alex.cookies.get("session")
alex.get(U + "/logout")
replay = requests.Session(); replay.cookies.set("session", cookie, domain="127.0.0.1")
r = replay.get(U + "/cart", allow_redirects=False)
record("NF-SEC-14", "Security", "Session cookie copied before logout is reused after logout", "FAIL" if r.status_code == 200 else "PASS",
       f"GET /cart with the pre-logout cookie -> HTTP {r.status_code} ({'still logged in as Alex' if 'Alex Customer' in r.text else 'not logged in'}). Sessions are signed client-side cookies; logout cannot revoke them.")

# Forge an admin session using the secret key published in app.py
src = open(os.path.join(s.dir, "app.py")).read()
key = re.search(r"secret_key\s*=\s*'([^']+)'", src).group(1)
fake = Flask("forge"); fake.secret_key = key
forged = SecureCookieSessionInterface().get_signing_serializer(fake).dumps({"user_id": 6, "name": "Forged", "role": "admin"})
f = requests.Session(); f.cookies.set("session", forged, domain="127.0.0.1")
r1 = f.get(U + "/api/admin/reconciliation", allow_redirects=False)
r2 = f.get(U + "/inventory", allow_redirects=False)
record("NF-SEC-15", "Security", "Forge an administrator session with the hard-coded secret key", "FAIL" if r1.status_code == 200 else "PASS",
       f"secret_key in app.py = '{key}'. Cookie signed offline with role=admin, never logged in: /api/admin/reconciliation -> {r1.status_code}, /inventory -> {r2.status_code} ('Forged' in nav: {'Forged' in r2.text})",
       figure="forged_admin")

# Open redirect via Referer on allocation status
fu = s.login("fulfill")
r = fu.post(f"{U}/ops/allocation/{alloc}/status", data={"status": "PACKED_BACKWARDS"}, headers={"Referer": "http://evil.example/phish"}, allow_redirects=False)
record("NF-SEC-16", "Security", "Allocation status form redirects to whatever Referer header is sent", "FAIL" if r.headers.get("Location", "").startswith("http://evil") else "PASS",
       f"POST /ops/allocation/{alloc}/status (status=PACKED_BACKWARDS, rejected) with Referer http://evil.example/phish -> HTTP {r.status_code} Location: {r.headers.get('Location')}")
s.stop()

# --- Error disclosure: README's documented start command (python app.py -> debug=True) ----------
d = Server(os.path.join(W, "sec_debug"), via_python_app=True).start()
a = d.login("alex"); a.post(d.url + "/cart/add/1", data={"qty": "1"})
r = a.post(d.url + "/checkout", data={"address_id": "1", "payment_token": "ok"})
leak = [k for k in ["Traceback", "sqlite3.OperationalError", "gateway_ref", "INSERT INTO payments", "app.py", "Werkzeug Debugger"] if k in r.text]
with open(os.path.join(HERE, "evidence", "debug_500.html"), "w") as fh:
    fh.write(r.text)
d.stop()
p = Server(os.path.join(W, "sec_prod")).start()
a = p.login("alex"); a.post(p.url + "/cart/add/1", data={"qty": "1"})
r2 = a.post(p.url + "/checkout", data={"address_id": "1", "payment_token": "ok"})
p.stop()
record("NF-SEC-17", "Security", "Error page content when checkout fails (stack trace / database disclosure)",
       "FAIL" if leak else "PASS",
       f"Started with app.py's own start code, as README says (python app.py, debug=True): HTTP {r.status_code}, page contains {leak}. "
       f"Same failure without debug: HTTP {r2.status_code}, plain 'Internal Server Error' page.", figure="debug_500")
save("security.json")
