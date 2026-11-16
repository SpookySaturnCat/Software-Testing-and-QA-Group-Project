DELIVERABLE 4 TESTS - AUTOMATED REGRESSION SUITE
================================================

pytest suite for the functional requirements (FR-01 to FR-45, BR-01 to BR-10) and the
Deliverable 3 / Deliverable 4 test cases.

FILES
  conftest.py                  Shared setup: fresh temporary database per test, logins, test orders
  test_catalog_cart.py         FR-01 to FR-07, D4 TC-01 to TC-03, TC-06, TC-08
  test_pricing.py              FR-09 to FR-14, BR-01, D4 TC-09
  test_checkout.py             FR-08, FR-15 to FR-21, BR-05, BR-09, D4 TC-07, TC-17
  test_allocation.py           FR-19, FR-20, FR-25 to FR-27, BR-04, BR-08
  test_orders_fulfillment.py   FR-22 to FR-24, FR-27 to FR-29, FR-41, BR-02, BR-06
  test_returns.py              FR-30 to FR-34, BR-03, BR-07
  test_inventory_admin.py      FR-35 to FR-45, BR-10, D4 TC-13, TC-14, TC-16
  test_auth.py                 D4 TC-04, TC-05, TC-10/11, TC-12, TC-15, TC-18, TC-19, role checks
  test_domain.py               5 starter tests supplied with the project (3 here, 2 in
  test_smoke.py                test_smoke.py): FR-01, FR-14, FR-25, FR-26; tagged "Starter"
  results/                     Output of the reported run: pytest_output_mac.txt, junit_mac.xml,
                               results_mac.json, mac_environment.txt, defect_map.py

Each test is tagged @pytest.mark.req(...) with the SRS and D3/D4 test IDs it covers.
Tests check what the SRS requires, so a FAILED test = a defect.

RUN (from the Project folder)
  pip install -r requirements.txt pytest-cov
  python -m pytest tests/deliverable_4_tests      (all 167 tests, including the 5 starter tests)
  Add --cov=. for coverage. Set RESULTS_JSON=<file> to save per-test results as JSON.
  python tests/deliverable_4_tests/results/defect_map.py   maps each failure to its defect ID
