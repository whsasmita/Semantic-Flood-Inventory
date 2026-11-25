"""
Packaging script to build the updated Kaggle/TRPL-SFi.zip with FULL datasets (695 items).
Includes:
- src/ (all updated code, NLP normalizers, geocoder centroids, excluding __pycache__)
- data/raw_data/dataset_raw_50.json (50 items)
- data/raw_data_full/dataset_cheerio-scraper_full_695.json (full 695 raw items)
- data/interim/preprocessing/dataset_cs_cleaned.json (preprocessed cleaned dataset)
- dataset_cs_cleaned.json (convenience root alias - full 695 items)
- data/interim/nllb_results/dataset_translate_nllb.json (50 items)
- data/interim/nllb_results/dataset_translate_nllb - full.json (full 695 items)
- dataset_translate_nllb.json (convenience root alias - full 695 items)
- data/processed/geocoder/geocode_cache.json & geocode_cache.json
- requirements.txt
- run_full_pipeline.py
"""

import os
import zipfile
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
KAGGLE_DIR = BASE_DIR / "Kaggle"
KAGGLE_DIR.mkdir(exist_ok=True)
ZIP_OUTPUT = KAGGLE_DIR / "TRPL-SFi.zip"

print(f"Creating {ZIP_OUTPUT} with FULL data (695 items) ...")

file_count = 0
with zipfile.ZipFile(ZIP_OUTPUT, "w", zipfile.ZIP_DEFLATED) as zf:
    # 1. Add src/
    src_dir = BASE_DIR / "src"
    for root, dirs, files in os.walk(src_dir):
        # Exclude __pycache__
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for file in files:
            if file.endswith((".pyc", ".pyo")):
                continue
            full_path = Path(root) / file
            rel_path = full_path.relative_to(BASE_DIR)
            zf.write(full_path, arcname=str(rel_path).replace("\\", "/"))
            file_count += 1
    print(f"  Added src/ ({file_count} files)")

    # 2. Add geocode_cache.json (root and nested)
    cache_path = BASE_DIR / "data" / "processed" / "geocoder" / "geocode_cache.json"
    if cache_path.exists():
        zf.write(cache_path, arcname="geocode_cache.json")
        zf.write(cache_path, arcname="data/processed/geocoder/geocode_cache.json")
        file_count += 2
        print("  Added geocode_cache.json (root and nested)")

    # 3. Add Raw Data (50 & Full 695)
    raw_50_path = BASE_DIR / "data" / "raw_data" / "dataset_raw_50.json"
    if raw_50_path.exists():
        zf.write(raw_50_path, arcname="data/raw_data/dataset_raw_50.json")
        zf.write(raw_50_path, arcname="dataset_raw_50.json")
        file_count += 2
        print("  Added dataset_raw_50.json (root and nested)")

    raw_695_path = BASE_DIR / "data" / "raw_data_full" / "dataset_cheerio-scraper_full_695.json"
    if raw_695_path.exists():
        zf.write(raw_695_path, arcname="data/raw_data_full/dataset_cheerio-scraper_full_695.json")
        zf.write(raw_695_path, arcname="dataset_cheerio-scraper_full_695.json")
        file_count += 2
        print("  Added dataset_cheerio-scraper_full_695.json (root and nested)")

    # 4. Add Cleaned Data (Full 695 & 50)
    full_cleaned_path = KAGGLE_DIR / "dataset_cs_cleaned.json"
    sample_cleaned_path = BASE_DIR / "data" / "interim" / "preprocessing" / "dataset_cs_cleaned.json"
    
    # Root alias uses the full 695 items
    if full_cleaned_path.exists():
        zf.write(full_cleaned_path, arcname="dataset_cs_cleaned.json")
        zf.write(full_cleaned_path, arcname="data/interim/preprocessing/dataset_cs_cleaned_full.json")
        file_count += 2
        print("  Added dataset_cs_cleaned.json (FULL 695 items at root)")
    elif sample_cleaned_path.exists():
        zf.write(sample_cleaned_path, arcname="dataset_cs_cleaned.json")
        file_count += 1

    if sample_cleaned_path.exists():
        zf.write(sample_cleaned_path, arcname="data/interim/preprocessing/dataset_cs_cleaned.json")
        file_count += 1
        print("  Added data/interim/preprocessing/dataset_cs_cleaned.json (50 items)")

    # 5. Add Translated Data NLLB (Full 695 & 50)
    trans_50_path = BASE_DIR / "data" / "interim" / "nllb_results" / "dataset_translate_nllb.json"
    trans_full_path = BASE_DIR / "data" / "interim" / "nllb_results" / "dataset_translate_nllb - full.json"

    if trans_full_path.exists():
        zf.write(trans_full_path, arcname="data/interim/nllb_results/dataset_translate_nllb - full.json")
        zf.write(trans_full_path, arcname="dataset_translate_nllb.json")
        file_count += 2
        print("  Added dataset_translate_nllb.json (FULL 695 items at root and nested)")

    if trans_50_path.exists():
        zf.write(trans_50_path, arcname="data/interim/nllb_results/dataset_translate_nllb.json")
        zf.write(trans_50_path, arcname="dataset_translate_nllb_50.json")
        file_count += 2
        print("  Added dataset_translate_nllb.json (50 items nested)")

    # 6. Add requirements.txt
    req_path = BASE_DIR / "requirements.txt"
    if req_path.exists():
        zf.write(req_path, arcname="requirements.txt")
        file_count += 1
        print("  Added requirements.txt")

    # 7. Add run_full_pipeline.py and run_translate_full.py
    runner_path = BASE_DIR / "run_full_pipeline.py"
    if runner_path.exists():
        zf.write(runner_path, arcname="run_full_pipeline.py")
        file_count += 1
        print("  Added run_full_pipeline.py")

    translate_runner_path = BASE_DIR / "run_translate_full.py"
    if translate_runner_path.exists():
        zf.write(translate_runner_path, arcname="run_translate_full.py")
        file_count += 1
        print("  Added run_translate_full.py")

zip_size_mb = ZIP_OUTPUT.stat().st_size / (1024 * 1024)
print(f"\n✓ Successfully packaged {file_count} files into {ZIP_OUTPUT} ({zip_size_mb:.2f} MB)")
