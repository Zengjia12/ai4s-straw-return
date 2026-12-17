"""Publication-style matplotlib theme for scientific reports (light + dark aware)."""
from __future__ import annotations

import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib import font_manager

# Semantic palette (colour-blind safe, print friendly)
PALETTE = {
    "ink": "#1c2b26",        # primary text / near-black green
    "muted": "#5d6f68",      # secondary text
    "grid": "#dfe4dd",       # hairlines
    "paper": "#faf8f2",      # warm paper background (matches the report page)
    "card": "#ffffff",
    "primary": "#0f5d4a",    # deep green - pooled effect / highlights
    "primary_soft": "#cfe4dc",
    "effect": "#0f5d4a",     # point estimates
    "ci": "#7fa89c",         # confidence interval whiskers
    "accent": "#c8553d",     # terracotta - comparison / reference line
    "accent_soft": "#f2d3c9",
    "sand": "#d9b26f",       # neutral third series
    "blue": "#3f6d8e",
}

CJK_FONTS = ["Microsoft YaHei", "Noto Sans SC", "SimHei", "PingFang SC",
             "Source Han Sans SC", "WenQuanYi Micro Hei", "Arial Unicode MS"]
SERIF_FONTS = ["Noto Serif SC", "Source Han Serif SC", "SimSun", "Songti SC"]


def _has_font(name: str) -> bool:
    return any(f.name == name for f in font_manager.fontManager.ttflist)


def apply_style(serif: bool = False, size: float = 10) -> None:
    """Apply rcParams. Call once at the top of every figure script."""
    cjk = [f for f in (SERIF_FONTS if serif else CJK_FONTS) if _has_font(f)]
    family = cjk[:1] + ["DejaVu Sans"] if cjk else ["DejaVu Sans"]
    mpl.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": family,
        "font.size": size,
        "axes.unicode_minus": False,
        "figure.facecolor": PALETTE["paper"],
        "savefig.facecolor": PALETTE["paper"],
        "axes.facecolor": PALETTE["paper"],
        "axes.edgecolor": PALETTE["grid"],
        "axes.labelcolor": PALETTE["ink"],
        "axes.titlecolor": PALETTE["ink"],
        "axes.titlesize": size + 2,
        "axes.titleweight": "bold",
        "axes.labelsize": size,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": False,
        "xtick.color": PALETTE["muted"],
        "ytick.color": PALETTE["muted"],
        "xtick.labelcolor": PALETTE["ink"],
        "ytick.labelcolor": PALETTE["ink"],
        "xtick.labelsize": size - 1,
        "ytick.labelsize": size - 1,
        "legend.frameon": False,
        "legend.fontsize": size - 1,
        "lines.linewidth": 1.4,
        "axes.linewidth": 0.8,
        "savefig.dpi": 300,
        "svg.fonttype": "none",
        "figure.autolayout": False,
    })


def savefig(fig, stem, out_dir, formats=("png", "svg"), dpi: int = 300) -> list[str]:
    """Save a figure to <out_dir>/<stem>.{png,svg} with the paper background."""
    from pathlib import Path
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    for fmt in formats:
        p = out / f"{stem}.{fmt}"
        fig.savefig(p, dpi=dpi, facecolor=PALETTE["paper"], bbox_inches="tight",
                    pad_inches=0.12)
        paths.append(str(p))
    plt.close(fig)
    return paths
