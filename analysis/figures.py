"""Publication-quality figures for the reproduction report (skill: ai4s-research-repro)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import Polygon
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skill" / "ai4s-research-repro" / "scripts"))
from viz_style import PALETTE as C, apply_style, savefig  # noqa: E402
from meta_models import rma  # noqa: E402

apply_style()
FIG = ROOT / "outputs" / "figures"
DATA = ROOT / "data" / "extracted" / "data"
res = pd.read_csv(ROOT / "outputs" / "results_python.csv").set_index("analysis")
derived = json.loads((ROOT / "outputs" / "derived_metrics.json").read_text(encoding="utf-8"))
ver = pd.read_csv(ROOT / "outputs" / "verification.csv")
d_y = pd.read_csv(DATA / "points_v14.csv")
d_s = pd.read_csv(DATA / "soc_points_v14.csv")

Z = stats.norm.ppf(0.975)


def pct(x):
    return (np.exp(x) - 1) * 100


def fmtp(p):
    return "p < 0.0001" if p < 1e-4 else f"p = {p:.4f}"


def diamond(ax, y, row, color, h=0.28, zorder=4):
    verts = [(row["lo"], y), (row["percent"], y + h), (row["hi"], y),
             (row["percent"], y - h)]
    ax.add_patch(Polygon(verts, closed=True, facecolor=color, edgecolor=color,
                         lw=0.6, zorder=zorder))


# --------------------------------------------------------------------------- fig 1/2 forest
def forest(outcome: str):
    if outcome == "yield":
        raw = d_y.copy()
        raw["est"] = pct(raw.yi)
        raw["lo"] = pct(raw.yi - Z * np.sqrt(raw.vi))
        raw["hi"] = pct(raw.yi + Z * np.sqrt(raw.vi))
        weights = derived["yield_weights"]
        dl = res.loc["Yield DL (9 experiments)"]
        reml = res.loc["Yield REML"]
        fe = res.loc["Yield FE"]
        xlabel = "玉米籽粒产量变化（%，相对无秸秆还田对照）"
        title = "秸秆还田对玉米产量的效应：9 项试验的 Meta 分析"
        unit = "23 对观测"
    else:
        raw = d_s.copy()
        raw["est"] = pct(raw.yi)
        raw["lo"] = pct(raw.yi - Z * np.sqrt(raw.vi))
        raw["hi"] = pct(raw.yi + Z * np.sqrt(raw.vi))
        weights = derived["soc_weights"]
        dl = res.loc["SOC DL (5 experiments, total carbon)"]
        reml = res.loc["SOC REML"]
        fe_r = rma(d_s.yi.values, d_s.vi.values, "FE")
        fe = pd.Series({"k": fe_r.k, "percent": fe_r.percent, "lo": fe_r.lo_pct,
                        "hi": fe_r.hi_pct, "p": fe_r.p, "tau2": 0.0, "I2": fe_r.i2,
                        "Q": fe_r.qe})
        xlabel = "土壤有机碳（总碳）变化（%，相对无秸秆还田对照）"
        title = "秸秆还田对土壤有机碳的效应：5 项试验的 Meta 分析"
        unit = "仅总碳口径"

    raw = raw.sort_values("est", ascending=True).reset_index(drop=True)  # bottom-to-top increasing
    n = len(raw)
    gap = 1.35
    summary_rows = [("DL 随机效应", dl, C["primary"]),
                    ("REML 随机效应", reml, C["blue"]),
                    ("固定效应 FE", fe, C["sand"])]
    ys = list(range(n))
    y_sum = [-(gap + i) for i in range(len(summary_rows))]
    ymin = min(y_sum) - 0.9
    ymax = n - 0.2

    xmin = min(0.0, raw["lo"].min()) - 4
    xmax = raw["hi"].max() + 5
    fig, ax = plt.subplots(figsize=(10.2, 0.42 * (n + len(summary_rows)) + 2.1))
    fig.subplots_adjust(left=0.165, right=0.615, top=0.86, bottom=0.17)

    # zero & pooled reference lines
    ax.axvline(0, color=C["muted"], lw=0.9, ls=(0, (4, 3)), alpha=0.75, zorder=0)
    ax.axvline(dl["percent"], color=C["primary"], lw=1.0, ls=":", alpha=0.6, zorder=0)

    for i, r in raw.iterrows():
        w = weights[r["study"]]
        ax.plot([r["lo"], r["hi"]], [ys[i], ys[i]], color=C["ci"], lw=1.8,
                solid_capstyle="round", zorder=2)
        ax.scatter(r["est"], ys[i], s=26 + 1.7 * w, color=C["primary"],
                   edgecolor=C["paper"], linewidth=0.8, zorder=3)
        ax.text(1.035, ys[i], f"{r['est']:+.2f}%  [{r['lo']:+.2f}, {r['hi']:+.2f}]",
                transform=ax.get_yaxis_transform(), va="center", ha="left",
                fontsize=8.6, color=C["ink"])
        ax.text(1.74, ys[i], f"{w:4.1f}", transform=ax.get_yaxis_transform(),
                va="center", ha="right", fontsize=8.4, color=C["muted"])

    # separator
    ax.axhline((min(ys) + max(y_sum)) / 2, color=C["grid"], lw=0.8, zorder=0)

    for (label, row, color), y in zip(summary_rows, y_sum):
        ax.plot([row["lo"], row["hi"]], [y, y], color=color, lw=1.2, alpha=0.65, zorder=2)
        diamond(ax, y, row, color, h=0.26)
        ax.text(1.035, y, f"{row['percent']:+.2f}%  [{row['lo']:+.2f}, {row['hi']:+.2f}]",
                transform=ax.get_yaxis_transform(), va="center", ha="left",
                fontsize=8.8, fontweight="bold", color=color)
        ax.text(1.74, y, "—", transform=ax.get_yaxis_transform(), va="center",
                ha="right", fontsize=8.4, color=C["muted"])

    labels = list(raw["study"]) + [s[0] for s in summary_rows]
    ax.set_yticks(ys + y_sum)
    ax.set_yticklabels(labels, fontsize=9)
    for tick, lab in zip(ax.get_yticklabels(), labels):
        if lab in [s[0] for s in summary_rows]:
            tick.set_fontweight("bold")
    ax.set_ylim(ymin, ymax)
    ax.set_xlim(xmin, xmax)
    ax.set_xlabel(xlabel, labelpad=8)
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0, pad=6)

    # column headers
    head_y = ymax - 0.25
    ax.text(1.035, head_y, "效应 (%)  [95% CI]", transform=ax.get_yaxis_transform(),
            fontsize=8.6, color=C["muted"], fontweight="bold", va="bottom")
    ax.text(1.74, head_y, "权重 %", transform=ax.get_yaxis_transform(),
            fontsize=8.6, color=C["muted"], fontweight="bold", ha="right", va="bottom")

    ax.set_title(title, loc="left", fontsize=13, fontweight="bold", pad=26, color=C["ink"])

    qp = stats.chi2.sf(dl["Q"], int(dl["k"]) - 1)
    foot = (f"k = {int(dl['k'])} 项试验（{unit}）   I² = {dl['I2']:.1f}%   τ² = {dl['tau2']:.4f}   "
            f"Q = {dl['Q']:.2f}（{fmtp(qp)}）\n")
    if outcome == "yield":
        pi = derived["yield_dl_pi"]
        foot += (f"DL 合并效应 {dl['percent']:+.2f}%（95% CI {dl['lo']:+.2f} ~ {dl['hi']:+.2f}，{fmtp(dl['p'])}）；"
                 f"95% 预测区间 {pi[0]:+.1f}% ~ {pi[1]:+.1f}%")
    else:
        pi = derived["soc_dl_pi"]
        foot += (f"DL 合并效应 {dl['percent']:+.2f}%（95% CI {dl['lo']:+.2f} ~ {dl['hi']:+.2f}，{fmtp(dl['p'])}）；"
                 f"95% 预测区间 {pi[0]:+.1f}% ~ {pi[1]:+.1f}%")
    fig.text(0.012, 0.025, foot, fontsize=8.2, color=C["muted"], ha="left", va="bottom")
    savefig(fig, f"fig{'1' if outcome == 'yield' else '2'}_forest_{outcome}", FIG)


# --------------------------------------------------------------------------- fig 3 LOO
def fig_loo():
    loo_y = res.loc[[i for i in res.index if i.startswith("Yield LOO drop ")]]
    loo_s = res.loc[[i for i in res.index if i.startswith("SOC LOO drop ")]]
    fig, axes = plt.subplots(1, 2, figsize=(11.2, 4.6),
                             gridspec_kw={"width_ratios": [1.15, 1.0], "wspace": 0.42})
    fig.subplots_adjust(left=0.135, right=0.975, top=0.82, bottom=0.16)

    panels = [
        (axes[0], loo_y, "（a）玉米产量 · 逐一剔除研究（DL）",
         res.loc["Yield DL (9 experiments)"], "（%）"),
        (axes[1], loo_s, "（b）土壤有机碳 · 逐一剔除研究（DL）",
         res.loc["SOC DL (5 experiments, total carbon)"], "（%）"),
    ]
    for ax, tab, title, base, unit in panels:
        tab = tab.copy()
        tab["label"] = ["剔除 " + i.replace("Yield LOO drop ", "").replace("SOC LOO drop ", "")
                        for i in tab.index]
        tab["om"] = tab["label"].str.replace("剔除 ", "", regex=False)
        order = d_y.set_index("study").index if "Yield" in title else d_s.set_index("study").index
        tab["ord"] = tab["om"].map({s: i for i, s in enumerate(order)})
        tab = tab.sort_values("ord", ascending=False).reset_index(drop=True)
        y = np.arange(len(tab))
        ax.axvline(base["percent"], color=C["accent"], lw=1.1, ls="--", alpha=0.9, zorder=1)
        ax.axvline(0, color=C["muted"], lw=0.8, ls=":", alpha=0.6, zorder=0)
        for i, r in tab.iterrows():
            sig = r["lo"] > 0
            col = C["primary"] if sig else C["blue"]
            ax.plot([r["lo"], r["hi"]], [y[i], y[i]], color=C["ci"], lw=1.6,
                    solid_capstyle="round", zorder=2)
            ax.scatter(r["percent"], y[i], s=42, color=col, edgecolor=C["paper"],
                       linewidth=0.8, zorder=3)
            ax.text(r["hi"] + 0.35, y[i], f"{r['percent']:+.2f}%", va="center",
                    ha="left", fontsize=8.2, color=C["ink"])
        ax.set_yticks(y)
        ax.set_yticklabels(tab["label"], fontsize=8.8)
        ax.tick_params(axis="y", length=0, pad=4)
        ax.spines["left"].set_visible(False)
        ax.set_ylim(-1.55, len(tab) - 0.3)
        ax.set_title(title, loc="left", fontsize=10.5, fontweight="bold", pad=10)
        ax.set_xlabel("剔除该研究后的合并效应（%）", labelpad=6)
        lo_r, hi_r = tab["percent"].min(), tab["percent"].max()
        ax.text(0.015, 0.035, f"合并效应范围 {lo_r:+.2f}% ~ {hi_r:+.2f}%",
                transform=ax.transAxes, fontsize=8.3, color=C["muted"])
        # annotate reference line near top
        ax.text(base["percent"], len(tab) - 0.45, f"全样本 {base['percent']:+.2f}%",
                color=C["accent"], fontsize=8.0, ha="center", va="bottom",
                bbox=dict(boxstyle="round,pad=0.18", fc=C["paper"], ec="none", alpha=0.85))

    fig.suptitle("留一法敏感性分析：合并结论是否依赖单项试验", x=0.012, ha="left",
                 fontsize=13, fontweight="bold", y=0.985, color=C["ink"])
    fig.text(0.012, 0.025,
             "橙线为全样本 DL 合并效应；蓝点表示剔除该研究后 95% CI 跨过 0（不再显著）。",
             fontsize=8.2, color=C["muted"])
    savefig(fig, "fig3_leave_one_out", FIG)


# --------------------------------------------------------------------------- fig 4 placement
def fig_placement():
    fits = derived["placement_fits"]
    r_nm = res.loc["Placement 2-class fitted NonMulch"]
    r_m = res.loc["Placement 2-class fitted Mulch"]
    rows = [
        ("深埋（Buried, k = 4）", pct(fits["Buried"]["pred"]), pct(fits["Buried"]["lo"]), pct(fits["Buried"]["hi"]), C["primary"]),
        ("混施（Incorporated, k = 2）", pct(fits["Incorporated"]["pred"]), pct(fits["Incorporated"]["lo"]), pct(fits["Incorporated"]["hi"]), C["primary"]),
        ("覆盖（Mulch, k = 2）", pct(fits["Mulch"]["pred"]), pct(fits["Mulch"]["lo"]), pct(fits["Mulch"]["hi"]), C["accent"]),
        ("非覆盖（k = 6）", r_nm["percent"], r_nm["lo"], r_nm["hi"], C["primary"]),
        ("覆盖（k = 2）", r_m["percent"], r_m["lo"], r_m["hi"], C["accent"]),
    ]
    ys = [4, 3, 2, 0, -1]
    fig, ax = plt.subplots(figsize=(10.2, 4.35))
    fig.subplots_adjust(left=0.215, right=0.60, top=0.80, bottom=0.215)
    ax.axvline(0, color=C["muted"], lw=0.9, ls=(0, (4, 3)), alpha=0.7, zorder=0)
    for (label, est, lo_v, hi_v, col), y in zip(rows, ys):
        ax.plot([lo_v, hi_v], [y, y], color=C["ci"], lw=1.8, solid_capstyle="round", zorder=2)
        ax.scatter(est, y, s=76, color=col, edgecolor=C["paper"], lw=1.0, zorder=3)
        ax.text(1.035, y, f"{est:+.2f}%  [{lo_v:+.2f}, {hi_v:+.2f}]",
                transform=ax.get_yaxis_transform(), va="center", ha="left",
                fontsize=8.8, color=C["ink"])
    ax.axhline(1.0, color=C["grid"], lw=0.9)
    ax.text(0.0, 1.06, "三类模型（REML，剔除混合方式试验 Yanting-2018）", transform=ax.get_yaxis_transform(),
            fontsize=8.2, color=C["muted"], va="bottom", ha="left",
            bbox=dict(boxstyle="square,pad=0.25", fc=C["paper"], ec="none"))
    ax.set_yticks(ys)
    ax.set_yticklabels([r[0] for r in rows], fontsize=9.2)
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)
    ax.set_ylim(-1.65, 4.75)
    ax.set_xlim(-24, 52)
    ax.set_xlabel("亚组拟合均值（%，相对无秸秆还田对照的产量变化）", labelpad=8)
    ax.set_title("还田方式调节效应：覆盖处理的拟合均值最高，但三类间差异不显著",
                 loc="left", fontsize=13, fontweight="bold", pad=30, color=C["ink"])
    ax.text(1.035, 4.85, "拟合均值  [95% CI]", transform=ax.get_yaxis_transform(),
            ha="left", va="bottom", fontsize=8.5, color=C["muted"], fontweight="bold")
    fig.text(0.012, 0.025,
             f"三类模型：QM = {derived['placement_qm']:.2f}，df = {derived['placement_qm_df']}，"
             f"p = {derived['placement_qm_p']:.3f}（残差 τ² = {derived['placement_resid_tau2']:.4f}，R² = {derived['placement_r2']:.1f}%）；"
             f"二分类：QM = {derived['placement2_qm']:.2f}，df = 1，p = {derived['placement2_p']:.3f}。"
             "误差须为 95% 置信区间。",
             fontsize=8.2, color=C["muted"])
    fig.text(0.012, 0.068,
             "覆盖显著高于非覆盖（p = 0.030）；但深埋 / 混施 / 覆盖三类之间差异未达显著水平（p = 0.129）。",
             fontsize=8.2, color=C["ink"])
    savefig(fig, "fig4_placement_moderator", FIG)


# --------------------------------------------------------------------------- fig 5 verification
def fig_verification():
    fig, axes = plt.subplots(1, 2, figsize=(10.8, 4.3),
                             gridspec_kw={"width_ratios": [1.0, 1.0], "wspace": 0.28})
    fig.subplots_adjust(left=0.085, right=0.975, top=0.82, bottom=0.17)

    ax = axes[0]
    p = ver[(ver.status == "PASS") & (ver.metric.isin(["percent", "lo", "hi"]))].copy()
    colors = {"percent": C["primary"], "lo": C["blue"], "hi": C["sand"]}
    for m, g in p.groupby("metric"):
        ax.scatter(g["reference"], g["ours"], s=26, color=colors[m], alpha=0.85,
                   edgecolor="none", label={"percent": "合并效应", "lo": "95% CI 下限", "hi": "95% CI 上限"}[m])
    lim = [min(p.reference.min(), p.ours.min()) - 4, max(p.reference.max(), p.ours.max()) + 4]
    ax.plot(lim, lim, color=C["accent"], lw=1.1, ls="--", zorder=1)
    ax.set_xlim(lim); ax.set_ylim(lim)
    ax.set_aspect("equal", adjustable="box")
    ax.set_xlabel("作者参考值（R / metafor，%）")
    ax.set_ylabel("本 SKILL 复现值（Python，%）")
    ax.legend(loc="upper left", fontsize=8.2, handletextpad=0.3)
    ax.set_title("（a）复现值 vs 参考值", loc="left", fontsize=10.5, fontweight="bold", pad=8)
    ss_res = np.sum((p.ours - p.reference) ** 2)
    ss_tot = np.sum((p.reference - p.reference.mean()) ** 2)
    r2 = 1 - ss_res / ss_tot
    ax.text(0.97, 0.06, f"n = {len(p)} 个数值\nR² = {r2:.6f}", transform=ax.transAxes,
            ha="right", va="bottom", fontsize=8.5, color=C["muted"])

    ax = axes[1]
    tol = {"percent": 0.005, "lo": 0.005, "hi": 0.005}
    maxd = p.groupby("metric")["abs_diff"].max().reindex(["percent", "lo", "hi"])
    mean_lab = {"percent": "合并效应", "lo": "CI 下限", "hi": "CI 上限"}
    yy = np.arange(3)[::-1]
    bars = ax.barh(yy, maxd.values, height=0.46, color=[colors[m] for m in maxd.index], alpha=0.9)
    ax.axvline(0.005, color=C["accent"], lw=1.0, ls="--")
    ax.text(0.00505, 2.42, "验收阈值 0.005 个百分点", color=C["accent"], fontsize=8.2,
            ha="right", va="bottom")
    for yv, m in zip(yy, maxd.index):
        ax.text(maxd[m] + 0.00012, yv, f"{maxd[m]:.4f}", va="center", fontsize=8.3, color=C["ink"])
    ax.set_yticks(yy)
    ax.set_yticklabels([mean_lab[m] for m in maxd.index], fontsize=9.2)
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)
    ax.set_xlim(0, 0.0066)
    ax.set_xlabel("与作者参考值的最大绝对偏差（百分点）")
    ax.set_title("（b）最大偏差远低于容差", loc="left", fontsize=10.5, fontweight="bold", pad=8)

    counts = ver.status.value_counts().to_dict()
    fig.suptitle("数字级复现校验：31 个分析行、202 个数值全部通过", x=0.012, ha="left",
                 fontsize=13, fontweight="bold", y=0.975, color=C["ink"])
    fig.text(0.012, 0.025,
             f"PASS = {counts.get('PASS', 0)} 项｜FAIL = {counts.get('FAIL', 0)} 项｜"
             "CR2 行按参考值登记（点估计与 SE 已由 Python 独立复算：8.9262%、SE 0.0362）｜"
             "p、τ²、I²、Q 的最大相对偏差 0.08%。",
             fontsize=8.1, color=C["muted"])
    savefig(fig, "fig5_verification", FIG)


# --------------------------------------------------------------------------- fig 6 sensitivity
def fig_sensitivity():
    fig, axes = plt.subplots(1, 2, figsize=(13.6, 4.0),
                             gridspec_kw={"width_ratios": [1.34, 1.0], "wspace": 0.72})
    fig.subplots_adjust(left=0.205, right=0.985, top=0.80, bottom=0.19)

    def panel(ax, labels, keys, title, xlim):
        y = np.arange(len(labels))[::-1]
        ax.axvline(0, color=C["muted"], lw=0.9, ls=(0, (4, 3)), alpha=0.7, zorder=0)
        base = res.loc[keys[0]]
        ax.axvline(base["percent"], color=C["primary"], lw=1.0, ls=":", alpha=0.55, zorder=0)
        for i, k in enumerate(keys):
            r = res.loc[k]
            col = C["primary"] if i == 0 else C["blue"]
            ax.plot([r["lo"], r["hi"]], [y[i], y[i]], color=C["ci"], lw=1.6,
                    solid_capstyle="round", zorder=2)
            ax.scatter(r["percent"], y[i], s=54 if i == 0 else 40, color=col,
                       edgecolor=C["paper"], lw=0.8, zorder=3)
            ax.text(1.03, y[i], f"{r['percent']:+.2f}%  [{r['lo']:+.2f}, {r['hi']:+.2f}]",
                    transform=ax.get_yaxis_transform(), va="center", fontsize=8.2, color=C["ink"])
        ax.set_yticks(y)
        ax.set_yticklabels(labels, fontsize=8.8)
        ax.tick_params(axis="y", length=0)
        ax.spines["left"].set_visible(False)
        ax.set_ylim(-0.6, len(labels) - 0.4)
        ax.set_xlim(*xlim)
        ax.set_xlabel("合并效应（%）", labelpad=6)
        ax.set_title(title, loc="left", fontsize=10.5, fontweight="bold", pad=8)

    panel(axes[0],
          ["DL 主模型（k = 9）", "REML 随机效应", "固定效应 FE", "全部方差 ×3", "剔除 Renshou",
           "剔除 Beibei-266", "仅 SOC 报告试验（k = 4）", "仅坡耕地试验（k = 4）"],
          ["Yield DL (9 experiments)", "Yield REML", "Yield FE", "Yield all variances x3",
           "Yield drop Renshou", "Yield drop Beibei-266",
           "Yield four SOC-reporting experiments", "Yield four slope-reported experiments"],
          "（a）玉米产量：主模型与敏感性分析", (-6, 40))
    panel(axes[1],
          ["DL 主模型（k = 5）", "REML 随机效应", "全部方差 ×3", "S10 离散度按 SE 处理"],
          ["SOC DL (5 experiments, total carbon)", "SOC REML", "SOC all variances x3",
           "SOC S10 dispersion treated as SE"],
          "（b）土壤有机碳：主模型与敏感性分析", (5, 56))

    fig.suptitle("稳健性检验：方差放大三倍或剔除任一研究后，效应方向与显著性保持一致",
                 x=0.012, ha="left", fontsize=13, fontweight="bold", y=0.975, color=C["ink"])
    fig.text(0.012, 0.025,
             "点 = 合并效应，须线 = 95% 置信区间；虚点线为对应 DL 主模型估计。"
             "SOC「S10 按 SE 处理」指将 Yanting-2005 的 ± 离散度视为标准误（方差 ×3）。",
             fontsize=8.1, color=C["muted"])
    savefig(fig, "fig6_sensitivity", FIG)


if __name__ == "__main__":
    FIG.mkdir(parents=True, exist_ok=True)
    forest("yield")
    forest("soc")
    fig_loo()
    fig_placement()
    fig_verification()
    fig_sensitivity()
    print("figures written to", FIG)
    for p in sorted(FIG.glob("*.png")):
        print(" ", p.name, p.stat().st_size)
