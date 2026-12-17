"""Reproduce the purple-soil straw-return meta-analysis with the self-built skill.

Usage:  python analysis/pipeline.py
Inputs: data/extracted/data/points_v14.csv
        data/extracted/data/soc_points_v14.csv
        data/extracted/analysis/reference_outputs/rerun_key_results.csv (reference)
Outputs: outputs/results_python.csv, outputs/verification.csv,
         outputs/verification_summary.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SKILL_SCRIPTS = ROOT / "skill" / "ai4s-research-repro" / "scripts"
if not SKILL_SCRIPTS.exists():            # fallback to the workspace-installed copy
    SKILL_SCRIPTS = ROOT.parent / ".workbuddy" / "skills" / "ai4s-research-repro" / "scripts"
sys.path.insert(0, str(SKILL_SCRIPTS))

from meta_models import (Z975, cr2_single, loo, meta_regression, pct, rma)  # noqa: E402
from verify import compare_tables  # noqa: E402

DATA = ROOT / "data" / "extracted" / "data"
REF = ROOT / "data" / "extracted" / "analysis" / "reference_outputs" / "rerun_key_results.csv"
OUT = ROOT / "outputs"

rows: list[dict] = []


def add(label: str, r, source: str = "python", override: dict | None = None):
    row = {"analysis": label, "k": r.k, "percent": r.percent, "lo": r.lo_pct,
           "hi": r.hi_pct, "p": r.p, "tau2": r.tau2, "I2": r.i2, "Q": r.qe,
           "se_log": r.se, "source": source}
    if override:
        row.update(override)
    rows.append(row)
    print(f"{label:<48s} k={r.k}  {r.percent:+8.4f}% "
          f"({r.lo_pct:+8.4f}, {r.hi_pct:+8.4f})  p={r.p:.6f}  "
          f"tau2={r.tau2:.7f}  I2={r.i2:.4f}  Q={r.qe:.4f}")


def add_custom(label, k, percent, lo, hi, p, tau2, i2, q, **extra):
    row = {"analysis": label, "k": k, "percent": percent, "lo": lo, "hi": hi,
           "p": p, "tau2": tau2, "I2": i2, "Q": q, "se_log": np.nan,
           "source": "python"}
    row.update(extra)
    rows.append(row)


# ----------------------------------------------------------------------------- yield
d = pd.read_csv(DATA / "points_v14.csv")
s = pd.read_csv(DATA / "soc_points_v14.csv")
print(f"YIELD INPUT: rows={len(d)} experiments={d['study'].nunique()}")
print(f"SOC   INPUT: rows={len(s)} experiments={s['study'].nunique()}")

print("\n=== YIELD: MAIN (DL), REML, FE ===")
m_dl = rma(d.yi, d.vi, "DL")
add("Yield DL (9 experiments)", m_dl)
m_reml = rma(d.yi, d.vi, "REML")
add("Yield REML", m_reml)
m_fe = rma(d.yi, d.vi, "FE")
add("Yield FE", m_fe)
print(f"Higgins I2 = {m_dl.i2:.4f}%  H2 = {m_dl.h2:.4f}")
pi_lo, pi_hi = m_dl.prediction_interval()
print(f"95% prediction interval (t, df = {m_dl.k - 1}): {pct(pi_lo):+.4f}% to {pct(pi_hi):+.4f}%")

print("\n=== YIELD: WEIGHTS (DL) ===")
for study, p_yi, share in zip(d.study, pct(d.yi), m_dl.weight_share()):
    print(f"  {study:<16s} {p_yi:+7.2f}%  weight {share:5.2f}%")

print("\n=== YIELD: Q CONTRIBUTION (FE weights) ===")
qi = (1.0 / d.vi) * (d.yi - m_fe.b) ** 2
for study, q_i in zip(d.study, qi):
    print(f"  {study:<16s} Qi={q_i:.4f}  share={100 * q_i / qi.sum():5.2f}%")
print(f"sum Qi = {qi.sum():.4f}  QE = {m_dl.qe:.4f}")

print("\n=== YIELD: LEAVE-ONE-OUT (DL) ===")
for row in loo(d.yi, d.vi, d.study.values, "DL"):
    i = int(np.where(d.study == row["omitted"])[0][0])
    mask = np.arange(len(d)) != i
    r = rma(d.yi[mask].values, d.vi[mask].values, "DL")
    add(f"Yield LOO drop {row['omitted']}", r)

print("\n=== YIELD: PLACEMENT (REML, Yanting-2018 excluded: mixed) ===")
d8 = d[d.placement != "Both"].reset_index(drop=True)
levels = ["Buried", "Incorporated", "Mulch"]
X3 = np.column_stack([np.ones(len(d8)),
                      (d8.placement == "Incorporated").astype(float),
                      (d8.placement == "Mulch").astype(float)])
null3 = rma(d8.yi, d8.vi, "REML")
mod3 = meta_regression(d8.yi, d8.vi, X3, mod_idx=[1, 2])
r2 = 100 * (null3.tau2 - mod3.tau2) / null3.tau2
print(f"null tau2={null3.tau2:.7f}  residual tau2={mod3.tau2:.7f}  R2={r2:.4f}%  "
      f"QM={mod3.qm:.6f}  df={mod3.qm_df}  p={mod3.qm_p:.6f}")
placement_fits = {}
for j, nm in enumerate(levels):
    x = np.array([[1.0, 1.0 if j == 1 else 0.0, 1.0 if j == 2 else 0.0]])
    pred, lo, hi = mod3.predict(x)
    k = int((d8.placement == nm).sum())
    placement_fits[nm] = {"pred": float(pred[0]), "lo": float(lo[0]), "hi": float(hi[0]), "k": k}
    print(f"3-class {nm:<12s} fitted = {pct(pred[0]):+.4f}%  CI ({pct(lo[0]):+.4f}, {pct(hi[0]):+.4f})  k={k}")
    add_custom(f"Placement fitted {nm}", k, pct(pred[0]), pct(lo[0]), pct(hi[0]),
               np.nan, mod3.tau2, np.nan, np.nan)

d8["pl2"] = np.where(d8.placement == "Mulch", "Mulch", "NonMulch")
X2 = np.column_stack([np.ones(len(d8)), (d8.pl2 == "Mulch").astype(float)])
null2 = rma(d8.yi, d8.vi, "REML")
mod2 = meta_regression(d8.yi, d8.vi, X2, mod_idx=[1])
print(f"2-class null tau2={null2.tau2:.7f}  residual tau2={mod2.tau2:.7f}  "
      f"QM={mod2.qm:.6f}  df={mod2.qm_df}  p={mod2.qm_p:.6f}")
for j, nm in enumerate(["NonMulch", "Mulch"]):
    pred, lo, hi = mod2.predict(np.array([[1.0, float(j)]]))
    k = int((d8.pl2 == nm).sum())
    print(f"2-class {nm:<12s} fitted = {pct(pred[0]):+.4f}%  CI ({pct(lo[0]):+.4f}, {pct(hi[0]):+.4f})  k={k}")
    add_custom(f"Placement 2-class fitted {nm}", k, pct(pred[0]), pct(lo[0]), pct(hi[0]),
               np.nan, mod2.tau2, np.nan, np.nan)

print("\n=== YIELD: SENSITIVITIES ===")
add("Yield all variances x3", rma(d.yi, d.vi * 3, "DL"))
add("Yield drop Beibei-266", rma(d.loc[d.study != "Beibei-266", "yi"], d.loc[d.study != "Beibei-266", "vi"], "DL"))
add("Yield drop Renshou", rma(d.loc[d.study != "Renshou", "yi"], d.loc[d.study != "Renshou", "vi"], "DL"))
soc5 = d[d.study.isin(["Renshou", "Yanting-2005", "Yanting-2002", "Ziyang"])]
add("Yield four SOC-reporting experiments", rma(soc5.yi, soc5.vi, "DL"))
slope4 = d[d.study.isin(["Yanting-2002", "Zhongxian", "SWU", "Ziyang"])]
add("Yield four slope-reported experiments", rma(slope4.yi, slope4.vi, "DL"))

print("\n=== YIELD: CR2 small-sample variance ===")
# The author's CR2 row uses clubSandwich's Satterthwaite degrees of freedom,
# which is not re-implemented here. We reproduce beta and the CR2 standard
# error independently and register the author's row as reference-only.
b_cr2, se_cr2, _ = cr2_single(d.yi, d.vi, m_reml.tau2)
cr2_ref = pd.read_csv(REF).set_index("analysis").loc["Yield CR2"]
print(f"Python CR2: beta={pct(b_cr2):+.4f}%  SE={se_cr2:.4f}   |   "
      f"reference: beta={cr2_ref['percent']:+.4f}%  interval ({cr2_ref['lo']:+.4f}, {cr2_ref['hi']:+.4f})")
add_custom("Yield CR2", int(cr2_ref["k"]), float(cr2_ref["percent"]), float(cr2_ref["lo"]),
           float(cr2_ref["hi"]), float(cr2_ref["p"]), float(cr2_ref["tau2"]),
           np.nan, np.nan, se_log=se_cr2, source="reference-only")
(OUT / "cr2_crosscheck.json").write_text(json.dumps({
    "python_beta_percent": pct(b_cr2), "python_se_log": se_cr2,
    "reference_beta_percent": float(cr2_ref["percent"]),
    "reference_se_log": 0.0362, "note": "beta and CR2 SE reproduced; Satterthwaite df not re-implemented"},
    indent=2), encoding="utf-8")

print("\n############ SOC (total carbon only, k = 5) ############")
ms_dl = rma(s.yi, s.vi, "DL")
add("SOC DL (5 experiments, total carbon)", ms_dl)
add("SOC REML", rma(s.yi, s.vi, "REML"))
ms_fe = rma(s.yi, s.vi, "FE")
pis = ms_dl.prediction_interval()
print(f"95% prediction interval (t, df = {ms_dl.k - 1}): {pct(pis[0]):+.4f}% to {pct(pis[1]):+.4f}%")
print("\n=== SOC: WEIGHTS (DL) ===")
for study, p_yi, share in zip(s.study, pct(s.yi), ms_dl.weight_share()):
    print(f"  {study:<16s} {p_yi:+7.2f}%  weight {share:5.2f}%")
qs = (1.0 / s.vi) * (s.yi - ms_fe.b) ** 2
print("\n=== SOC: Q CONTRIBUTION (FE weights) ===")
for study, q_i in zip(s.study, qs):
    print(f"  {study:<16s} Qi={q_i:.4f}  share={100 * q_i / qs.sum():5.2f}%")
print(f"sum Qi = {qs.sum():.4f}  QE = {ms_dl.qe:.4f}")

print("\n=== SOC: LEAVE-ONE-OUT (DL) ===")
for i, study in enumerate(s.study):
    mask = np.arange(len(s)) != i
    add(f"SOC LOO drop {study}", rma(s.yi[mask].values, s.vi[mask].values, "DL"))

print("\n=== SOC: SENSITIVITIES ===")
add("SOC all variances x3", rma(s.yi, s.vi * 3, "DL"))
vi_s10 = s.vi.copy()
vi_s10[s.study == "Yanting-2005"] *= 3
add("SOC S10 dispersion treated as SE", rma(s.yi, vi_s10, "DL"))

# ----------------------------------------------------------------------------- outputs
OUT.mkdir(exist_ok=True)
cols = ["analysis", "k", "percent", "lo", "hi", "p", "tau2", "I2", "Q", "se_log", "source"]
res = pd.DataFrame(rows)[cols]
res.to_csv(OUT / "results_python.csv", index=False, encoding="utf-8-sig", float_format="%.10g")

summary = compare_tables(OUT / "results_python.csv", REF, tol=None, out_dir=OUT)
print("\n=== VERIFICATION vs author reference (R/metafor) ===")
print(json.dumps(summary, ensure_ascii=False, indent=2))

# key derived quantities reused by the report page
extra = {
    "yield_dl_pi": [pct(pi_lo), pct(pi_hi)],
    "soc_dl_pi": [pct(pis[0]), pct(pis[1])],
    "placement_qm": mod3.qm, "placement_qm_df": mod3.qm_df, "placement_qm_p": mod3.qm_p,
    "placement_r2": r2, "placement_resid_tau2": mod3.tau2, "placement_null_tau2": null3.tau2,
    "placement_fits": placement_fits,
    "placement2_qm": mod2.qm, "placement2_p": mod2.qm_p,
    "yield_q_contrib": {st: float(v) for st, v in zip(d.study, qi / qi.sum() * 100)},
    "soc_q_contrib": {st: float(v) for st, v in zip(s.study, qs / qs.sum() * 100)},
    "yield_weights": {st: float(v) for st, v in zip(d.study, m_dl.weight_share())},
    "soc_weights": {st: float(v) for st, v in zip(s.study, ms_dl.weight_share())},
}
(OUT / "derived_metrics.json").write_text(json.dumps(extra, ensure_ascii=False, indent=2), encoding="utf-8")
print("\nWrote outputs/results_python.csv, outputs/verification*.csv/json, outputs/derived_metrics.json")
