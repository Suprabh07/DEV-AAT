# Bengaluru Urban Flood-Risk Pipeline

This repository builds a reproducible geospatial analysis pipeline from Bengaluru flood-prone, flood-vulnerable, and low-lying location inventories. It generates an enriched hotspot CSV, rainfall analysis chart, and interactive map.

## Repository layout

- `data/raw/`: source KML, CSV, JSON, and the optional COP30 archive.
- `data/raw/kml/`: the three source KML inventories.
- `data/processed/`: extracted DEM, normalized inventory CSVs, and merged hotspot data.
- `src/`: reusable extraction, parsing, spatial analysis, rainfall, mapping, and path configuration modules.
- `outputs/`: generated rainfall chart and interactive GIS map.
- `main.py`: end-to-end command-line pipeline.
- `download_datasets.py`: optional helper to refresh/check upstream datasets.

## Data sources

The supplied source files include a Copernicus DEM archive, OpenStreetMap node/location metadata, BBMP/KGIS flood inventories in KML, and Bengaluru rainfall observations. Retain the source attribution and licensing terms distributed with each dataset. Ward assignment uses the nearest available ward-labelled flood-inventory location; the supplied location metadata identifies Bengaluru but does not contain ward boundaries. OSM proximity fields are calculated from tagged nodes in the supplied OSM extract, so a missing distance means the extract has no matching tagged nodes.

## Dataset acquisition helper

`download_datasets.py` creates the `data/raw/` directory structure, requests
daily rainfall from NASA POWER and road/drainage node data from OpenStreetMap's
Overpass API, and checks whether the OpenCity KML files and Copernicus DEM are
already present. It prints source links for missing KML/DEM files; it does not
download those files itself.

Run it from the repository root when you intend to refresh/check source data:

```powershell
python download_datasets.py
```

This script makes external network requests and successful rainfall/OSM
requests overwrite the corresponding files in `data/raw/`. Review or back up
those files before running it if you need to preserve the current inputs. The
analysis pipeline is run separately with `python main.py`.

## Installation

Use Python 3.10 or later, then install the pinned dependencies:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## Run

Run the complete pipeline, extracting the DEM from `data/raw/rasters_COP30.tar.gz` when the processed DEM does not exist:

```powershell
python main.py
```

To keep and use the existing processed DEM:

```powershell
python main.py --skip-extract
```

To replace the processed DEM with the raster in the archive:

```powershell
python main.py --force-extract
```

The pipeline writes `data/processed/merged_flood_hotspots.csv`,
`data/processed/bengaluru_rainfall_cleaned.csv`,
`outputs/rainfall_trends.png`, and `outputs/waterlogging_gis_map.html`.
The hotspot table includes a risk tier, sampled elevation, local elevation
depression relative to the surrounding 90 m neighborhood, nearest available
ward reference, locality, and distances to tagged road/drainage OSM nodes.

Rainfall analysis flags an isolated maximum when it is at least three times
the next-highest daily reading, imputes that observation with the mean of all
other daily values (rounded to 0.01 mm), and records both the original reading
and an `outlier_imputed` flag in the cleaned CSV. The raw rainfall file remains
unchanged.
