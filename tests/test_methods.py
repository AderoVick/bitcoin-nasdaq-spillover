"""Checks of the estimators on simulated data with known answers."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from spillover.methods import (bootstrap_spillover, cheung_ng, dcc_fit, gfevd_spillover,  # noqa: E402
                               granger_hc, var_ols)


def simulate_dcc(T, a, b, rbar, seed):
    rng = np.random.default_rng(seed)
    qbar = np.array([[1, rbar], [rbar, 1]])
    Q = qbar.copy()
    z = np.empty((T, 2))
    for t in range(T):
        if t:
            Q = (1 - a - b) * qbar + a * np.outer(z[t - 1], z[t - 1]) + b * Q
        d = np.sqrt(np.diag(Q))
        R = Q / np.outer(d, d)
        z[t] = np.linalg.cholesky(R) @ rng.standard_normal(2)
    return z


def test_dcc_recovers_parameters():
    z = simulate_dcc(4000, 0.04, 0.93, 0.3, seed=1)
    fit = dcc_fit(z)
    assert abs(fit["alpha"] - 0.04) < 0.02
    assert abs(fit["beta"] - 0.93) < 0.04
    assert fit["rho"].shape == (4000,)


def test_cheung_ng_size_and_power():
    rng = np.random.default_rng(2)
    rejections = 0
    for _ in range(200):
        u = rng.standard_normal(1500)
        v = rng.standard_normal(1500)
        rejections += cheung_ng(u, v, 5)["p"] < 0.05
    assert rejections / 200 < 0.10          # close to the nominal 5% under independence
    # variance of v driven by lagged u^2: the test should reject
    u = rng.standard_normal(1500)
    sig = np.sqrt(0.5 + 0.5 * np.r_[1.0, u[:-1] ** 2])
    v = sig * rng.standard_normal(1500)
    assert cheung_ng(u, v, 5)["p"] < 0.01
    assert cheung_ng(v, u, 5)["p"] > 0.001  # no causality the other way


def test_spillover_known_cases():
    # Diagonal VAR with uncorrelated errors: no spillovers.
    A = [np.diag([0.5, 0.3])]
    s = gfevd_spillover(A, np.eye(2), 10)
    assert s["total"] < 1e-10
    # Variable 0 drives variable 1, not the reverse.
    A = [np.array([[0.5, 0.0], [0.6, 0.2]])]
    s = gfevd_spillover(A, np.eye(2), 10)
    assert s["theta"][1, 0] > 20 and s["theta"][0, 1] < 1e-10
    assert s["net"][0] > 0 > s["net"][1]
    assert np.allclose(s["theta"].sum(axis=1), 100)


def test_var_ols_and_bootstrap_recover_direction():
    rng = np.random.default_rng(3)
    T = 600
    y = np.zeros((T, 2))
    for t in range(1, T):
        y[t] = [0.5 * y[t - 1, 0], 0.4 * y[t - 1, 0] + 0.3 * y[t - 1, 1]] + rng.standard_normal(2)
    fit = var_ols(y, 1)
    assert abs(fit["A"][0][1, 0] - 0.4) < 0.1
    boot = bootstrap_spillover(y, 1, 10, B=99, seed=4)
    lo = np.percentile(boot[:, 0], 5)
    assert lo > 5                            # spillover 0 -> 1 clearly positive
    assert granger_hc(y, 1, cause=0, effect=1)["p"] < 0.001
    assert granger_hc(y, 1, cause=1, effect=0)["p"] > 0.001
