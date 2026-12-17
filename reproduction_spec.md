# 复现验收单（Reproduction Spec）

由 SKILL `ai4s-research-repro` 阶段 1 产出，后续阶段不得临时改动。

## 1. 复现对象

- 研究：Lin & Dong (2026), *Straw return raises soil organic carbon and modestly increases maize yield on purple-soil sloping croplands of the Sichuan Basin: a meta-analysis*（提交至 *Soil Use and Management*）。
- 数据版本：Zenodo record `10.5281/zenodo.25125597`，`zenodo_package_v1.1.zip`（v1.1 修正版，2026-12-11）。
- 参考输出：`analysis/reference_outputs/rerun_key_results.csv`（R 4.6.2, metafor 5.2.1, clubSandwich 0.7.0）。

## 2. 输入与口径边界

| 输入文件 | 行数 | 口径 |
| --- | --- | --- |
| `data/points_v14.csv` | 9 项试验 | 玉米产量对数响应比 `yi`、抽样方差 `vi`、还田方式 `placement`；共 23 对观测 |
| `data/soc_points_v14.csv` | 5 项试验 | 仅总碳（`carbon_form = total`）的 SOC 对数响应比 |

边界约定：

1. 还田方式元回归剔除混合方式试验 `Yanting-2018`（`placement = Both`），三类模型 `k = 8`。
2. 产量与 SOC 分别建模，不联合估计；4 项同时报告两个结局的试验在两套模型中各自出现。
3. 效应百分比一律 `(exp(b) - 1) × 100`，不跳过对数尺度换算。
4. 不纳入检索筛选流程计数与 PRISMA 流程图（其审计脚本依赖商业数据库原始导出，数据包未再分发）。
5. `v1.1` 修正项：`Yanting-2005` 产量效应等权均值 `yi = 0.020978, vi = 0.0013228`（v1.0 的 0.02108 为已修正错误）。

## 3. 待复现指标清单（32 个分析行）

| 组别 | 分析项 | k | 模型 |
| --- | --- | --- | --- |
| 主模型 | Yield DL / REML / FE | 9 | 随机效应 / 随机效应 / 固定效应 |
| 留一法 | Yield LOO drop × 9 项试验 | 8 | DL |
| 调节效应 | Placement 3-class fitted: Buried / Incorporated / Mulch | 4 / 2 / 2 | REML 元回归，QM(df=2) |
| 调节效应 | Placement 2-class fitted: NonMulch / Mulch | 6 / 2 | REML 元回归，QM(df=1) |
| 敏感性 | Yield 方差 ×3；drop Beibei-266；drop Renshou；仅 SOC 报告试验 4 项；仅坡耕地试验 4 项 | 9 / 8 / 8 / 4 / 4 | DL |
| 稳健推断 | Yield CR2（β、SE；区间与 p 按参考值登记） | 9 | REML + CR2 |
| 主模型 | SOC DL / REML | 5 | 随机效应 |
| 留一法 | SOC LOO drop × 5 项试验 | 4 | DL |
| 敏感性 | SOC 方差 ×3；Yanting-2005 离散度按 SE 处理 | 5 / 5 | DL |

## 4. 验收标准

| 度量 | 绝对容差 | 相对容差 | 判定 |
| --- | --- | --- | --- |
| `percent`、`lo`、`hi` | 0.005 个百分点 | 0.5% | 满足其一即 PASS |
| `p` | 0.0005 | 1% | 同上 |
| `tau2`、`I2`、`Q` | 1e-6 | 1% | 同上 |

- 任一指标超出容差即 FAIL，须定位到实现差异并修正后重跑。
- 未由 Python 重新实现而按参考值登记的行（`source = reference-only`）记为 REF_ONLY，不计入 PASS。
- 页面与 README 引用的每个数字必须来自 `outputs/results_python.csv` 或经校验的参考值，不得手工录入。

## 5. 验收结果（2026-12-18 运行）

- 32 个分析行全部对齐；**PASS 202 个数值 / 0 FAIL / 0 WARN / 1 行 REF_ONLY（Yield CR2）**；
- 效应与 CI 最大绝对偏差 0.0049 个百分点；τ² / I² / Q 最大相对偏差 0.08%；
- CR2 行独立复算 β = 8.9262%、SE = 0.0362，与参考一致。
- 结果文件：`outputs/results_python.csv`、`outputs/verification.csv`、`outputs/verification_summary.json`、`outputs/cr2_crosscheck.json`。
