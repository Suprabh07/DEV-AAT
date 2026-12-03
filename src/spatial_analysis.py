import json
import logging
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from rasterio.warp import transform
from rasterio.windows import Window
from scipy.spatial import cKDTree

from src.config import (
    DEM_TIF,
    FLOOD_PRONE_CSV,
    FLOOD_VULNERABLE_CSV,
    LOCAL_NEIGHBORHOOD_RADIUS_M,
    LOCATION_INFO_JSON,
    LOWLYING_CSV,
    MERGED_HOTSPOTS_CSV,
    OSM_NODES_JSON,
)


LOGGER = logging.getLogger(__name__)
INVENTORIES = (
    (FLOOD_PRONE_CSV, "High - Flood Prone"),
    (FLOOD_VULNERABLE_CSV, "Medium - Flood Vulnerable"),
    (LOWLYING_CSV, "Watch - Low Lying"),
)
TIER_PRIORITY = {
    "High - Flood Prone": 0,
    "Medium - Flood Vulnerable": 1,
    "Watch - Low Lying": 2,
}


def _read_inventory(path: Path, tier: str) -> pd.DataFrame:
    if not path.is_file():
        raise FileNotFoundError(f"Location inventory not found: {path}")
    frame = pd.read_csv(path)
    normalized = {column.lower(): column for column in frame.columns}
    latitude = normalized.get("latitude", normalized.get("lat"))
    longitude = normalized.get("longitude", normalized.get("lon", normalized.get("lng")))
    if latitude is None or longitude is None:
        raise ValueError(f"{path} must contain latitude and longitude columns")

    renames = {latitude: "latitude", longitude: "longitude"}
    for source_name, target_name in (
        ("locationname", "name"),
        ("ward_name", "ward_name"),
        ("wardno", "ward_no"),
        ("zone", "zone"),
    ):
        source_column = normalized.get(source_name)
        if source_column and target_name not in frame.columns:
            renames[source_column] = target_name
    frame = frame.rename(columns=renames)
    if "name" not in frame:
        frame["name"] = ""
    for column in ("ward_name", "ward_no", "zone", "description"):
        if column not in frame:
            frame[column] = ""
    frame["latitude"] = pd.to_numeric(frame["latitude"], errors="coerce")
    frame["longitude"] = pd.to_numeric(frame["longitude"], errors="coerce")
    frame = frame.dropna(subset=["latitude", "longitude"]).copy()
    frame["name"] = frame["name"].fillna("").astype(str).str.strip()
    frame["risk_tier"] = tier
    return frame


def _metric_coordinates(longitude: np.ndarray, latitude: np.ndarray) -> np.ndarray:
    """Project Bengaluru coordinates to UTM zone 43N for distance calculations."""
    eastings, northings = transform(
        "EPSG:4326", "EPSG:32643", latitude.tolist(), longitude.tolist()
    )
    return np.column_stack((eastings, northings))


def _nearest_metadata(
    hotspots: pd.DataFrame, references: pd.DataFrame, fields: list[str]
) -> pd.DataFrame:
    result = hotspots.copy()
    for field in fields:
        result[field] = ""
    valid = references.dropna(subset=["latitude", "longitude"])
    if valid.empty:
        return result
    reference_coordinates = _metric_coordinates(
        valid["longitude"].to_numpy(), valid["latitude"].to_numpy()
    )
    hotspot_coordinates = _metric_coordinates(
        hotspots["longitude"].to_numpy(), hotspots["latitude"].to_numpy()
    )
    _, indices = cKDTree(reference_coordinates).query(hotspot_coordinates)
    for field in fields:
        if field in valid:
            result[field] = valid.iloc[indices][field].fillna("").to_numpy()
    return result


def _sample_elevations(
    frame: pd.DataFrame, dem_path: Path, neighborhood_radius_m: int
) -> tuple[list[float], list[float]]:
    if not dem_path.is_file():
        raise FileNotFoundError(f"DEM raster not found: {dem_path}")
    elevations: list[float] = []
    depressions: list[float] = []
    with rasterio.open(dem_path) as raster:
        x_resolution, y_resolution = raster.res
        for latitude, longitude in zip(frame["latitude"], frame["longitude"]):
            try:
                row, column = raster.index(longitude, latitude)
            except (ValueError, IndexError):
                elevations.append(np.nan)
                depressions.append(np.nan)
                continue
            if not (0 <= row < raster.height and 0 <= column < raster.width):
                elevations.append(np.nan)
                depressions.append(np.nan)
                continue

            sample = raster.read(1, window=Window(column, row, 1, 1), masked=True)
            value = float(sample[0, 0]) if sample.count() else np.nan
            if not np.isfinite(value):
                elevations.append(np.nan)
                depressions.append(np.nan)
                continue

            latitude_m_per_pixel = abs(y_resolution) * 111_320
            longitude_m_per_pixel = (
                abs(x_resolution) * 111_320 * np.cos(np.radians(latitude))
            )
            row_radius = max(1, int(np.ceil(neighborhood_radius_m / latitude_m_per_pixel)))
            column_radius = max(
                1, int(np.ceil(neighborhood_radius_m / longitude_m_per_pixel))
            )
            row_start = max(0, row - row_radius)
            row_stop = min(raster.height, row + row_radius + 1)
            column_start = max(0, column - column_radius)
            column_stop = min(raster.width, column + column_radius + 1)
            neighborhood = raster.read(
                1,
                window=Window(
                    column_start,
                    row_start,
                    column_stop - column_start,
                    row_stop - row_start,
                ),
                masked=True,
            )
            values = neighborhood.compressed()
            if values.size:
                center_row, center_column = row - row_start, column - column_start
                valid_values = np.ma.array(neighborhood, copy=True)
                valid_values[center_row, center_column] = np.ma.masked
                surrounding = valid_values.compressed()
                median = float(np.median(surrounding if surrounding.size else values))
                depression = median - value
            else:
                depression = np.nan
            elevations.append(value)
            depressions.append(float(depression))
    return elevations, depressions


def _load_osm_nodes(path: Path) -> pd.DataFrame:
    if not path.is_file():
        raise FileNotFoundError(f"OSM nodes file not found: {path}")
    with path.open(encoding="utf-8") as source:
        raw = json.load(source)
    elements = raw.get("elements", raw) if isinstance(raw, dict) else raw
    nodes = []
    for element in elements:
        if "lat" not in element or "lon" not in element:
            continue
        tags = element.get("tags", {})
        nodes.append(
            {
                "latitude": float(element["lat"]),
                "longitude": float(element["lon"]),
                "is_road": "highway" in tags,
                "is_drainage": (
                    "waterway" in tags
                    or tags.get("man_made") == "drain"
                    or tags.get("natural") == "water"
                ),
            }
        )
    return pd.DataFrame(nodes)


def _add_infrastructure_distances(
    frame: pd.DataFrame, osm_nodes_path: Path
) -> pd.DataFrame:
    result = frame.copy()
    nodes = _load_osm_nodes(osm_nodes_path)
    hotspot_coordinates = _metric_coordinates(
        frame["longitude"].to_numpy(), frame["latitude"].to_numpy()
    )
    for kind, column in (
        ("road", "nearest_road_node_distance_m"),
        ("drainage", "nearest_drainage_node_distance_m"),
    ):
        references = nodes[nodes[f"is_{kind}"]]
        if references.empty:
            result[column] = np.nan
            LOGGER.warning("No tagged OSM %s nodes are available", kind)
            continue
        reference_coordinates = _metric_coordinates(
            references["longitude"].to_numpy(), references["latitude"].to_numpy()
        )
        distances, _ = cKDTree(reference_coordinates).query(hotspot_coordinates)
        result[column] = distances.round(1)
    return result


def build_merged_hotspots(
    output_path: Path = MERGED_HOTSPOTS_CSV,
    dem_path: Path = DEM_TIF,
    osm_nodes_path: Path = OSM_NODES_JSON,
    location_info_path: Path = LOCATION_INFO_JSON,
) -> pd.DataFrame:
    """Merge inventories, enrich coordinates, and write the hotspot dataset."""
    frames = [_read_inventory(path, tier) for path, tier in INVENTORIES]
    hotspots = pd.concat(frames, ignore_index=True, sort=False)
    hotspots = hotspots.sort_values(
        ["risk_tier"], key=lambda values: values.map(TIER_PRIORITY), kind="stable"
    )
    hotspots = hotspots.drop_duplicates(
        subset=["latitude", "longitude"], keep="first"
    ).reset_index(drop=True)

    ward_references = hotspots[
        hotspots["ward_name"].fillna("").astype(str).str.strip().ne("")
    ].copy()
    hotspots = _nearest_metadata(
        hotspots, ward_references, ["ward_name", "ward_no", "zone"]
    )
    locality_references = hotspots[
        hotspots["name"].fillna("").astype(str).str.strip().ne("")
    ].copy()
    hotspots = _nearest_metadata(hotspots, locality_references, ["name"])
    hotspots = hotspots.rename(columns={"name": "locality"})

    if not Path(location_info_path).is_file():
        raise FileNotFoundError(f"Location metadata file not found: {location_info_path}")
    with Path(location_info_path).open(encoding="utf-8") as source:
        location_metadata = json.load(source)
    if isinstance(location_metadata, list):
        city = location_metadata[0].get("name", "") if location_metadata else ""
    elif isinstance(location_metadata, dict):
        city = location_metadata.get("name", "")
    else:
        raise ValueError("Location metadata must be a JSON object or list of objects")
    hotspots["city"] = city

    elevations, depressions = _sample_elevations(
        hotspots, Path(dem_path), LOCAL_NEIGHBORHOOD_RADIUS_M
    )
    hotspots["elevation_m"] = elevations
    hotspots["local_elevation_depression_m"] = depressions
    hotspots = _add_infrastructure_distances(hotspots, Path(osm_nodes_path))

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    hotspots.to_csv(output_path, index=False)
    LOGGER.info("Wrote %d deduplicated hotspots to %s", len(hotspots), output_path)
    return hotspots
