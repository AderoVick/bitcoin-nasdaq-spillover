"""Run every estimate reported in the paper and write them to ``results/``.

    python analysis/get_data.py      # once, downloads the two FRED series
    python analysis/run_analysis.py

The script is deterministic: bootstrap draws use fixed seeds.
"""
from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from arch import arch_model
from scipy import stats
from statsmodels.stats.diagnostic import acorr_ljungbox
from statsmodels.tsa.stattools import adfuller

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from spillover import data as D  # noqa: E402
from spillover import methods as M  # noqa: E402

RAW = ROOT / "data" / "raw"
OUT = ROOT / "results"
OUT.mkdir(exist_ok=True)

# Before 19 January 2015 CBBTCUSD is missing on 34 of 49 days and includes implausible
# prints (a fall followed by a sharp rebound), so the sample starts on 1 February 2015.
START, END = "2015-02-01", "2026-12-24"
WEEK_END = "2026-12-25"
PERIODS = {
    "2015-2019": ("2015-02-01", "2019-12-31"),
    "2020-2021": ("2020-01-01", "2021-12-31"),
    "2022-2023": ("2022-01-01", "2023-12-31"),
    "2024-2026": ("2024-01-01", "2026-12-31"),
}
H, PMAX, B = 10, 4, 999
ROLL = 104
NAMES = ["BTC", "NDX"]


def describe(r: pd.Series) -> dict:
    jb = stats.jarque_bera(r)
    lb = acorr_ljungbox(r, lags=[10], return_df=True)
    lb2 = acorr_ljungbox(r ** 2, lags=[10], return_df=True)
    return {"n": int(r.size), "mean": r.mean(), "sd": r.std(ddof=1), "min": r.min(), "max": r.max(),
            "skew": float(stats.skew(r)), "exkurt": float(stats.kurtosis(r)),
            "jb": float(jb.statistic), "jb_p": float(jb.pvalue),
            "q10": float(lb["lb_stat"].iloc[0]), "q10_p": float(lb["lb_pvalue"].iloc[0]),
            "q2_10": float(lb2["lb_stat"].iloc[0]), "q2_10_p": float(lb2["lb_pvalue"].iloc[0])}


SPECS = {"gjr": dict(vol="GARCH", p=1, o=1, q=1), "garch": dict(vol="GARCH", p=1, o=0, q=1),
         "egarch": dict(vol="EGARCH", p=1, o=1, q=1)}


def fit_garch(r: pd.Series, spec: str = "gjr") -> tuple[dict, pd.Series]:
    """Constant mean and Student-t errors; GJR-GARCH(1,1) unless ``spec`` says otherwise."""
    res = arch_model(r, mean="Constant", dist="t", **SPECS[spec]).fit(disp="off")
    p, se = res.params, res.std_err  # robust (QML) standard errors
    z = res.resid / res.conditional_volatility
    lb2 = acorr_ljungbox(z ** 2, lags=[10], return_df=True)
    out = {k: {"est": float(p[k]), "se": float(se[k]), "p": float(res.pvalues[k])} for k in p.index}
    if spec == "gjr":
        out["persistence"] = float(p["alpha[1]"] + p["beta[1]"] + 0.5 * p["gamma[1]"])
    out["loglik"] = float(res.loglikelihood)
    out["n"] = int(res.nobs)
    out["q2_10_std"] = float(lb2["lb_stat"].iloc[0])
    out["q2_10_std_p"] = float(lb2["lb_pvalue"].iloc[0])
    out["converged"] = bool(res.convergence_flag == 0)
    return out, z


def cn_table(zb: np.ndarray, zn: np.ndarray, lags=(1, 5, 10)) -> list:
    rows = []
    for cause, effect, label in [(zb, zn, "BTC->NDX"), (zn, zb, "NDX->BTC")]:
        for K in lags:
            t = M.cheung_ng(cause, effect, K)
            row = {"direction": label, "K": K, "S": t["S"], "p": t["p"], "T": t["T"], "r0": t["r0"]}
            if K > 1:  # drop lag 1, which the closing-time mismatch can contaminate
                S2 = t["T"] * float(np.sum(np.square(t["r"][1:])))
                row.update({"S_ex1": S2, "p_ex1": float(stats.chi2.sf(S2, K - 1))})
            rows.append(row)
    return rows


def spill_block(y: np.ndarray, p: int, h: int, seed: int, boot: bool = True) -> dict:
    fit = M.var_ols(y, p)
    s = M.gfevd_spillover(fit["A"], fit["sigma"], h)
    out = {"p": p, "n": int(y.shape[0] - p), "theta": s["theta"].round(4).tolist(),
           "btc_to_ndx": float(s["theta"][1, 0]), "ndx_to_btc": float(s["theta"][0, 1]),
           "total": s["total"], "net_btc": float(s["net"][0])}
    sig = fit["sigma"]
    out["resid_corr"] = float(sig[0, 1] / np.sqrt(sig[0, 0] * sig[1, 1]))
    out["total_h1"] = M.gfevd_spillover(fit["A"], sig, 1)["total"]  # one-week benchmark, normalized independently
    if boot:
        bs = M.bootstrap_spillover(y, p, h, B=B, seed=seed)
        for j, key in enumerate(["btc_to_ndx", "ndx_to_btc", "total"]):
            lo, hi = np.percentile(bs[:, j], [2.5, 97.5])
            out[key + "_ci"] = [float(lo), float(hi)]
        net = bs[:, 0] - bs[:, 1]
        out["net_btc_ci"] = [float(np.percentile(net, 2.5)), float(np.percentile(net, 97.5))]
    for c, e, lab in [(0, 1, "granger_btc_to_ndx"), (1, 0, "granger_ndx_to_btc")]:
        g = M.granger_hc(y, p, cause=c, effect=e)
        out[lab] = {"W": g["W"], "df": g["df"], "p": g["p"]}
    return out


def rolling(rv: pd.DataFrame, window: int, p: int, h: int) -> pd.DataFrame:
    rows = []
    y = rv.values
    for end in range(window, len(rv) + 1):
        fit = M.var_ols(y[end - window:end], p)
        s = M.gfevd_spillover(fit["A"], fit["sigma"], h)
        rows.append({"date": rv.index[end - 1], "btc_to_ndx": s["theta"][1, 0],
                     "ndx_to_btc": s["theta"][0, 1], "total": s["total"],
                     "net_btc": s["theta"][1, 0] - s["theta"][0, 1]})
    return pd.DataFrame(rows).set_index("date")


def main() -> None:
    warnings.simplefilter("ignore")
    prices = D.load(RAW, START, END)
    ret = D.daily_returns(prices)
    weekly_prices = D.load(RAW, START, WEEK_END)
    weekly_prices.loc[weekly_prices.index > END, 'NDX'] = np.nan
    rv = D.weekly_log_rv(weekly_prices)
    res: dict = {"sample": {"start": str(ret.index[0].date()), "end": str(ret.index[-1].date()),
                            "daily_n": int(len(ret)),
                            "weekly_start": str(rv.index[0].date()), "weekly_end": str(rv.index[-1].date()),
                            "weekly_n": int(len(rv))}}

    # ---------------------------------------------------------------- descriptive
    res["describe"] = {n: describe(ret[n]) for n in NAMES}
    res["corr_daily"] = {}
    for lab, (a, b) in {"full": (START, END), **PERIODS}.items():
        x = ret.loc[a:b]
        r = float(np.corrcoef(x["BTC"], x["NDX"])[0, 1])
        se = 1 / np.sqrt(len(x) - 3)
        ci = np.tanh(np.arctanh(r) + np.array([-1.96, 1.96]) * se)
        res["corr_daily"][lab] = {"r": r, "ci": ci.tolist(), "n": int(len(x))}
    res["adf_logrv"] = {}
    for n in NAMES:
        st = adfuller(rv[n], autolag="BIC")
        res["adf_logrv"][n] = {"stat": float(st[0]), "p": float(st[1]), "lags": int(st[2])}

    # -------------------------------------------------- univariate models and DCC
    garch, z = {}, {}
    for n in NAMES:
        garch[n], z[n] = fit_garch(ret[n])
    res["garch"] = garch
    Z = np.column_stack([z["BTC"].values, z["NDX"].values])
    dcc = M.dcc_fit(Z)
    rho = pd.Series(dcc["rho"], index=ret.index, name="rho")
    res["dcc"] = {k: dcc[k] for k in ["alpha", "beta", "se_alpha", "se_beta", "loglik"]}
    res["dcc"]["rho_by_period"] = {}
    for lab, (a, b) in {"full": (START, END), **PERIODS}.items():
        s = rho.loc[a:b]
        res["dcc"]["rho_by_period"][lab] = {"mean": float(s.mean()), "median": float(s.median()),
                                            "p10": float(s.quantile(.1)), "p90": float(s.quantile(.9)),
                                            "min": float(s.min()), "max": float(s.max())}
    rho.to_frame().to_csv(OUT / "dcc_correlation.csv", float_format="%.6f")

    # -------------------------------------------------------- causality in variance
    res["cheung_ng"] = {"full": cn_table(Z[:, 0], Z[:, 1])}
    res["garch_by_period"] = {}
    for lab, (a, b) in PERIODS.items():
        sub = ret.loc[a:b]
        gz = {}
        res["garch_by_period"][lab] = {}
        for n in NAMES:
            g, gz[n] = fit_garch(sub[n])
            res["garch_by_period"][lab][n] = g
        res["cheung_ng"][lab] = cn_table(gz["BTC"].values, gz["NDX"].values)

    rob = []
    for spec in ["garch", "egarch"]:
        for lab, (a, b) in {"full": (START, END), **PERIODS}.items():
            sub = ret.loc[a:b]
            zz = {n: fit_garch(sub[n], spec)[1].values for n in NAMES}
            for row in cn_table(zz["BTC"], zz["NDX"], lags=(1, 5)):
                rob.append({"spec": spec, "period": lab, **row})
    res["cheung_ng_robustness"] = rob

    labs = list(PERIODS)
    res["corr_change"] = []
    for x, y_ in zip(labs[:-1], labs[1:]):
        c1, c2 = res["corr_daily"][x], res["corr_daily"][y_]
        zd = (np.arctanh(c2["r"]) - np.arctanh(c1["r"])) / np.sqrt(1 / (c1["n"] - 3) + 1 / (c2["n"] - 3))
        res["corr_change"].append({"from": x, "to": y_, "z": float(zd), "p": float(2 * stats.norm.sf(abs(zd)))})

    # ----------------------------------------------------- Diebold-Yilmaz on log RV
    y = rv[NAMES].values
    p_full, bic = M.var_bic(y, PMAX)
    res["var_bic"] = {"chosen": p_full, "bic": bic}
    res["spillover"] = {"full": spill_block(y, p_full, H, seed=1)}
    for i, (lab, (a, b)) in enumerate(PERIODS.items()):
        ys = rv.loc[a:b, NAMES].values
        p_s, _ = M.var_bic(ys, PMAX)
        res["spillover"][lab] = spill_block(ys, p_s, H, seed=10 + i)

    # rolling windows: baseline and robustness variants
    base = rolling(rv[NAMES], ROLL, p_full, H)
    base.to_csv(OUT / "rolling_spillover.csv", float_format="%.4f")
    variants = {"window78": (78, p_full, H), "window156": (156, p_full, H),
                "H5": (ROLL, p_full, 5), "H20": (ROLL, p_full, 20),
                "p1": (ROLL, 1, H), "p2": (ROLL, 2, H)}
    res["rolling"] = {"baseline": {"window": ROLL, "p": p_full, "H": H, "n_windows": int(len(base)),
                                   "summary": base.describe().round(4).to_dict()}}
    rob_rows = []
    for lab, (w, p, h) in variants.items():
        v = rolling(rv[NAMES], w, p, h)
        common = base.index.intersection(v.index)
        rob_rows.append({"variant": lab, "window": w, "p": p, "H": h,
                         "corr_total": float(base.loc[common, "total"].corr(v.loc[common, "total"])),
                         "corr_net": float(base.loc[common, "net_btc"].corr(v.loc[common, "net_btc"])),
                         "mean_total": float(v["total"].mean()),
                         "share_net_btc_positive": float((v["net_btc"] > 0).mean())})
        full_v = M.var_ols(y, p)
        s = M.gfevd_spillover(full_v["A"], full_v["sigma"], h)
        rob_rows[-1].update({"full_total": s["total"], "full_btc_to_ndx": float(s["theta"][1, 0]),
                             "full_ndx_to_btc": float(s["theta"][0, 1])})
    res["robustness"] = rob_rows
    res["rolling"]["baseline"]["share_net_btc_positive"] = float((base["net_btc"] > 0).mean())
    by_period = {}
    for lab, (a, b) in PERIODS.items():
        s = base.loc[a:b]
        by_period[lab] = {k: float(s[k].mean()) for k in ["btc_to_ndx", "ndx_to_btc", "total", "net_btc"]}
    res["rolling"]["mean_by_period"] = by_period

    # Derived statistics only: the raw prices are licensed and are not redistributed.
    rv.to_csv(OUT / "weekly_log_rv.csv", float_format="%.6f")

    (OUT / "results.json").write_text(json.dumps(res, indent=2, default=float))
    print(json.dumps(res, indent=1, default=float)[:200])
    print("written", OUT / "results.json")


if __name__ == "__main__":
    main()
