"""Starter tests supplied with the project (originally Project/tests/test_smoke.py), moved into
the Deliverable 4 suite unchanged except for the requirement tags and the path to the Project
folder (now two levels up). Like every test in this folder, they use a fresh temporary database
(conftest.py), so they no longer touch Project/app.db.
"""
import os, sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))
import pytest
from app import app

@pytest.fixture()
def client():
    app.config.update(TESTING=True)
    with app.test_client() as c: yield c

@pytest.mark.req("Starter", "FR-01")
def test_catalog_page_loads(client): assert client.get('/').status_code == 200

@pytest.mark.req("Starter")
def test_login_page_loads(client): assert client.get('/login').status_code == 200
