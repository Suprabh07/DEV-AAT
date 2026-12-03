import html
import logging
from pathlib import Path

import folium
import numpy as np
import pandas as pd
from folium.plugins import HeatMap

from src.config import GIS_MAP_HTML, MERGED_HOTSPOTS_CSV


LOGGER = logging.getLogger(__name__)
TIER_COLORS = {
    "High - Flood Prone": "red",
    "Medium - Flood Vulnerable": "orange",
    "Watch - Low Lying": "blue",
}


def _display(value: object, suffix: str = "") -> str:
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        numeric = np.nan
    if np.isfinite(numeric):
        return f"{numeric:.2f}{suffix}"
    if isinstance(value, (int, float, np.number)):
        return "Not available"
    return html.escape(str(value)) if value not in (None, "") else "Not available"


def build_gis_map(
    hotspots_path: Path = MERGED_HOTSPOTS_CSV, output_path: Path = GIS_MAP_HTML
) -> folium.Map:
    hotspots_path = Path(hotspots_path)
    if not hotspots_path.is_file():
        raise FileNotFoundError(f"Merged hotspot dataset not found: {hotspots_path}")
    hotspots = pd.read_csv(hotspots_path)
    required = {"latitude", "longitude", "risk_tier"}
    missing = required.difference(hotspots.columns)
    if missing:
        raise ValueError(f"Hotspot dataset is missing required columns: {sorted(missing)}")
    hotspots["latitude"] = pd.to_numeric(hotspots["latitude"], errors="coerce")
    hotspots["longitude"] = pd.to_numeric(hotspots["longitude"], errors="coerce")
    hotspots = hotspots.dropna(subset=["latitude", "longitude"])
    if hotspots.empty:
        raise ValueError("Cannot build a map without valid hotspot coordinates")

    map_view = folium.Map(
        location=[hotspots["latitude"].mean(), hotspots["longitude"].mean()],
        zoom_start=12,
        tiles="OpenStreetMap",
    )
    for tier, color in TIER_COLORS.items():
        layer = folium.FeatureGroup(name=tier, show=True)
        tier_hotspots = hotspots[hotspots["risk_tier"] == tier]
        for _, row in tier_hotspots.iterrows():
            name = html.escape(str(row.get("locality", "") or "Unnamed location"))
            ward = html.escape(str(row.get("ward_name", "") or "Not available"))
            popup = (
                "<div>"
                f"<b>Location Name:</b> {name}<br>"
                f"<b>Risk tier:</b> {html.escape(tier)}<br>"
                f"<b>DEM elevation:</b> {_display(row.get('elevation_m'), ' m')}<br>"
                f"<b>Ward/locality:</b> {ward}<br>"
                f"<b>Coordinates:</b> {row['latitude']:.6f}, {row['longitude']:.6f}"
                "</div>"
            )
            folium.CircleMarker(
                location=[row["latitude"], row["longitude"]],
                radius=5,
                color=color,
                fill=True,
                fill_opacity=0.8,
                popup=folium.Popup(popup, max_width=320),
            ).add_to(layer)
        layer.add_to(map_view)

    HeatMap(
        hotspots[["latitude", "longitude"]].values.tolist(),
        name="Flood hotspot heatmap",
        radius=18,
        blur=12,
    ).add_to(map_view)
    folium.LayerControl(collapsed=False).add_to(map_view)

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    map_view.save(output_path)
    LOGGER.info("Saved GIS map with %d hotspots to %s", len(hotspots), output_path)
    return map_view
