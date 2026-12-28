"""Paired circular block bootstrap for daily return correlations.

Run after analysis/run_analysis.py. This diagnostic resamples consecutive
common trading days within each period. It preserves the contemporaneous
pairing and some short-range dependence. It assumes approximate stationarity
within each period and treats adjacent periods as independent samples.
Intervals are pointwise percentile intervals, not simultaneous bands.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from spillover import data  # noqa: E402

PERIODS = ("2015-2019", "2020-2021", "2022-2023", "2024-2026")
LENGTHS = (5, 10, 20)
SEED, REPLICATIONS = 2758, 1999


def paired_draws(values, length, replications, rng):
    """Resample blocks of paired observations, wrapping within the period."""
    values = np.asarray(values, dtype=float)
    n = len(values)
    if values.shape != (n, 2) or n < 3 or not np.isfinite(values).all():
        raise ValueError("Expected at least three finite pairs of returns")
    if not 1 <= length <= n or replications < 1:
        raise ValueError("Invalid block length or replication count")
    blocks = (n + length - 1) // length
    starts = rng.integers(n, size=(replications, blocks, 1))
    indices = ((starts + np.arange(length)) % n).reshape(replications, -1)[:, :n]
    sample = values[indices]
    sample -= sample.mean(axis=1, keepdims=True)
    denominator = np.sqrt((sample ** 2).sum(axis=1).prod(axis=1))
    if np.any(denominator == 0):
        raise ValueError("Correlation is undefined for a constant resampled series")
    return (sample[:, :, 0] * sample[:, :, 1]).sum(axis=1) / denominator


def estimate(samples, length, replications=REPLICATIONS, seed=SEED):
    """Compute period correlations and later-minus-earlier bootstrap changes."""
    rng = np.random.default_rng(seed)
    periods, changes = {}, {}
    previous = None
    for label, pairs in samples.items():
        draws = paired_draws(pairs, length, replications, rng)
        r = float(np.corrcoef(pairs, rowvar=False)[0, 1])
        periods[label] = {"n": len(pairs), "r": r,
                          "ci": np.quantile(draws, [0.025, 0.975]).tolist()}
        if previous is not None:
            prev_label, prev_r, prev_draws = previous
            changes[label] = {
                "from": prev_label, "to": label, "delta": r - prev_r,
                "ci": np.quantile(draws - prev_draws, [0.025, 0.975]).tolist(),
            }
        previous = label, r, draws
    return {"periods": periods, "changes": changes}


def main():
    results = ROOT / "results"
    baseline = json.loads((results / "results.json").read_text(encoding="utf-8"))
    prices = data.load(ROOT / "data" / "raw", "2015-02-01", "2026-12-24")
    returns = data.daily_returns(prices)[["BTC", "NDX"]]
    samples = {}
    for label in PERIODS:
        start, end = label.split("-")
        pairs = returns.loc[start:end].to_numpy()
        expected = baseline["corr_daily"][label]
        r = np.corrcoef(pairs, rowvar=False)[0, 1]
        if len(pairs) != expected["n"] or not np.isclose(r, expected["r"], rtol=0, atol=1e-12):
            raise ValueError(f"Daily sample differs from results.json for {label}. Rerun the analysis.")
        samples[label] = pairs
    output = {
        "method": "Paired circular block bootstrap within periods, independent across periods",
        "unit": "common trading days",
        "interval": "Pointwise 95% percentile",
        "seed": SEED,
        "replications": REPLICATIONS,
        "blocks": {str(length): estimate(samples, length) for length in LENGTHS},
    }
    dest = results / "correlation_sensitivity.json"
    dest.write_text(json.dumps(output, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Wrote {dest}")


if __name__ == "__main__":
    main()
