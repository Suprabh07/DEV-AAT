import argparse
import json
import logging
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from scipy import stats
from scipy.spatial import cKDTree

from src.analyze_rainfall import analyze_rainfall
from src.build_gis_map import build_gis_map
from src.config import COP30_ARCHIVE
from src.extract_dem import extract_cop30_dem
from src.parse_kml import convert_all_kmls
from src.spatial_analysis import build_merged_hotspots

ROOT_DIR = Path(__file__).resolve().parent
RAW_DIR = ROOT_DIR / "data" / "raw"
PROCESSED_DIR = ROOT_DIR / "data" / "processed"
OUTPUTS_DIR = ROOT_DIR / "outputs"


def _get_lat_lon(df: pd.DataFrame) -> np.ndarray:
    lat_col = next(c for c in df.columns if "lat" in c.lower())
    lon_col = next(c for c in df.columns if "lon" in c.lower())
    return df[[lat_col, lon_col]].dropna().to_numpy(dtype=float)


def generate_report_assets() -> None:
    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Load datasets
    rainfall_path = PROCESSED_DIR / "bengaluru_rainfall_cleaned.csv"
    if not rainfall_path.exists():
        rainfall_path = RAW_DIR / "bengaluru_rainfall.csv"
    rain_df = pd.read_csv(rainfall_path)

    date_col = next((c for c in rain_df.columns if "date" in c.lower()), rain_df.columns[0])
    val_col = next(
        (c for c in rain_df.columns if "rain" in c.lower() or "prec" in c.lower()),
        rain_df.columns[-1],
    )
    rain_df["Date"] = pd.to_datetime(rain_df[date_col].astype(str), errors="coerce")
    rain_df["Rainfall_mm"] = pd.to_numeric(rain_df[val_col], errors="coerce").fillna(0.0)
    rain_df = rain_df.dropna(subset=["Date"]).sort_values("Date").reset_index(drop=True)

    prone_df = pd.read_csv(PROCESSED_DIR / "flood_prone_locations.csv")
    vuln_df = pd.read_csv(PROCESSED_DIR / "flood_vulnerable_locations.csv")
    low_df = pd.read_csv(PROCESSED_DIR / "lowlying_locations.csv")

    with open(RAW_DIR / "bengaluru_osm_nodes.json", "r", encoding="utf-8") as f:
        osm_raw = json.load(f)
    osm_nodes = pd.DataFrame(
        [
            {"id": el["id"], "lat": el["lat"], "lon": el["lon"]}
            for el in osm_raw.get("elements", [])
            if "lat" in el and "lon" in el
        ]
    )

    # 2. Compute KD-Tree nearest-neighbor distances (km at Bengaluru latitude ~12.97°N)
    scale = np.array([110.574, 111.320 * np.cos(np.radians(12.97))])
    prone_coords = _get_lat_lon(prone_df) * scale
    vuln_coords = _get_lat_lon(vuln_df) * scale
    low_coords = _get_lat_lon(low_df) * scale
    osm_coords = osm_nodes[["lat", "lon"]].to_numpy(dtype=float) * scale

    tree_low = cKDTree(low_coords)
    tree_vuln = cKDTree(vuln_coords)
    tree_prone = cKDTree(prone_coords)

    dist_prone_to_low, _ = tree_low.query(prone_coords, k=1)
    dist_prone_to_vuln, _ = tree_vuln.query(prone_coords, k=1)

    osm_nodes["Dist_to_LowLying_km"] = tree_low.query(osm_coords, k=1)[0]
    osm_nodes["Dist_to_Vulnerable_km"] = tree_vuln.query(osm_coords, k=1)[0]
    osm_nodes["Dist_to_FloodProne_km"] = tree_prone.query(osm_coords, k=1)[0]

    # 3. Daily Rainfall Histogram with KDE
    plt.figure(figsize=(10, 5.5), dpi=300)
    sns.histplot(rain_df["Rainfall_mm"], bins=60, kde=True, color="#1f77b4", edgecolor="white")
    mean_val = rain_df["Rainfall_mm"].mean()
    med_val = rain_df["Rainfall_mm"].median()
    plt.axvline(mean_val, color="#d62728", linestyle="--", linewidth=1.5, label=f"Mean: {mean_val:.2f} mm")
    plt.axvline(med_val, color="#2ca02c", linestyle="-.", linewidth=1.5, label=f"Median: {med_val:.2f} mm")
    plt.title("Distribution of Daily Rainfall in Bengaluru (2020–2025)", fontsize=13, fontweight="bold")
    plt.xlabel("Daily Precipitation (mm)", fontsize=11)
    plt.ylabel("Frequency (Days)", fontsize=11)
    plt.legend()
    plt.grid(alpha=0.25)
    plt.tight_layout()
    plt.savefig(OUTPUTS_DIR / "rainfall_distribution_kde.png")
    plt.close()

    # 4. BBMP Zone Horizontal Bar Chart
    zone_col = next((c for c in vuln_df.columns if "zone" in c.lower()), None)
    if zone_col is not None:
        zone_counts = vuln_df[zone_col].fillna("Unknown").value_counts().sort_values(ascending=True)
        plt.figure(figsize=(10, 5.5), dpi=300)
        bars = plt.barh(zone_counts.index, zone_counts.values, color="#2b5c8f", edgecolor="black", alpha=0.9)
        for bar in bars:
            w = bar.get_width()
            plt.text(w + 0.5, bar.get_y() + bar.get_height() / 2, f"{int(w)}", va="center", fontsize=10)
        plt.title("Distribution of Flood-Vulnerable Locations Across BBMP Zones", fontsize=13, fontweight="bold")
        plt.xlabel("Number of Vulnerable Hotspots", fontsize=11)
        plt.ylabel("BBMP Administrative Zone", fontsize=11)
        plt.xlim(0, zone_counts.max() * 1.15)
        plt.grid(axis="x", alpha=0.25)
        plt.tight_layout()
        plt.savefig(OUTPUTS_DIR / "bbmp_zone_distribution.png")
        plt.close()

    # 5. Spatial Proximity Boxplot
    box_df = pd.DataFrame(
        {
            "Flood-Prone to\nLow-Lying Basin": dist_prone_to_low,
            "Flood-Prone to\nVulnerable Hotspot": dist_prone_to_vuln,
        }
    )
    plt.figure(figsize=(9, 5.5), dpi=300)
    sns.boxplot(data=box_df, palette=["#4c72b0", "#dd8452"], width=0.45)
    plt.title("Spatial Proximity of Flood-Prone Hotspots to Low-Lying & Vulnerable Areas", fontsize=12, fontweight="bold")
    plt.ylabel("Nearest-Neighbor Distance (km)", fontsize=11)
    plt.grid(axis="y", alpha=0.25)
    plt.tight_layout()
    plt.savefig(OUTPUTS_DIR / "spatial_proximity_boxplot.png")
    plt.close()

    # 6. Correlation Matrix Heatmap Across OSM Nodes
    corr = osm_nodes[
        ["lat", "lon", "Dist_to_LowLying_km", "Dist_to_Vulnerable_km", "Dist_to_FloodProne_km"]
    ].rename(
        columns={
            "lat": "Latitude",
            "lon": "Longitude",
            "Dist_to_LowLying_km": "Dist: Low-Lying",
            "Dist_to_Vulnerable_km": "Dist: Vulnerable",
            "Dist_to_FloodProne_km": "Dist: Flood-Prone",
        }
    ).corr()

    plt.figure(figsize=(8.5, 6.5), dpi=300)
    sns.heatmap(corr, annot=True, fmt=".2f", cmap="coolwarm", vmin=-1, vmax=1, square=True, linewidths=0.5)
    plt.title("Correlation Matrix Heatmap Across 17,386 OSM Nodes", fontsize=12, fontweight="bold")
    plt.tight_layout()
    plt.savefig(OUTPUTS_DIR / "spatial_correlation_heatmap.png")
    plt.close()

    # 7. Descriptive Statistical Summary (Terminal Print + CSV)
    summary_df = pd.DataFrame(
        {
            "Daily_Rainfall_mm": rain_df["Rainfall_mm"].describe(),
            "Dist_Prone_to_LowLying_km": pd.Series(dist_prone_to_low).describe(),
            "Dist_Prone_to_Vulnerable_km": pd.Series(dist_prone_to_vuln).describe(),
        }
    ).T
    summary_df["Skewness"] = [
        stats.skew(rain_df["Rainfall_mm"]),
        stats.skew(dist_prone_to_low),
        stats.skew(dist_prone_to_vuln),
    ]
    summary_df["Kurtosis"] = [
        stats.kurtosis(rain_df["Rainfall_mm"]),
        stats.kurtosis(dist_prone_to_low),
        stats.kurtosis(dist_prone_to_vuln),
    ]

    print("\n" + "=" * 84)
    print("DESCRIPTIVE STATISTICAL SUMMARY")
    print("=" * 84)
    print(summary_df.round(3).to_string())
    print("=" * 84 + "\n")
    summary_df.round(4).to_csv(OUTPUTS_DIR / "descriptive_statistical_summary.csv")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build the Bengaluru urban flood-risk analysis pipeline."
    )
    parser.add_argument(
        "--skip-extract",
        action="store_true",
        help="Skip DEM extraction (use an existing processed DEM).",
    )
    parser.add_argument(
        "--force-extract",
        action="store_true",
        help="Replace the existing DEM with the raster in the COP30 archive.",
    )
    parser.add_argument(
        "--skip-report-assets",
        action="store_true",
        help="Skip generating extra report figures and statistical summaries.",
    )
    return parser.parse_args()


def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    args = parse_args()
    if args.skip_extract and args.force_extract:
        raise SystemExit("--skip-extract and --force-extract cannot be used together")

    if not args.skip_extract:
        extract_cop30_dem(COP30_ARCHIVE, force=args.force_extract)
    convert_all_kmls()
    build_merged_hotspots()
    analyze_rainfall()
    build_gis_map()

    if not args.skip_report_assets:
        logging.info("Generating analysis charts and descriptive statistical summary...")
        generate_report_assets()

    logging.info("Pipeline completed successfully")


if __name__ == "__main__":
    main()