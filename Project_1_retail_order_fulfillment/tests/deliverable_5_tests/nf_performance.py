"""Performance tests (NFR-01: 95% of normal interactive requests complete within 2.0 s).

The SRS never defines the "reference workload" (RQ-09), so this file defines one:
read-only pages that work today, measured sequentially and with 10 and 25 concurrent users,
then repeated with a 5,000-product catalog.
"""
import os, time, statistics, threading, random
from concurrent.futures import ThreadPoolExecutor
import requests
from common import Server, record, save, HERE, RUN_DIR

W = RUN_DIR
PAGES = [("Catalog", "/", False), ("Product detail", "/product/1", False), ("Login page", "/login", False),
         ("Availability API", "/api/products/1/availability", False), ("Cart", "/cart", True), ("My Orders", "/orders", True)]


def pct(xs, p):
    xs = sorted(xs); k = max(0, min(len(xs) - 1, int(round(p / 100 * len(xs) + 0.5)) - 1)); return xs[k]


def timed(sess, url):
    t = time.perf_counter(); r = sess.get(url); return (time.perf_counter() - t) * 1000, r.status_code


def summary(ms):
    return dict(n=len(ms), p50=round(pct(ms, 50), 1), p95=round(pct(ms, 95), 1), max=round(max(ms), 1),
                under_2s=round(100 * sum(1 for x in ms if x <= 2000) / len(ms), 2))


s = Server(os.path.join(W, "perf")).start(); U = s.url
alex = s.login("alex")
for _ in range(20):
    for _, p, _ in PAGES: (alex if _ else requests).get(U + p)  # warm-up

# PERF-01 sequential, single user
per_page = {}
for name, path, auth in PAGES:
    sess = alex if auth else requests.Session()
    ms = []; codes = set()
    for _ in range(200):
        t, c = timed(sess, U + path); ms.append(t); codes.add(c)
    per_page[name] = dict(summary(ms), codes=sorted(codes))
worst = max(v["p95"] for v in per_page.values())
record("NF-PERF-01", "Performance", "Single user, 200 sequential requests to each of 6 pages (1,200 total)",
       "PASS" if worst <= 2000 else "FAIL",
       "; ".join(f"{k}: p50 {v['p50']} ms, p95 {v['p95']} ms, max {v['max']} ms" for k, v in per_page.items()),
       data=per_page)


def load(users, total):
    sessions = [s.login("alex") for _ in range(users)]
    ms, codes, lock = [], [], threading.Lock()
    def worker(i):
        name, path, auth = PAGES[i % len(PAGES)]
        sess = sessions[i % users]
        t, c = timed(sess, U + path)
        with lock: ms.append(t); codes.append(c)
    t0 = time.perf_counter()
    with ThreadPoolExecutor(users) as ex: list(ex.map(worker, range(total)))
    dur = time.perf_counter() - t0
    return dict(summary(ms), errors=sum(1 for c in codes if c >= 400), throughput=round(total / dur, 1), seconds=round(dur, 1))


for tid, users, total in (("NF-PERF-02", 10, 1200), ("NF-PERF-03", 25, 2500)):
    r = load(users, total)
    record(tid, "Performance", f"{users} concurrent users, {total} mixed page requests",
           "PASS" if r["p95"] <= 2000 and r["errors"] == 0 else "FAIL",
           f"p50 {r['p50']} ms, p95 {r['p95']} ms, max {r['max']} ms; {r['under_2s']}% under 2.0 s; errors {r['errors']}; throughput {r['throughput']} req/s over {r['seconds']} s",
           data=r)

# PERF-04 large catalog
c = s.db()
c.executemany("INSERT INTO products(sku,name,category,description,price,active) VALUES(?,?,?,?,?,1)",
              [(f"BULK-{i:05d}", f"Bulk Item {i:05d}", random.choice(["electronics", "apparel", "supplies"]), "load test", 9.99) for i in range(5000)])
c.execute("INSERT INTO inventory(warehouse_id,product_id,on_hand,reserved) SELECT 1,id,10,0 FROM products WHERE sku LIKE 'BULK-%'")
c.execute("INSERT INTO inventory(warehouse_id,product_id,on_hand,reserved) SELECT 2,id,10,0 FROM products WHERE sku LIKE 'BULK-%'")
c.commit(); c.close()
res = {}
for name, path in (("Catalog (all)", "/"), ("Search 'Bulk Item 04'", "/?q=Bulk+Item+04"), ("Category filter", "/?category=apparel"),
                   ("Product detail", "/product/4000"), ("Availability API", "/api/products/4000/availability")):
    sess = requests.Session(); ms = [timed(sess, U + path)[0] for _ in range(100)]
    res[name] = summary(ms)
size = len(requests.get(U + "/").content)
shown = requests.get(U + "/").text.count("/product/")
worst = max(v["p95"] for v in res.values())
record("NF-PERF-04", "Performance", "Same pages with a 5,005-product catalog (10,010 inventory rows), 100 requests each",
       "PASS" if worst <= 2000 else "FAIL",
       "; ".join(f"{k}: p95 {v['p95']} ms" for k, v in res.items()) + f". Catalog page lists {shown} of 5,005 products ({size/1024:.0f} KB) with no way to reach the rest (no pagination, FR-02).",
       data=res)

# PERF-05 write path that works today: add to cart
jam = s.login("jamie"); ms = []
for i in range(200):
    t = time.perf_counter(); jam.post(U + "/cart/add/3", data={"qty": "1"}, allow_redirects=False); ms.append((time.perf_counter() - t) * 1000)
r = summary(ms)
record("NF-PERF-05", "Performance", "Write path: 200 sequential 'Add to cart' requests",
       "PASS" if r["p95"] <= 2000 else "FAIL", f"p50 {r['p50']} ms, p95 {r['p95']} ms, max {r['max']} ms", data=r)
s.stop()
save("performance.json")
