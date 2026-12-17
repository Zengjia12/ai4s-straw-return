---
name: ai4s-research-repro
description: 面向科研数据分析与可视化的 AI4S 工作流技能。当需要复现论文统计结果（尤其是 Meta 分析、效应量合并）、校验自建分析流程与作者参考输出的一致性、生成出版级科研图表并发布为可复现报告页面时使用。覆盖：数据溯源审计、DerSimonian-Laird / REML / 固定效应模型、留一法敏感性、亚组元回归、预测区间、跨语言交叉验证、统一风格的森林图 / 敏感性图 / 亚组图。
agent_created: true
---

# AI4S Research Repro — 科研数据分析与可视化技能

## 目的

把「一篇论文的数字」变成「可验证、可复现、可发布」的成果。本技能提供一套固定的六阶段工作流和三件可复用工具：统计引擎（`scripts/meta_models.py`）、出版级图表样式（`scripts/viz_style.py`）、数据溯源审计（`scripts/audit_provenance.py`）。统计口径与验收阈值见 `references/statistics-reference.md`，图表规范见 `references/visualization-standards.md`。

## 何时使用

- 用户要求复现某篇论文的结果（Meta 分析、效应量合并、亚组差异检验、敏感性分析）。
- 用户拿到作者的 R / Stata 代码与参考输出，需要换语言（Python）独立重算并核对每一个数字。
- 用户需要把分析结果做成含图表、校验表、方法说明的静态报告页（可发布到 GitHub Pages）。
- 用户需要对一份公开数据集做「可复现性体检」：哈希、样本量、口径、异常值、结论稳健性。

## 六阶段工作流

### 阶段 1 · 定义复现目标（先写验收单，再碰数据）

1. 读论文 / 数据集说明（README、数据字典、作者脚本），列出「待复现指标清单」：指标名、模型、点估计、区间、检验统计量、来源表 / 图。
2. 为每个指标写明验收标准：数值容差（默认绝对偏差 ≤ 0.005 个百分点或相对偏差 ≤ 0.5%）、方向一致性、显著性结论一致性。
3. 明确口径边界：哪些记录纳入 / 排除（例如「仅总碳 total carbon，k=5」「混合方式 Both 在亚组模型中剔除」），把边界写成文字，后续不得临时改动。

产出：`reproduction_spec.md`（或报告页的「复现范围」小节）。

### 阶段 2 · 数据获取与溯源审计

1. 下载原始数据到 `data/raw/`，保留原始文件名与许可信息；解压到 `data/extracted/`，不覆盖原始文件。
2. 运行审计脚本登记 SHA-256、字节数与行数：

   ```bash
   python <skill>/scripts/audit_provenance.py <data_dir> --out outputs/provenance.csv
   ```

3. 用 pandas 做基础体检：行数、缺失值、重复 study、`vi > 0`、效应量量纲（log 响应比 vs 百分比）、`k` 是否与 README 声明一致。
4. 任何与 README 不一致的地方先停下来核对，不得带着疑问建模。

### 阶段 3 · 统计引擎复现

调用 `scripts/meta_models.py`，不要手写公式。核心 API：

```python
import sys; sys.path.insert(0, "<skill>/scripts")
from meta_models import rma, loo, meta_regression, prediction_interval, pct

res = rma(yi, vi, method="DL")                 # "DL" | "REML" | "FE"
res.b, res.se, res.lo, res.hi, res.p, res.tau2, res.i2, res.qe, res.k
pct(res.b)                                      # log 尺度转百分比：(exp(b)-1)*100
prediction_interval(res)                        # t 分布预测区间，df = k-1
loo(yi, vi, method="DL")                        # 逐项剔除
mr = meta_regression(yi, vi, X, mod_idx=[1, 2]) # X 首列为截距
mr.qm, mr.qm_df, mr.qm_p, mr.tau2; mr.predict(x_new)
```

操作要点：
- 先跑 DL 主模型，再跑 REML 与 FE，三者并列汇报（`references/statistics-reference.md` §1–§3）。
- 敏感性分析至少覆盖：留一法（LOO）、方差整体放大 ×3、剔除高权重 / 异常研究、仅保留与另一结局重叠的研究。
- 亚组 / 元回归：用 REML 估计 τ²，`QM` 为调节变量的联合 Wald 检验；拟合均值区间用正态分位数，不要与预测区间混淆。
- 将结果整理为与作者参考输出同构的表：`analysis, k, percent, lo, hi, p, tau2, I2, Q`。
- 若某一步（如 CR2 稳健方差）无法用现有依赖精确复现，不要用近似值冒充：在结果表标注 `reference-only`，说明原因并给出替代校验。

### 阶段 4 · 数字级交叉验证（质量闸门）

1. 用同一份参考输出逐行比对：

   ```python
   from verify import compare_tables
   summary = compare_tables("outputs/results_python.csv",
                            "reference/rerun_key_results.csv",
                            tol_abs=0.005, tol_rel=0.005)
   ```

2. 每个指标给出 PASS / WARN / FAIL 与最大偏差；FAIL 必须定位到模型实现差异（权重、τ² 估计、自由度、区间用 z 还是 t），修正后重跑。
3. 把校验结果写入 `outputs/verification.csv` 与 `outputs/verification_summary.json`，并生成校验图或报告页表格。
4. 报告里同时写出「复现值 vs 作者参考值」两列，不能只写复现值。

### 阶段 5 · 出版级可视化

调用 `scripts/viz_style.py`（`apply_style()` + `PALETTE`），不要逐图手调颜色。至少产出：
1. 主效应森林图（每个研究一行：效应百分比 + 95% CI 须线，底部合并菱形，标注 k、I²、τ²）。
2. 第二结局森林图（同版式、同列宽，便于并排阅读）。
3. 留一法敏感性图（点估计与区间随剔除研究变化，参考线为全样本合并值）。
4. 亚组元回归拟合均值图（分组点 + CI，标注每组 k 与 QM / p）。
5. 复现校验图（复现值 vs 作者参考值，偏差条 + 容差带）。
6. 权重或方差敏感性图（如 ×3 方差前后结果对比）。

每张图导出 PNG（300 dpi，facecolor 与页面底色一致）与 SVG。图内文字用中文，变量与单位用国际符号（%、kg ha⁻¹、τ²、I²）。检查表见 `references/visualization-standards.md`。

### 阶段 6 · 成果封装与发布

1. 目录约定：

   ```
   <project>/
     data/raw/           原始下载物（含许可）
     data/extracted/     解压后的作者数据与代码
     analysis/           复现脚本（pipeline.py, verify.py, figures.py）
     outputs/            结果表、校验表、图片
     docs/               报告页面（GitHub Pages 根目录）
     skill/              本技能的随仓库副本
   ```

2. 报告页为单页静态 HTML / CSS，不依赖外部 CDN 与远程字体；页面配色、字体与图表延用同一套设计变量。
3. 发布到 GitHub Pages 时，在 `docs/` 放 `.nojekyll`，并添加 `.github/workflows/pages.yml`（`actions/upload-pages-artifact` + `actions/deploy-pages`）。推送前检查 `git status`，确认不包含许可禁止再分发的文件。
4. 页面必须包含：研究问题、数据与许可、方法、关键结果卡片、图表、数字级校验表、局限、复现方式（命令）、引用。

## 反面清单（常见失败）

- 直接引用论文数字当「复现结果」，没有用自己的代码重算。
- 效应量尺度混用：对 log 尺度的 yi 直接取平均而非换算 `exp(b)-1`，导致百分比偏差。
- 把 FE 的 QE 与 DL 的 τ² 混用；用 DL 的 τ² 代替 REML 的 τ² 做亚组模型。
- 把亚组拟合均值的置信区间写成预测区间；把 z 区间写成 t 区间。
- 图表颜色随机、双 y 轴、截断坐标轴未标注、CI 须线被画布裁剪。
- 报告只写结论不写口径（k 的定义、纳入口径、被剔除的混合组）。

## 参考文件

- `references/statistics-reference.md` — 公式、参数化、区间类型、验收阈值。
- `references/visualization-standards.md` — 版式、配色、字号、导出规范与检查表。
- `scripts/meta_models.py` — 统计引擎。
- `scripts/verify.py` — 参考输出逐行比对。
- `scripts/viz_style.py` — 统一图表样式与调色板。
- `scripts/audit_provenance.py` — 数据文件哈希与体量登记。
