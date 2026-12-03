import argparse
import logging

from src.analyze_rainfall import analyze_rainfall
from src.build_gis_map import build_gis_map
from src.config import COP30_ARCHIVE
from src.extract_dem import extract_cop30_dem
from src.parse_kml import convert_all_kmls
from src.spatial_analysis import build_merged_hotspots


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
    logging.info("Pipeline completed successfully")


if __name__ == "__main__":
    main()
