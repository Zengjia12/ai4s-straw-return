# 统计参考：Meta 分析引擎的口径与验收阈值

本文件是 `scripts/meta_models.py` 的公式与约定说明。所有模型作用于对数响应比
`yi` 与抽样方差 `vi`；报告值换算为百分比 `(exp(b) - 1) × 100`。

## 1. 模型与公式

| 符号 | 含义 |
| --- | --- |
| `k` | 纳入的试验数（效应量个数） |
| `w_i = 1 / vi` | 固定效应权重 |
| `w_i* = 1 / (vi + tau2)` | 随机效应权重 |
| `Q = Σ w_i (yi - b_FE)^2` | 固定效应加权离差平方和，df = k - 1 |
| `SE(b)` | `sqrt(1 / Σ w_i*)` |

### 1.1 固定效应（FE）

`tau2 = 0`，`b = Σ w_i yi / Σ w_i`，`Q ~ chi2(k-1)`。
区间用正态分位数：`b ± 1.96 SE`。

### 1.2 DerSimonian-Laird（DL）

```
tau2 = max(0, (Q - (k - 1)) / (Σw_i - Σw_i^2 / Σw_i))
b    = Σ w_i* yi / Σ w_i*
SE   = sqrt(1 / Σ w_i*)
```

区间：`b ± z_0.975 SE`，`p = 2Φ(-|b/SE|)`。

### 1.3 REML

通过数值优化最大化受限对数似然（省去常数）：

```
ℓ(tau2) = -0.5 * [ Σ ln(vi + tau2) + ln|X'WX| + Σ w_i* (yi - X b)^2 ]
```

实现：`0` 与几何网格粗搜后，在最优值邻域做有界 Brent 精化（容差 `1e-12`），
并显式比较 `tau2 = 0` 的边界解。`metafor` 的 REML 与本实现允许 `tau2` 存在
约 1e-6 量级的优化器差异（相对偏差 < 0.1%，在容差内）。

## 2. 异质性统计量

- `I2`：固定效应 / DL 使用 `max(0, (Q - (k-1)) / Q) × 100%`；REML 使用
  `tau2 / (tau2 + s2) × 100%`，其中 `s2 = (k-1)·Σw / [(Σw)^2 - Σw^2]`，`w = 1/vi`
  为典型组内方差（与 `metafor` 行为一致）。
- `H2 = Q / (k - 1)`。
- `Q` 的 p 值来自 `chi2(k-1)` 右尾；不要把 `Q` 与 `tau2` 的显著性混为一谈。

## 3. 预测区间

```
PI = b ± t_{0.975, k-1} · sqrt(SE^2 + tau2)
```

预测区间刻画「下一项新试验」的效应范围，自由度用 `k - 1` 的 t 分布；它与合并
效应的置信区间含义不同，报告中不可互换。

## 4. 留一法（LOO）

逐一剔除第 i 项试验后重跑指定模型（默认 DL），记录 `k, percent, lo, hi, p,
tau2, I2, Q`。用于识别对合并结果有杠杆的单项试验。

## 5. 混合效应元回归（亚组调节）

```
yi = Xi β + ui + ei,   ui ~ N(0, tau2),  ei ~ N(0, vi)
beta = (X' W X)^-1 X' W y,   W = diag(1 / (vi + tau2))
QM  = beta_mod' V_mod^-1 beta_mod ~ chi2(q)
```

- `tau2` 用 REML 估计（含调节变量的受限似然）。
- `QM` 只检验调节变量对应的系数块（不含截距），`df = q`。
- 因子编码使用 treatment 对照（如 `Buried` 为基准，`Incorporated`、`Mulch` 为哑变量）。
- `predict(x_new)` 返回 `x_new·beta ± z_0.975 · sqrt(x_new V x_new')`（正态区间）。
- 仍需给出空模型 `tau2` 与残差 `tau2`，以计算 `R2 = 1 - tau2_mod / tau2_null`。

## 6. 小样本稳健方差（CR2）

对于一簇一观测的设计（本技能实现范围）：

```
h_j = w_j / Σw,  A_j = (1 - h_j)^(-1/2),  e_j = y_j - b
Var_CR2(b) = Σ_j (A_j w_j e_j)^2 / (Σw)^2
```

`beta` 与 CR2 标准误可与 R `clubSandwich` 对照；Satterthwaite 自由度未包含在本
引擎中时，不得用正态区间冒充 CR2 区间，应在结果表标注 `reference-only`。

## 7. 验收阈值（默认）

| 度量 | 绝对容差 | 相对容差 |
| --- | --- | --- |
| 效应 / CI 上下限（百分比） | 0.005 个百分点 | 0.5% |
| p 值 | 0.0005 | 1% |
| tau2 / I2 / Q | 1e-6 | 1% |

判定规则：绝对或相对任一满足即 `PASS`；否则 `FAIL`。参考表中有而本引擎未复算
（且已在结果表标注 `source=reference-only`）的行记为 `REF_ONLY`，不计入 `PASS`。

## 8. 与 metafor 的已知差异清单

- REML 的 `tau2` 数值优化器差异：约 1e-6 量级。
- `metafor` 的 `I2` 在 REML 下按 `tau2/(tau2+s2)` 报告，本引擎已对齐。
- CR2 的 Satterthwaite 自由度不在本引擎内。
