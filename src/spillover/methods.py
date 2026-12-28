"""Estimators used in the study.

All functions are deterministic given their inputs (and a seed where noted) and are
tested on simulated data in ``tests/test_methods.py``.

* ``dcc_fit``          Engle (2002) DCC(1,1), second step, bivariate, Gaussian QML.
* ``cheung_ng``        Cheung and Ng (1996) causality-in-variance test.
* ``var_ols``          VAR(p) with intercept estimated by OLS.
* ``gfevd_spillover``  Diebold and Yilmaz (2012) spillover table from the
                       generalized forecast-error variance decomposition
                       (Koop, Pesaran and Potter 1996; Pesaran and Shin 1998).
* ``bootstrap_spillover``  residual (recursive-design) bootstrap of the table.
* ``granger_hc``       Granger-causality Wald test with HC3 standard errors.
"""
from __future__ import annotations

import numpy as np
from scipy import optimize, stats


# --------------------------------------------------------------------------- DCC
def _dcc_path(params, z):
    a, b = params
    T = z.shape[0]
    qbar = z.T @ z / T
    q11, q22, q12 = qbar[0, 0], qbar[1, 1], qbar[0, 1]
    rho = np.empty(T)
    c = 1.0 - a - b
    for t in range(T):
        if t > 0:
            z1, z2 = z[t - 1]
            q11 = c * qbar[0, 0] + a * z1 * z1 + b * q11
            q22 = c * qbar[1, 1] + a * z2 * z2 + b * q22
            q12 = c * qbar[0, 1] + a * z1 * z2 + b * q12
        rho[t] = q12 / np.sqrt(q11 * q22)
    return rho


def _dcc_negll(params, z):
    a, b = params
    if a < 0 or b < 0 or a + b >= 0.9999:
        return 1e12
    rho = _dcc_path(params, z)
    z1, z2 = z[:, 0], z[:, 1]
    one_m = 1.0 - rho ** 2
    ll = -0.5 * (np.log(one_m) + (z1 ** 2 + z2 ** 2 - 2 * rho * z1 * z2) / one_m - (z1 ** 2 + z2 ** 2))
    return -ll.sum()


def _num_hessian(f, x, eps=1e-5):
    x = np.asarray(x, float)
    k = len(x)
    h = np.zeros((k, k))
    for i in range(k):
        for j in range(k):
            ei = np.zeros(k); ej = np.zeros(k)
            ei[i] = eps; ej[j] = eps
            h[i, j] = (f(x + ei + ej) - f(x + ei - ej) - f(x - ei + ej) + f(x - ei - ej)) / (4 * eps * eps)
    return h


def dcc_fit(z):
    """Fit a bivariate DCC(1,1) to standardized residuals ``z`` (T x 2).

    Returns a dict with alpha, beta, their standard errors from the inverse numerical
    Hessian of the second-step likelihood (these ignore first-step estimation error,
    so they are somewhat too small), the log-likelihood and the correlation path.
    """
    z = np.asarray(z, float)
    best = None
    for a0, b0 in [(0.02, 0.95), (0.05, 0.90), (0.01, 0.98), (0.10, 0.80)]:
        res = optimize.minimize(_dcc_negll, [a0, b0], args=(z,), method="Nelder-Mead",
                                options={"xatol": 1e-8, "fatol": 1e-8, "maxiter": 4000})
        if best is None or res.fun < best.fun:
            best = res
    a, b = best.x
    hess = _num_hessian(lambda p: _dcc_negll(p, z), best.x)
    try:
        cov = np.linalg.inv(hess)
        se = np.sqrt(np.clip(np.diag(cov), 0, None))
    except np.linalg.LinAlgError:
        se = np.array([np.nan, np.nan])
    return {"alpha": float(a), "beta": float(b), "se_alpha": float(se[0]), "se_beta": float(se[1]),
            "loglik": float(-best.fun), "rho": _dcc_path(best.x, z)}


# ------------------------------------------------------------------ Cheung and Ng
def cheung_ng(cause, effect, lags):
    """Causality-in-variance test of Cheung and Ng (1996).

    ``cause`` and ``effect`` are standardized residuals of the two series on the
    same dates. H0: squared standardized residuals of ``cause`` at lags 1..``lags``
    are uncorrelated with the current squared standardized residual of ``effect``.
    Returns S = T * sum_k r(k)^2 (asymptotically chi-square with ``lags`` d.f.), its
    p-value and the cross-correlations r(1..lags) plus r(0).
    """
    u = np.asarray(cause, float) ** 2
    v = np.asarray(effect, float) ** 2
    u = u - u.mean()
    v = v - v.mean()
    T = len(u)
    denom = np.sqrt((u @ u / T) * (v @ v / T))
    r = np.array([(v[k:] @ u[:T - k]) / T / denom for k in range(0, lags + 1)])
    S = T * np.sum(r[1:] ** 2)
    return {"S": float(S), "df": int(lags), "p": float(stats.chi2.sf(S, lags)),
            "r0": float(r[0]), "r": r[1:].tolist(), "T": int(T)}


# --------------------------------------------------------------------------- VAR
def _lagmat(y, p):
    T, k = y.shape
    X = np.ones((T - p, 1 + k * p))
    for L in range(1, p + 1):
        X[:, 1 + k * (L - 1):1 + k * L] = y[p - L:T - L]
    return X, y[p:]


def var_ols(y, p):
    """OLS VAR(p) with intercept. Returns intercept c (k,), list of A_1..A_p (k x k),
    residuals (T-p x k) and the residual covariance (divided by T-p-kp-1)."""
    y = np.asarray(y, float)
    X, Y = _lagmat(y, p)
    B, *_ = np.linalg.lstsq(X, Y, rcond=None)
    resid = Y - X @ B
    k = y.shape[1]
    dof = Y.shape[0] - X.shape[1]
    sigma = resid.T @ resid / dof
    c = B[0]
    A = [B[1 + k * (L - 1):1 + k * L].T for L in range(1, p + 1)]
    return {"c": c, "A": A, "resid": resid, "sigma": sigma, "p": p}


def var_bic(y, pmax):
    """Lag order minimizing BIC over 1..pmax on a common estimation sample."""
    y = np.asarray(y, float)
    T, k = y.shape
    out = {}
    for p in range(1, pmax + 1):
        X, Y = _lagmat(y[pmax - p:], p)
        B, *_ = np.linalg.lstsq(X, Y, rcond=None)
        e = Y - X @ B
        n = Y.shape[0]
        sig = e.T @ e / n
        out[p] = float(np.log(np.linalg.det(sig)) + np.log(n) * (k * k * p + k) / n)
    return min(out, key=out.get), out


# ------------------------------------------------------------- Diebold and Yilmaz
def _ma_coefs(A, H):
    k = A[0].shape[0]
    p = len(A)
    phi = [np.eye(k)]
    for h in range(1, H):
        m = np.zeros((k, k))
        for j in range(1, min(h, p) + 1):
            m += A[j - 1] @ phi[h - j]
        phi.append(m)
    return phi


def gfevd_spillover(A, sigma, H):
    """Diebold-Yilmaz (2012) spillover table from a VAR with coefficient matrices
    ``A`` and residual covariance ``sigma`` at forecast horizon ``H``.

    Returns the row-normalized table ``theta`` (percent; row i = share of variable i's
    H-step forecast-error variance due to shocks in variable j), the total
    spillover index and, for each variable, spillovers to and from the others and
    the net spillover.
    """
    phi = _ma_coefs(A, H)
    k = sigma.shape[0]
    num = np.zeros((k, k))
    den = np.zeros(k)
    for ph in phi:
        ps = ph @ sigma
        num += ps ** 2
        den += np.diag(ps @ ph.T)
    theta = num / den[:, None] / np.diag(sigma)[None, :]
    theta = theta / theta.sum(axis=1, keepdims=True) * 100.0
    off = theta - np.diag(np.diag(theta))
    from_others = off.sum(axis=1)
    to_others = off.sum(axis=0)
    return {"theta": theta, "total": float(off.sum() / k), "from": from_others,
            "to": to_others, "net": to_others - from_others}


def bootstrap_spillover(y, p, H, B=999, seed=0):
    """Residual bootstrap (recursive design, i.i.d. resampling of residual vectors)
    of the 2-variable spillover measures. Returns an array (B x 3) with columns
    [spillover 0->1, spillover 1->0, total]."""
    y = np.asarray(y, float)
    rng = np.random.default_rng(seed)
    fit = var_ols(y, p)
    T, k = y.shape
    e = fit["resid"] - fit["resid"].mean(axis=0)
    out = np.empty((B, 3))
    for b in range(B):
        ys = np.empty_like(y)
        ys[:p] = y[:p]
        draw = e[rng.integers(0, e.shape[0], size=T - p)]
        for t in range(p, T):
            v = fit["c"].copy()
            for L in range(1, p + 1):
                v += fit["A"][L - 1] @ ys[t - L]
            ys[t] = v + draw[t - p]
        f = var_ols(ys, p)
        s = gfevd_spillover(f["A"], f["sigma"], H)
        out[b] = [s["theta"][1, 0], s["theta"][0, 1], s["total"]]
    return out


# ----------------------------------------------------------------------- Granger
def granger_hc(y, p, cause, effect):
    """Wald test that lags 1..p of column ``cause`` do not enter the equation for
    column ``effect`` of a VAR(p), with HC3 heteroskedasticity-robust covariance."""
    y = np.asarray(y, float)
    X, Y = _lagmat(y, p)
    yv = Y[:, effect]
    XtX_inv = np.linalg.inv(X.T @ X)
    beta = XtX_inv @ X.T @ yv
    e = yv - X @ beta
    h = np.einsum("ij,jk,ik->i", X, XtX_inv, X)
    meat = (X * (e / (1 - h))[:, None]).T @ (X * (e / (1 - h))[:, None])
    V = XtX_inv @ meat @ XtX_inv
    k = y.shape[1]
    idx = [1 + k * (L - 1) + cause for L in range(1, p + 1)]
    b = beta[idx]
    W = float(b @ np.linalg.inv(V[np.ix_(idx, idx)]) @ b)
    return {"W": W, "df": p, "p": float(stats.chi2.sf(W, p)), "coefs": b.tolist()}
