import pytest

from lectern.address import (Address, ThreadId, format_address, parse_address,
                             parse_thread_id, valid_item_id)
from lectern.errors import BadRequest


def test_parse_and_format_round_trip():
    a = parse_address("reviewer/07")
    assert a == Address("reviewer", "07")
    assert str(a) == "reviewer/07"
    assert format_address("figures", "rate-bands.v2") == "figures/rate-bands.v2"


@pytest.mark.parametrize("bad", [
    "", "reviewer", "reviewer/", "/07", "reviewer/07/x", "Reviewer/07", "reviewer/*",
    "reviewer/..", "reviewer/.", "reviewer/a b", "reviewer/07 ", "reviewer/a#b", None, 7,
    "reviewer/07\n",
])
def test_parse_address_rejects(bad):
    with pytest.raises(BadRequest):
        parse_address(bad)


def test_valid_item_id_rejects_dot_only_names():
    assert valid_item_id("a.b")
    assert not valid_item_id(".")
    assert not valid_item_id("..")
    assert not valid_item_id("...")


def test_thread_ids():
    live = parse_thread_id("reviewer/07#3")
    assert live == ThreadId(Address("reviewer", "07"), 3, False)
    assert str(live) == "reviewer/07#3"
    arch = parse_thread_id("reviewer/07#a2")
    assert arch.archived and arch.index == 2
    assert str(arch) == "reviewer/07#a2"


@pytest.mark.parametrize("bad", ["reviewer/07", "reviewer/07#", "reviewer/07#x",
                                 "reviewer/07#-1", "reviewer/07#1#2", "reviewer#1",
                                 "reviewer/07#3\n"])
def test_parse_thread_id_rejects(bad):
    with pytest.raises(BadRequest):
        parse_thread_id(bad)
