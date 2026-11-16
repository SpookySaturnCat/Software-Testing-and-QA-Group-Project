"""Report-style results summary, printed at the end of every test run.

After pytest's normal output, this prints the results laid out the way the reports present them:
  Deliverable 4  results by area (report section 3), then failures grouped by defect (sections 4-5)
  Deliverable 5  results by area (report section 4), then one table per area (sections 5-10)
Only the deliverables that ran are printed. This file changes no test and no pass/fail result.
"""
import ast, os, re, textwrap, collections
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
WIDTH = 100

# Deliverable 4 report, section 3: (test files, Area, Requirements)
D4_AREAS = [
    (("test_auth.py",), "Login, logout, roles (test_auth)", "D4 TC-04, 05, 10-12, 15, 18, 19; NFR-03"),
    (("test_catalog_cart.py",), "Catalog and cart (test_catalog_cart)", "FR-01 to 07"),
    (("test_pricing.py",), "Pricing and promotions (test_pricing)", "FR-09 to 14, BR-01"),
    (("test_checkout.py",), "Checkout and payment (test_checkout)", "FR-08, 15 to 21, BR-05, BR-09"),
    (("test_allocation.py",), "Allocation and states (test_allocation)", "FR-19, 20, 25 to 27, BR-04, BR-08"),
    (("test_orders_fulfillment.py",), "Orders, cancel, shipping (test_orders_fulfillment)", "FR-22 to 29, FR-41, BR-02, BR-06"),
    (("test_returns.py",), "Returns and refunds (test_returns)", "FR-30 to 34, BR-03, BR-07"),
    (("test_inventory_admin.py",), "Inventory, admin, APIs (test_inventory_admin)", "FR-35 to 45, BR-10"),
    (("test_domain.py", "test_smoke.py"), "Starter tests (test_domain, test_smoke)", "-"),
]

# Defect names as in the Deliverable 4 report (sections 4 and 5) and Deliverable 5 report (section 11)
DEFECTS = {
    "D-1": "Checkout crashes", "D-2": "Admin dashboard crashes", "D-3": "Inventory adjustment crashes",
    "D-4": "No address, raw error", "D-5": "No ownership checks", "D-6": "Admin session can be forged",
    "D-7": "No CSRF protection", "D-8": "Plain-text passwords", "D-9": "No login attempt limit",
    "D-10": "Session survives logout", "D-11": "Open redirect", "D-12": "Debug error pages",
    "D-13": "Unhandled bad input", "D-14": "Payment timeout approved", "D-15": "Concurrent add-to-cart crashes",
    "D-16": "Audit write crashes", "D-17": "Reconciliation incomplete", "D-18": "Data wiped on restart, no backup",
    "D-19": "Missing labels and page language", "D-20": "No reflow on small screens", "D-21": "Errors give no guidance",
    "D-22": "Cart quantity not validated", "D-23": "No catalog pagination", "D-24": "No way to add an address",
    "D-25": "Promotion rules not enforced", "D-26": "Illegal allocation transitions allowed",
    "D-27": "Allocation update crashes", "D-28": "Warehouse preference ignored", "D-29": "Reserved quantity unused",
    "D-30": "Shipping crashes", "D-31": "Order delivered too early", "D-32": "Return decisions unchecked",
    "D-33": "Refunds crash", "D-34": "No order search", "D-35": "API shows inactive products",
    "D-36": "Promotions cannot be disabled", "D-37": "Promotion use not recorded", "D-38": "Payment reference lost",
    "D-39": "JSON API errors inconsistent (new 11/16, not yet in BUGS.txt or a report)",
}

# Deliverable 5 report, section 11 (Defect ID (tests)); NF-USE-03 is D4's D-22 (report section 4)
D5_DEFECT_OF = {
    **{f"NF-SEC-0{i}": "D-5" for i in (1, 2, 3)}, "NF-SEC-04": "D-5, D-16", "NF-SEC-15": "D-6",
    "NF-SEC-12": "D-7", "NF-SEC-13": "D-7", "NF-SEC-07": "D-8", "NF-SEC-09": "D-9", "NF-SEC-14": "D-10",
    "NF-SEC-16": "D-11", "NF-SEC-17": "D-12", "NF-REL-01": "D-13", "NF-USE-06": "D-13", "NF-REL-02": "D-14",
    "NF-REL-04": "D-15", "NF-REL-07": "D-16", "NF-REL-06": "D-17", "NF-REL-09": "D-18", "NF-REL-10": "D-18",
    "NF-ACC-01": "D-19", "NF-ACC-02": "D-19", "NF-ACC-04": "D-19", "NF-ACC-05": "D-20", "NF-COMP-02": "D-20",
    "NF-USE-01": "D-21", "NF-USE-02": "D-21", "NF-USE-04": "D-21", "NF-USE-05": "D-21", "NF-USE-03": "D-22",
    "NF-REL-11": "D-39",
}
D5_AREAS = [("SEC", "Security", 5), ("REL", "Reliability", 6), ("PERF", "Performance", 7),
            ("ACC", "Accessibility", 8), ("USE", "Usability", 9), ("COMP", "Compatibility", 10)]

# Deliverable 5 report, sections 5-10, "SRS / Severity" column: the requirements each NF test verifies.
_T = lambda *ids: ("D5 report", list(ids))
D5_TRACE = {
    "NF-SEC-01": _T("FR-22", "NFR-03"), "NF-SEC-02": _T("FR-41", "NFR-03"), "NF-SEC-03": _T("FR-04", "NFR-03"),
    "NF-SEC-04": _T("FR-22", "FR-23"), "NF-SEC-05": _T("NFR-03"), "NF-SEC-06": _T("NFR-03"),
    "NF-SEC-07": _T("NFR-04"), "NF-SEC-08": _T("NFR-04"), "NF-SEC-09": _T("NFR-04"),
    "NF-SEC-10": _T("NFR-05"), "NF-SEC-11": _T("NFR-05"), "NF-SEC-12": _T("NFR-07"),
    "NF-SEC-13": _T("NFR-07"), "NF-SEC-14": _T("NFR-07"), "NF-SEC-15": _T("NFR-03", "NFR-07"),
    "NF-SEC-16": _T("NFR-05"), "NF-SEC-17": _T("NFR-06"),
    "NF-REL-01": _T("NFR-06"), "NF-REL-02": _T("FR-16", "NFR-12"), "NF-REL-03": _T("FR-16"),
    "NF-REL-04": _T("NFR-02"), "NF-REL-05": _T("NFR-02", "FR-19"), "NF-REL-06": _T("FR-45", "NFR-15"),
    "NF-REL-07": _T("FR-42", "NFR-09"), "NF-REL-08": _T("NFR-13"), "NF-REL-09": _T("NFR-14"),
    "NF-REL-10": _T("NFR-14"),
    "NF-PERF-01": _T("NFR-01"), "NF-PERF-02": _T("NFR-01"), "NF-PERF-03": _T("NFR-01"),
    "NF-PERF-04": _T("NFR-01", "FR-02"), "NF-PERF-05": _T("NFR-01"),
    **{f"NF-ACC-0{i}": _T("NFR-11") for i in range(1, 6)},
    "NF-USE-01": _T("NFR-10"), "NF-USE-02": _T("NFR-10"), "NF-USE-03": _T("FR-05", "NFR-10"),
    "NF-USE-04": _T("FR-26", "NFR-10"), "NF-USE-05": _T("NFR-10", "FR-07"), "NF-USE-06": _T("NFR-06", "NFR-10"),
    "NF-COMP-01": _T("README (Python 3.11+)"), "NF-COMP-02": _T("NFR-11"),
    # Added 11/16/2026, not in the Nov 5 report: the only SRS requirement no test covered.
    "NF-REL-11": ("added 11/16", ["NFR-08"]),
}
REQ_ID = re.compile(r"^(FR|BR|NFR)-\d+$")


def _srs_requirements():
    """Every FR, BR and NFR ID in Project/SRS.md, in document order."""
    try:
        text = open(os.path.join(HERE, "..", "SRS.md"), encoding="utf-8").read()
    except OSError:
        return []
    return list(dict.fromkeys(re.findall(r"^\|\s*((?:FR|BR|NFR)-\d+)\s*\|", text, re.M)))


def _d4_defect_of():
    """Test function name -> defect ID, read from results/defect_map.py (the mapping used for the report)."""
    path = os.path.join(HERE, "deliverable_4_tests", "results", "defect_map.py")
    try:
        for node in ast.parse(open(path).read()).body:
            if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "M":
                return {t: d for d, ts in ast.literal_eval(node.value).items() for t in ts}
    except (OSError, SyntaxError, ValueError):
        pass
    return {}


_d4, _d5 = [], []


def _cause(rep):
    """One line saying why a test failed: the app's own error if it crashed, else the failed check."""
    logs = "\n".join(c for t, c in rep.sections if "log" in t or "stderr" in t)
    errors = re.findall(r"^((?:\w+\.)*\w*(?:Error|Exception)\b.*)$", logs, re.M)
    if errors:
        return errors[-1].strip()
    crash = getattr(rep.longrepr, "reprcrash", None)
    msg = (crash.message if crash else str(rep.longrepr)).strip().splitlines()[0]
    msg = re.sub(r"^(AssertionError|Failed): ", "", msg)
    msg = re.sub(r"'<!doctype html>.*?</html>'", "'<HTML page>'", msg, flags=re.S | re.I)  # whole pages in an assert
    msg = re.sub(r"'<!doctype h\.\.\.body></html>'", "'<HTML page>'", msg, flags=re.I)
    return msg if len(msg) <= 200 else msg[:197] + "..."


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    if not (rep.when == "call" or (rep.when == "setup" and rep.outcome != "passed")):
        return
    path = str(item.fspath)
    if os.sep + "deliverable_4_tests" + os.sep in path:
        doc = (getattr(item.obj, "__doc__", None) or "").strip()
        marker = item.get_closest_marker("req")
        tags = [t for t in (marker.args if marker else ()) if t != "Starter"]
        _d4.append(dict(file=os.path.basename(path), name=item.name, tags=tags,
                        func=getattr(item, "originalname", None) or item.name.split("[")[0],
                        doc=" ".join(doc.split()), outcome=rep.outcome,
                        cause=_cause(rep) if rep.failed else ""))
    elif os.path.basename(path) == "nf_pytest_suite.py":
        info = dict(item.user_properties).get("nf") or {}
        test_id = item.callspec.params.get("test_id", item.name) if hasattr(item, "callspec") else item.name
        _d5.append(dict(id=test_id, outcome=rep.outcome, title=info.get("title", ""),
                        observed=info.get("observed") or (_cause(rep) if rep.failed else "")))


def _line(tr, text=""):
    tr.write_line(text)


def _wrap(tr, text, indent, hang=None):
    """Wrap text to WIDTH; continuation lines are indented by `hang` (default: same as first line)."""
    hang = indent if hang is None else hang
    for ln in textwrap.wrap(text, WIDTH, initial_indent=" " * indent, subsequent_indent=" " * hang) or [""]:
        _line(tr, ln)


def _pf(outcome):
    return {"passed": "P", "failed": "F"}.get(outcome, outcome[:1].upper())


def _d4_summary(tr):
    tr.write_sep("=", "DELIVERABLE 4 RESULTS (as in report section 3)")
    _line(tr, f"{'Area (test file)':<52}{'Requirements':<42}{'Tests':>5}{'Pass':>6}{'Fail':>6}")
    tot = collections.Counter()
    for files, area, reqs in D4_AREAS:
        rows = [r for r in _d4 if r["file"] in files]
        if not rows:
            continue
        c = collections.Counter(r["outcome"] for r in rows)
        tot.update(c); tot["n"] += len(rows)
        _line(tr, f"{area:<52}{reqs:<42}{len(rows):>5}{c['passed']:>6}{c['failed']:>6}")
    other = [r for r in _d4 if not any(r["file"] in f for f, _, _ in D4_AREAS)]
    if other:
        c = collections.Counter(r["outcome"] for r in other); tot.update(c); tot["n"] += len(other)
        _line(tr, f"{'Other':<52}{'':<42}{len(other):>5}{c['passed']:>6}{c['failed']:>6}")
    _line(tr, f"{'Total':<94}{tot['n']:>5}{tot['passed']:>6}{tot['failed']:>6}")

    defect_of = _d4_defect_of()
    fails = [r for r in _d4 if r["outcome"] == "failed"]
    if fails:
        _line(tr)
        tr.write_sep("-", "Failures by defect (as in report sections 4 and 5)")
        groups = collections.defaultdict(list)
        for r in fails:
            groups[defect_of.get(r["func"], "Not mapped to a defect")].append(r)
        order = sorted(groups, key=lambda d: int(d[2:]) if d.startswith("D-") else 10 ** 6)
        for d in order:
            rows = groups[d]
            causes = collections.Counter(r["cause"] for r in rows)
            common, k = causes.most_common(1)[0]
            shared = k > 1 and re.search(r"(Error|Exception)\b", common)
            _line(tr)
            _line(tr, f"{d} {DEFECTS.get(d, '')} - {len(rows)} failing test{'s' if len(rows) != 1 else ''}".replace("  ", " "))
            if shared:
                _wrap(tr, f"App error: {common}", 4)
            for r in rows:
                _wrap(tr, f"F  {r['name']}", 4)
                if r["tags"]:
                    _wrap(tr, f"Traces to: {', '.join(r['tags'])}", 7, 18)
                if r["doc"]:
                    _wrap(tr, f"Expected: {r['doc']}", 7)
                if not (shared and r["cause"] == common):
                    _wrap(tr, f"Actual:   {r['cause']}", 7)
    fixed = sorted({defect_of[r["func"]] for r in _d4 if r["outcome"] == "passed" and r["func"] in defect_of},
                   key=lambda d: int(d[2:]))
    if fixed:
        _line(tr)
        tr.write_sep("-", "Tests linked to a defect that now PASS (retest: defect may be fixed)")
        for r in _d4:
            if r["outcome"] == "passed" and r["func"] in defect_of:
                _line(tr, f"    P  {r['name']}  ({defect_of[r['func']]} {DEFECTS.get(defect_of[r['func']], '')})")


def _d5_summary(tr):
    def area_of(test_id):
        for prefix, name, sec in D5_AREAS:
            if test_id.startswith(f"NF-{prefix}-"):
                return name, sec
        return "Other", None

    tr.write_sep("=", "DELIVERABLE 5 RESULTS (as in report section 4)")
    _line(tr, f"{'Area':<20}{'Tests':>6}{'Passed':>8}{'Failed':>8}")
    tot = collections.Counter()
    for _, name, _ in D5_AREAS + [(None, "Other", None)]:
        rows = [r for r in _d5 if area_of(r["id"])[0] == name]
        if rows:
            c = collections.Counter(r["outcome"] for r in rows); tot.update(c); tot["n"] += len(rows)
            _line(tr, f"{name:<20}{len(rows):>6}{c['passed']:>8}{c['failed']:>8}")
    _line(tr, f"{'Total':<20}{tot['n']:>6}{tot['passed']:>8}{tot['failed']:>8}")
    _line(tr, "P = Passed test, F = Failed test (Actual Outcome column)")

    for _, name, sec in D5_AREAS + [(None, "Other", None)]:
        rows = [r for r in _d5 if area_of(r["id"])[0] == name]
        if not rows:
            continue
        _line(tr)
        tr.write_sep("-", f"{sec}. {name} Tests" if sec else f"{name} Tests")
        for r in rows:
            defect = D5_DEFECT_OF.get(r["id"]) if r["outcome"] == "failed" else None
            _line(tr)
            _wrap(tr, f"{r['id']:<12}{_pf(r['outcome'])}  {r['title']}" + (f"   [{defect}]" if defect else ""), 0, 15)
            if r["id"] in D5_TRACE:
                risk, reqs = D5_TRACE[r["id"]]
                _wrap(tr, f"Traces to: {', '.join(reqs)} ({risk})", 15, 26)
            _wrap(tr, r["observed"], 15)


def _traceability(tr):
    """Requirement -> tests -> result -> defects, for the Status column of the traceability matrix."""
    defect_of = _d4_defect_of()
    per = collections.defaultdict(lambda: dict(n=0, p=0, f=0, src=set(), defects=set()))
    for r in _d4:
        for req in (t for t in r["tags"] if REQ_ID.match(t)):
            e = per[req]; e["n"] += 1; e["src"].add("D4")
            e["p" if r["outcome"] == "passed" else "f"] += 1
            if r["outcome"] == "failed" and r["func"] in defect_of:
                e["defects"].add(defect_of[r["func"]])
    for r in _d5:
        for req in D5_TRACE.get(r["id"], ("", []))[1]:
            if not REQ_ID.match(req):
                continue
            e = per[req]; e["n"] += 1; e["src"].add("D5")
            e["p" if r["outcome"] == "passed" else "f"] += 1
            if r["outcome"] == "failed" and r["id"] in D5_DEFECT_OF:
                e["defects"].update(d.strip() for d in D5_DEFECT_OF[r["id"]].split(","))

    # Scope: D4 covers the functional requirements (FR, BR); D5 covers the nonfunctional ones (NFR).
    # A requirement is listed if it is in scope for a deliverable that ran, or if any test in the run traces to it.
    prefixes = (("FR-", "BR-") if _d4 else ()) + (("NFR-",) if _d5 else ())
    reqs = [q for q in (_srs_requirements() or sorted(per)) if q.startswith(prefixes) or q in per]
    reqs += [q for q in sorted(per) if q not in reqs]
    ran = [s for s, rows in (("D4", _d4), ("D5", _d5)) if rows]
    scope = " and ".join(n for n, on in (("FR/BR (D4)", _d4), ("NFR (D5)", _d5)) if on)
    tr.write_sep("=", "REQUIREMENTS TRACEABILITY (" + " + ".join(ran) + " tests in this run)")
    _line(tr, f"Lists every {scope} requirement in the SRS, plus any other requirement a test in this run traces to.")
    _line(tr, "Status: Pass = every test passed; Fail = at least one test failed; Not tested = no test traces to it")
    if _d5:
        _line(tr, "D5 tests trace to the requirements in the D5 report's SRS column (sections 5-10).")
    _line(tr)
    _line(tr, f"{'Requirement':<13}{'Tests':>5}{'Pass':>6}{'Fail':>6}  {'From':<8}{'Status':<9}Defects")
    status_count = collections.Counter()
    for q in reqs:
        e = per.get(q)
        if not e:
            status = "Not tested"
            _line(tr, f"{q:<13}{0:>5}{0:>6}{0:>6}  {'-':<8}{status}")
        else:
            status = "Fail" if e["f"] else "Pass"
            defects = ", ".join(sorted(e["defects"], key=lambda d: int(d[2:])))
            _line(tr, f"{q:<13}{e['n']:>5}{e['p']:>6}{e['f']:>6}  {', '.join(sorted(e['src'])):<8}{status:<9}{defects}")
        status_count[status] += 1
    _line(tr)
    _line(tr, f"{len(reqs)} requirements: {status_count['Pass'] + status_count['Fail']} tested, "
              f"{status_count['Pass']} pass, {status_count['Fail']} fail, {status_count['Not tested']} not tested")


def pytest_terminal_summary(terminalreporter):
    if _d4:
        _line(terminalreporter)
        _d4_summary(terminalreporter)
        _line(terminalreporter)
        terminalreporter.write_sep("=", "end of deliverable 4 tests")
    if _d5:
        _line(terminalreporter)
        _d5_summary(terminalreporter)
        _line(terminalreporter)
        terminalreporter.write_sep("=", "end of deliverable 5 tests")
    if _d4 or _d5:
        _line(terminalreporter)
        _traceability(terminalreporter)
