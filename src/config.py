from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
KML_DIR = RAW_DIR / "kml"
PROCESSED_DIR = DATA_DIR / "processed"
OUTPUTS_DIR = ROOT_DIR / "outputs"

KML_FILES = {
    "flood_prone": KML_DIR / "flood_prone_locations.kml",
    "flood_vulnerable": KML_DIR / "flood_vulnerable_locations.kml",
    "lowlying": KML_DIR / "lowlying_locations.kml",
}
COP30_ARCHIVE = RAW_DIR / "rasters_COP30.tar.gz"
RAINFALL_CSV = RAW_DIR / "bengaluru_rainfall.csv"
OSM_NODES_JSON = RAW_DIR / "bengaluru_osm_nodes.json"
LOCATION_INFO_JSON = RAW_DIR / "bengaluru_location_info.json"

DEM_TIF = PROCESSED_DIR / "dem_bengaluru.tif"
FLOOD_PRONE_CSV = PROCESSED_DIR / "flood_prone_locations.csv"
FLOOD_VULNERABLE_CSV = PROCESSED_DIR / "flood_vulnerable_locations.csv"
LOWLYING_CSV = PROCESSED_DIR / "lowlying_locations.csv"
MERGED_HOTSPOTS_CSV = PROCESSED_DIR / "merged_flood_hotspots.csv"
RAINFALL_PLOT = OUTPUTS_DIR / "rainfall_trends.png"
RAINFALL_CLEANED_CSV = PROCESSED_DIR / "bengaluru_rainfall_cleaned.csv"
GIS_MAP_HTML = OUTPUTS_DIR / "waterlogging_gis_map.html"

LOCAL_NEIGHBORHOOD_RADIUS_M = 90

for directory in (RAW_DIR, KML_DIR, PROCESSED_DIR, OUTPUTS_DIR):
    directory.mkdir(parents=True, exist_ok=True)
