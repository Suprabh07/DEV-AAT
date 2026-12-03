import logging
import tarfile
from pathlib import Path
from shutil import copyfileobj

from src.config import COP30_ARCHIVE, DEM_TIF, PROCESSED_DIR


LOGGER = logging.getLogger(__name__)


def extract_cop30_dem(
    archive_path: Path = COP30_ARCHIVE,
    output_dir: Path = PROCESSED_DIR,
    force: bool = False,
) -> Path:
    """Extract the first GeoTIFF in the COP30 archive as dem_bengaluru.tif."""
    archive_path = Path(archive_path)
    output_dir = Path(output_dir)
    output_path = output_dir / "dem_bengaluru.tif"

    if output_path.exists() and not force:
        LOGGER.info("DEM already exists; skipping extraction: %s", output_path)
        return output_path
    if not archive_path.is_file():
        raise FileNotFoundError(f"COP30 archive not found: {archive_path}")

    output_dir.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive_path, mode="r:gz") as archive:
        members = [
            member
            for member in archive.getmembers()
            if member.isfile() and Path(member.name).suffix.lower() in {".tif", ".tiff"}
        ]
        if not members:
            raise ValueError(f"No GeoTIFF found in COP30 archive: {archive_path}")

        member = members[0]
        source = archive.extractfile(member)
        if source is None:
            raise OSError(f"Could not read GeoTIFF member: {member.name}")

        temporary_path = output_dir / f"{output_path.name}.tmp"
        try:
            with source, temporary_path.open("wb") as target:
                copyfileobj(source, target)
            temporary_path.replace(output_path)
        except Exception:
            temporary_path.unlink(missing_ok=True)
            raise

    LOGGER.info("Extracted %s to %s", member.name, output_path)
    return output_path
