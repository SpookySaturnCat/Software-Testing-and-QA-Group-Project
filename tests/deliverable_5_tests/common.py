"""Shared helpers for the Deliverable 5 nonfunctional tests.

Each test group starts the unmodified ShopRight app as a real HTTP server on
localhost, using a fresh copy of the seed database, and talks to it over HTTP.
"""
import os, sys, time, shutil, signal, sqlite3, subprocess, socket, json, tempfile
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
APP_SRC = os.environ.get("SHOPRIGHT_APP", os.path.join(HERE, "..", ".."))
RESULTS = []
RUN_DIR = os.path.join(tempfile.gettempdir(), "shopright_d5_run")  # temporary app copies, outside the project

ACCOUNTS = {
    "alex": ("alex@example.com", "student"),
    "jamie": ("jamie@example.com", "student"),
    "fulfill": ("fulfill@example.com", "staff"),
    "inventory": ("inventory@example.com", "inventory"),
    "support": ("support@example.com", "support"),
    "admin": ("admin@example.com", "admin"),
}


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


class Server:
    """Runs a private copy of the app so tests never touch the team's app.db."""

    def __init__(self, workdir, debug=False, via_python_app=False):
        self.dir = workdir
        if os.path.exists(workdir):
            shutil.rmtree(workdir)
        shutil.copytree(APP_SRC, workdir, ignore=shutil.ignore_patterns("app.db", "__pycache__", "deliverable_5_tests", "deliverable_4_tests", ".venv", ".coverage", ".pytest_cache"))
        self.port = free_port()
        self.debug = debug
        self.via_python_app = via_python_app
        self.log = open(os.path.join(workdir, "server.log"), "w")
        self.proc = None

    @property
    def url(self):
        return f"http://127.0.0.1:{self.port}"

    def start(self):
        if self.via_python_app:
            # Runs app.py's own start code (init_db() + app.run(debug=True)) exactly as "python app.py" does.
            # Only the port changes: app.py hard-codes 5000, which macOS AirPlay Receiver also uses.
            with open(os.path.join(self.dir, "_launch_app.py"), "w") as f:
                f.write("import os, runpy, flask\n"
                        "_run = flask.Flask.run\n"
                        "flask.Flask.run = lambda self, *a, **k: _run(self, *a, **{**k, 'port': int(os.environ['SHOPRIGHT_PORT'])})\n"
                        "runpy.run_path('app.py', run_name='__main__')\n")
            os.environ["SHOPRIGHT_PORT"] = str(self.port)
            cmd = [sys.executable, "_launch_app.py"]
        else:
            cmd = [sys.executable, "-m", "flask", "--app", "app", "run", "--port", str(self.port)]
            if self.debug:
                cmd.append("--debug")
        self.proc = subprocess.Popen(cmd, cwd=self.dir, stdout=self.log, stderr=subprocess.STDOUT,
                                     start_new_session=True)
        for _ in range(100):
            try:
                requests.get(self.url + "/login", timeout=10); return self
            except requests.ConnectionError:
                time.sleep(0.1)
        raise RuntimeError("server did not start")

    def stop(self):
        if self.proc:
            os.killpg(self.proc.pid, signal.SIGTERM); self.proc.wait(5); self.proc = None

    def db(self):
        c = sqlite3.connect(os.path.join(self.dir, "app.db")); c.row_factory = sqlite3.Row; return c

    def q(self, sql, args=()):
        c = self.db(); r = [dict(x) for x in c.execute(sql, args).fetchall()]; c.close(); return r

    def ex(self, sql, args=()):
        c = self.db(); cur = c.execute(sql, args); c.commit(); rid = cur.lastrowid; c.close(); return rid

    def login(self, who):
        s = requests.Session(); email, pw = ACCOUNTS[who]
        r = s.post(self.url + "/login", data={"email": email, "password": pw}, allow_redirects=False)
        assert r.status_code == 302, f"login failed for {who}"
        return s

    _n = 0

    def fixture_order(self, user_id=1, status="PAID", alloc_status="RESERVED", created="2026-11-05T12:00:00"):
        """Checkout crashes (D-1), so orders are inserted directly using the real schema."""
        Server._n += 1
        oid = self.ex("INSERT INTO orders(order_number,user_id,address_id,status,shipping_method,subtotal,discount,tax,"
                      "shipping,total,created_at,version) VALUES(?,?,?,?, 'STANDARD',49.99,0,3.50,6.99,60.48,?,1)",
                      (f"FX-{Server._n:03d}", user_id, 1 if user_id == 1 else 2, status, created))
        item = self.ex("INSERT INTO order_items(order_id,product_id,sku,name,unit_price,qty) "
                       "VALUES(?,1,'EL-100','Wireless Keyboard',49.99,1)", (oid,))
        alloc = self.ex("INSERT INTO allocations(order_item_id,warehouse_id,qty,status,created_at) VALUES(?,1,1,?,?)",
                        (item, alloc_status, created))
        return oid, item, alloc


def record(test_id, area, title, result, observed, **extra):
    RESULTS.append(dict(id=test_id, area=area, title=title, result=result, observed=observed, **extra))
    print(f"[{result:7s}] {test_id:12s} {title}\n           {observed}")


def save(name):
    out = os.path.join(HERE, "evidence", name)
    with open(out, "w") as f:
        json.dump(RESULTS, f, indent=2)
    print("saved", out)
