"""
test_hs_sim.py - checks behind the "Validación" section of the README.

Run:  python3 test_hs_sim.py
"""
import itertools

from hs_sim import simulate, theory_msg_bound, theory_time_bound


def test_reference_example():
    """Worked example of the course source: IDs 3,7,1,5,2."""
    r = simulate(5, ids=[3, 7, 1, 5, 2], announce=True)
    assert r.correct, r.check_detail
    assert r.leader_uid == 7 and r.ids.index(7) == 1
    assert r.msgs_at_leader == 55
    assert r.msgs_announce == 5
    assert r.t_leader == 19


def test_all_orders_small_rings():
    """Every ID order for n = 3..7 (and n = 8 with the max fixed, since the
    ring is symmetric under rotation): unique max leader, message bound
    respected, exact time formula."""
    for n in range(3, 9):
        base = range(n - 1) if n == 8 else range(n)
        for p in itertools.permutations(base):
            ids = list(p) + [n - 1] if n == 8 else list(p)
            r = simulate(n, ids=ids)
            assert r.correct, (ids, r.check_detail)
            assert r.msgs_at_leader <= theory_msg_bound(n), ids
            assert r.t_leader == theory_time_bound(n), ids


def test_random_rings():
    """5 random rings for each n = 3..69."""
    for n in range(3, 70):
        for seed in range(1, 6):
            r = simulate(n, "random", seed)
            assert r.correct, (n, seed, r.check_detail)
            assert r.msgs_at_leader <= theory_msg_bound(n), (n, seed)
            assert r.t_leader == theory_time_bound(n), (n, seed)


if __name__ == "__main__":
    for t in (test_reference_example, test_all_orders_small_rings, test_random_rings):
        t()
        print(f"{t.__name__}: OK")