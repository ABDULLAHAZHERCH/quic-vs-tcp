import glob
import os
import re
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

DATA_DIR = r"C:\wcmn_project2"
OUT_DIR = os.path.join(DATA_DIR, "plots")
os.makedirs(OUT_DIR, exist_ok=True)

# Consistent report-ready styling
plt.rcParams.update({
    "figure.facecolor": "white",
    "axes.grid": True,
    "grid.alpha": 0.3,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "font.size": 11,
})

COLORS = {"tcp": "#1f77b4", "quic": "#ff7f0e"}
LABELS = {"tcp": "TCP (Port 4434)", "quic": "QUIC / UDP (Port 4433)"}


def parse_filename(filepath):
    """Extract protocol, scenario name, and run number from filename."""
    base = os.path.basename(filepath).replace(".csv", "")
    match = re.match(r"^(tcp|quic)_(.+?)(?:_run(\d+))?$", base, re.IGNORECASE)
    if not match:
        return None, None, None
    proto = match.group(1).lower()
    scenario = match.group(2).lower()
    run = int(match.group(3)) if match.group(3) else 1
    return proto, scenario, run


def compute_stall_time(df, gap_threshold=1.0, low_mbps=0.1):
    """
    Estimate stall/freeze duration (in seconds) during a reconnect or handoff.
    Checks for:
      1) Time gaps > gap_threshold between consecutive CSV rows (socket freeze)
      2) Intervals where goodput_mbps <= low_mbps
    """
    if len(df) < 2:
        return 0.0
    diffs = df["time_sec"].diff().dropna()
    gap_stall = diffs[diffs > gap_threshold].sum()
    low_intervals = (df["goodput_mbps"] <= low_mbps).sum() * 0.5
    return round(float(gap_stall + low_intervals), 2)


def load_all_data():
    files = glob.glob(os.path.join(DATA_DIR, "tcp_*.csv")) + glob.glob(
        os.path.join(DATA_DIR, "quic_*.csv")
    )
    records = []
    dfs = {}  # (scenario, proto) -> list of (run, df)

    for fp in sorted(files):
        proto, scenario, run = parse_filename(fp)
        if not proto:
            continue
        try:
            df = pd.read_csv(fp)
        except Exception as e:
            print(f"[SKIP] {fp}: {e}")
            continue
        if df.empty or "goodput_mbps" not in df.columns:
            continue

        dfs.setdefault((scenario, proto), []).append((run, df))
        records.append({
            "scenario": scenario,
            "protocol": proto,
            "run": run,
            "avg_mbps": df["goodput_mbps"].mean(),
            "max_mbps": df["goodput_mbps"].max(),
            "p95_mbps": np.percentile(df["goodput_mbps"], 95),
            "total_mb": df["total_bytes"].max() / 1e6,
            "duration_s": df["time_sec"].max(),
            "stall_s": compute_stall_time(df),
            "file": os.path.basename(fp),
        })

    return pd.DataFrame(records), dfs


def plot_goodput_comparison(summary):
    """Bar chart comparing mean goodput (with std error bars) across all scenarios."""
    scenarios = sorted(summary["scenario"].unique())
    x = np.arange(len(scenarios))
    width = 0.35

    fig, ax = plt.subplots(figsize=(9, 5))
    for i, proto in enumerate(["tcp", "quic"]):
        means, stds = [], []
        for sc in scenarios:
            sub = summary[(summary["scenario"] == sc) & (summary["protocol"] == proto)]
            means.append(sub["avg_mbps"].mean() if not sub.empty else 0)
            stds.append(sub["avg_mbps"].std(ddof=0) if len(sub) > 1 else 0)
        bars = ax.bar(
            x + (i - 0.5) * width,
            means,
            width,
            yerr=stds,
            capsize=4,
            color=COLORS[proto],
            label=LABELS[proto],
        )
        for bar, val in zip(bars, means):
            if val > 0:
                ax.text(
                    bar.get_x() + bar.get_width() / 2,
                    bar.get_height() + 0.5,
                    f"{val:.1f}",
                    ha="center",
                    va="bottom",
                    fontsize=9,
                )

    ax.set_xticks(x)
    ax.set_xticklabels([s.replace("_", " ").title() for s in scenarios])
    ax.set_ylabel("Average Goodput (Mbps)")
    ax.set_title("TCP vs. QUIC Average Goodput by Scenario")
    ax.legend()
    fig.tight_layout()
    out = os.path.join(OUT_DIR, "1_goodput_comparison_bar.png")
    fig.savefig(out, dpi=300)
    plt.close(fig)
    print(f"Saved: {out}")


def plot_timelines(dfs):
    """Generate a time-series goodput recovery plot for each scenario."""
    scenarios = sorted({sc for sc, _ in dfs.keys()})
    for sc in scenarios:
        fig, ax = plt.subplots(figsize=(9.5, 4.8))
        plotted = False
        for proto in ["tcp", "quic"]:
            runs = dfs.get((sc, proto), [])
            if not runs:
                continue
            # Plot run 1 prominently; plot additional runs faintly for context
            runs_sorted = sorted(runs, key=lambda item: item[0])
            for idx, (run_num, df) in enumerate(runs_sorted):
                alpha = 0.95 if idx == 0 else 0.25
                lw = 2.0 if idx == 0 else 1.1
                label = f"{LABELS[proto]} (Run {run_num})" if idx == 0 else None
                ax.plot(
                    df["time_sec"],
                    df["goodput_mbps"],
                    color=COLORS[proto],
                    alpha=alpha,
                    linewidth=lw,
                    label=label,
                )
                plotted = True

        if not plotted:
            plt.close(fig)
            continue

        if any(k in sc for k in ["reconnect", "handoff", "roam"]):
            ax.axvline(5.0, color="#555555", linestyle="--", linewidth=1.2, label="~5s Event Trigger")

        ax.set_xlabel("Elapsed Time (seconds)")
        ax.set_ylabel("Instantaneous Goodput (Mbps)")
        ax.set_title(f"Goodput Over Time — {sc.replace('_', ' ').title()}")
        ax.legend()
        fig.tight_layout()
        out = os.path.join(OUT_DIR, f"2_timeline_{sc}.png")
        fig.savefig(out, dpi=300)
        plt.close(fig)
        print(f"Saved: {out}")


def plot_stall_times(summary):
    """Bar chart comparing detected stall/freeze time for reconnect/handoff/roam scenarios."""
    target = summary[summary["scenario"].str.contains("reconnect|handoff|roam", case=False)]
    if target.empty:
        print("[INFO] No reconnect/handoff/roam CSVs found yet — skipping stall-time chart.")
        return

    scenarios = sorted(target["scenario"].unique())
    x = np.arange(len(scenarios))
    width = 0.35

    fig, ax = plt.subplots(figsize=(8, 4.8))
    for i, proto in enumerate(["tcp", "quic"]):
        means, stds = [], []
        for sc in scenarios:
            sub = target[(target["scenario"] == sc) & (target["protocol"] == proto)]
            means.append(sub["stall_s"].mean() if not sub.empty else 0)
            stds.append(sub["stall_s"].std(ddof=0) if len(sub) > 1 else 0)
        bars = ax.bar(
            x + (i - 0.5) * width,
            means,
            width,
            yerr=stds,
            capsize=4,
            color=COLORS[proto],
            label=LABELS[proto],
        )
        for bar, val in zip(bars, means):
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                bar.get_height() + 0.08,
                f"{val:.2f}s",
                ha="center",
                va="bottom",
                fontsize=9,
            )

    ax.set_xticks(x)
    ax.set_xticklabels([s.replace("_", " ").title() for s in scenarios])
    ax.set_ylabel("Detected Stall / Freeze Duration (seconds)")
    ax.set_title("TCP vs. QUIC Stall Duration During Link Disruptions")
    ax.legend()
    fig.tight_layout()
    out = os.path.join(OUT_DIR, "3_reconnect_stall_comparison.png")
    fig.savefig(out, dpi=300)
    plt.close(fig)
    print(f"Saved: {out}")


def plot_goodput_cdf(dfs):
    """Empirical CDF comparing instantaneous goodput stability across protocols."""
    fig, ax = plt.subplots(figsize=(8, 4.8))
    for proto in ["tcp", "quic"]:
        vals = []
        for (sc, p), runs in dfs.items():
            if p == proto:
                for _, df in runs:
                    vals.extend(df["goodput_mbps"].values)
        if not vals:
            continue
        vals = np.sort(vals)
        y = np.arange(1, len(vals) + 1) / len(vals)
        ax.plot(vals, y, color=COLORS[proto], linewidth=2.0, label=LABELS[proto])

    ax.set_xlabel("Instantaneous Goodput (Mbps)")
    ax.set_ylabel("Cumulative Probability (CDF)")
    ax.set_title("Empirical CDF of Goodput Across All Runs")
    ax.legend()
    fig.tight_layout()
    out = os.path.join(OUT_DIR, "4_goodput_cdf.png")
    fig.savefig(out, dpi=300)
    plt.close(fig)
    print(f"Saved: {out}")


if __name__ == "__main__":
    summary, dfs = load_all_data()
    if summary.empty:
        print(f"No tcp_*.csv or quic_*.csv files found in {DATA_DIR}")
        raise SystemExit(1)

    print("\n=== SUMMARY BY SCENARIO & PROTOCOL ===")
    agg = (
        summary.groupby(["scenario", "protocol"])
        .agg(
            runs=("run", "count"),
            mean_mbps=("avg_mbps", "mean"),
            max_mbps=("max_mbps", "max"),
            mean_total_mb=("total_mb", "mean"),
            mean_stall_s=("stall_s", "mean"),
        )
        .round(2)
    )
    print(agg.to_string())
    print()

    plot_goodput_comparison(summary)
    plot_timelines(dfs)
    plot_stall_times(summary)
    plot_goodput_cdf(dfs)
    print(f"\nAll graphs saved to: {OUT_DIR}")
