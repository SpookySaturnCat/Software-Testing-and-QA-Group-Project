DELIVERABLE 5 TESTS - NONFUNCTIONAL & RISK-BASED TESTING
========================================================

These scripts produced every result in the Deliverable 5 report (run Nov 5, 2026).
Each one starts its own private copy of ShopRight (the Project folder) in the system's
temporary directory with fresh sample data, so they never change Project/app.db.

FILES
  run_all.py                      Runs everything below in order.
  nf_security.py                  NF-SEC-01 to NF-SEC-17
  nf_reliability.py               NF-REL-01 to NF-REL-11 (NF-REL-11 added 11/16/2026: NFR-08)
  nf_race_cart.py                 NF-REL-04 repeated 10 times (concurrent add-to-cart)
  nf_performance.py               NF-PERF-01 to NF-PERF-05
  nf_accessibility_usability.py   NF-ACC-01 to 05, NF-USE-01 to 06, NF-COMP-01 to 02
  nf_shot_forged.py               Screenshot for Figure 1 (forged admin session)
  common.py                       Shared helpers (starts/stops the app, logins, test orders)
  axe.min.js                      axe-core 4.10.2 accessibility engine
  evidence/                       Results of the Nov 5 run: one .json per group + screenshots

The scripts are named nf_*.py (not test_*.py) so pytest does not collect them; they are run
directly with Python.

REQUIREMENTS
  Python 3.11+, the packages in ../requirements.txt, plus:  requests  playwright
  Then install the test browser once:  python -m playwright install chromium

RUN
  In VS Code (Project folder open):
    Testing panel > deliverable_5_tests > play button       pass/fail for each NF test
    Terminal > Run Task... > "Save D5 test evidence ..."   all scripts, results saved in evidence/
  Or from this folder:  python run_all.py
  New results overwrite the files in evidence/.

NOTES
  - Where a test needs the README start command (python app.py), common.py runs app.py's own
    start code unchanged except for the port, so it does not collide with anything on port 5000.
  - Response times depend on the computer.
  - NF-REL-04 is a race condition, so it does not fail on every run (see nf_race_cart.py).
