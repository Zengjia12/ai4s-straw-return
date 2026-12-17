"""Row-by-row comparison of reproduced results against the author's reference output."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd


DEFAULT_TOL = {
    "percent": {"abs": 0.005, "rel": 0.005},
    "lo": {"abs": 0.005, "rel": 0.005},
    "hi": {"abs": 0.005, "rel": 0.005},
    "p": {"abs": 5e-4, "rel": 0.01},
    "tau2": {"abs": 1e-6, "rel": 0.01},
    "I2": {"abs": 1e-6, "rel": 0.01},
    "Q": {"abs": 1e-6, "rel": 0.01},
}


def _is_missing(v) -> bool:
    if v is None:
        return True
    if isinstance(v, float) and np.isnan(v):
        return True
    return str(v).strip().upper() in {"", "NA", "NAN", "NONE"}


def compare_tables(our_path, ref_path, key: str = "analysis",
                   tol: dict | None = None, out_dir=None, suffix: str = "") -> dict:
    """Compare reproduced table against reference; returns a summary dict.

    Columns compared: percent, lo, hi, p, tau2, I2, Q (whichever exist in both).
    Rows matched on `key`; rows present only in reference are reported as
    reference-only (not counted as PASS).
    """
    tol = tol or DEFAULT_TOL
    ours = pd.read_csv(our_path)
    ref = pd.read_csv(ref_path)
    ours_keys = set(ours[key])
    detail = []
    counts = {"PASS": 0, "WARN": 0, "FAIL": 0, "REF_ONLY": 0}
    for _, r in ref.iterrows():
        label = r[key]
        if label not in ours_keys:
            detail.append({"analysis": label, "metric": "-", "ours": np.nan,
                           "reference": np.nan, "abs_diff": np.nan,
                           "rel_diff": np.nan, "status": "REF_ONLY"})
            counts["REF_ONLY"] += 1
            continue
        o = ours.loc[ours[key] == label].iloc[0]
        if "source" in ours.columns and str(o.get("source", "")).strip() == "reference-only":
            detail.append({"analysis": label, "metric": "-", "ours": np.nan,
                           "reference": np.nan, "abs_diff": np.nan,
                           "rel_diff": np.nan, "status": "REF_ONLY"})
            counts["REF_ONLY"] += 1
            continue
        for col, t in tol.items():
            if col not in ref.columns or col not in ours.columns:
                continue
            rv, ov = r[col], o[col]
            if _is_missing(rv) or _is_missing(ov):
                continue
            rv, ov = float(rv), float(ov)
            ad = abs(ov - rv)
            rd = ad / abs(rv) if rv != 0 else ad
            ok_abs = ad <= t["abs"]
            ok_rel = rd <= t["rel"]
            status = "PASS" if (ok_abs or ok_rel) else "FAIL"
            counts[status] += 1
            detail.append({"analysis": label, "metric": col, "ours": ov,
                           "reference": rv, "abs_diff": ad, "rel_diff": rd,
                           "status": status})
    det = pd.DataFrame(detail)
    worst = (det.loc[det["status"] == "FAIL"].sort_values("abs_diff", ascending=False)
             .head(10).to_dict("records")) if (det["status"] == "FAIL").any() else []
    summary = {"n_reference_rows": int(len(ref)),
               "n_reproduced_rows": int(len(ours)),
               "counts": counts,
               "worst_failures": worst}
    if out_dir is not None:
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        det.to_csv(out / f"verification{suffix}.csv", index=False,
                   encoding="utf-8-sig", float_format="%.10g")
        (out / f"verification_summary{suffix}.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary
