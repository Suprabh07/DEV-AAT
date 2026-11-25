import json
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rasterio
import seaborn as sns
import folium
from folium.plugins import HeatMap


# ==========================================
# 1. LOAD DATASETS
# ==========================================
def load_data():
    print("Loading datasets...")

    # Load OpenStreetMap nodes (JSON)
    with open("bengaluru_osm_nodes.json", "r") as f:
        osm_raw = json.load(f)

    # Handle Overpass API output structure
    elements = osm_raw.get("elements", osm_raw) if isinstance(osm_raw, dict) else osm_raw
    nodes_df = pd.DataFrame(
        [
            {"id": n["id"], "lat": n["lat"], "lon": n["lon"]}
            for n in elements
            if "lat" in n and "lon" in n
        ]
    )

    # Load Rainfall data
    rainfall_df = pd.read_csv("bengaluru_rainfall.csv")

    # Load Spatial Vulnerability CSVs
    flood_prone = pd.read_csv("flood_prone_locations.csv")
    flood_vulnerable = pd.read_csv("flood_vulnerable_locations.csv")
    lowlying = pd.read_csv("lowlying_locations.csv")

    return nodes_df, rainfall_df, flood_prone, flood_vulnerable, lowlying


# ==========================================
# 2. FEATURE EXTRACTION & PROCESSING
# ==========================================
def extract_elevation(nodes_df, dem_path="dem_bengaluru.tif"):
    """Extracts elevation (Z-coordinate) for each OSM node from DEM raster."""
    print("Extracting elevation values from DEM...")
    try:
        with rasterio.open(dem_path) as src:
            coords = list(zip(nodes_df["lon"], nodes_df["lat"]))
            # Sample raster values at lat/lon points
            elevations = [val[0] for val in src.sample(coords)]
            nodes_df["elevation"] = elevations
    except Exception as e:
        print(f"Warning: Could not process DEM raster ({e}). Filling elevation with NaN.")
        nodes_df["elevation"] = np.nan

    return nodes_df


# ==========================================
# FIX 1: Convert Date String/Int to Datetime
# ==========================================
def plot_rainfall_trends(rainfall_df):
    print("Generating Rainfall Trend Plot...")
    plt.figure(figsize=(12, 4))

    # Identify date and rainfall columns
    date_col = next(
        (
            col
            for col in rainfall_df.columns
            if "date" in col.lower() or "year" in col.lower()
        ),
        rainfall_df.columns[0],
    )
    rain_col = next(
        (
            col
            for col in rainfall_df.columns
            if "rain" in col.lower() or "precip" in col.lower() or "mm" in col.lower()
        ),
        rainfall_df.columns[-1],
    )

    # Convert YYYYMMDD integers or text into real datetime objects
    rainfall_df[date_col] = pd.to_datetime(
        rainfall_df[date_col].astype(str), format="%Y%m%d", errors="coerce"
    )

    # Sort chronologically
    rainfall_df = rainfall_df.sort_values(by=date_col)

    sns.lineplot(
        data=rainfall_df, x=date_col, y=rain_col, marker="o", color="#1f77b4", linewidth=1.5
    )
    plt.title("Bengaluru Rainfall Trends", fontsize=12, fontweight="bold")
    plt.xlabel("Date")
    plt.ylabel("Rainfall (mm)")
    plt.grid(True, linestyle="--", alpha=0.6)
    plt.tight_layout()
    plt.savefig("rainfall_trends.png", dpi=300)
    plt.close()
    print("-> Fixed and saved 'rainfall_trends.png'")


# ==========================================
# FIX 2: Change Map Tiles to Free OpenStreetMap
# ==========================================
def generate_gis_map_and_heatmap(nodes_df, flood_prone, flood_vulnerable, lowlying):
    print("Generating Interactive GIS Map & Heatmap...")

    map_center = [12.9716, 77.5946]
    if not nodes_df.empty:
        map_center = [nodes_df["lat"].mean(), nodes_df["lon"].mean()]

    # Use 'OpenStreetMap' tiles instead of CartoDB to avoid "API KEY REQUIRED"
    m = folium.Map(location=map_center, zoom_start=12, tiles="OpenStreetMap")

    all_locations = []
    for df, label in [
        (flood_prone, "Flood Prone"),
        (flood_vulnerable, "Flood Vulnerable"),
        (lowlying, "Low Lying"),
    ]:
        lat_col = next((c for c in df.columns if "lat" in c.lower()), None)
        lon_col = next(
            (c for c in df.columns if "lon" in c.lower() or "lng" in c.lower()), None
        )

        if lat_col and lon_col:
            points = df[[lat_col, lon_col]].dropna().values.tolist()
            all_locations.extend(points)

            feature_group = folium.FeatureGroup(name=f"Locations: {label}")
            for lat, lon in points:
                folium.CircleMarker(
                    location=[lat, lon],
                    radius=4,
                    color="red" if "Prone" in label else "orange",
                    fill=True,
                    popup=label,
                ).add_to(feature_group)
            feature_group.add_to(m)

    if all_locations:
        HeatMap(
            all_locations, name="Waterlogging Risk Heatmap", radius=15, blur=10
        ).add_to(m)

    folium.LayerControl().add_to(m)
    m.save("waterlogging_gis_map.html")
    print("-> Fixed and saved 'waterlogging_gis_map.html'")


# ==========================================
# MAIN EXECUTION ROUTINE
# ==========================================
if __name__ == "__main__":
    # 1. Load data
    nodes_df, rainfall_df, flood_prone, flood_vulnerable, lowlying = load_data()

    # 2. Process spatial features
    nodes_df = extract_elevation(nodes_df, dem_path="dem_bengaluru.tif")

    # 3. Generate Visualizations (Matching Row 25 deliverables)
    plot_rainfall_trends(rainfall_df)
    generate_gis_map_and_heatmap(nodes_df, flood_prone, flood_vulnerable, lowlying)

    print("\nExecution complete! You can open 'waterlogging_gis_map.html' in your browser.")