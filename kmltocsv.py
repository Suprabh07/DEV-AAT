import glob
import xml.etree.ElementTree as ET
import pandas as pd


def kml_to_csv(kml_path, csv_path):
  tree = ET.parse(kml_path)
  root = tree.getroot()
  ns = {'kml': 'http://www.opengis.net/kml/2.2'}

  records = []
  for placemark in root.findall('.//kml:Placemark', ns):
    row = {}

    # Extract Placemark name
    name_elem = placemark.find('kml:name', ns)
    if name_elem is not None and name_elem.text:
      row['LocationName'] = name_elem.text.strip()

    # Extract ExtendedData schema fields (e.g., WARD_NAME, WARDNO, ZONE, OBJECTID)
    for simple_data in placemark.findall('.//kml:SimpleData', ns):
      field_name = simple_data.get('name')
      row[field_name] = (
          simple_data.text.strip() if simple_data.text else None
      )

    # Extract Coordinates
    coords_elem = placemark.find('.//kml:coordinates', ns)
    if coords_elem is not None and coords_elem.text:
      coords_str = coords_elem.text.strip()
      if coords_str and coords_str.lower() != 'nan,nan':
        coords = coords_str.split(',')
        try:
          row['Longitude'] = float(coords[0])
          row['Latitude'] = float(coords[1])
          records.append(row)
        except ValueError:
          continue  # Skip unparseable coordinate strings

  df = pd.DataFrame(records)

  # Drop duplicate or missing rows if present
  df = df.dropna(subset=['Longitude', 'Latitude'])

  df.to_csv(csv_path, index=False)
  print(f"Successfully created: {csv_path} ({len(df)} rows)")


# Automatically process all .kml files in your DEV folder
kml_files = glob.glob('*.kml')

for kml_file in kml_files:
  output_csv = kml_file.replace('.kml', '.csv')
  kml_to_csv(kml_file, output_csv)