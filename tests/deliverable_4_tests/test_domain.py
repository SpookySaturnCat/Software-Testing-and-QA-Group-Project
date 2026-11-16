"""Starter tests supplied with the project (originally Project/tests/test_domain.py), moved into
the Deliverable 4 suite unchanged except for the requirement tags: FR-14, FR-25, FR-26.
"""
import pytest
from domain import valid_next, money


@pytest.mark.req("Starter", "FR-14")
def test_money_basic(): assert money(10.125) == 10.13


@pytest.mark.req("Starter", "FR-25", "TC-ST-01")
def test_allocation_forward_transition(): assert valid_next('RESERVED','PICKING')


@pytest.mark.req("Starter", "FR-26", "TC-ST-04")
def test_reverse_transition_rejected(): assert not valid_next('PACKED','PICKING')
