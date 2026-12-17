from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

METRICS_PATH = Path("results/metrics.json")
NBHD_CSV = Path("reports/neighbourhood_unavailability.csv")
OUT_PNG = Path("docs/neighbourhood_unavailability.png")
OUT_MD = Path("docs/index.md")


def main() -> None:
    metrics = json.loads(METRICS_PATH.read_text(encoding="utf-8"))
    df = pd.read_csv(NBHD_CSV).query("listings >= 30").sort_values("mean", ascending=True).copy()
    OUT_PNG.parent.mkdir(parents=True, exist_ok=True)

    fig, ax = plt.subplots(figsize=(9, max(5, len(df) * 0.28)))
    y = range(len(df))
    means = df["mean"] * 100
    err_low = (df["mean"] - df["ci_low"]) * 100
    err_high = (df["ci_high"] - df["mean"]) * 100

    ax.errorbar(means, y, xerr=[err_low, err_high], fmt="o", capsize=3, color="#1f77b4")
    ax.set_yticks(list(y))
    ax.set_yticklabels(df["neighbourhood"])
    ax.set_xlabel("Share of nights unavailable (%)")
    ax.set_ylabel("Boston neighbourhood")
    ax.set_title("Boston Airbnb Calendar Unavailability by Neighbourhood (95% Host-Resampled CI)")
    ax.grid(axis="x", alpha=0.25)
    fig.tight_layout()
    fig.savefig(OUT_PNG, dpi=200)
    plt.close(fig)

    b_overall = metrics["build"]["finding"]["overall"]
    held = metrics.get("test", {}).get("held")
    held_str = (
        "held in the September 2026 check"
        if held is True
        else ("did not hold in the September 2026 check" if held is False else "is awaiting the September 2026 check")
    )

    page = f"""# Boston Airbnb Calendar Unavailability

Boston Airbnb listings were unavailable on **{b_overall['mean']*100:.0f}%** of their nights in June 2026, but it depends a lot on the neighbourhood: **{metrics['build']['finding']['top']['mean']*100:.0f}%** in {metrics['build']['finding']['top']['neighbourhood']}, only **{metrics['build']['finding']['bottom']['mean']*100:.0f}%** in {metrics['build']['finding']['bottom']['neighbourhood']}. This pattern **{held_str}**.

![Average share of nights unavailable across Boston neighbourhoods with 95% host-resampled confidence intervals](neighbourhood_unavailability.png)

*Each dot shows a neighbourhood's average share of unavailable nights, and each horizontal line shows the 95% confidence interval accounting for hosts who manage multiple listings.*

**Important limit:** Unavailable means booked by a guest *or* blocked by the host, so this is an upper limit on real bookings—and it only covers listings visible on Airbnb on the scrape dates, not other platforms.

---

**Credits:** Walid Elnozahy, Max Goldmuntz, and Ziang Chen (DS 5110, Northeastern University).  
**Data source:** [Inside Airbnb](https://insideairbnb.com/) (licensed under CC BY 4.0).  
**Full technical report:** [reports/final_report.pdf](https://github.com/walidelnozahy/ds5110-final-project-occupancy/blob/main/reports/final_report.pdf)
"""
    OUT_MD.write_text(page, encoding="utf-8")
    print(f"Wrote {OUT_PNG} and {OUT_MD}")


if __name__ == "__main__":
    main()
