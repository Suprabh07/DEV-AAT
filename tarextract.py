import os
import tarfile

# Define archive name
tar_file_path = "rasters_COP30.tar.gz"

# 1. Extract the tar.gz file
if os.path.exists(tar_file_path):
  print("Extracting archive...")
  with tarfile.open(tar_file_path, "r:gz") as tar:
    tar.extractall(path=".")
  print("Extraction complete!")

  # 2. Find the extracted .tif file and rename it to dem_bengaluru.tif
  for file in os.listdir("."):
    if file.endswith(".tif") and file != "dem_bengaluru.tif":
      os.rename(file, "dem_bengaluru.tif")
      print(f"Renamed {file} -> dem_bengaluru.tif")
      break
else:
  print(f"Error: {tar_file_path} not found in the current directory.")