# Data and code for the purple-soil straw-return meta-analysis

Version 1.1 ｜ December 2026 ｜ License: CC-BY-4.0

Version 1.0 was released on 2026-12-11; Version 1.1 is a correction release and is described in the first section below.

This package contains the derived data, code and audit material behind the manuscript *Straw return raises soil organic carbon and modestly increases maize yield on purple-soil sloping croplands of the Sichuan Basin: a meta-analysis* (submitted to Soil Use and Management).

This is the first public release (2026-12-11); it supersedes the internal working drafts circulated before submission. Relative to those drafts: the yield input uses four within-experiment pairs for the Zhongjiang two-year experiment (`data/points_v14.csv`); the SOC input is restricted to total carbon, k = 5 (`data/soc_points_v14.csv`), and the Renshou SOC effect was recomputed from six within-season contrasts; two rows of the screening master table were recoded (C0453 to "same-data duplicate", C2084 to "same-platform derivative"); the PRISMA diagram and checklist carry the final counts; and the analysis script reproduces every submitted number from the two input files alone.

## What changed in 1.1

Version 1.0 deposited `yi = 0.02108` for the Yanting-2005 yield effect. That experiment contributes three straw contrasts sharing one unamended control (control 6115 ± 342 kg ha-1, n = 3; treatments 6217 ± 330, 6254 ± 269 and 6263 ± 337). Section 2.4 of the manuscript specifies that these three contrasts are combined **as an equal-weight mean, with an analytic variance in which the shared control enters once**, v = Sv_T/k^2 + v_C with k = 3. The equal-weight mean is 0.0209779 and its variance 0.0013228. The deposited 0.02108 was an inverse-variance point estimate paired with that equal-weight variance: the point estimate and the variance came from two different combination rules. Version 1.1 replaces the cell with the equal-weight values (yi = 0.020978, vi = 0.0013228; the variance moves only in its seventh decimal place, 0.0013230 -> 0.0013228, which is the same analytic value at six decimals).

Three files change; all other files are byte-identical to Version 1.0:

```
data/points_v14.csv                                     one cell: 0.02108 -> 0.020978
  sha256 638499e8bdc91b3d3825189a1335f419d4f34b719f421f1960d931411bba89dd
  ->     c2d1178a271c22ab8da8bc3c4079ff2f861c8809fb6603b12a541cdf78b1e811
analysis/reference_outputs/rerun_models_results.txt     re-run of the unchanged script on the corrected input
  sha256 1cf725d39d87a10a50cb25567e6bdf3ddad90943963864d43b0b813b8c853c12
  ->     9506894f8a9f499d5783a037088808646cb61e33b25078fbebf6463ed106eb7e
analysis/reference_outputs/rerun_key_results.csv        same re-run, tabulated
  sha256 62cec5827508fdbcc8249a4f51cc8a8fdf8ca6638ecff534e077f9be484373ed
  ->     a5a3661cd737e8d120015d09e65d72857ad1e79fbf549615a4bbd446e4e5fda6
```

`analysis/rerun_models_v14.R` is unchanged and reproduces the new reference outputs from `data/points_v14.csv` alone.

Effect on the reported results: 20 of the 121 output lines move, all in the third or fourth decimal. One printed value crosses a rounding boundary: the incorporation fitted mean moves from +2.6523% to +2.6456%, that is from +2.7% to +2.6% at one decimal place; the three-class placement test stays at QM = 4.09, df = 2, P = 0.129. The pooled yield effect moves from +8.6275% to +8.6260% (95% CI +2.1308 to +15.5342), the REML fit from +8.9277% to +8.9263%, and the CR2 fit from +8.9276% to +8.9262% (SE 0.0362, df 7.25, P = 0.049); all remain identical at the precision printed in the manuscript. tau-squared, I-squared, Q, the 95% prediction interval, the nine leave-one-out estimates and the sensitivity analyses are unchanged at that precision, and the whole SOC chain is unaffected.

The manuscript cites the concept DOI (10.5281/zenodo.24707112), which resolves to the latest version, so no change to the article was required.

## What is in the package

```
LICENSE.txt                              CC-BY-4.0 license terms

screening/
  统一筛选主表_2086_20261211.csv          2,086 de-duplicated records; disposition and reason code for each
  全文台账_119条_重建版_20261130.csv       full-text ledger rebuilt from the master table: 109 database-stream + 10 other-source reports
  全文筛选判定_129条_全量_20261201.csv      raw file inventory (119 literature rows + 6 non-literature files + 4 duplicate or redundant assessment copies); provenance only, not the manuscript denominator

extraction/
  提取核对表_72条_20261211.csv             record-level extraction check: mean, dispersion, n, source table or figure, per report
  可计算观测实数表_20261122_历史工作底稿.xlsx     earlier working log of the extraction; retained for provenance only, superseded by `data/`

data/
  points_v14.csv                         nine experiment-level yield effects (yi, vi, placement), 23 paired observations
  soc_points_v14.csv                     five experiment-level SOC effects (yi, vi), total carbon only

analysis/
  rerun_models_v14.R                     the reported models, all sensitivity analyses and the placement moderator
  soc_observations_reconstructed.csv     observation-level SOC inputs from which the five experiment-level effects were combined; the aggregate-carbon rows of Beibei-266 are kept for provenance and are not used
  audit_search_repro.py                  search-count audit; requires the original database exports (not included)
  reference_outputs/
    rerun_models_results.txt             console output of a successful run of rerun_models_v14.R
    rerun_key_results.csv                tabulated key results of that run

digitisation/
  Wang2025_Fig6_读数底稿_20261130/        the figure-reading dossier for the one figure-derived yield pair:
                                         00 reconstruction note, 01 15-bar readings, 02 six pairings,
                                         03 annotated panel, 04 three-equation calibration and residuals

prisma/
  PRISMA2020流程图_20261211.png            flow diagram, 300 dpi
  PRISMA2020清单_20261211.csv/.md          PRISMA 2020 checklist, 27 items (13 split a-f), mapped to sections
```

## How to reproduce the analysis

Requirements: R 4.6.2, `metafor` (5.2.1) and `clubSandwich` (0.7.0).

```r
setwd("analysis")            # the folder that contains rerun_models_v14.R
source("rerun_models_v14.R")
```

The script reads `../data/points_v14.csv` and `../data/soc_points_v14.csv` and writes `rerun_models_results.txt` and `rerun_key_results.csv` into the working directory. Expected output is reproduced in `analysis/reference_outputs/`. Every number quoted in the manuscript is printed by this script: the DL, REML and FE pooled effects, the Q decomposition on fixed-effect weights, all leave-one-out estimates, the three-class and two-class placement models (fitted group means from `predict()`), the variance stress tests, the CR2 interval, and the two SOC sensitivities.

`audit_search_repro.py` regenerates the search and de-duplication counts from the raw exports. **Those exports are not redistributed** (database terms of use), so the script only runs if the exports are obtained from the corresponding author.

## Provenance and counts

- 2,086 de-duplicated clusters were screened; 1,986 were excluded on title and abstract, leaving 100 full texts from the database stream (a further 10 reports came from citation tracking and thesis checking).
- Of the 100 database full texts, 70 were excluded, 9 await author reply (window closes 23 December 2026) and 21 were retained (12 contributing to a pooled analysis, 9 to sensitivity or mechanistic support). The 21 retained reports plus the 10 other-source reports describe 10 field experiments; 14 reports (12 contributing and 2 companion reports of experiments already included) are cited for those experiments.
- The 70 full-text exclusions fall into three groups: **57** eligibility or no-target-outcome defects, **3** non-maize season, and **10** reports that are not independent of an included experiment (6 same-data duplicates, 3 same-platform derivatives, 1 repeat sampling of the same plots in an earlier year). Within the 57, **27** carry a specific reason code in `复核类别` (17 no yield or SOC outcome, 6 design or dispersion, 4 no straw arm or improper amendment) and the remaining **30** are recorded as eligibility failures without a sub-code. The manuscript's Figure 1 reports the 57/3/10 split.
- Nine experiments contribute grain yield (23 paired observations) and five contribute SOC (total carbon); four experiments contribute both.
- The screening table in `screening/` is the canonical copy. A second copy exists elsewhere in the working archive; this package uses the `04_主表` version, in which C0453 is coded as a same-data duplicate and C2084 as a same-platform derivative.
- The rebuilt ledger (`全文台账_119条_重建版_20261130.csv`) reconciles to Appendix A: of the 119 records, 88 were excluded at full text, 10 remain pending author reply, and 21 were retained. The 129-row file is the raw file inventory, kept for provenance; it is not the manuscript denominator.
- Ledger category ↔ Appendix A crosswalk:
  - 排除（C）42 = database 37 (35 eligibility + 2 biochar/biogas-only) + other-source 5 eligibility. **Recoded 2026-12-03:** 33 of the reports formerly labelled derivative are substantive and now sit under eligibility, taking the database eligibility group from 37 to 68.
  - 同平台衍生 39 = database 39 derivative reports. The label is kept in the ledger as the pre-revision record; the current coding in the master table splits these 39 into 6 duplicate or repeat-sampling reports of included experiments (5 same-data duplicates, 1 repeat sampling of the same plots in an earlier year) and 33 eligibility defects.
  - 不入（季别/设计）7 = database 3 non-maize season + other-source 4 crop/season/design mismatch. After recoding the database group is 5, so the ledger total becomes 9.
  - 待核 10 = database 9 awaiting author reply + other-source 1.
  - The nine records "previously flagged for retrieval" were assessed and excluded on 2026-11-30 (seven further reports of the Yanting platform, two eligibility) and are counted within the 79 database exclusions; they are a different batch from the nine awaiting author correspondence. Appendix A therefore reports 109 database reports all assessed, with no "remain to be assessed" category.

## Key results reproduced by the script

| Analysis | k | Estimate (95% CI) | τ² | I² | Q |
| --- | --- | --- | --- | --- | --- |
| Yield, DL | 9 | +8.63% (+2.13, +15.54) | 0.00507 | 68.6% | 25.52 (df 8) |
| Yield, REML | 9 | +8.93% (+1.42, +16.99) | 0.00781 | 77.1% | 25.52 |
| Yield, FE | 9 | +4.92% (+2.12, +7.79) | — | — | — |
| Yield, CR2 (Satterthwaite) | 9 | +8.93% (+0.06, +18.59), p = 0.049 | — | — | — |
| Yield, drop Renshou | 8 | +3.72% (+0.91, +6.62) | 0 | 0% | 5.42 |
| Yield, drop Beibei | 8 | +10.28% (+2.17, +19.03) | 0.00730 | 66.5% | 20.89 |
| Yield, all variances ×3 | 9 | +5.45% (+0.10, +11.09) | 0.00044 | 5.9% | 8.51 |
| SOC, DL (total C) | 5 | +28.74% (+16.34, +42.45) | 0.01017 | 86.7% | 29.97 (df 4) |
| SOC, all variances ×3 | 5 | +28.28% (+15.90, +41.98) | 0.00704 | 60.0% | 9.99 |
| SOC, S10 dispersion as SE | 5 | +27.71% (+16.85, +39.58) | 0.00689 | 76.5% | 17.04 |

Placement (REML, Yanting-2018 excluded as mixed): QM = 4.09, df = 2, p = 0.129; fitted means +5.87% (buried), +2.65% (incorporated) and +23.80% (mulch); mulch versus non-mulch QM = 4.69, p = 0.030.

## The one figure-derived point

Nine of the ten experiments report yield dispersion numerically. The tenth (Wang 2025, Ziyang) reports it graphically. Its values were read from the vector PDF on a calibrated axis, and the calibration is documented in `digitisation/`:

- axis scale 96.90 kg ha⁻¹ per pixel; bar baseline at y = 564.04;
- additive baseline offset k = 1,151 kg ha⁻¹, fitted to the three cross-treatment percentages reported in the source, with residuals within 0.03 percentage points;
- calibrated TR2 → TR4 change +7.99%, against +8.11% from the original digitisation used in the model.

## Not included

- Original bibliographic exports (CNKI, Wanfang, VIP, Web of Science, CAB Abstracts, ProQuest): licence terms prohibit bulk redistribution. Available from the corresponding author on reasonable request.
- Full texts of the included reports: copyright remains with the publishers.

## Citation

Lin, J., & Dong, J. (2026). Data and code for: Straw return raises soil organic carbon and modestly increases maize yield on purple-soil sloping croplands of the Sichuan Basin: a meta-analysis (Version 1.0) [Data set]. Zenodo. https://doi.org/10.5281/zenodo.24707113
