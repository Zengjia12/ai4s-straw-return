# AI4S 工作流与数据分析项目 · 复现案例 01

**秸秆还田，能让紫色土坡耕地增产又增碳吗？**
自建一个面向科研数据分析与可视化的 SKILL（`ai4s-research-repro`），调用它完成一篇真实 Meta 分析的独立复现：在 Python 中重算作者 R/metafor 的全部模型，逐值校验 202 个数字，生成 6 张出版级图表，并发布为静态报告页（GitHub Pages）。

- 在线报告页：<https://zengjia12.github.io/ai4s-straw-return/>
- 复现对象：Lin & Dong (2026), *Straw return raises soil organic carbon and modestly increases maize yield on purple-soil sloping croplands of the Sichuan Basin: a meta-analysis*（提交至 *Soil Use and Management*）
- 数据与参考输出：Zenodo, DOI [10.5281/zenodo.25125597](https://doi.org/10.5281/zenodo.25125597)（CC-BY-4.0）

## 关键结果（由 `analysis/pipeline.py` 重算）

| 结局 | 模型 | k | 合并效应 | 95% CI | p | τ² | I² | Q |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 玉米产量 | DL（主模型） | 9 | **+8.63%** | +2.13% ~ +15.53% | 0.0085 | 0.00507 | 68.7% | 25.52 |
| 玉米产量 | REML | 9 | +8.93% | +1.42% ~ +16.99% | 0.0190 | 0.00781 | 77.1% | 25.52 |
| 玉米产量 | 固定效应 | 9 | +4.92% | +2.12% ~ +7.79% | 0.0005 | 0 | 68.7% | 25.52 |
| 土壤有机碳（总碳） | DL（主模型） | 5 | **+28.74%** | +16.34% ~ +42.45% | < 0.0001 | 0.01017 | 86.7% | 29.97 |
| 土壤有机碳（总碳） | REML | 5 | +28.73% | +16.43% ~ +42.32% | < 0.0001 | 0.00997 | 86.4% | 29.97 |

其他复现要点：
- 产量 95% 预测区间 **−9.2% ~ +30.0%**，跨过 0（新试验的效应方向仍不确定）；
- 还田方式元回归：三类（Buried / Incorporated / Mulch）差异不显著（QM = 4.09, df = 2, p = 0.129）；覆盖 vs 非覆盖二分类显著（QM = 4.69, p = 0.030，覆盖组仅 2 项试验）；
- 留一法：产量合并效应在 +3.72% ~ +10.28% 之间，SOC 在 +23.35% ~ +33.40% 之间，方向与显著性均稳健；Renshou 一项贡献 Q 的 76%，是主要异质性来源；
- 方差整体 ×3 后产量 +5.45%、SOC +28.28%，仍显著。

## 自建 SKILL：`ai4s-research-repro`

位于 [`skill/ai4s-research-repro/`](skill/ai4s-research-repro/)，同时安装于项目级 `.workbuddy/skills/ai4s-research-repro/`。`quick_validate.py` 校验通过。

```
skill/ai4s-research-repro/
├── SKILL.md                              六阶段工作流、质量闸门、反面清单
├── scripts/meta_models.py                统计引擎：DL / REML / FE、LOO、元回归、预测区间、CR2 复算
├── scripts/verify.py                     与参考输出逐行比对（PASS / FAIL / REF_ONLY）
├── scripts/viz_style.py                  调色板、字体回退、PNG/SVG 导出
├── scripts/audit_provenance.py           数据文件 SHA-256 / 字节数 / 行数登记
└── references/
    ├── statistics-reference.md           公式、参数化、验收阈值、与 metafor 的已知差异
    └── visualization-standards.md        配色语义、版式、导出规范与交稿检查表
```

它把「复现一篇论文」拆成六个可检查的阶段：定义复现目标 → 数据溯源审计 → 统计引擎复现 → 数字级验证闸门 → 出版级可视化 → 封装与发布。换一个数据集或论文时，可直接复用引擎、校验器与样式模块。

## 复现校验

与作者参考输出（R 4.6.2, metafor 5.2.1, clubSandwich 0.7.0）逐值比对：

- 参考表 32 个分析行全部对齐；**31 行、202 个数值 PASS，0 FAIL，0 WARN**；
- 效应与 95% CI 最大绝对偏差 **0.0049 个百分点**（容差 0.005）；τ² / I² / Q 最大相对偏差 **0.08%**（容差 1%）；
- `Yield CR2` 行的 β = 8.9262% 与 CR2 标准误 0.0362 已由 Python 独立复算并与参考一致；其 Satterthwaite 自由度未重新实现，区间与 p 值按参考值登记（`REF_ONLY`，不计入 202 个 PASS）。

明细见 `outputs/verification.csv`、`outputs/verification_summary.json`、`outputs/cr2_crosscheck.json`。

## 目录结构

```
ai4s-straw-return/
├── data/
│   ├── raw/zenodo_package_v1.1.zip      原始下载物（保留原文件名）
│   └── extracted/                       解压后的作者数据、R 脚本与参考输出（22 个文件）
├── analysis/
│   ├── pipeline.py                      统计复现 + 校验（调用 SKILL 引擎 / 校验器）
│   ├── figures.py                       6 张图（调用 SKILL 样式模块）
│   └── build_site.py                    由 outputs/ 生成 docs/index.html
├── outputs/
│   ├── results_python.csv               复现结果表（32 行）
│   ├── verification.csv                 逐值比对明细
│   ├── verification_summary.json        汇总（PASS / FAIL / REF_ONLY）
│   ├── derived_metrics.json             图表与页面引用的派生指标
│   ├── provenance.csv                   数据文件哈希与体量登记
│   ├── pipeline_log.txt                 最近一次完整运行日志
│   └── figures/                         fig1–fig6（PNG 300 dpi + SVG）
├── docs/                                GitHub Pages 站点（index.html + assets/）
├── skill/ai4s-research-repro/           自建 SKILL
├── reproduction_spec.md                 复现验收单（指标 / 容差 / 口径）
├── .github/workflows/pages.yml          部署 GitHub Pages
├── .github/workflows/verify.yml         重跑复现并断言 0 FAIL
└── README.md
```

## 快速开始

环境：Python 3.13（本机 NumPy 2.5.5、pandas 3.1.2、SciPy 1.18.1、matplotlib 3.11.2），仅需四个第三方库。

```bash
python -m pip install numpy pandas scipy matplotlib

python analysis/pipeline.py    # 重算全部模型 + 逐值校验（约数秒）
python analysis/figures.py     # 重新导出 6 张图（PNG + SVG）
python analysis/build_site.py  # 重新生成 docs/index.html

# 本地预览报告页
python -m http.server 8000 -d docs
# 打开 http://localhost:8000
```

原始数据已随仓库放在 `data/raw/` 与 `data/extracted/`，无需联网；如需重新下载：
<https://zenodo.org/api/records/25125597/files/zenodo_package_v1.1.zip/content>。

## 发布到 GitHub Pages

仓库已包含 `docs/`（含 `.nojekyll`）与 `.github/workflows/pages.yml`（`upload-pages-artifact` + `deploy-pages`）。
推送到 `main` 后，在仓库 **Settings → Pages** 确认 Source 为 **GitHub Actions**，工作流会自动部署；也可将 Source 设为 **Deploy from a branch → `main` / `/docs`**。

## 局限

1. 数据仅覆盖四川盆地紫色土坡耕地，产量 9 项、SOC 5 项试验，REML / CR2 的区间与显著性对方法选择敏感；
2. 均值显著但 95% 预测区间跨 0，新试验的产量方向不确定；
3. 异质性集中于少数试验（Renshou 贡献 Q 的 76%、Beibei-266 权重 18.3%），留一法显示单项试验有杠杆作用；
4. 覆盖方式仅 2 项试验，调节效应结论只能作为假设；
5. 未复现两项：检索 / PRISMA 流程审计（需商业数据库导出，许可禁止再分发）、CR2 的 Satterthwaite 自由度（依赖 R 包 clubSandwich）；原论文尚未见刊，所有数字来自 Zenodo v1.1 数据包。

## 数据许可与引用

原始数据与作者参考输出采用 **CC-BY-4.0**，仅用于研究与教学复现，本仓库不对原始数据主张任何权利；本仓库代码、SKILL 与报告文字采用 **MIT** 许可。

> Lin, J., & Dong, J. (2026). *Data and code for: Straw return raises soil organic carbon and modestly increases maize yield on purple-soil sloping croplands of the Sichuan Basin: a meta-analysis* (Version 1.1) [Data set]. Zenodo. https://doi.org/10.5281/zenodo.25125597
