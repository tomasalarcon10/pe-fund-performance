"""Tests: parsing, reconstruction (totals and IRR), PME algebra and outputs."""
import datetime as dt
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import model as Mo  # noqa: E402

M = json.load(open(ROOT / "outputs/metrics.json"))
F = M["funds"]


def test_parsed_all_funds():
    assert len(F) == 484 and M["summary"]["as_of"] == "2026-03-31"
    assert len(Mo.parse()) == 484


@pytest.mark.parametrize("f", F[::7], ids=[f["fund"][:30] for f in F[::7]])
def test_flows_match_calpers_totals(f):
    calls = -sum(c for _, c, _ in f["flows"])
    dists = sum(p for _, _, p in f["flows"])
    assert calls == pytest.approx(f["cash_in"], rel=1e-12)
    assert dists == pytest.approx(f["cash_out"] + f["nav"], rel=1e-12)


def test_fitted_irrs_reproduce_calpers():
    fitted = [f for f in F if "fitted" in f["timing"]]
    assert len(fitted) > 250
    assert all(abs(f["irr_reconstructed"] - f["net_irr"]) < 1e-6 for f in fitted)


def test_pme_equals_tvpi_when_index_flat():
    flat = {dt.date(1990, 1, 1): 100.0, dt.date(2030, 1, 1): 100.0}
    keys = sorted(flat)
    fl = [(dt.date(2015, 3, 31), -100.0, 0.0), (dt.date(2020, 3, 31), 0.0, 60.0), (dt.date(2026, 3, 31), 0.0, 90.0)]
    ks, da = Mo.pme(fl, flat, keys)
    assert ks == pytest.approx(1.5) and da == pytest.approx(Mo.xirr([(d, c + p) for d, c, p in fl]), abs=1e-9)


def test_pme_one_when_fund_tracks_index():
    idx = {dt.date(2010, 1, 1): 100.0, dt.date(2015, 1, 1): 160.0, dt.date(2026, 3, 31): 300.0}
    keys = sorted(idx)
    fl = [(dt.date(2010, 1, 1), -100.0, 0.0), (dt.date(2015, 1, 1), -50.0, 80.0), (dt.date(2026, 3, 31), 0.0, 300 - 0.8 * 300 / 1.6 * 1.0 + 50 * 300 / 160 - 300 + 300 * 1 - 0)]
    # build terminal so the fund exactly replicates the index
    term = 100 * 3.0 + 50 * 300 / 160 - 80 * 300 / 160
    fl[-1] = (dt.date(2026, 3, 31), 0.0, term)
    ks, da = Mo.pme(fl, idx, keys)
    assert ks == pytest.approx(1.0) and abs(da) < 1e-9


def test_xirr_known():
    fl = [(dt.date(2020, 1, 1), -100.0), (dt.date(2021, 1, 1), 110.0)]
    assert Mo.xirr(fl) == pytest.approx((110 / 100) ** (365 / 366) - 1, abs=1e-9)


def test_vintages_add_up():
    for k in ("cash_in", "cash_out", "nav"):
        assert sum(v[k] for v in M["vintages"].values()) == pytest.approx(M["program"][k])
        assert M["program"][k] == pytest.approx(sum(f[k] for f in F))


def test_outputs():
    assert len(list((ROOT / "excel").glob("PE_*.xlsx"))) == len(M["vintages"]) + 1
    for c in ("pme_by_vintage", "tvpi_by_vintage", "reconstruction_check", "funds_3d"):
        assert (ROOT / f"outputs/charts/{c}.png").exists()
