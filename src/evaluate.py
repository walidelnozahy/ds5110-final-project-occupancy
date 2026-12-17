from __future__ import annotations

import json
import subprocess
from datetime import date
from pathlib import Path

import joblib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, r2_score

from model import bootstrap, prepare

SEPT_PARQUET = Path("data/derived/2026-09-19/listings_model.parquet")
MODEL_PATH = Path("data/derived/model.joblib")
METRICS_PATH = Path("results/metrics.json")
OUT_PNG = Path("reports/figures/june_vs_september.png")


def main() -> None:
    metrics = json.loads(METRICS_PATH.read_text(encoding="utf-8"))
    june = metrics["build"]["finding"]

    df = prepare(pd.read_parquet(SEPT_PARQUET))
    active = df[df["always_unavailable"] == 0].copy()

    model = joblib.load(MODEL_PATH)
    y_true = active["unavailable_share"].to_numpy()
    y_pred = model.predict(active)

    r2 = float(r2_score(y_true, y_pred))
    mae = float(mean_absolute_error(y_true, y_pred))

    overall = bootstrap(active)
    nbhd_rows = []
    for nbhd, g in active.groupby("neighbourhood"):
        if len(g) >= 30:
            stats = bootstrap(g)
            stats["neighbourhood"] = nbhd
            stats["listings"] = int(len(g))
            nbhd_rows.append(stats)
    nbhd_df = pd.DataFrame(nbhd_rows).sort_values("mean", ascending=False)

    june_top = june["top"]["neighbourhood"]
    june_bot = june["bottom"]["neighbourhood"]
    top5 = nbhd_df.head(5)["neighbourhood"].tolist()
    bot5 = nbhd_df.tail(5)["neighbourhood"].tolist()

    held = bool(
        (june["overall"]["low"] <= overall["mean"] <= june["overall"]["high"])
        and (june_top in top5)
        and (june_bot in bot5)
    )

    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    metrics["test"] = {
        "improved": {"r2": r2, "mae": mae},
        "finding": {
            "overall": overall,
            "top": nbhd_df[nbhd_df["neighbourhood"] == june_top].iloc[0].to_dict(),
            "bottom": nbhd_df[nbhd_df["neighbourhood"] == june_bot].iloc[0].to_dict(),
        },
        "commit": commit,
        "run_date": date.today().isoformat(),
        "held": held,
    }
    METRICS_PATH.write_text(json.dumps(metrics, indent=2), encoding="utf-8")

    OUT_PNG.parent.mkdir(parents=True, exist_ok=True)
    labels = ["Overall", june_top, june_bot]
    j_vals = [june["overall"], june["top"], june["bottom"]]
    s_vals = [overall, metrics["test"]["finding"]["top"], metrics["test"]["finding"]["bottom"]]

    x = np.arange(len(labels))
    w = 0.22
    fig, ax = plt.subplots(figsize=(8, 4.8))
    ax.errorbar(
        x - w / 2,
        [v["mean"] * 100 for v in j_vals],
        yerr=[[(v["mean"] - v["low"]) * 100 for v in j_vals], [(v["high"] - v["mean"]) * 100 for v in j_vals]],
        fmt="o",
        capsize=4,
        label="June 2026 (build)",
    )
    ax.errorbar(
        x + w / 2,
        [v["mean"] * 100 for v in s_vals],
        yerr=[[(v["mean"] - v["low"]) * 100 for v in s_vals], [(v["high"] - v["mean"]) * 100 for v in s_vals]],
        fmt="s",
        capsize=4,
        label="September 2026 (test)",
    )
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylabel("Mean share of nights unavailable (%)")
    ax.set_title(f"June vs. September 2026 (Held: {held})")
    ax.legend()
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(OUT_PNG, dpi=200)
    plt.close(fig)

    print(f"Commit: {commit} | R2: {r2:.3f} | MAE: {mae:.3f} | Held: {held}")


if __name__ == "__main__":
    main()
