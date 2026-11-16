import os, threading, collections, re
from common import Server, HERE, RUN_DIR
s = Server(os.path.join(RUN_DIR, "race")).start(); U = s.url
trials = []; errs = collections.Counter()
for t in range(10):
    s.ex("DELETE FROM cart_items"); s.ex("DELETE FROM carts")
    sess = s.login("jamie"); b = threading.Barrier(20); codes = []
    def add():
        b.wait(); codes.append(sess.post(U + "/cart/add/3", data={"qty": "1"}, allow_redirects=False).status_code)
    ts = [threading.Thread(target=add) for _ in range(20)]; [x.start() for x in ts]; [x.join() for x in ts]
    q = s.q("SELECT COALESCE(SUM(ci.qty),0) n FROM cart_items ci JOIN carts c ON c.id=ci.cart_id WHERE c.user_id=2")[0]["n"]
    trials.append((codes.count(500), q))
s.stop()
log = open(os.path.join(s.dir, "server.log")).read()
for m in re.findall(r"^(sqlite3\.\w+: .+)$", log, re.M): errs[m] += 1
print("TRIALS (500s, qty stored of 20):", trials)
print("ERRORS:", dict(errs))
