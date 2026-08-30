from domain import valid_next, money

def test_money_basic(): assert money(10.125) == 10.13
def test_allocation_forward_transition(): assert valid_next('RESERVED','PICKING')
def test_reverse_transition_rejected(): assert not valid_next('PACKED','PICKING')
