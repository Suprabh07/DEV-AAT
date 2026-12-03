import logging
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd

from src.config import RAINFALL_CSV, RAINFALL_CLEANED_CSV, RAINFALL_PLOT


LOGGER = logging.getLogger(__name__)


def _rainfall_columns(frame: pd.DataFrame) -> tuple[str, str]:
    date_column = next(
        (column for column in frame if "date" in column.lower()),
        next((column for column in frame if "year" in column.lower()), frame.columns[0]),
    )
    rainfall_column = next(
        (
            column
            for column in frame
            if any(token in column.lower() for token in ("rain", "precip", "mm"))
        ),
        frame.columns[-1],
    )
    return date_column, rainfall_column


def load_rainfall_data(path: Path = RAINFALL_CSV) -> pd.DataFrame:
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"Rainfall data not found: {path}")
    frame = pd.read_csv(path)
    if frame.empty or len(frame.columns) < 2:
        raise ValueError(f"Rainfall data must contain date and rainfall columns: {path}")
    date_column, rainfall_column = _rainfall_columns(frame)
    dates = frame[date_column]
    if pd.api.types.is_numeric_dtype(dates):
        dates = dates.astype("Int64").astype(str)
    frame["date"] = pd.to_datetime(dates, errors="coerce")
    frame["rainfall_mm"] = pd.to_numeric(frame[rainfall_column], errors="coerce")
    frame = frame.dropna(subset=["date", "rainfall_mm"]).sort_values("date")
    if frame.empty:
        raise ValueError(f"No valid rainfall observations found in {path}")
    return frame


def analyze_rainfall(
    input_path: Path = RAINFALL_CSV,
    output_path: Path = RAINFALL_PLOT,
    cleaned_path: Path = RAINFALL_CLEANED_CSV,
) -> pd.DataFrame:
    frame = load_rainfall_data(input_path)
    frame["rainfall_mm_original"] = frame["rainfall_mm"]
    frame["outlier_imputed"] = False

    largest_index = frame["rainfall_mm"].idxmax()
    remaining = frame.drop(index=largest_index)["rainfall_mm"]
    second_largest = remaining.max()
    largest = frame.at[largest_index, "rainfall_mm"]
    if second_largest > 0 and largest >= 3 * second_largest:
        imputed_mean = round(float(remaining.mean()), 2)
        frame.at[largest_index, "rainfall_mm"] = imputed_mean
        frame.at[largest_index, "outlier_imputed"] = True
        LOGGER.warning(
            "Imputed isolated rainfall maximum %.2f mm on %s with the mean of "
            "remaining observations (%.2f mm); original source is unchanged",
            largest,
            frame.at[largest_index, "date"].date(),
            imputed_mean,
        )

    frame["rolling_30d_mm"] = frame["rainfall_mm"].rolling(30, min_periods=1).mean()
    wet_days = frame.loc[frame["rainfall_mm"] > 0, "rainfall_mm"]
    threshold = float(wet_days.quantile(0.95)) if not wet_days.empty else 0.0
    monthly = frame.groupby(frame["date"].dt.month)["rainfall_mm"].mean().reindex(
        range(1, 13), fill_value=0
    )
    extremes = frame[frame["rainfall_mm"] >= threshold]

    figure, axes = plt.subplots(3, 1, figsize=(13, 11), constrained_layout=True)
    axes[0].plot(frame["date"], frame["rainfall_mm"], color="#8bbce5", linewidth=0.7)
    axes[0].plot(
        frame["date"],
        frame["rolling_30d_mm"],
        color="#145b8c",
        linewidth=1.5,
        label="30-day rolling mean",
    )
    axes[0].set_title("Daily Rainfall and Long-Term Trend")
    axes[0].set_ylabel("Rainfall (mm)")
    axes[0].xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    axes[0].legend()
    axes[0].grid(alpha=0.25)

    axes[1].bar(monthly.index, monthly.values, color="#4c9f70")
    axes[1].set_xticks(range(1, 13))
    axes[1].set_xticklabels(
        ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    )
    axes[1].set_title("Mean Rainfall by Month (Seasonal Pattern)")
    axes[1].set_ylabel("Mean rainfall (mm/day)")
    axes[1].grid(axis="y", alpha=0.25)

    axes[2].bar(frame["date"], frame["rainfall_mm"], color="#a8c9dc", width=1.0)
    axes[2].scatter(
        extremes["date"],
        extremes["rainfall_mm"],
        color="#d73027",
        s=18,
        label=f"Extreme days (95th percentile: {threshold:.1f} mm)",
        zorder=3,
    )
    axes[2].axhline(threshold, color="#d73027", linestyle="--", linewidth=1)
    axes[2].set_title("Extreme Precipitation Days")
    axes[2].set_ylabel("Rainfall (mm)")
    axes[2].xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    axes[2].legend()
    axes[2].grid(axis="y", alpha=0.25)

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(output_path, dpi=300)
    plt.close(figure)
    cleaned_path = Path(cleaned_path)
    cleaned_path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(cleaned_path, index=False)
    LOGGER.info("Saved cleaned rainfall data to %s", cleaned_path)
    LOGGER.info("Saved rainfall analysis to %s", output_path)
    return frame
