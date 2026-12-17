# Independent rerun for the submitted manuscript (v14, 2026-12-11).
# Working directory: the "analysis" folder that contains this file.
# Inputs: ../data/points_v14.csv (9 experiment-level yield effects, 23 paired observations)
#         ../data/soc_points_v14.csv (5 experiment-level SOC effects, total carbon only)
# Outputs: rerun_models_results.txt, rerun_key_results.csv
suppressPackageStartupMessages({library(metafor); library(clubSandwich)})
options(stringsAsFactors = FALSE)
sink("rerun_models_results.txt", split = FALSE)
pc <- function(x) (exp(as.numeric(x)) - 1) * 100
fmt <- function(m, label) {
  cat(sprintf("%-46s k=%d  %+8.4f%% (%+8.4f, %+8.4f)  p=%.6f  tau2=%.7f  I2=%.4f  Q=%.4f\n",
              label, as.integer(m$k), pc(m$b), pc(m$ci.lb), pc(m$ci.ub), as.numeric(m$pval),
              as.numeric(m$tau2), as.numeric(m$I2), as.numeric(m$QE)))
}
results <- list()
push <- function(df) results[[length(results) + 1]] <<- df
addres <- function(label, m, k = NULL) {
  push(data.frame(
    analysis = label, k = if (is.null(k)) as.integer(m$k) else as.integer(k),
    percent = pc(m$b), lo = pc(m$ci.lb), hi = pc(m$ci.ub),
    p = as.numeric(m$pval), tau2 = as.numeric(m$tau2), I2 = as.numeric(m$I2), Q = as.numeric(m$QE)))
  fmt(m, label)
}

pi_t <- function(m) {
  se <- sqrt(as.numeric(m$se)^2 + as.numeric(m$tau2))
  tc <- qt(.975, df = as.integer(m$k) - 1)
  c(pc(as.numeric(m$b) - tc * se), pc(as.numeric(m$b) + tc * se))
}
cat("ENVIRONMENT\n")
cat(R.version.string, "\n")
cat("metafor", as.character(packageVersion("metafor")),
    "clubSandwich", as.character(packageVersion("clubSandwich")), "\n\n")

d <- read.csv("../data/points_v14.csv")
cat("YIELD INPUT: rows =", nrow(d), " experiments =", length(unique(d$study)), "\n")
print(d)
cat("\n=== YIELD: MAIN (DL), REML, FE ===\n")
m  <- rma(yi, vi, data = d, method = "DL");  addres("Yield DL (9 experiments)", m)
mr <- rma(yi, vi, data = d, method = "REML"); addres("Yield REML", mr)
fe <- rma(yi, vi, data = d, method = "FE");  addres("Yield FE", fe)
cat(sprintf("Higgins I2 = %.4f%%  H2 = %.4f\n", as.numeric(m$I2), as.numeric(m$H2)))
piy <- pi_t(m)
cat(sprintf("95%% prediction interval (t, df = %d): %+.4f%% to %+.4f%%\n", m$k - 1, piy[1], piy[2]))

cat("\n=== YIELD: WEIGHTS AND PER-EXPERIMENT EFFECTS ===\n")
print(data.frame(study = d$study, percent = pc(d$yi), weight = round(as.numeric(weights(m)) / sum(weights(m)) * 100, 2)))

cat("\n=== YIELD: Q CONTRIBUTION (FE weights) ===\n")
qi <- (1 / d$vi) * (d$yi - as.numeric(fe$b))^2
print(data.frame(study = d$study, Qi = round(qi, 4), percent = round(100 * qi / sum(qi), 2)))
cat("sum Qi =", round(sum(qi), 4), " QE =", round(as.numeric(m$QE), 4), "\n")

cat("\n=== YIELD: LEAVE-ONE-OUT (DL) ===\n")
for (i in seq_len(nrow(d))) addres(paste0("Yield LOO drop ", d$study[i]), rma(yi, vi, data = d[-i, ], method = "DL"))

cat("\n=== YIELD: PLACEMENT (REML, Yanting-2018 excluded: mixed) ===\n")
d8 <- d[d$placement != "Both", ]
d8$placement <- factor(d8$placement, levels = c("Buried", "Incorporated", "Mulch"))
null3 <- rma(yi, vi, data = d8, method = "REML")
mod3  <- rma(yi, vi, data = d8, method = "REML", mods = ~ placement)
cat(sprintf("null tau2 = %.7f  residual tau2 = %.7f  R2 = %.4f%%  QM = %.6f  df = %d  p = %.6f\n",
            as.numeric(null3$tau2), as.numeric(mod3$tau2),
            100 * (as.numeric(null3$tau2) - as.numeric(mod3$tau2)) / as.numeric(null3$tau2),
            as.numeric(mod3$QM), as.integer(mod3$QMdf[1]), as.numeric(mod3$QMp)))
new3 <- list(Buried = c(0, 0), Incorporated = c(1, 0), Mulch = c(0, 1))
for (nm in names(new3)) {
  pr <- predict(mod3, newmods = new3[[nm]])
  cat(sprintf("3-class %-12s fitted = %+.4f%%  CI (%+.4f, %+.4f)  k = %d\n",
              nm, pc(pr$pred), pc(pr$ci.lb), pc(pr$ci.ub), sum(d8$placement == nm)))
  push(data.frame(analysis = paste("Placement fitted", nm), k = sum(d8$placement == nm),
    percent = pc(pr$pred), lo = pc(pr$ci.lb), hi = pc(pr$ci.ub), p = NA, tau2 = as.numeric(mod3$tau2), I2 = NA, Q = NA))
}
d8$pl2 <- factor(ifelse(d8$placement == "Mulch", "Mulch", "NonMulch"), levels = c("NonMulch", "Mulch"))
null2 <- rma(yi, vi, data = d8, method = "REML")
mod2  <- rma(yi, vi, data = d8, method = "REML", mods = ~ pl2)
cat(sprintf("2-class null tau2 = %.7f  residual tau2 = %.7f  QM = %.6f  df = %d  p = %.6f\n",
            as.numeric(null2$tau2), as.numeric(mod2$tau2), as.numeric(mod2$QM),
            as.integer(mod2$QMdf[1]), as.numeric(mod2$QMp)))
for (nm in c("NonMulch", "Mulch")) {
  pr <- predict(mod2, newmods = ifelse(nm == "Mulch", 1, 0))
  cat(sprintf("2-class %-12s fitted = %+.4f%%  CI (%+.4f, %+.4f)  k = %d\n",
              nm, pc(pr$pred), pc(pr$ci.lb), pc(pr$ci.ub), sum(d8$pl2 == nm)))
  push(data.frame(analysis = paste("Placement 2-class fitted", nm), k = sum(d8$pl2 == nm),
    percent = pc(pr$pred), lo = pc(pr$ci.lb), hi = pc(pr$ci.ub), p = NA, tau2 = as.numeric(mod2$tau2), I2 = NA, Q = NA))
}

cat("\n=== YIELD: SENSITIVITIES ===\n")
d3 <- d; d3$vi <- d3$vi * 3
addres("Yield all variances x3", rma(yi, vi, data = d3, method = "DL"))
addres("Yield drop Beibei-266", rma(yi, vi, data = d[d$study != "Beibei-266", ], method = "DL"))
addres("Yield drop Renshou", rma(yi, vi, data = d[d$study != "Renshou", ], method = "DL"))
soc5 <- d[d$study %in% c("Renshou", "Yanting-2005", "Yanting-2002", "Ziyang"), ]
addres("Yield four SOC-reporting experiments", rma(yi, vi, data = soc5, method = "DL"))
slope4 <- d[d$study %in% c("Yanting-2002", "Zhongxian", "SWU", "Ziyang"), ]
addres("Yield four slope-reported experiments", rma(yi, vi, data = slope4, method = "DL"))

cat("\n=== YIELD: CR2 (rma.mv REML + clubSandwich, Satterthwaite) ===\n")
mm <- rma.mv(yi, vi, random = ~ 1 | study, data = d, method = "REML")
ct <- coef_test(mm, vcov = "CR2", cluster = d$study, test = "Satterthwaite")
tc <- qt(.975, df = ct$df_Satt)
lo <- ct$beta - tc * ct$SE; hi <- ct$beta + tc * ct$SE
cat(sprintf("rows = %d  clusters = %d  sigma2 = %.7f\n", nrow(d), length(unique(d$study)), as.numeric(mm$sigma2[1])))
cat(sprintf("CR2 beta = %+.4f%%  CI (%+.4f, %+.4f)  SE = %.4f  df = %.2f  p = %.4f\n",
            pc(ct$beta), pc(lo), pc(hi), ct$SE, ct$df_Satt, ct$p_Satt))
push(data.frame(analysis = "Yield CR2", k = nrow(d), percent = pc(ct$beta),
  lo = pc(lo), hi = pc(hi), p = ct$p_Satt, tau2 = as.numeric(mm$sigma2[1]), I2 = NA, Q = NA))

cat("\n\n############ SOC (total carbon only, k = 5) ############\n")
s <- read.csv("../data/soc_points_v14.csv")
cat("SOC INPUT: rows =", nrow(s), " experiments =", length(unique(s$study)), "\n")
print(s)
ms  <- rma(yi, vi, data = s, method = "DL");   addres("SOC DL (5 experiments, total carbon)", ms)
msr <- rma(yi, vi, data = s, method = "REML"); addres("SOC REML", msr)
fes <- rma(yi, vi, data = s, method = "FE")
pis <- pi_t(ms)
cat(sprintf("95%% prediction interval (t, df = %d): %+.4f%% to %+.4f%%\n", ms$k - 1, pis[1], pis[2]))

cat("\n=== SOC: WEIGHTS AND PER-EXPERIMENT EFFECTS ===\n")
print(data.frame(study = s$study, percent = pc(s$yi), weight = round(as.numeric(weights(ms)) / sum(weights(ms)) * 100, 2)))

cat("\n=== SOC: Q CONTRIBUTION (FE weights) ===\n")
qs <- (1 / s$vi) * (s$yi - as.numeric(fes$b))^2
print(data.frame(study = s$study, Qi = round(qs, 4), percent = round(100 * qs / sum(qs), 2)))
cat("sum Qi =", round(sum(qs), 4), " QE =", round(as.numeric(ms$QE), 4), "\n")

cat("\n=== SOC: LEAVE-ONE-OUT (DL) ===\n")
for (i in seq_len(nrow(s))) addres(paste0("SOC LOO drop ", s$study[i]), rma(yi, vi, data = s[-i, ], method = "DL"))

cat("\n=== SOC: SENSITIVITIES ===\n")
s3 <- s; s3$vi <- s3$vi * 3
addres("SOC all variances x3", rma(yi, vi, data = s3, method = "DL"))
# S10 (Yanting-2005, Table 4.2) reports +/- with no statement of what it is;
# treating the +/- as standard errors multiplies that experiment's sampling variance by 3.
s10 <- s; s10$vi[s10$study == "Yanting-2005"] <- s10$vi[s10$study == "Yanting-2005"] * 3
addres("SOC S10 dispersion treated as SE", rma(yi, vi, data = s10, method = "DL"))

write.csv(do.call(rbind, results), "rerun_key_results.csv", row.names = FALSE)
cat("\nWROTE rerun_key_results.csv\n")
sink()
cat("Completed: see rerun_models_results.txt and rerun_key_results.csv\n")
