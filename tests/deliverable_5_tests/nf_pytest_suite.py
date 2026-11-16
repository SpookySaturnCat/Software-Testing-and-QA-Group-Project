"""Runs the Deliverable 5 nonfunctional tests under pytest, so they appear in VS Code's
Testing panel next to the Deliverable 4 tests.

Each group script (nf_*.py) is run once, exactly as run_all.py runs it, and every NF test ID
it records becomes one pytest test. A recorded FAIL is a failed test (a defect), the same way
a failed Deliverable 4 test is a defect. The observed result is shown as the failure message.

The list of test IDs is read from the result files in evidence/. Running these tests
overwrites those files, the same as run_all.py does.

Not run here (they record no pass/fail results; run them with run_all.py):
  nf_race_cart.py    NF-REL-04 repeated 10 times, prints counts only
  nf_shot_forged.py  screenshot for Figure 1

This file is named nf_* so Deliverable 4 runs (python -m pytest tests, and the
"Save D4 test evidence" task) do not pick it up. VS Code runs it because .vscode/settings.json
adds this file name to pytest's python_files setting.
"""
import os, sys, json, subprocess
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
EVIDENCE = os.path.join(HERE, "evidence")

_runs = {}


def _ids(results_file):
    try:
        with open(os.path.join(EVIDENCE, results_file)) as f:
            return [r["id"] for r in json.load(f)]
    except (OSError, ValueError):
        return []


def _results(script, results_file):
    """Runs one group script once per pytest session and returns {test ID: recorded result}."""
    if script not in _runs:
        path = os.path.join(EVIDENCE, results_file)
        before = os.path.getmtime(path) if os.path.exists(path) else None
        proc = subprocess.run([sys.executable, script], cwd=HERE, capture_output=True, text=True)
        after = os.path.getmtime(path) if os.path.exists(path) else None
        if proc.returncode != 0 or after is None or after == before:
            _runs[script] = f"{script} did not finish (exit code {proc.returncode}):\n{(proc.stdout + proc.stderr)[-3000:]}"
        else:
            with open(path) as f:
                _runs[script] = {r["id"]: r for r in json.load(f)}
    return _runs[script]


def _check(script, results_file, test_id, record_property):
    results = _results(script, results_file)
    if isinstance(results, str):
        pytest.fail(results, pytrace=False)
    r = results.get(test_id)
    if r is None:
        pytest.fail(f"{test_id} was not recorded by {script}", pytrace=False)
    record_property("nf", r)  # used by tests/conftest.py for the report-style summary
    if r["result"] != "PASS":
        pytest.fail(f"{r['result']}: {r['title']}\n{r['observed']}", pytrace=False)


@pytest.mark.parametrize("test_id", _ids("security.json"))
def test_security(test_id, record_property):
    _check("nf_security.py", "security.json", test_id, record_property)


@pytest.mark.parametrize("test_id", _ids("reliability.json"))
def test_reliability(test_id, record_property):
    _check("nf_reliability.py", "reliability.json", test_id, record_property)


@pytest.mark.parametrize("test_id", _ids("performance.json"))
def test_performance(test_id, record_property):
    _check("nf_performance.py", "performance.json", test_id, record_property)


@pytest.mark.parametrize("test_id", _ids("a11y_usability_compat.json"))
def test_accessibility_usability_compatibility(test_id, record_property):
    _check("nf_accessibility_usability.py", "a11y_usability_compat.json", test_id, record_property)
