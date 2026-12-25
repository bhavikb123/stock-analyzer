"""The weights must add up to 100 whatever the user does."""
from hypothesis import given
from hypothesis import strategies as st

from stockapp.weights import rebalance, round_100


@given(st.lists(st.floats(0, 1000), min_size=1, max_size=9))
def test_rounded_shares_add_up_to_100(v):
    out = round_100({str(i): x for i, x in enumerate(v)})
    assert sum(out.values()) == (100 if sum(v) > 0 else 0)
    assert all(abs(out[str(i)] - x / sum(v) * 100) < 1 + 1e-6 for i, x in enumerate(v)) if sum(v) > 0 else True


@given(st.integers(3, 8).flatmap(lambda n: st.tuples(st.lists(st.integers(0, 40), min_size=n, max_size=n), st.integers(0, n - 1), st.sampled_from([40, 50, 100]))))
def test_moving_one_weight_keeps_the_total(a):
    v, i, cap = a
    w = {str(k): x for k, x in enumerate(v)}
    out = rebalance(w, str(i), cap)
    assert sum(out.values()) == 100 and all(0 <= x <= cap for x in out.values())
    if v[i] >= 100 - cap * (len(v) - 1):
        assert out[str(i)] == v[i]


def test_the_others_keep_their_proportions():
    assert rebalance({"a": 40, "b": 30, "c": 30}, "a") == {"a": 40, "b": 30, "c": 30}
    assert rebalance({"a": 60, "b": 40, "c": 20}, "a") == {"a": 60, "b": 27, "c": 13}
    assert rebalance({"a": 50, "b": 0, "c": 0}, "a") == {"a": 50, "b": 25, "c": 25}


@given(st.lists(st.tuples(st.integers(0, 6), st.integers(0, 30)), min_size=1, max_size=12))
def test_what_the_user_set_earlier_stays_put_when_it_can(moves):
    w, held = dict(zip("abcdefg", (16, 16, 16, 16, 15, 15, 6))), []
    for i, v in moves:
        name = "abcdefg"[i]
        before, held = w, [h for h in held if h != name]
        w = rebalance({**w, name: v}, name, 30, held)
        assert sum(w.values()) == 100 and all(0 <= x <= 30 for x in w.values()) and w[name] == v
        rest = 100 - v - sum(before[h] for h in held)
        if 0 <= rest <= 30 * (6 - len(held)) and len(held) < 6:
            assert all(w[h] == before[h] for h in held)
        held = [name, *held]


def test_setting_three_in_a_row():
    w, held = dict(zip("abcdefg", (16, 16, 16, 16, 15, 15, 6))), []
    for name in "abc":
        w = rebalance({**w, name: 30}, name, 30, held)
        held = [name, *held]
    assert (w["a"], w["b"], w["c"]) == (30, 30, 30) and sum(w.values()) == 100
