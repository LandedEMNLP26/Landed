#!/usr/bin/env python3
"""Generate Figure 1 (horizontal bars + 95% Wilson CIs) for paper draft. Outputs figure1.png next to this script."""

from __future__ import annotations

import math
from pathlib import Path

import matplotlib.pyplot as plt

SCRIPT_DIR = Path(__file__).resolve().parent
OUT_PATH = SCRIPT_DIR / "figure1.png"

N = 143
# Integer successes matching headline percentages × n=143 from the paper figure
ACC2_K = 114
ACC4_K = 97
ACC6_K = 65

# Displayed percentages (verbatim from manuscript)
DISPLAY = (
    ("Acc-2 (Chapter, 2-digit)", ACC2_K, 79.72),
    ("Acc-4 (Heading, 4-digit)", ACC4_K, 67.83),
    ("Acc-6 (Subheading, 6-digit)", ACC6_K, 45.45),
)


def wilson_ci95(k: int, n: int) -> tuple[float, float]:
    """Wilson score interval on proportion, 95%; returns (lower, upper) as fractions."""
    z = 1.959963984540054  # Φ^{-1}(0.975)
    phat = k / n
    denom = 1 + z**2 / n
    centre = phat + z**2 / (2 * n)
    rad = z * math.sqrt((phat * (1 - phat) + z**2 / (4 * n)) / n)
    low = max(0.0, (centre - rad) / denom)
    high = min(1.0, (centre + rad) / denom)
    return low, high


def main() -> None:
    # Bars from bottom (Acc-6) to top (Acc-2): clearest depiction of collapse
    order = list(reversed(DISPLAY))
    labels = [o[0] for o in order]
    ks = [o[1] for o in order]
    pcts = [o[2] for o in order]

    y_pos = range(len(labels))
    xerr_low, xerr_high = [], []

    for k_i, pct in zip(ks, pcts):
        lo_f, hi_f = wilson_ci95(k_i, N)
        lo_pct, hi_pct = 100 * lo_f, 100 * hi_f
        xerr_low.append(pct - lo_pct)
        xerr_high.append(hi_pct - pct)

    errors = [xerr_low, xerr_high]

    fig, ax = plt.subplots(figsize=(7.5, 2.75), dpi=150)
    colors = ["#2c5282", "#4299e1", "#90cdf4"]
    ax.barh(
        list(y_pos),
        pcts,
        xerr=errors,
        height=0.55,
        color=colors,
        edgecolor="#1a202c",
        linewidth=0.6,
        capsize=4,
    )

    ax.set_yticks(list(y_pos))
    ax.set_yticklabels(labels, fontsize=9)
    ax.set_xlabel(
        "Accuracy (%), CBP benchmark (n = 143). Error bars: 95% Wilson score CI.",
        fontsize=9,
    )
    ax.set_xlim(0, 105)
    ax.grid(axis="x", linestyle="--", alpha=0.35)

    for pct, yi in zip(pcts, y_pos):
        ax.text(min(pct * 0.48, pct - 8), yi, f"{pct:.2f}%", va="center", fontsize=9, fontweight="bold", color="#1a202c")

    plt.tight_layout()
    plt.savefig(OUT_PATH, bbox_inches="tight")
    plt.close(fig)
    print("Wrote", OUT_PATH)


if __name__ == "__main__":
    main()
