"""The tornado table moves one knob at a time, so it holds one row per factor and puts the worst drop first."""

from fintwin.sensitivity.tornado import FACTORS, tornado


def test_one_row_per_factor(params):
    rows = tornado(params, n_paths=300)
    assert len(rows) == len(FACTORS)
    assert sorted((r["knob"], r["value"], r["label"]) for r in rows) == sorted(FACTORS)


def test_rows_sorted_by_health_drop(params):
    rows = tornado(params, n_paths=300)
    d_health = [r["d_health"] for r in rows]
    assert d_health == sorted(d_health)


def test_every_factor_is_a_stress(params):
    rows = tornado(params, n_paths=300)
    assert all(r["d_health"] < 0 for r in rows)


def test_same_seed_same_table(params):
    table = tornado(params, n_paths=300, seed=11)
    assert tornado(params, n_paths=300, seed=11) == table
    # The seed reaches the table, so another one draws other paths.
    assert tornado(params, n_paths=300, seed=12) != table
