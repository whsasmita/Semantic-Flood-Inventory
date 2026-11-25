"""
Runner script to execute NLLB-200 Machine Translation on the FULL 695 articles dataset in Kaggle.
"""

import sys
import os
from pathlib import Path

# Setup paths
BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.nlp.mt.nllb_processor import process_translation

# Input: File 695 artikel hasil preprocessing
INPUT_FILE = BASE_DIR / "dataset_cs_cleaned.json"
if not INPUT_FILE.exists():
    INPUT_FILE = BASE_DIR / "data" / "interim" / "preprocessing" / "dataset_cs_cleaned.json"

# Output: File hasil terjemahan NLLB-200
OUTPUT_DIR = BASE_DIR / "data" / "interim" / "nllb_results"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_FILE = OUTPUT_DIR / "dataset_translate_nllb.json"
CHECKPOINT_FILE = OUTPUT_DIR / "checkpoint_translate_nllb.jsonl"
ERROR_LOG_FILE = OUTPUT_DIR / "translation_error_log.json"

print("=" * 80)
print("=== MENJALANKAN NLLB-200 TRANSLATION PADA DATASET LENGKAP (695 DATA) ===")
print(f"Input File      : {INPUT_FILE}")
print(f"Output File     : {OUTPUT_FILE}")
print(f"Checkpoint File : {CHECKPOINT_FILE}")
print("=" * 80)

if __name__ == "__main__":
    process_translation(
        input_file=str(INPUT_FILE),
        output_file=str(OUTPUT_FILE),
        checkpoint_file=str(CHECKPOINT_FILE),
        error_log_file=str(ERROR_LOG_FILE),
        batch_size=4,
        max_articles=None,
        auto_finalize=True
    )
