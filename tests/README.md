# Automated Tests

pytest, each test tagged with the SRS requirement it checks. A failed test is a defect.

| Folder | Covers | Tests | Pass | Fail |
|---|---|---|---|---|
| `deliverable_4_tests/` | Functional (FR, BR) | 167 | 88 | 79 |
| `deliverable_5_tests/` | Nonfunctional (NFR) | 46 | 15 | 31 |
| **Total** | 70/70 requirements | **213** | **103** | **110** |

- **D4:** calls the app directly, fresh temporary database per test.
- **D5:** `nf_*.py` run a private copy of the app over HTTP and in Chromium. `nf_pytest_suite.py` lists them in VS Code.
- **`conftest.py`:** end-of-run summary: results by area, failures by defect, requirements traceability.
- **`save_evidence.py`:** saves results files (Run Task > Save D4 / D5 test evidence).
