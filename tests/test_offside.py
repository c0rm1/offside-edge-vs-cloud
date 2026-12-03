import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parents[1]))
from offside.model import Job, Tier, breakeven_mbps, expected_ms, haversine_km, rtt_ms, should_offload, simulate
from offside.partition import verdict_delay


def test_haversine_london_frankfurt():
    assert abs(haversine_km((51.51, -0.13), (50.11, 8.68)) - 636) < 10


def test_rtt_is_about_1ms_per_100km_of_fibre_route():
    assert abs(rtt_ms(100 / 1.6, 0) - 1.0) < 1e-9


def test_offloading_rule_flips_with_bandwidth():
    job = Job(); local = Tier("local", 0, 0, 0, 5, 0, 0, 0)
    slow = Tier("cloud", 300, 10, 100, 300, 0.5, 0, 0); fast = Tier("cloud", 300, 10, 100_000, 300, 0.5, 0, 0)
    assert not should_offload(job, local, slow) and should_offload(job, local, fast)
    be = breakeven_mbps(job, local, slow)
    at = Tier(**{**slow.__dict__, "uplink_mbps": be})
    assert abs(expected_ms(job, at)["total"] - expected_ms(job, local)["total"]) < 1e-6


def test_simulation_mean_matches_expectation_without_loss():
    job = Job(); t = Tier("c", 500, 10, 1000, 300, 0.6, 1.0, 0.0)
    assert abs(simulate(job, t, 200_000).mean() - expected_ms(job, t)["total"]) / expected_ms(job, t)["total"] < 0.02


def test_cp_waits_out_the_partition_ap_does_not():
    arr = np.array([100.0, 1900.0, 2600.0]); out = (1800, 2700)
    cp, ap = verdict_delay(arr, out, 25, "CP"), verdict_delay(arr, out, 25, "AP")
    assert cp[1] == 2700 - 1900 + 25 and (ap == 25).all() and cp[0] == 25
