"""Generate paired comparison figure from CSV summaries (optional matplotlib)."""
import csv
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def main():
    plt.style.use("seaborn-v0_8-whitegrid")
    cases = [("results", "Base"), ("high_fee", "Higher fee"),
             ("high_impact", "Higher adverse selection"), ("stress", "Both stresses")]
    data = {}
    for prefix, label in cases:
        with open(prefix + "_summary.csv", encoding="utf-8") as file:
            data[label] = {r["metric"]: r for r in csv.DictReader(file)}
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.6))
    for ax, metric, title in zip(axes, ["pnl", "inventory_rms"],
                                 ["Liquidation-adjusted P&L", "RMS inventory"]):
        for i, (_, label) in enumerate(cases):
            row = data[label][metric]
            avg, lo, hi = (float(row[k]) for k in ("paired_delta", "ci_low", "ci_high"))
            ax.errorbar(avg, i, xerr=[[avg-lo], [hi-avg]], fmt="o",
                        color="#177569", capsize=4, lw=2)
        ax.set_yticks(range(len(cases)), [label for _, label in cases] if metric == "pnl" else [""]*len(cases))
        ax.invert_yaxis()
        ax.axvline(0, color="#53616b", ls="--", lw=1)
        ax.set_title(title, loc="left", fontweight="bold")
        ax.set_xlabel("Skewed − symmetric (tick-lots)" if metric == "pnl" else "Skewed − symmetric (lots)")
        ax.grid(axis="y", visible=False)
    fig.suptitle("Inventory skew: risk reduction is not always higher P&L",
                 x=.06, ha="left", fontsize=15, fontweight="bold")
    fig.text(.06, .018, "Synthetic, 100 matched paths × 1,000 events per scenario. "
             "Approximate 95% paired-seed confidence intervals.",
             fontsize=9, color="#53616b")
    fig.tight_layout(rect=(0,.06,1,.92))
    fig.savefig("paired_comparison.png", dpi=180, bbox_inches="tight")


if __name__ == "__main__":
    main()
