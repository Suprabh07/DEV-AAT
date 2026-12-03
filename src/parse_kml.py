import logging
from html.parser import HTMLParser
from pathlib import Path
import re
import xml.etree.ElementTree as ET

import pandas as pd

from src.config import KML_DIR, KML_FILES, PROCESSED_DIR


LOGGER = logging.getLogger(__name__)
KML_NAMESPACE = {"kml": "http://www.opengis.net/kml/2.2"}
OUTPUTS = {
    "flood_prone": "flood_prone_locations.csv",
    "flood_vulnerable": "flood_vulnerable_locations.csv",
    "lowlying": "lowlying_locations.csv",
}


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in {"br", "p", "div", "li"}:
            self.parts.append(" ")


def _clean_description(value: str | None) -> str:
    if not value:
        return ""
    parser = _TextExtractor()
    parser.feed(value)
    return re.sub(r"\s+", " ", " ".join(parser.parts)).strip()


def _parse_placemark(placemark: ET.Element) -> dict[str, object] | None:
    record: dict[str, object] = {}
    name_element = placemark.find("kml:name", KML_NAMESPACE)
    description_element = placemark.find("kml:description", KML_NAMESPACE)
    if name_element is not None and name_element.text:
        record["name"] = name_element.text.strip()
    if description_element is not None:
        record["description"] = _clean_description(description_element.text)

    for data_element in placemark.findall(".//kml:SimpleData", KML_NAMESPACE):
        field_name = data_element.get("name")
        if field_name and field_name.lower() not in {"latitude", "longitude"}:
            record[field_name] = (
                data_element.text.strip() if data_element.text else ""
            )

    if not record.get("name"):
        record["name"] = str(record.get("LocationName", "")).strip()

    coordinates_element = placemark.find(".//kml:coordinates", KML_NAMESPACE)
    if coordinates_element is None or not coordinates_element.text:
        return None

    for coordinate in coordinates_element.text.split():
        values = coordinate.split(",")
        if len(values) < 2:
            continue
        try:
            longitude, latitude = float(values[0]), float(values[1])
        except ValueError:
            continue
        if -180 <= longitude <= 180 and -90 <= latitude <= 90:
            record["latitude"] = latitude
            record["longitude"] = longitude
            return record
    return None


def convert_kml_to_csv(kml_path: Path, csv_path: Path) -> pd.DataFrame:
    """Convert point placemarks in one KML file to a standardized CSV."""
    kml_path = Path(kml_path)
    if not kml_path.is_file():
        raise FileNotFoundError(f"KML file not found: {kml_path}")

    root = ET.parse(kml_path).getroot()
    records = [
        record
        for placemark in root.findall(".//kml:Placemark", KML_NAMESPACE)
        if (record := _parse_placemark(placemark)) is not None
    ]
    frame = pd.DataFrame(records)
    for column in ("latitude", "longitude", "name", "description"):
        if column not in frame.columns:
            frame[column] = ""
    frame["name"] = frame["name"].fillna("").astype(str).str.strip()
    frame["description"] = frame["description"].fillna("").astype(str).map(
        _clean_description
    )
    frame = frame.dropna(subset=["latitude", "longitude"])

    csv_path = Path(csv_path)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(csv_path, index=False)
    LOGGER.info("Created %s with %d points", csv_path, len(frame))
    return frame


def convert_all_kmls(
    kml_dir: Path = KML_DIR, output_dir: Path = PROCESSED_DIR
) -> dict[str, pd.DataFrame]:
    """Convert each configured flood inventory KML to its matching CSV."""
    kml_dir = Path(kml_dir)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    results = {}
    for dataset, filename in OUTPUTS.items():
        kml_path = KML_FILES[dataset] if kml_dir == KML_DIR else kml_dir / f"{dataset}_locations.kml"
        csv_path = output_dir / filename
        results[dataset] = convert_kml_to_csv(kml_path, csv_path)
    return results
