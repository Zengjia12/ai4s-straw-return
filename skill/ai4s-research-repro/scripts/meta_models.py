"""Meta-analysis engine (log response-ratio scale), mirroring metafor::rma.

All functions take effects `yi` on the natural-log scale and sampling
variances `vi`. Reported `percent` values follow the manuscript convention
`(exp(b) - 1) * 100`.

Implemented (validated against metafor 5.x reference output):
  * fixed-effect (FE), DerSimonian-Laird (DL), REML random-effects models
  * Q, I2, H2, z-based CIs, t-based prediction intervals
  * leave-one-out sensitivity analysis
  * mixed-effects meta-regression with categorical moderators (REML tau2,
    joint Wald test QM for the moderator block, fitted means via predict)
  * small-sample CR2-type variance for one-observation-per-cluster designs
"""
from __future__ import annotations

import numpy as np
from dataclasses import dataclass, field
from scipy import optimize, stats

Z975 = stats.norm.ppf(0.975)


def pct(x: float) -> float:
    """Log response ratio -> percent change."""
    return (np.exp(x) - 1.0) * 100.0


@dataclass
class RMAResult:
    method: str
    k: int
    b: float
    se: float
    lo: float
    hi: float
    p: float
    tau2: float
    i2: float
    h2: float
    qe: float
    qe_df: int
    qe_p: float
    weights: np.ndarray = field(repr=False, default_factory=lambda: np.array([]))

    @property
    def percent(self) -> float:
        return pct(self.b)

    @property
    def lo_pct(self) -> float:
        return pct(self.lo)

    @property
    def hi_pct(self) -> float:
        return pct(self.hi)

    def weight_share(self) -> np.ndarray:
        w = np.asarray(self.weights, dtype=float)
        return 100.0 * w / w.sum()

    def prediction_interval(self, level: float = 0.95):
        """Higgins-Thompson-Spiegelhalter prediction interval (t, df = k - 1)."""
        tcrit = stats.t.ppf(0.5 + level / 2.0, df=self.k - 1)
        half = tcrit * np.sqrt(self.se ** 2 + self.tau2)
        return self.b - half, self.b + half


def _fe_components(yi: np.ndarray, vi: np.ndarray):
    w = 1.0 / vi
    b = np.sum(w * yi) / np.sum(w)
    qe = float(np.sum(w * (yi - b) ** 2))
    return b, w, qe


def _reml_tau2(yi: np.ndarray, vi: np.ndarray, X: np.ndarray | None = None,
               tol: float = 1e-12) -> float:
    """REML tau2 by nested optimisation of the restricted log-likelihood."""
    k = len(yi)
    if X is None:
        X = np.ones((k, 1))

    def negll(tau2: float) -> float:
        w = 1.0 / (vi + tau2)
        XtWX = X.T @ (w[:, None] * X)
        sign, logdet = np.linalg.slogdet(XtWX)
        if sign <= 0:
            return 1e12
        beta = np.linalg.solve(XtWX, X.T @ (w * yi))
        resid = yi - X @ beta
        return 0.5 * (np.sum(np.log(vi + tau2)) + logdet + np.sum(w * resid ** 2))

    upper = max(1.0, 100.0 * (np.var(yi, ddof=1) + np.max(vi)))
    # coarse grid guards against local flat regions, then bounded refinement
    grid = np.concatenate(([0.0], np.geomspace(1e-8, upper, 80)))
    vals = [negll(g) for g in grid]
    best = grid[int(np.argmin(vals))]
    lo = max(0.0, best / 4.0)
    hi = min(upper, best * 4.0 + 1e-6)
    res = optimize.minimize_scalar(negll, bounds=(lo, hi), method="bounded",
                                   options={"xatol": tol})
    tau2 = float(res.x)
    if negll(0.0) <= negll(tau2):
        tau2 = 0.0
    return max(tau2, 0.0)


def rma(yi, vi, method: str = "DL") -> RMAResult:
    yi = np.asarray(yi, dtype=float)
    vi = np.asarray(vi, dtype=float)
    k = len(yi)
    b_fe, w_fe, qe = _fe_components(yi, vi)
    df = k - 1
    qe_p = float(stats.chi2.sf(qe, df)) if df > 0 else float("nan")
    i2 = max(0.0, (qe - df) / qe) * 100.0 if qe > 0 else 0.0
    h2 = qe / df if df > 0 else float("nan")

    m = method.upper()
    if m == "FE":
        tau2 = 0.0
        weights = w_fe
        b = b_fe
        se = float(np.sqrt(1.0 / np.sum(w_fe)))
    else:
        if m == "DL":
            c = np.sum(w_fe) - np.sum(w_fe ** 2) / np.sum(w_fe)
            tau2 = max(0.0, (qe - df) / c)
        elif m == "REML":
            tau2 = _reml_tau2(yi, vi)
        else:
            raise ValueError(f"unknown method: {method}")
        weights = 1.0 / (vi + tau2)
        b = float(np.sum(weights * yi) / np.sum(weights))
        se = float(np.sqrt(1.0 / np.sum(weights)))

    if m == "REML" and tau2 > 0:
        # metafor reports I2 for REML as tau2 / (tau2 + s2), where s2 is the
        # typical within-study variance (Higgins & Thompson 2002).
        w0 = 1.0 / vi
        s2 = (k - 1) * np.sum(w0) / (np.sum(w0) ** 2 - np.sum(w0 ** 2))
        i2 = 100.0 * tau2 / (tau2 + s2)
    lo, hi = b - Z975 * se, b + Z975 * se
    p = float(2.0 * stats.norm.sf(abs(b / se)))
    return RMAResult(method=m, k=k, b=float(b), se=se, lo=lo, hi=hi, p=p,
                     tau2=float(tau2), i2=float(i2), h2=float(h2), qe=qe,
                     qe_df=df, qe_p=qe_p, weights=weights)


def loo(yi, vi, studies=None, method: str = "DL"):
    """Leave-one-out: return list of dicts with the omitted label and model."""
    yi = np.asarray(yi, dtype=float)
    vi = np.asarray(vi, dtype=float)
    n = len(yi)
    if studies is None:
        studies = [f"row_{i}" for i in range(n)]
    rows = []
    for i in range(n):
        mask = np.ones(n, dtype=bool)
        mask[i] = False
        r = rma(yi[mask], vi[mask], method=method)
        rows.append({"omitted": studies[i], "k": r.k, "percent": r.percent,
                     "lo": r.lo_pct, "hi": r.hi_pct, "p": r.p, "tau2": r.tau2,
                     "i2": r.i2, "qe": r.qe})
    return rows


@dataclass
class MetaRegressionResult:
    k: int
    tau2: float
    beta: np.ndarray
    vcov: np.ndarray
    se: np.ndarray
    z: np.ndarray
    p: np.ndarray
    qm: float
    qm_df: int
    qm_p: float

    def predict(self, x_new, level: float = 0.95):
        x_new = np.atleast_2d(np.asarray(x_new, dtype=float))
        zc = stats.norm.ppf(0.5 + level / 2.0)
        pred = x_new @ self.beta
        se = np.sqrt(np.einsum("ij,jk,ik->i", x_new, self.vcov, x_new))
        return pred, pred - zc * se, pred + zc * se


def meta_regression(yi, vi, X, mod_idx=None) -> MetaRegressionResult:
    """Mixed-effects meta-regression, REML tau2.

    X: (k, p) design matrix; first column is the intercept.
    mod_idx: column indices tested jointly by QM (default: all but intercept).
    """
    yi = np.asarray(yi, dtype=float)
    vi = np.asarray(vi, dtype=float)
    X = np.asarray(X, dtype=float)
    if X.ndim == 1:
        X = X[:, None]
    k, p = X.shape
    tau2 = _reml_tau2(yi, vi, X)
    w = 1.0 / (vi + tau2)
    XtWX = X.T @ (w[:, None] * X)
    vcov = np.linalg.inv(XtWX)
    beta = vcov @ (X.T @ (w * yi))
    se = np.sqrt(np.diag(vcov))
    z = beta / se
    pval = 2.0 * stats.norm.sf(np.abs(z))
    if mod_idx is None:
        mod_idx = list(range(1, p))
    mod_idx = list(mod_idx)
    if len(mod_idx) == 0:
        qm, qm_df, qm_p = 0.0, 0, float("nan")
    else:
        bm = beta[mod_idx]
        vm = vcov[np.ix_(mod_idx, mod_idx)]
        qm = float(bm @ np.linalg.solve(vm, bm))
        qm_df = len(mod_idx)
        qm_p = float(stats.chi2.sf(qm, qm_df))
    return MetaRegressionResult(k=k, tau2=float(tau2), beta=beta, vcov=vcov,
                                se=se, z=z, p=pval, qm=qm, qm_df=qm_df, qm_p=qm_p)


def cr2_single(yi, vi, tau2: float):
    """CR2-type small-sample correction for a model with one observation per cluster.

    Returns (beta, se_cr2, df_satt). Uses the cluster-robust sandwich with
    per-cluster adjustment A_j = (1 - h_jj)^(-1/2) and Satterthwaite df.
    """
    yi = np.asarray(yi, dtype=float)
    vi = np.asarray(vi, dtype=float)
    w = 1.0 / (vi + tau2)
    W = np.sum(w)
    b = float(np.sum(w * yi) / W)
    h = w / W                       # leverage of each singleton cluster
    a = 1.0 / np.sqrt(1.0 - h)      # CR2 adjustment
    resid = yi - b
    # variance contribution of each cluster to the sandwich
    s_j = (a * w * resid) ** 2 / W ** 2
    var_cr2 = float(np.sum(s_j))
    se = float(np.sqrt(var_cr2))
    # Satterthwaite df for the single linear contrast (Tipton & Pustejovsky)
    # df = (sum_j a_j^2)^2 / sum_j (a_j^2 * ...) -> closed form via w and h
    # Effective df from the CR2 weight matrix: nu = (tr M)^2 / tr(M^2)-style
    g = a ** 2 * w / W
    df = float(np.sum(g) ** 2 / np.sum(g ** 2))
    return b, se, df
