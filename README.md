# ShopRight 2.0 — Test Suite

CSCI 4534, Team Dissent. A Flask/SQLite retail app under test, with pytest suites for every SRS requirement.

## Results (11/16/2026)

| | Tests | Pass | Fail |
|---|---|---|---|
| D4: functional | 167 | 88 | 79 |
| D5: nonfunctional | 46 | 15 | 31 |
| **Total** | **213** | **103** | **110** |

70/70 requirements traced · 93% statement coverage · **No-Go**

## Use (VS Code)

- **Setup (first time):** Run Task > Setup: create Python environment, then reload the window.
- **App:** Run and Debug > Run ShopRight → http://127.0.0.1:5001
- **Tests:** Testing panel. Shield button = coverage. Details: [tests/README.md](tests/README.md).
- **Save results:** Run Task > Save D4 / D5 test evidence.
- **Reset data:** Run Task > Reset app data.

Logins (all `@example.com`): `alex` / `jamie` student · `fulfill` staff · `inventory` inventory · `support` support · `admin` admin
