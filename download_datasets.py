#!/usr/bin/env python3
"""
Consolidated Dataset Acquisition & Verification Script
Project: Waterlogging and Flood-Prone Area Analysis in Bengaluru
GitHub Repository: https://github.com/Suprabh07/DEV-AAT

Downloads and prepares all multi-modal datasets required for the pipeline:
1. NASA POWER Daily Rainfall (2020-2025) -> data/raw/bengaluru_rainfall.csv
2. OpenStreetMap Road & Drainage Nodes (Overpass API) -> data/raw/bengaluru_osm_nodes.json
3. OpenCity / BBMP Civic Flood & Low-Lying KMLs -> data/raw/kml/
4. ESA Copernicus GLO-30 Digital Elevation Model -> data/raw/rasters_COP30.tar.gz
"""

import json
import os
import sys
import time
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from urllib.error import URLError, HTTPError

ROOT_DIR = Path(__file__).resolve().parent
RAW_DIR = ROOT_DIR / "data" / "raw"
KML_DIR = RAW_DIR / "kml"

# Dataset Source Links
SOURCES = {
    "github_repo": "https://github.com/Suprabh07/DEV-AAT",
    "nasa_power_portal": "https://power.larc.nasa.gov/",
    "nasa_power_api": (
        "https://power.larc.nasa.gov/api/temporal/daily/point?"
        "parameters=PRECTOTCORR&community=RE&longitude=77.5946&latitude=12.9716"
        "&start=20200101&end=20251231&format=CSV"
    ),
    "overpass_api": "https://overpass-api.de/api/interpreter",
    "opencity_portal": "https://opencity.in/",
    "opencity_flood_datasets": {
        "flood_prone_locations.kml": (
            "https://data.opencity.in/dataset/bengaluru-flood-prone-locations"
        ),
        "flood_vulnerable_locations.kml": (
            "https://data.opencity.in/dataset/bengaluru-flood-vulnerable-locations"
        ),
        "lowlying_locations.kml": (
            "https://data.opencity.in/dataset/bengaluru-low-lying-areas"
        ),
    },
    "copernicus_dem": "https://spacedata.copernicus.eu/collections/copernicus-digital-elevation-model",
}


def ensure_directories() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    KML_DIR.mkdir(parents=True, exist_ok=True)
    print(f"[OK] Verified directory layout under {RAW_DIR}")


def download_nasa_rainfall() -> None:
    dest = RAW_DIR / "bengaluru_rainfall.csv"
    print(f"[1/4] Downloading NASA POWER daily rainfall (2020-2025)...")
    print(f"      Source: {SOURCES['nasa_power_portal']}")
    try:
        req = Request(SOURCES["nasa_power_api"], headers={"User-Agent": "DEV-AAT-Downloader/1.0"})
        with urlopen(req, timeout=60) as resp:
            raw_text = resp.read().decode("utf-8")

        # Strip NASA POWER metadata header lines before the CSV table header
        lines = raw_text.splitlines()
        header_idx = next(
            (i for i, line in enumerate(lines) if line.startswith("YEAR,MO,DY") or line.startswith("Date")),
            0,
        )
        cleaned_csv = "\n".join(lines[header_idx:]) + "\n"
        dest.write_text(cleaned_csv, encoding="utf-8")
        print(f"      Saved -> {dest} ({dest.stat().st_size:,} bytes)")
    except (URLError, HTTPError) as exc:
        print(f"      [WARN] Could not fetch NASA POWER API automatically ({exc}).")
        print(f"      Download manually from: {SOURCES['nasa_power_portal']}")


def download_osm_nodes() -> None:
    dest = RAW_DIR / "bengaluru_osm_nodes.json"
    print(f"[2/4] Querying OpenStreetMap Overpass API for Bengaluru road/drainage nodes...")
    print(f"      Source: {SOURCES['overpass_api']}")
    # Bounding box covering Bengaluru Metropolitan Region (South, West, North, East)
    overpass_ql = """
    [out:json][timeout:90];
    (
      way["highway"~"primary|secondary|tertiary|trunk"](12.83,77.46,13.14,77.78);
      way["waterway"~"drain|canal|stream"](12.83,77.46,13.14,77.78);
    );
    node(w);
    out body;
    """
    try:
        data = urlencode({"data": overpass_ql.strip()}).encode("utf-8")
        req = Request(
            SOURCES["overpass_api"],
            data=data,
            headers={"User-Agent": "DEV-AAT-Downloader/1.0"},
        )
        with urlopen(req, timeout=120) as resp:
            payload = resp.read().decode("utf-8")
        dest.write_text(payload, encoding="utf-8")
        parsed = json.loads(payload)
        node_count = len(parsed.get("elements", []))
        print(f"      Saved -> {dest} ({node_count:,} OSM elements)")
    except (URLError, HTTPError) as exc:
        print(f"      [WARN] Overpass API request failed ({exc}).")
        print(f"      Query manually via: https://overpass-turbo.eu/")


def check_opencity_kmls() -> None:
    print(f"[3/4] Checking OpenCity Bengaluru Flood & Low-Lying KML datasets...")
    print(f"      Portal: {SOURCES['opencity_portal']}")
    for filename, url in SOURCES["opencity_flood_datasets"].items():
        target = KML_DIR / filename
        if target.exists() and target.stat().st_size > 0:
            print(f"      [FOUND] {target} ({target.stat().st_size:,} bytes)")
        else:
            print(f"      [MISSING] {target}")
            print(f"                Download KML from: {url}")


def check_copernicus_dem() -> None:
    archive_path = RAW_DIR / "rasters_COP30.tar.gz"
    tif_path = ROOT_DIR / "data" / "processed" / "dem_bengaluru.tif"
    print(f"[4/4] Checking ESA Copernicus GLO-30 Digital Elevation Model (DEM)...")
    print(f"      Source: {SOURCES['copernicus_dem']}")
    if archive_path.exists() or tif_path.exists():
        found = archive_path if archive_path.exists() else tif_path
        print(f"      [FOUND] {found} ({found.stat().st_size:,} bytes)")
    else:
        print(f"      [MISSING] Place 'rasters_COP30.tar.gz' into {RAW_DIR}/")
        print(f"                Download (Lat: 12.80-13.20 N, Lon: 77.40-77.80 E) from:")
        print(f"                {SOURCES['copernicus_dem']}")


def main() -> None:
    print("=" * 72)
    print("BENGALURU WATERLOGGING & FLOOD-PRONE AREA ANALYSIS - DATA DOWNLOADER")
    print(f"Repository: {SOURCES['github_repo']}")
    print("=" * 72)
    ensure_directories()
    download_nasa_rainfall()
    time.sleep(1)
    download_osm_nodes()
    check_opencity_kmls()
    check_copernicus_dem()
    print("=" * 72)
    print("Dataset acquisition check complete. Next step: run `python main.py`")
    print("=" * 72)


if __name__ == "__main__":
    main()