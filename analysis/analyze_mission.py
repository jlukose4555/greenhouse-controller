"""
analyze_mission.py - fly missions, compute per-sol metrics, plot, print a scoreboard.
Writes: mission_log_<seed>.csv, per_sol_metrics.csv, and the PNG plots.

"""

import argparse
import math
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from martian_greenhouse_sim.constants import M4_SENSOR_FAULTS, SOL_SECONDS
from martian_greenhouse_sim.simulation import (
    load_student_controller,
    load_student_hardware,
    run_simulation,
)

# ----------------------------------------------------------------------------
# CONFIGURATION 1: missions and log column names.
# ----------------------------------------------------------------------------
SEEDS = (42, 7, 1234)
DAYS = 30
PLOT_SEED = 42                      # mission shown in the single-mission plots
TIME_COL = "time_s"
TEMP_COL = "t_in_c"
CO2_COL = "co2_ppm"
K30_COL = "co2_k30_reading"
SCD41_COL = "co2_scd41_reading"
HEATER_COL = "heater_pct"
POWER_COL = "electrical_w"
STORM_COL = "dust_storm_active"
K30_FREEZE_COL = "co2_freeze_active"
SCD41_DRIFT_COL = "scd41_drift_active"

# ----------------------------------------------------------------------------
# CONFIGURATION 2: scoreboard attributes of the `result` object.
# ----------------------------------------------------------------------------
RESULT_ATTRS = {
    "mean temp err (C)": ("mean_temp_error_c", max),
    "CO2 in band (%)": ("pct_co2_in_band", min),
    "sols survived": ("sols_survived", min),
    "launch mass (kg)": ("launch_mass_kg", max),
}

DAY_SETPOINT_C = 23.0
NIGHT_SETPOINT_C = 18.0
BAND_C = 2.0
CO2_LOW_PPM, CO2_HIGH_PPM = 800.0, 1000.0


# ---------------------------------------------------------------- functions --
def setpoint_c(time_s):
    """
    Return the temperature setpoint (deg C) at a mission time.
    Args: time_s: Time since mission start, in seconds.
    Returns: 23 deg C when the simulator counts the moment as day, else 18 deg C.
    """
    is_day = math.sin(2 * math.pi * time_s / SOL_SECONDS - math.pi / 2) > 0
    return DAY_SETPOINT_C if is_day else NIGHT_SETPOINT_C


def find_windows(flags, times):
    """
    Return (start_time, end_time) for every run of True in `flags`.

    Args:
        flags: Sequence of booleans, one per tick (for example the dust_storm_active column).
        times: Sequence of tick times, same length as flags.

    Returns: List of (start, end) tuples. start is the time of the first true tick 
    in a run and end is the time of the last True tick in that run.
    """
    windows = []
    start = None
    prev_time = None
    for flag, time in zip(flags, times):
        if flag and start is None:
            start = time
        elif not flag and start is not None:
            windows.append((start, prev_time))
            start = None
        prev_time = time
    if start is not None:
        windows.append((start, prev_time))
    return windows


def summarize_sol(rows):
    """
    Return the per-sol metrics for one complete sol of one mission.

    Args:
        rows: DataFrame holding every log row of a single sol, in time order.

    Returns:
        Dict with mean_temp_error_c, pct_temp_in_band, pct_co2_in_band,
        energy_kwh, storm, k30_frozen_min and scd41_drift_min. Each row records
        the state at the START of its interval, so the interval length of a
        row is the time until the next row (the last row reuses the previous
        interval length).
    """
    times = rows[TIME_COL].to_numpy(dtype=float)
    steps = np.diff(times)
    interval_s = np.append(steps, steps[-1] if len(steps) else 0.0)

    setpoints = np.array([setpoint_c(t) for t in times])
    temp_error = np.abs(rows[TEMP_COL].to_numpy() - setpoints)
    co2 = rows[CO2_COL].to_numpy()
    k30_frozen = rows[K30_FREEZE_COL].to_numpy(dtype=bool)
    scd41_drift = rows[SCD41_DRIFT_COL].to_numpy(dtype=bool)

    return {
        "mean_temp_error_c": float(temp_error.mean()),
        "pct_temp_in_band": float((temp_error <= BAND_C).mean() * 100),
        "pct_co2_in_band": float(((co2 >= CO2_LOW_PPM) & (co2 <= CO2_HIGH_PPM)).mean() * 100),
        "energy_kwh": float((rows[POWER_COL].to_numpy() * interval_s).sum() / 3_600_000),
        "storm": bool(rows[STORM_COL].to_numpy(dtype=bool).any()),
        "k30_frozen_min": float(interval_s[k30_frozen].sum() / 60),
        "scd41_drift_min": float(interval_s[scd41_drift].sum() / 60),
    }


def per_sol_table(seed, log):
    """Build the per-sol metric rows for one mission (complete sols only)."""
    sol_index = (log[TIME_COL] // SOL_SECONDS).astype(int)
    nominal_dt = float(np.median(np.diff(log[TIME_COL])))
    last_sol = int(sol_index.max())
    rows_out = []
    for sol in range(last_sol + 1):
        rows = log[sol_index == sol]
        complete = sol < last_sol or rows[TIME_COL].iloc[-1] >= (sol + 1) * SOL_SECONDS - nominal_dt
        if not complete:
            continue
        rows_out.append({"seed": seed, "sol": sol, **summarize_sol(rows)})
    return rows_out


def check_columns(log, seed):
    """Stop with a readable message if a configured column is missing."""
    needed = [TIME_COL, TEMP_COL, CO2_COL, K30_COL, SCD41_COL, HEATER_COL, POWER_COL,
              STORM_COL, K30_FREEZE_COL, SCD41_DRIFT_COL]
    missing = [c for c in needed if c not in log.columns]
    if missing:
        raise SystemExit(f"Seed {seed} log is missing columns {missing}.\n"
                         f"Columns present: {list(log.columns)}\n"
                         "Fix the names in CONFIGURATION 1 at the top of this file.")


# -------------------------------------------------------------------- plots --
def _shade(ax, windows_by_label):
    """Shade (start_s, end_s) windows in sols; one legend entry per label."""
    for label, (color, windows) in windows_by_label.items():
        for i, (start, end) in enumerate(windows):
            ax.axvspan(start / SOL_SECONDS, end / SOL_SECONDS, color=color, alpha=0.2,
                       label=label if i == 0 else None)


def plot_temperature(seed, log):
    """Temperature tracking: t_in_c vs sol, with setpoint, band and storm."""
    sol = log[TIME_COL] / SOL_SECONDS
    setpoints = np.array([setpoint_c(t) for t in log[TIME_COL]])
    fig, ax = plt.subplots(figsize=(12, 4.5))
    ax.fill_between(sol, setpoints - BAND_C, setpoints + BAND_C, color="tab:green", alpha=0.2,
                    step="post", label=f"Setpoint ±{BAND_C:.0f} °C band")
    ax.plot(sol, log[TEMP_COL], lw=0.6, label="Greenhouse temperature")
    ax.step(sol, setpoints, where="post", color="k", lw=0.8, label="Setpoint (day 23 °C / night 18 °C)")
    storm = find_windows(log[STORM_COL], log[TIME_COL])
    _shade(ax, {"Dust storm": ("tab:brown", storm)})
    ax.set_xlabel("Mission time (sol)")
    ax.set_ylabel("Air temperature (°C)")
    ax.set_title(f"Temperature tracking, seed {seed}")
    ax.grid(alpha=0.3)
    ax.legend(loc="upper right", fontsize=8, ncol=2)
    fig.tight_layout()
    fig.savefig(f"plot_temperature_seed{seed}.png", dpi=200)
    plt.close(fig)


def plot_co2(seed, log):
    """CO2 data: actual, K30 and SCD41 vs sol, fault windows marked (+ zoom)."""
    sol = log[TIME_COL] / SOL_SECONDS
    k30_windows = find_windows(log[K30_FREEZE_COL], log[TIME_COL])
    scd41_windows = find_windows(log[SCD41_DRIFT_COL], log[TIME_COL])

    def draw(ax, lo_sol=None, hi_sol=None):
        mask = np.ones(len(log), dtype=bool)
        if lo_sol is not None:
            mask = (sol >= lo_sol) & (sol <= hi_sol)
        ax.plot(sol[mask], log.loc[mask, K30_COL], lw=0.5, alpha=0.8, label="K30 reading")
        ax.plot(sol[mask], log.loc[mask, SCD41_COL], lw=0.5, alpha=0.8, label="SCD41 reading")
        ax.plot(sol[mask], log.loc[mask, CO2_COL], lw=1.2, color="k", label="Actual CO2")
        ax.axhspan(CO2_LOW_PPM, CO2_HIGH_PPM, color="gray", alpha=0.12, label="Target band 800–1000 ppm")
        _shade(ax, {"K30 frozen": ("tab:red", k30_windows),
                    "SCD41 drifting": ("tab:orange", scd41_windows)})
        ax.set_xlabel("Mission time (sol)")
        ax.set_ylabel("CO2 concentration (ppm)")
        ax.grid(alpha=0.3)
        ax.legend(loc="upper right", fontsize=8, ncol=3)

    fig, ax = plt.subplots(figsize=(12, 4.5))
    draw(ax)
    ax.set_title(f"CO2: actual vs sensor readings, seed {seed}")
    fig.tight_layout()
    fig.savefig(f"plot_co2_seed{seed}.png", dpi=200)
    plt.close(fig)

    first = (k30_windows + scd41_windows)
    if first:
        start, end = min(first)
        lo, hi = start / SOL_SECONDS - 0.3, end / SOL_SECONDS + 0.3
        fig, ax = plt.subplots(figsize=(12, 4.5))
        draw(ax, lo, hi)
        ax.set_title(f"CO2 around the first sensor fault, seed {seed}")
        fig.tight_layout()
        fig.savefig(f"plot_co2_zoom_seed{seed}.png", dpi=200)
        plt.close(fig)


def plot_effort(seed, log):
    """Effort: heater command vs sol."""
    fig, ax = plt.subplots(figsize=(12, 3.5))
    ax.plot(log[TIME_COL] / SOL_SECONDS, log[HEATER_COL], lw=0.6)
    ax.set_xlabel("Mission time (sol)")
    ax.set_ylabel("Heater command (%)")
    ax.set_title(f"Heater effort, seed {seed}")
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(f"plot_heater_seed{seed}.png", dpi=200)
    plt.close(fig)


def plot_per_sol(metrics, column, ylabel, title, filename):
    """Per-sol comparison: one metric vs sol, one line per mission."""
    fig, ax = plt.subplots(figsize=(10, 4.5))
    for seed, group in metrics.groupby("seed"):
        ax.plot(group["sol"], group[column], marker="o", ms=3, lw=1, label=f"seed {seed}")
    ax.set_xlabel("Sol")
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(filename, dpi=200)
    plt.close(fig)


# --------------------------------------------------------------- scoreboard --
def log_headlines(log):
    """Headline numbers computed from the LOG (state at start of each tick)."""
    times = log[TIME_COL].to_numpy()
    setpoints = np.array([setpoint_c(t) for t in times])
    co2 = log[CO2_COL].to_numpy()
    return {
        "log temp err (C)": float(np.abs(log[TEMP_COL].to_numpy() - setpoints).mean()),
        "log CO2 in band (%)": float(((co2 >= CO2_LOW_PPM) & (co2 <= CO2_HIGH_PPM)).mean() * 100),
    }


def print_scoreboard(rows):
    """Print one line per mission and a worst-case line."""
    result_cols = [f"{name} [result]" for name in RESULT_ATTRS]
    log_cols = ["log temp err (C) [log]", "log CO2 in band (%) [log]"]
    columns = result_cols + log_cols
    print("\nSCOREBOARD")
    print(f"{'seed':>6} " + " ".join(f"{c:>26}" for c in columns))
    for row in rows:
        cells = [row.get(c) for c in columns]
        print(f"{row['seed']:>6} " + " ".join(f"{_fmt(v):>26}" for v in cells))
    worst = []
    for name, (_, pick) in RESULT_ATTRS.items():
        values = [r[f"{name} [result]"] for r in rows if isinstance(r.get(f"{name} [result]"), (int, float))]
        worst.append(pick(values) if values else None)
    worst += [max(r["log temp err (C) [log]"] for r in rows), min(r["log CO2 in band (%) [log]"] for r in rows)]
    print(f"{'WORST':>6} " + " ".join(f"{_fmt(v):>26}" for v in worst))


def _fmt(value):
    """Format a scoreboard cell."""
    if value is None:
        return "n/a"
    return f"{value:.2f}" if isinstance(value, float) else str(value)


# --------------------------------------------------------------------- main --
def fly_or_load(seed, controller, hardware, reuse):
    """Return (log DataFrame, result or None) for one seed."""
    path = f"mission_log_{seed}.csv"
    if reuse and os.path.exists(path):
        return pd.read_csv(path), None
    result = run_simulation(days=DAYS, seed=seed, controller_cls=controller, hardware=hardware,
                            log_records=True, sensor_overrides=M4_SENSOR_FAULTS)
    with open(path, "w") as f:
        f.write(result.to_csv())
    return pd.read_csv(path), result


def main():
    """Run every mission, write the metrics CSV and plots, print the scoreboard."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--reuse-logs", action="store_true",
                        help="reuse mission_log_<seed>.csv files that already exist "
                             "(result-based scoreboard columns will be n/a for those seeds)")
    args = parser.parse_args()

    controller = load_student_controller(search_dirs=["."])
    hardware = load_student_hardware(search_dirs=["."])

    metric_rows, board_rows, logs = [], [], {}
    for seed in SEEDS:
        log, result = fly_or_load(seed, controller, hardware, args.reuse_logs)
        check_columns(log, seed)
        logs[seed] = log
        metric_rows += per_sol_table(seed, log)
        board = {"seed": seed, **{f"{k} [log]": v for k, v in log_headlines(log).items()}}
        for name, (attr, _) in RESULT_ATTRS.items():
            board[f"{name} [result]"] = getattr(result, attr, None) if result is not None else None
        board_rows.append(board)
        if result is not None:
            print(f"\n--- seed {seed} ---")
            print(result.summary())

    metrics = pd.DataFrame(metric_rows)
    metrics.to_csv("per_sol_metrics.csv", index=False, float_format="%.3f")

    plot_seed = PLOT_SEED if PLOT_SEED in logs else SEEDS[0]
    plot_temperature(plot_seed, logs[plot_seed])
    plot_co2(plot_seed, logs[plot_seed])
    plot_effort(plot_seed, logs[plot_seed])
    plot_per_sol(metrics, "pct_temp_in_band", "Time within ±2 °C of setpoint (%)",
                 "Temperature in band per sol, all missions", "plot_per_sol_temp_in_band.png")
    plot_per_sol(metrics, "energy_kwh", "Heater + LED energy (kWh)",
                 "Energy per sol, all missions", "plot_per_sol_energy.png")

    print_scoreboard(board_rows)
    print("\nWrote per_sol_metrics.csv and the plot_*.png files.")


if __name__ == "__main__":
    main()
