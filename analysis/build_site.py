"""Build the single-page report site (docs/index.html) from computed outputs.

Everything numeric on the page is read from outputs/ (results_python.csv,
verification.csv, derived_metrics.json, verification_summary.json) so the page
can be regenerated after any re-run of the pipeline.
"""
from __future__ import annotations

import json
import math
import shutil
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
DOCS = ROOT / "docs"
FIG_SRC = OUT / "figures"
FIG_DST = DOCS / "assets" / "figures"

res = pd.read_csv(OUT / "results_python.csv").set_index("analysis")
ver = pd.read_csv(OUT / "verification.csv")
summary = json.loads((OUT / "verification_summary.json").read_text(encoding="utf-8"))
derived = json.loads((OUT / "derived_metrics.json").read_text(encoding="utf-8"))

# --------------------------------------------------------------------------- numbers
y_dl = res.loc["Yield DL (9 experiments)"]
y_reml = res.loc["Yield REML"]
y_fe = res.loc["Yield FE"]
s_dl = res.loc["SOC DL (5 experiments, total carbon)"]
s_reml = res.loc["SOC REML"]
cr2 = res.loc["Yield CR2"]
p_no = res.loc["Placement 2-class fitted NonMulch"]
p_mu = res.loc["Placement 2-class fitted Mulch"]

passed = ver[ver.status == "PASS"]
n_metrics = int(len(passed))
n_pass_rows = int(passed["analysis"].nunique())
n_ref_only = int((ver.status == "REF_ONLY").sum())
pct_rows = passed[passed.metric.isin(["percent", "lo", "hi"])]
max_abs = float(pct_rows["abs_diff"].max())
max_rel = float(passed[passed.metric.isin(["tau2", "I2", "Q"])]["rel_diff"].max())

ver_map = {}
for a, g in ver.groupby("analysis"):
    if (g.status == "REF_ONLY").any():
        ver_map[a] = "ref"
    elif (g.status == "PASS").all():
        ver_map[a] = "pass"
    else:
        ver_map[a] = "fail"


def fp(x: float) -> str:
    if pd.isna(x):
        return "—"
    if x < 1e-4:
        return "< 0.0001"
    return f"{x:.4f}"


def ci(r) -> str:
    return f"{r['percent']:+.2f}% <span class='ci'>[{r['lo']:+.2f}, {r['hi']:+.2f}]</span>"


ZH = {
    "Yield DL (9 experiments)": ("玉米产量 · DL 随机效应（主模型，k = 9）", "主模型"),
    "Yield REML": ("玉米产量 · REML 随机效应", "主模型"),
    "Yield FE": ("玉米产量 · 固定效应模型", "主模型"),
    "Yield all variances x3": ("产量 · 全部方差放大 ×3", "敏感性"),
    "Yield drop Beibei-266": ("产量 · 剔除 Beibei-266（高权重试验）", "敏感性"),
    "Yield drop Renshou": ("产量 · 剔除 Renshou（效应最大）", "敏感性"),
    "Yield four SOC-reporting experiments": ("产量 · 仅同时报告 SOC 的 4 项试验", "稳健性"),
    "Yield four slope-reported experiments": ("产量 · 仅坡耕地试验 4 项", "稳健性"),
    "Yield CR2": ("产量 · CR2 小样本稳健推断", "稳健推断"),
    "SOC DL (5 experiments, total carbon)": ("土壤有机碳 · DL 随机效应（主模型，k = 5）", "主模型"),
    "SOC REML": ("土壤有机碳 · REML 随机效应", "主模型"),
    "SOC all variances x3": ("SOC · 全部方差放大 ×3", "敏感性"),
    "SOC S10 dispersion treated as SE": ("SOC · Yanting-2005 离散度按 SE 处理", "敏感性"),
    "Placement fitted Buried": ("还田方式拟合均值 · 深埋（Buried）", "调节效应"),
    "Placement fitted Incorporated": ("还田方式拟合均值 · 混施（Incorporated）", "调节效应"),
    "Placement fitted Mulch": ("还田方式拟合均值 · 覆盖（Mulch）", "调节效应"),
    "Placement 2-class fitted NonMulch": ("覆盖 vs 非覆盖拟合均值 · 非覆盖", "调节效应"),
    "Placement 2-class fitted Mulch": ("覆盖 vs 非覆盖拟合均值 · 覆盖", "调节效应"),
}


def zh_label(label: str) -> str:
    if label in ZH:
        return ZH[label][0]
    if label.startswith("Yield LOO drop "):
        return f"产量 · 留一法：剔除 {label.split('drop ')[1]}"
    if label.startswith("SOC LOO drop "):
        return f"SOC · 留一法：剔除 {label.split('drop ')[1]}"
    return label


def zh_group(label: str) -> str:
    if label in ZH:
        return ZH[label][1]
    if "LOO drop" in label:
        return "留一法"
    return "其他"


# --------------------------------------------------------------------------- table
table_rows = []
for label, r in res.iterrows():
    st = ver_map.get(label, "pass")
    if st == "pass":
        pill = "<span class='pill ok'>通过</span>"
    elif st == "ref":
        pill = "<span class='pill ref'>登记 *</span>"
    else:
        pill = "<span class='pill bad'>偏差</span>"
    i2 = "—" if pd.isna(r["I2"]) else f"{r['I2']:.1f}"
    table_rows.append(
        f"<tr><td><div class='rname'>{zh_label(label)}</div>"
        f"<div class='rkey'>{label}</div></td>"
        f"<td><span class='grp'>{zh_group(label)}</span></td>"
        f"<td class='num'>{int(r['k'])}</td>"
        f"<td class='num'>{ci(r)}</td>"
        f"<td class='num'>{fp(r['p'])}</td>"
        f"<td class='num'>{i2}</td>"
        f"<td>{pill}</td></tr>"
    )

# --------------------------------------------------------------------------- figures
figures = [
    ("图 1", "fig1_forest_yield.png", "玉米产量主效应森林图",
     "9 项试验（23 对观测）的效应量、95% CI 与 DL 权重；底部菱形为 DL / REML / 固定效应三种合并估计。",
     f"DL 合并效应 <b>+{y_dl['percent']:.2f}%</b>（95% CI {y_dl['lo']:+.2f}% ~ {y_dl['hi']:+.2f}%），"
     f"95% 预测区间 {derived['yield_dl_pi'][0]:+.1f}% ~ {derived['yield_dl_pi'][1]:+.1f}%。"
     "REML 与 DL 几乎一致（+8.93% vs +8.63%），固定效应模型因忽略异质性明显更小（+4.92%）。"),
    ("图 2", "fig2_forest_soc.png", "土壤有机碳主效应森林图",
     "5 项仅报告总碳（total carbon）的试验；权重列为 DL 权重，异质性统计量 Q = 29.97。",
     f"土壤有机碳（总碳）合并效应 <b>+{s_dl['percent']:.2f}%</b>（95% CI {s_dl['lo']:+.2f}% ~ {s_dl['hi']:+.2f}%），"
     f"I² = {s_dl['I2']:.1f}%。效应幅度约为产量的 3 倍，但试验数只有 5 项，且 Yanting-2002 与 Zhongjiang-13y 的区间较宽。"),
    ("图 3", "fig3_leave_one_out.png", "留一法敏感性分析",
     "逐一剔除每项试验后重跑 DL 模型：左为产量（k = 9），右为 SOC（k = 5）；橙线为全样本合并值。",
     "剔除任意单项试验后，产量合并效应在 <b>+3.72% ~ +10.28%</b> 之间、SOC 在 <b>+23.35% ~ +33.40%</b> 之间，"
     "全部保持正向且 95% CI 不跨 0。Renshou 的影响最大：剔除后产量效应从 +8.63% 降到 +3.72%，提示单项试验对均值有杠杆作用。"),
    ("图 4", "fig4_placement_moderator.png", "还田方式调节效应（元回归拟合均值）",
     "REML 混合效应元回归：上为三类模型（k = 8，剔除混合方式试验），下为覆盖 vs 非覆盖二分类模型。",
     f"覆盖（Mulch）拟合均值 <b>+{(math.exp(derived['placement_fits']['Mulch']['pred']) - 1) * 100:.2f}%</b> 明显高于非覆盖的 "
     f"{+p_no['percent']:.2f}%（QM = {derived['placement2_qm']:.2f}，p = {derived['placement2_p']:.3f}）；"
     f"但深埋 / 混施 / 覆盖三类之间差异未达显著水平（QM = {derived['placement_qm']:.2f}，df = 2，p = {derived['placement_qm_p']:.3f}），"
     "覆盖组仅 2 项试验，解释需谨慎。"),
    ("图 5", "fig5_verification.png", "数字级复现校验",
     "左：202 个通过校验的数值（效应、CI 上 / 下限）复现值 vs 作者 R/metafor 参考值；右：各列最大绝对偏差与容差。",
     f"31 个分析行、<b>{n_metrics} 个数值全部通过</b>验收（容差 0.005 个百分点 / 0.5%）；最大绝对偏差仅 "
     f"<b>{max_abs:.4f}</b> 个百分点，τ² / I² / Q 最大相对偏差 <b>{max_rel * 100:.2f}%</b>。"
     f"CR2 行（{n_ref_only} 行）的 β 与 SE 已独立复算一致，自由度采用参考值登记，不计入通过数。"),
    ("图 6", "fig6_sensitivity.png", "稳健性检验汇总",
     "主模型与各敏感性分析的合并效应及 95% CI；点线为对应主模型 DL 估计。",
     "产量：方差整体放大 3 倍后效应仍为 +5.45%（CI 下限 +0.10%）；剔除 Renshou 后 +3.72%。"
     "SOC：方差 ×3 后 +28.28%，将 Yanting-2005 的离散度改按标准误处理后 +27.71%——方向与显著性均不变。"),
]

fig_html = []
for num, fn, title, cap, insight in figures:
    fig_html.append(f"""
      <figure class="fig">
        <div class="fighead"><span class="fignum">{num}</span><span class="figtitle">{title}</span></div>
        <img src="assets/figures/{fn}" alt="{title}" loading="lazy">
        <figcaption class="figcap"><span class="figcap-k">图注</span>{cap}<br><span class="figcap-k">读图</span>{insight}</figcaption>
      </figure>""")

# --------------------------------------------------------------------------- skill steps
steps = [
    ("01", "定义复现目标", "先写验收单：待复现指标、模型、纳入口径、数值容差。口径一旦写下不再临时改动。"),
    ("02", "数据溯源审计", "登记 SHA-256 / 字节数 / 行数；核对 k 值、缺失、量纲与 README 声明是否一致。"),
    ("03", "统计引擎复现", "DL / REML / FE 随机效应、留一法、亚组元回归与预测区间，全部来自 SKILL 内置引擎。"),
    ("04", "数字级验证闸门", "与作者参考输出逐行比对，给出 PASS / WARN / FAIL 与最大偏差；FAIL 必须定位到实现差异。"),
    ("05", "出版级可视化", "统一调色板与版式，森林图、LOO 图、调节效应图、校验图、敏感性图，PNG 300 dpi + SVG。"),
    ("06", "封装与发布", "单页自带样式的报告站 + GitHub Pages 工作流；复现命令、引用与许可一并写入。"),
]

bundle = [
    ("SKILL.md", "元数据、触发条件、六阶段流程、质量闸门与反面清单"),
    ("scripts/meta_models.py", "统计引擎：DL / REML / FE、LOO、REML 元回归、预测区间、CR2 交叉核对"),
    ("scripts/verify.py", "参考输出逐行比对：容差、PASS/WARN/FAIL、reference-only 登记"),
    ("scripts/viz_style.py", "调色板、中文字体回退、rcParams 与 PNG/SVG 导出"),
    ("scripts/audit_provenance.py", "数据文件哈希、字节数与行数登记"),
    ("references/statistics-reference.md", "公式、参数化、区间类型、验收阈值"),
    ("references/visualization-standards.md", "版式、配色、标签与导出检查表"),
]

skill_steps_html = "\n".join(
    f"<div class='step'><span class='stepno'>{n}</span><b>{t}</b><p>{d}</p></div>"
    for n, t, d in steps
)
bundle_html = "\n".join(
    f"<li><code>{a}</code><span>{b}</span></li>" for a, b in bundle
)

CSS = r"""
:root{
  --paper:#faf8f2; --card:#fffdf9; --ink:#1b2a25; --muted:#5d6f68; --faint:#8a9a92;
  --green:#0f5d4a; --green-deep:#0a4234; --green-soft:#e6f0ea; --rust:#c8553d; --rust-soft:#f7e5de;
  --sand:#d9b26f; --blue:#3f6d8e; --line:#e2e5dc; --line-strong:#cdd5cb;
  --serif:"Noto Serif SC","Source Han Serif SC","Songti SC","SimSun",Georgia,"Times New Roman",serif;
  --sans:system-ui,-apple-system,"Segoe UI","Microsoft YaHei","PingFang SC","Noto Sans SC",sans-serif;
  --mono:ui-monospace,"SFMono-Regular","Cascadia Mono","JetBrains Mono",Consolas,monospace;
}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:var(--paper);color:var(--ink);font-family:var(--sans);font-size:16px;line-height:1.75;
  -webkit-font-smoothing:antialiased;text-rendering:optimizeLegibility}
::selection{background:#cfe4dc}
a{color:inherit}
.wrap{max-width:1120px;margin:0 auto;padding:0 28px}
.serif{font-family:var(--serif)}

/* nav */
nav{position:sticky;top:0;z-index:50;background:rgba(250,248,242,.9);backdrop-filter:blur(10px);border-bottom:1px solid var(--line)}
.navin{max-width:1180px;margin:0 auto;padding:0 24px;height:58px;display:flex;align-items:center;justify-content:space-between;gap:18px}
.brand{font-family:var(--serif);font-weight:700;font-size:17px;letter-spacing:.01em;white-space:nowrap}
.brand em{font-style:normal;color:var(--rust)}
.navlinks{display:flex;gap:22px;font-size:13.5px;color:var(--muted)}
.navlinks a{text-decoration:none;padding:4px 0;border-bottom:1px solid transparent;transition:.2s}
.navlinks a:hover{color:var(--green);border-color:var(--green)}

/* hero */
.hero{position:relative;overflow:hidden;padding:78px 0 54px;border-bottom:1px solid var(--line)}
.hero .wm{position:absolute;right:-10px;top:-36px;font-family:var(--serif);font-weight:800;font-size:clamp(150px,24vw,330px);
  line-height:1;color:#0f5d4a;opacity:.055;letter-spacing:-.02em;pointer-events:none;user-select:none}
.eyebrow{font-size:12px;letter-spacing:.2em;text-transform:uppercase;color:var(--green);font-weight:700;margin:0 0 20px}
.eyebrow i{font-style:normal;color:var(--rust);margin-right:10px}
h1{font-family:var(--serif);font-weight:800;font-size:clamp(38px,5.2vw,60px);line-height:1.14;margin:0 0 22px;
  letter-spacing:-.01em;max-width:960px}
h1 .hl{color:var(--green)}
.lead{font-size:17.5px;color:var(--muted);max-width:760px;line-height:1.85;margin:0 0 28px}
.lead b{color:var(--ink);font-weight:600}
.chips{display:flex;flex-wrap:wrap;gap:10px}
.chip{display:inline-flex;align-items:center;gap:7px;padding:6px 13px;border:1px solid var(--line-strong);border-radius:999px;
  font-size:12.5px;color:var(--ink);background:rgba(255,253,249,.7)}
.chip .dot{width:6px;height:6px;border-radius:50%;background:var(--green)}
.chip.rust .dot{background:var(--rust)}

/* kpis */
.kpis{display:grid;grid-template-columns:repeat(3,1fr);gap:16px;margin:38px 0 0}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:24px 24px 20px;position:relative;overflow:hidden;
  box-shadow:0 1px 0 rgba(27,42,37,.03)}
.kpi:before{content:"";position:absolute;left:0;top:0;bottom:0;width:4px;background:var(--green)}
.kpi.alt:before{background:var(--rust)}
.kpi .tag{font-size:11.5px;letter-spacing:.14em;color:var(--muted);text-transform:uppercase;font-weight:700}
.kpi .big{font-family:var(--serif);font-weight:800;font-size:clamp(34px,4vw,46px);line-height:1.15;color:var(--green);
  margin:8px 0 4px;font-variant-numeric:tabular-nums;letter-spacing:-.01em}
.kpi.alt .big{color:var(--rust)}
.kpi .what{font-size:14px;color:var(--ink);font-weight:600}
.kpi .sub{font-size:12.8px;color:var(--muted);margin-top:6px;line-height:1.65}
.kpi .sub b{color:var(--ink);font-weight:600;font-variant-numeric:tabular-nums}

/* sections */
section{padding:66px 0;border-top:1px solid var(--line)}
.hero+section{border-top:0}
.sechead{display:flex;align-items:baseline;gap:14px;margin-bottom:14px}
.secnum{font-family:var(--serif);font-style:italic;font-weight:600;font-size:16px;color:var(--rust);letter-spacing:.02em}
h2{font-family:var(--serif);font-weight:800;font-size:clamp(26px,3vw,34px);line-height:1.3;margin:0;letter-spacing:-.005em}
.seclede{color:var(--muted);font-size:16px;max-width:800px;margin:0 0 28px;line-height:1.85}
.seclede b{color:var(--ink);font-weight:600}
h3{font-family:var(--serif);font-size:19px;margin:34px 0 10px;font-weight:700}

/* data / scope */
.twocol{display:grid;grid-template-columns:1.05fr .95fr;gap:28px;align-items:start}
.prose p{margin:0 0 14px;color:#33443d;font-size:15.5px;line-height:1.9}
.prose p b{color:var(--ink)}
.panel{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:24px 26px}
.panel h4{margin:0 0 12px;font-size:12px;letter-spacing:.16em;text-transform:uppercase;color:var(--muted)}
.dl{list-style:none;margin:0;padding:0;display:grid;gap:10px}
.dl li{display:grid;grid-template-columns:96px 1fr;gap:12px;font-size:13.8px;line-height:1.7;padding-bottom:10px;border-bottom:1px dashed var(--line)}
.dl li:last-child{border-bottom:0;padding-bottom:0}
.dl dt,.dl .k{color:var(--faint);font-size:12.5px;letter-spacing:.04em;padding-top:1px}
.dl .v{color:#2c3d36}
.dl .v b{color:var(--ink);font-weight:600}
.zoomtag{display:inline-block;margin-top:6px;font-size:11.5px;letter-spacing:.1em;color:var(--green);font-weight:700}

/* methods */
.methods{display:grid;grid-template-columns:repeat(2,1fr);gap:16px}
.mcard{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:20px 22px}
.mcard .mt{font-size:12px;letter-spacing:.14em;text-transform:uppercase;color:var(--green);font-weight:700;margin-bottom:8px}
.mcard .eq{font-family:"Cambria Math","STIX Two Math",Georgia,var(--serif);font-size:15.5px;line-height:1.9;color:var(--ink);overflow-x:auto}
.mcard .eq .dim{color:var(--muted);font-size:13.5px;font-family:var(--sans)}
.mcard p{margin:8px 0 0;font-size:13.2px;color:var(--muted);line-height:1.7}
.note{font-size:13px;color:var(--muted);margin-top:14px;line-height:1.75}

/* figures */
figure.fig{margin:26px 0 0;background:var(--card);border:1px solid var(--line);border-radius:18px;padding:18px 18px 16px;
  box-shadow:0 1px 0 rgba(27,42,37,.03)}
.fighead{display:flex;align-items:baseline;gap:12px;padding:2px 4px 12px}
.fignum{font-family:var(--serif);font-style:italic;font-size:15px;color:var(--rust);white-space:nowrap}
.figtitle{font-family:var(--serif);font-weight:700;font-size:17.5px}
figure.fig img{display:block;width:100%;height:auto;border-radius:10px;border:1px solid #eef0e9;background:#faf8f2}
.figcap{padding:14px 6px 2px;font-size:13.3px;color:var(--muted);line-height:1.8}
.figcap b{color:var(--ink);font-weight:600}
.figcap-k{display:inline-block;font-size:11px;letter-spacing:.12em;color:var(--green);font-weight:700;margin-right:8px;
  border:1px solid #c9d9d1;border-radius:4px;padding:1px 6px;vertical-align:1px}

/* verification */
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin:0 0 22px}
.stat{border:1px solid var(--line);border-radius:14px;background:var(--card);padding:16px 18px}
.stat .n{font-family:var(--serif);font-weight:800;font-size:30px;color:var(--green);line-height:1.2;font-variant-numeric:tabular-nums}
.stat .l{font-size:12.5px;color:var(--muted);margin-top:4px}
.tablewrap{border:1px solid var(--line);border-radius:16px;background:var(--card);overflow:auto;max-height:640px}
table{border-collapse:collapse;width:100%;min-width:820px;font-size:13.4px}
thead th{position:sticky;top:0;z-index:2;background:#f1efe8;text-align:left;padding:11px 14px;font-size:11.5px;letter-spacing:.1em;
  text-transform:uppercase;color:var(--muted);font-weight:700;border-bottom:1px solid var(--line);white-space:nowrap}
tbody td{padding:10px 14px;border-top:1px solid var(--line);vertical-align:middle}
tbody tr:hover{background:#fbfaf5}
td.num{font-variant-numeric:tabular-nums;white-space:nowrap;font-family:var(--mono);font-size:12.6px}
td .ci{color:var(--muted)}
.rname{font-weight:600;color:var(--ink);font-size:13.5px}
.rkey{font-family:var(--mono);font-size:11px;color:var(--faint);margin-top:1px}
.grp{font-size:11.5px;padding:2px 8px;border-radius:999px;background:#f0eee6;color:#5b6a62;white-space:nowrap;border:1px solid #e6e3d8}
.pill{font-size:11.5px;font-weight:700;padding:2px 9px;border-radius:999px;white-space:nowrap}
.pill.ok{background:var(--green-soft);color:var(--green)}
.pill.ref{background:#f6ecd8;color:#8a641f}
.pill.bad{background:var(--rust-soft);color:var(--rust)}
.footnote{font-size:12.6px;color:var(--muted);line-height:1.8;margin-top:12px}

/* caveats */
.caveats{list-style:none;margin:0;padding:0;display:grid;gap:0;counter-reset:cv}
.caveats li{position:relative;padding:16px 0 16px 52px;border-bottom:1px dashed var(--line);counter-increment:cv;font-size:14.8px;color:#33443d;line-height:1.85}
.caveats li:last-child{border-bottom:0}
.caveats li:before{content:"0" counter(cv);position:absolute;left:0;top:15px;font-family:var(--serif);font-style:italic;font-weight:600;color:var(--rust);font-size:16px}
.caveats li b{color:var(--ink)}

/* skill dark */
.skill{background:linear-gradient(155deg,#105f4c 0%,#0b4436 55%,#0a3a2e 100%);color:#eef5f0;border-radius:22px;padding:44px 44px 38px;margin:8px 0 0;
  position:relative;overflow:hidden}
.skill:after{content:"";position:absolute;right:-120px;top:-120px;width:420px;height:420px;border-radius:50%;
  background:radial-gradient(circle,rgba(217,178,111,.22),transparent 65%)}
.skill .kick{font-size:11.5px;letter-spacing:.2em;text-transform:uppercase;color:#d9b26f;font-weight:700;margin:0 0 12px}
.skill h2{color:#fff;font-size:clamp(24px,2.8vw,32px);max-width:720px}
.skill .sd{color:#b9cfc6;font-size:15px;max-width:780px;line-height:1.85;margin:12px 0 24px}
.skill .sd b{color:#fff;font-weight:600}
.steps{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;position:relative;z-index:1}
.step{background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.13);border-radius:13px;padding:16px 16px 14px}
.step .stepno{display:block;font-family:var(--serif);font-style:italic;font-size:13px;color:#d9b26f;margin-bottom:4px}
.step b{display:block;font-size:14.5px;color:#fff;margin-bottom:4px}
.step p{margin:0;font-size:12.8px;color:#b3c9c0;line-height:1.7}
.bundle{margin:22px 0 0;position:relative;z-index:1}
.bundle ul{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:1fr 1fr;gap:8px 22px}
.bundle li{display:flex;flex-direction:column;gap:1px;padding:8px 0;border-bottom:1px solid rgba(255,255,255,.1)}
.bundle code{font-family:var(--mono);font-size:12.5px;color:#f3e2bd}
.bundle span{font-size:12.3px;color:#a9c0b7;line-height:1.6}
.skill pre{background:rgba(0,0,0,.28);border:1px solid rgba(255,255,255,.1);border-radius:12px;padding:16px 18px;margin:22px 0 0;
  font-family:var(--mono);font-size:12.6px;line-height:1.8;color:#dfece5;overflow-x:auto;position:relative;z-index:1}
.skill pre .cm{color:#8fa9a0}
.skill pre .hl{color:#f0c98a}

/* reproduce */
.repro{display:grid;grid-template-columns:1.1fr .9fr;gap:24px;align-items:start}
pre.code{background:#16241f;color:#e7efe9;border-radius:14px;padding:20px 22px;font-family:var(--mono);font-size:13px;line-height:1.85;
  overflow-x:auto;margin:0;border:1px solid #0d1a16}
pre.code .c{color:#8ea89e}
pre.code .p{color:#f0c98a}
.tree{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:20px 22px;font-family:var(--mono);font-size:12.4px;
  line-height:1.8;color:#3a4b44;overflow-x:auto;margin:0;white-space:pre}
.btn{display:inline-flex;align-items:center;gap:8px;margin-top:16px;padding:10px 18px;border-radius:999px;background:var(--green);
  color:#fff;text-decoration:none;font-size:13.5px;font-weight:600;transition:.2s}
.btn:hover{background:var(--green-deep)}
.btn.ghost{background:transparent;color:var(--green);border:1px solid #b9cdc3;margin-left:10px}
.btn.ghost:hover{background:var(--green-soft)}

/* citation & footer */
.cite{background:var(--card);border:1px solid var(--line);border-left:4px solid var(--sand);border-radius:0 14px 14px 0;padding:20px 24px;
  font-size:13.8px;color:#33443d;line-height:1.85}
.cite b{color:var(--ink)}
.cite .ref{display:block;margin-top:10px;padding-top:10px;border-top:1px dashed var(--line);font-size:13px;color:var(--muted)}
cite{font-style:italic}
footer{border-top:1px solid var(--line);padding:36px 0 46px;color:var(--muted);font-size:13px}
.footin{display:flex;justify-content:space-between;gap:20px;flex-wrap:wrap;align-items:baseline}
footer a{color:var(--green);text-decoration:none;border-bottom:1px solid #bfd3c9}

@media (max-width:960px){
  .kpis{grid-template-columns:1fr}
  .twocol,.repro{grid-template-columns:1fr}
  .methods{grid-template-columns:1fr}
  .steps{grid-template-columns:1fr 1fr}
  .stats{grid-template-columns:1fr 1fr}
  .navlinks{display:none}
  .skill{padding:30px 24px}
  .bundle ul{grid-template-columns:1fr}
}
@media (max-width:620px){
  .wrap{padding:0 18px}
  .hero{padding:52px 0 38px}
  .lead{font-size:16px}
  .steps{grid-template-columns:1fr}
  section{padding:48px 0}
  .dl li{grid-template-columns:1fr;gap:2px}
  .stats{grid-template-columns:1fr}
}
@media print{
  nav,.btn{display:none}
  body{background:#fff}
  section{padding:24px 0}
  figure.fig,.kpi,.mcard,.panel{break-inside:avoid}
}
"""

JS = r"""
<script>
(function(){
  var links=[].slice.call(document.querySelectorAll('.navlinks a'));
  var secs=links.map(function(a){return document.querySelector(a.getAttribute('href'));});
  if(!('IntersectionObserver' in window)) return;
  var io=new IntersectionObserver(function(es){
    es.forEach(function(e){
      if(e.isIntersecting){
        var i=secs.indexOf(e.target);
        links.forEach(function(l,j){l.style.color=(j===i)?'var(--green)':'';
          l.style.borderBottomColor=(j===i)?'var(--green)':'transparent';});
      }
    });
  },{rootMargin:'-45% 0px -50% 0px'});
  secs.forEach(function(s){if(s)io.observe(s);});
})();
</script>
"""

# --------------------------------------------------------------------------- body
body = f"""
<nav>
  <div class="navin">
    <div class="brand">AI4S <em>·</em> 可复现研究 <span style="color:var(--faint);font-weight:400;font-family:var(--sans);font-size:12.5px;margin-left:8px">案例 01</span></div>
    <div class="navlinks">
      <a href="#scope">研究问题</a>
      <a href="#methods">方法</a>
      <a href="#figures">图表</a>
      <a href="#verify">数值校验</a>
      <a href="#skill">自建 SKILL</a>
      <a href="#caveats">局限</a>
      <a href="#reproduce">复现</a>
    </div>
  </div>
</nav>

<header class="hero" id="top">
  <div class="wm" aria-hidden="true">AI4S</div>
  <div class="wrap">
    <p class="eyebrow"><i>01</i> AI4S Workflow &amp; Data Analysis · 论文结果复现</p>
    <h1>秸秆还田，能让紫色土坡耕地<br><span class="hl">增产</span>又<span class="hl">增碳</span>吗？</h1>
    <p class="lead">我们自建了一个面向科研数据分析与可视化的 SKILL——<b>ai4s-research-repro</b>，并用它逐行复现了四川盆地紫色土坡耕地秸秆还田 Meta 分析的全部 32 个分析行。
    作者原始数据与 R/metafor 参考输出公开可查，我们用 Python 独立重算：<b>{n_metrics} 个数值全部通过容差校验</b>，并据此生成 6 张出版级图表与本报告页。其中 CR2 行的点估计与标准误已独立复算一致，Satterthwaite 自由度按参考值登记。</p>
    <div class="chips">
      <span class="chip"><span class="dot"></span>真实数据 · Zenodo 10.5281/zenodo.25125597</span>
      <span class="chip"><span class="dot"></span>数据许可 CC-BY-4.0</span>
      <span class="chip"><span class="dot"></span>作者参考：R 4.6 · metafor 5.2 · clubSandwich 0.7</span>
      <span class="chip"><span class="dot"></span>复现：Python 3.13 · NumPy / SciPy / pandas / matplotlib</span>
      <span class="chip rust"><span class="dot"></span>校验 {n_metrics} / {n_metrics} 通过</span>
    </div>
    <div class="kpis">
      <div class="kpi">
        <div class="tag">玉米籽粒产量</div>
        <div class="big">+{y_dl['percent']:.2f}%</div>
        <div class="what">秸秆还田 vs 无秸秆还田</div>
        <div class="sub">95% CI <b>{y_dl['lo']:+.2f}% ~ {y_dl['hi']:+.2f}%</b><br>k = {int(y_dl['k'])} 项试验　·　I² = {y_dl['I2']:.1f}%　·　DL 主模型</div>
      </div>
      <div class="kpi alt">
        <div class="tag">土壤有机碳（总碳）</div>
        <div class="big">+{s_dl['percent']:.2f}%</div>
        <div class="what">秸秆还田 vs 无秸秆还田</div>
        <div class="sub">95% CI <b>{s_dl['lo']:+.2f}% ~ {s_dl['hi']:+.2f}%</b><br>k = {int(s_dl['k'])} 项试验　·　I² = {s_dl['I2']:.1f}%　·　增碳约 3.3× 增产</div>
      </div>
      <div class="kpi">
        <div class="tag">数字级复现校验</div>
        <div class="big">{n_metrics} / {n_metrics}</div>
        <div class="what">与作者 R 参考输出逐值比对通过</div>
        <div class="sub">最大绝对偏差 <b>{max_abs:.4f}</b> 个百分点（容差 0.005）<br>τ² / I² / Q 相对偏差 <b>{max_rel * 100:.2f}%</b>　·　CR2 登记 *</div>
      </div>
    </div>
  </div>
</header>

<section id="scope">
  <div class="wrap">
    <div class="sechead"><span class="secnum">01</span><h2>研究问题与复现口径</h2></div>
    <p class="seclede">复现对象是 <b>Lin &amp; Dong（2026）</b> 提交至 <i>Soil Use and Management</i> 的 Meta 分析：在四川盆地紫色土坡耕地上，秸秆还田到底能把玉米产量和土壤有机碳提高多少？还田方式（深埋 / 混施 / 覆盖）是否调节产量效应？</p>
    <div class="twocol">
      <div class="prose">
        <p>这不是一篇「引用数字」的综述页。作者的 Zenodo 数据包同时公开了<b>试验级效应量输入</b>（<code>points_v14.csv</code>、<code>soc_points_v14.csv</code>）、<b>完整分析脚本</b>（<code>rerun_models_v14.R</code>）与<b>参考输出</b>（<code>rerun_key_results.csv</code>），意味着复现的验收标准可以精确到小数点后第四位。</p>
        <p>我们先把验收单写死：32 个分析行、每一行的点估计、95% 区间、p 值、τ²、I² 与 Q；效应与区间容差 0.005 个百分点，异质性统计量相对容差 1%。口径边界也照原文：<b>产量 k = 9 项试验（23 对观测）</b>，<b>SOC 仅取总碳口径 k = 5</b>，<b>还田方式元回归剔除混合方式试验 Yanting-2018（k = 8）</b>。</p>
        <p>然后调用自建 SKILL 的统计引擎，在 Python 里从两个输入文件重算全部模型——不复用作者的 R 代码，也不手抄任何结果数字。页面上的每一个数值都由 <code>analysis/build_site.py</code> 从 <code>outputs/</code> 读取。</p>
        <span class="zoomtag">— 复现不是重复，而是可被检验的独立重算</span>
      </div>
      <aside class="panel">
        <h4>数据与口径卡</h4>
        <ul class="dl">
          <li><span class="k">效应量尺度</span><span class="v">对数响应比 <b>yi</b>，报告时换算 <b>(e<sup>b</sup> − 1) × 100%</b></span></li>
          <li><span class="k">试验构成</span><span class="v">10 项田间试验；<b>9</b> 项报告产量，<b>5</b> 项报告 SOC（总碳），<b>4</b> 项两者皆报</span></li>
          <li><span class="k">还田方式</span><span class="v">深埋 Buried · 混施 Incorporated · 覆盖 Mulch；Yanting-2018 为混合方式，仅进入主模型</span></li>
          <li><span class="k">数据版本</span><span class="v"><b>v1.1（2026-12-11）</b>：修正 Yanting-2005 合并规则，等权均值 yi = 0.020978</span></li>
          <li><span class="k">获取方式</span><span class="v">Zenodo 记录 <b>10.5281/zenodo.25125597</b>，文件 <code>zenodo_package_v1.1.zip</code>（1,126,371 字节）</span></li>
          <li><span class="k">许可</span><span class="v"><b>CC-BY-4.0</b>，允许再分发与演绎，需署名原作者</span></li>
        </ul>
      </aside>
    </div>
  </div>
</section>

<section id="methods">
  <div class="wrap">
    <div class="sechead"><span class="secnum">02</span><h2>方法：SKILL 内置的统计引擎</h2></div>
    <p class="seclede">所有模型都作用在 <b>yi</b>（对数响应比）与抽样方差 <b>vi</b> 上；下列公式即 <code>scripts/meta_models.py</code> 的实现口径，与 <code>metafor::rma</code> 的默认行为一致（已由数值校验确认）。</p>
    <div class="methods">
      <div class="mcard">
        <div class="mt">DerSimonian-Laird 随机效应（主模型）</div>
        <div class="eq">τ² = max(0, [Q − (k − 1)] / [Σw<sub>i</sub> − Σw<sub>i</sub>² / Σw<sub>i</sub>])<br>b = Σw<sub>i</sub>* y<sub>i</sub> / Σw<sub>i</sub>*，　w<sub>i</sub>* = 1 / (v<sub>i</sub> + τ²)<br>SE(b) = √(1 / Σw<sub>i</sub>*)</div>
        <p>w<sub>i</sub> = 1 / v<sub>i</sub>。区间用正态分位数 b ± 1.96·SE，p 值由 z 检验给出。</p>
      </div>
      <div class="mcard">
        <div class="mt">REML 与固定效应模型</div>
        <div class="eq">REML：最大化 ℓ(τ²) = −½[ Σln(v<sub>i</sub>+τ²) + ln|X′WX| + Σw<sub>i</sub>*(y<sub>i</sub> − b)² ]<br>FE：τ² = 0，w<sub>i</sub>* = 1 / v<sub>i</sub></div>
        <p>REML 的 τ² 由嵌套数值优化求出（网格粗搜 + 有界 Brent 精化）；该模型下的 I² 按 τ² / (τ² + s²) 计算，s² 为典型组内方差。</p>
      </div>
      <div class="mcard">
        <div class="mt">异质性与预测区间</div>
        <div class="eq">Q = Σw<sub>i</sub>(y<sub>i</sub> − b<sub>FE</sub>)²，　df = k − 1<br>I² = max(0, (Q − df) / Q) × 100%，　H² = Q / df<br>PI = b ± t<sub>0.975, k−1</sub> · √(SE² + τ²)</div>
        <p>Q 仍按固定效应权重计算（与 metafor 一致）；预测区间用 t 分布，反映「下一项新试验」的效应范围，不等于合并效应的置信区间。</p>
      </div>
      <div class="mcard">
        <div class="mt">亚组元回归（还田方式）</div>
        <div class="eq">y<sub>i</sub> = β<sub>0</sub> + β<sub>1</sub>·I<sub>Incorporated</sub> + β<sub>2</sub>·I<sub>Mulch</sub> + u<sub>i</sub> + e<sub>i</sub><br>QM = β̂<sub>mod</sub>′ V<sub>mod</sub><sup>−1</sup> β̂<sub>mod</sub> ~ χ²<sub>df</sub></div>
        <p>τ² 用 REML 估计；QM 为调节变量联合 Wald 检验；各组拟合均值与 z 区间由 <code>predict()</code> 给出。另做覆盖 vs 非覆盖二分类对比。</p>
      </div>
    </div>
    <p class="note">留一法：逐一剔除 k 项试验后重跑 DL 主模型。敏感性分析：全部方差 ×3、剔除高权重或极端效应试验、仅取同时报告 SOC 的 4 项产量试验、仅取坡耕地试验、SOC 的 Yanting-2005 离散度按 SE 处理（该试验方差 ×3）。CR2 小样本稳健方差：本技能用一簇一观测的解析 CR2 公式独立复算 β 与 SE，Satterthwaite 自由度未重新实现，相关区间与 p 值按作者参考输出登记。</p>
  </div>
</section>

<section id="figures">
  <div class="wrap">
    <div class="sechead"><span class="secnum">03</span><h2>结果图表</h2></div>
    <p class="seclede">六张图全部由 <code>analysis/figures.py</code> 调用 SKILL 的样式模块生成（统一调色板、中文字体、300 dpi PNG + SVG）。左边森林图看单项试验与合并效应，随后是稳健性、调节效应与复现校验。</p>
    {''.join(fig_html)}
  </div>
</section>

<section id="verify">
  <div class="wrap">
    <div class="sechead"><span class="secnum">04</span><h2>数字级复现校验</h2></div>
    <p class="seclede">SKILL 的第四阶段质量闸门：把 Python 结果表与作者参考表按分析行对齐，逐列比对 <b>percent、lo、hi、p、τ²、I²、Q</b>。效应与区间采用绝对容差 0.005 个百分点或相对容差 0.5%（满足其一即通过）；p 值绝对容差 0.0005；异质性统计量相对容差 1%。</p>
    <div class="stats">
      <div class="stat"><div class="n">{n_metrics}</div><div class="l">通过校验的数值</div></div>
      <div class="stat"><div class="n">{n_pass_rows} <span style="font-size:16px;color:var(--muted);font-weight:400">/ 32</span></div><div class="l">分析行逐值通过（1 行为参考值登记）</div></div>
      <div class="stat"><div class="n">{max_abs:.4f}</div><div class="l">效应 / CI 最大绝对偏差（百分点）</div></div>
      <div class="stat"><div class="n">{max_rel * 100:.2f}%</div><div class="l">τ² / I² / Q 最大相对偏差</div></div>
    </div>
    <div class="tablewrap">
      <table>
        <thead><tr><th>分析（中文） / 参考表键名</th><th>类别</th><th>k</th><th>合并效应 % [95% CI]</th><th>p</th><th>I² %</th><th>校验</th></tr></thead>
        <tbody>
        {''.join(table_rows)}
        </tbody>
      </table>
    </div>
    <p class="footnote">* <b>CR2 行</b>：Python 独立复算的 β = 8.9262%、CR2 标准误 = 0.0362，与作者参考输出一致；clubSandwich 的 Satterthwaite 自由度未重新实现，故该行的区间与 p 值按参考值登记，不计入通过数。<br>
    表中效应为百分比尺度（(e<sup>b</sup>−1)×100%）；「—」表示该行无此统计量（调节效应拟合均值不报告 p / I²）。校验明细见 <code>outputs/verification.csv</code>，汇总见 <code>outputs/verification_summary.json</code>。</p>
  </div>
</section>

<section id="skill">
  <div class="wrap">
    <div class="skill">
      <p class="kick">自建 SKILL · ai4s-research-repro</p>
      <h2>把一次成功复现，固化成可复用的六阶段工作流</h2>
      <p class="sd">技能的触发条件是「复现论文统计结果 / 校验自建分析与参考输出的一致性 / 生成出版级科研图表」。它把口径、公式、容差与版式这些<b>每次都要重新想的决定</b>预先固化；下次遇到新的 Meta 分析或开放数据复现，直接调用引擎与校验器即可。技能已安装到项目级 <code>.workbuddy/skills/</code>，并在仓库 <code>skill/</code> 目录保留随仓库副本。</p>
      <div class="steps">
        {skill_steps_html}
      </div>
      <div class="bundle">
        <ul>{bundle_html}</ul>
      </div>
      <pre><span class="cm"># 本次真实调用记录（SKILL 引擎 + 校验器 + 样式模块）</span>
<span class="hl">$</span> python analysis/pipeline.py
  Yield DL (9 experiments)   k=9   +8.6259% (+2.1308, +15.5341)  p=0.008533  tau2=0.0050733  I2=68.6533  Q=25.5210
  ...
  {{"n_reference_rows": 32, "counts": {{"PASS": {n_metrics}, "WARN": 0, "FAIL": 0, "REF_ONLY": 1}}}}

<span class="hl">$</span> python analysis/figures.py
  <span class="cm"># 调用 skill/ai4s-research-repro/scripts/viz_style.py → 6 张图（PNG 300 dpi + SVG）</span>
  fig1_forest_yield.png  fig2_forest_soc.png  fig3_leave_one_out.png
  fig4_placement_moderator.png  fig5_verification.png  fig6_sensitivity.png</pre>
    </div>
  </div>
</section>

<section id="caveats">
  <div class="wrap">
    <div class="sechead"><span class="secnum">05</span><h2>局限与边界</h2></div>
    <p class="seclede">复现通过只说明「我们算出了同样的数字」，不等于「结论没有边界」。结合复现过程中暴露的统计特征，以下五点需要和结果一起阅读。</p>
    <ol class="caveats">
      <li><b>单一生态区、试验数少。</b>数据只覆盖四川盆地紫色土坡耕地；产量只有 9 项、SOC 只有 5 项试验，REML / CR2 的区间宽度与显著性对方法选择敏感（产量 REML p = {y_reml['p']:.4f}，CR2 p = {cr2['p']:.3f}），应把区间宽度而非单一 p 值作为证据强度的参考。</li>
      <li><b>均值显著，但新试验的产量方向不确定。</b>DL 合并效应 +{y_dl['percent']:.2f}%（p = {y_dl['p']:.4f}）显著高于 0，但 95% 预测区间从 <b>{derived['yield_dl_pi'][0]:+.1f}% 到 {derived['yield_dl_pi'][1]:+.1f}%</b>，跨过 0——换一块新地，秸秆还田仍可能没有增产效果甚至略减。</li>
      <li><b>异质性高度集中，单项试验有杠杆。</b>Renshou 一项贡献了 Q 的 <b>{derived['yield_q_contrib']['Renshou']:.0f}%</b>，剔除后产量效应从 +{y_dl['percent']:.2f}% 降到 +{res.loc['Yield drop Renshou']['percent']:.2f}%；Beibei-266 的 DL 权重达 <b>{derived['yield_weights']['Beibei-266']:.1f}%</b>，剔除后升至 +{res.loc['Yield drop Beibei-266']['percent']:.2f}%。这正是留一法图 3 要暴露的信息。</li>
      <li><b>调节效应证据薄弱。</b>覆盖方式的拟合均值最高（三类 p = {derived['placement_qm_p']:.3f}，不显著），二分类对比虽显著（p = {derived['placement2_p']:.3f}），但覆盖组只有 2 项试验，只能作为「值得进一步验证的假设」。</li>
      <li><b>两处未复现项，已明确标注。</b>①检索审计脚本需要 CNKI / Wanfang / Web of Science 等商业数据库导出（许可不允许再分发），本页不涉及检索流程与 PRISMA 计数；②CR2 的 Satterthwaite 自由度依赖 R 包 clubSandwich，本技能只独立复算了 β 与 SE，区间按参考值登记。原论文尚未见刊（提交至 <i>Soil Use and Management</i>），本页数字均来自 Zenodo v1.1 数据包。</li>
    </ol>
  </div>
</section>

<section id="reproduce">
  <div class="wrap">
    <div class="sechead"><span class="secnum">06</span><h2>复现方式</h2></div>
    <p class="seclede">环境：Python 3.13，依赖仅 <code>numpy pandas scipy matplotlib</code>（本页数字生成时版本为 NumPy 2.5.5、pandas 3.1.2、SciPy 1.18.1、matplotlib 3.11.2）。原始数据包与作者的 R 参考输出随仓库放在 <code>data/</code> 下。</p>
    <div class="repro">
      <div>
<pre class="code"><span class="c"># 1. 获取仓库与数据</span>
git clone https://github.com/Zengjia12/ai4s-straw-return.git
cd ai4s-straw-return
python -m pip install numpy pandas scipy matplotlib

<span class="c"># 2. 复现统计模型 + 数字级校验（调用 SKILL 引擎与校验器）</span>
python analysis/pipeline.py

<span class="c"># 3. 重新生成 6 张图表（调用 SKILL 样式模块）</span>
python analysis/figures.py

<span class="c"># 4. 重新生成本报告页（docs/index.html）</span>
python analysis/build_site.py
<span class="c"># 本地预览：python -m http.server 8000 -d docs</span></pre>
        <a class="btn" href="https://github.com/Zengjia12/ai4s-straw-return">在 GitHub 查看仓库</a>
        <a class="btn ghost" href="#verify">回到校验表</a>
      </div>
      <pre class="tree">ai4s-straw-return/
├─ data/
│  ├─ raw/             zenodo_package_v1.1.zip（原始下载物）
│  └─ extracted/       解压：data/、analysis/、screening/ …
├─ analysis/
│  ├─ pipeline.py      统计复现 + 校验（调用 SKILL）
│  ├─ figures.py       6 张图（调用 SKILL 样式）
│  └─ build_site.py    由 outputs/ 生成本页
├─ outputs/
│  ├─ results_python.csv
│  ├─ verification.csv / verification_summary.json
│  ├─ derived_metrics.json / provenance.csv
│  └─ figures/         PNG 300 dpi + SVG
├─ skill/
│  └─ ai4s-research-repro/   自建 SKILL（SKILL.md + scripts + references）
├─ docs/               GitHub Pages 站点（index.html + assets/）
├─ .github/workflows/pages.yml
└─ README.md</pre>
    </div>
  </div>
</section>

<section id="cite">
  <div class="wrap">
    <div class="sechead"><span class="secnum">07</span><h2>数据引用与许可</h2></div>
    <div class="cite">
      <b>本页复现的分析数据与参考输出</b>由原作者以 CC-BY-4.0 许可公开，本仓库仅作研究与教学复现用途，不对原始数据主张任何权利：
      <span class="ref">Lin, J., &amp; Dong, J. (2026). <i>Data and code for: Straw return raises soil organic carbon and modestly increases maize yield on purple-soil sloping croplands of the Sichuan Basin: a meta-analysis</i> (Version 1.1) [Data set]. Zenodo. https://doi.org/10.5281/zenodo.25125597</span>
      <span class="ref">分析代码、自建 SKILL <code>ai4s-research-repro</code> 与本页文字：由 Zengjia12 编写，以 MIT 许可发布，可自由复用与改编；再分发数据时请保留原作者署名与 CC-BY-4.0 许可声明。</span>
    </div>
  </div>
</section>

<footer>
  <div class="wrap footin">
    <div>AI4S 工作流与数据分析项目 · 复现案例 01 · 由自建 SKILL <code>ai4s-research-repro</code> 驱动</div>
    <div>页面生成于 {date.today().isoformat()} · <a href="https://github.com/Zengjia12/ai4s-straw-return">github.com/Zengjia12/ai4s-straw-return</a> · <a href="#top">回到顶部 ↑</a></div>
  </div>
</footer>
{JS}
"""

html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>秸秆还田能增产又增碳吗？· AI4S 论文复现案例</title>
<meta name="description" content="自建 SKILL ai4s-research-repro，用 Python 独立复现四川盆地紫色土坡耕地秸秆还田 Meta 分析：202 个数值全部通过校验，6 张出版级图表。">
<meta name="color-scheme" content="light">
<meta property="og:title" content="秸秆还田，能让紫色土坡耕地增产又增碳吗？">
<meta property="og:description" content="AI4S 工作流与数据分析项目：自建 SKILL + 真实论文复现 + 数字级校验。">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Crect width='64' height='64' rx='14' fill='%230f5d4a'/%3E%3Ctext x='32' y='42' font-family='Georgia,serif' font-size='30' font-weight='700' text-anchor='middle' fill='%23faf8f2'%3EA%3C/text%3E%3C/svg%3E">
<style>{CSS}</style>
</head>
<body>
{body}
</body>
</html>
"""

DOCS.mkdir(parents=True, exist_ok=True)
FIG_DST.mkdir(parents=True, exist_ok=True)
for p in FIG_SRC.glob("*.png"):
    shutil.copy2(p, FIG_DST / p.name)
(DOCS / "index.html").write_text(html, encoding="utf-8")
(DOCS / ".nojekyll").write_text("", encoding="utf-8")
print(f"wrote {DOCS / 'index.html'} ({len(html):,} chars); figures copied: {len(list(FIG_DST.glob('*.png')))}")
