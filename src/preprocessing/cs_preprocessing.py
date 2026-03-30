import json
import re
import os


# Scraper artifact prefix to strip from content
SCRAPER_PREFIX = 'บริษัทในเครือติดตาม'

# Illegal/unwanted Unicode characters (Thai chars are intentionally excluded)
ILLEGAL_CHARS_PATTERN = re.compile(
    r'['
    r'\u200B'        # Zero-width space
    r'\u00A0'        # Non-breaking space
    r'\u2981'        # ⦁ Z Notation Spot (rogue bullet)
    r'\u00AD'        # Soft hyphen
    r'\uFFFD'        # Replacement character
    r'\u203A'        # › Single right-pointing angle quotation mark
    r'\u2039'        # ‹ Single left-pointing angle quotation mark
    r'\x00-\x08\x0B\x0C\x0E-\x1F\x7F'  # Non-printable control characters
    r']',
    re.UNICODE
)


def clean_text(text):
    """Clean and normalize a text string by removing illegal characters and excess whitespace."""
    if not text or not isinstance(text, str):
        return text

    # Remove illegal/unwanted Unicode characters
    text = ILLEGAL_CHARS_PATTERN.sub('', text)

    # Normalize whitespace
    text = text.replace('\n', ' ')
    text = text.replace('\t', ' ')
    text = text.replace('\r', ' ')
    text = re.sub(r'\s+', ' ', text)
    text = text.strip()

    return text


def clean_record(record):
    """Recursively clean all string values in a dict or list."""
    if isinstance(record, dict):
        return {key: clean_record(value) for key, value in record.items()}
    elif isinstance(record, list):
        return [clean_record(item) for item in record]
    elif isinstance(record, str):
        return clean_text(record)
    return record


def process_cs_data(input_file, output_file):
    """
    Load, clean, and save Cheerio Scraper article data.

    Cleaning steps:
    - Remove scraper artifact prefix from content fields
    - Strip illegal/non-standard Unicode characters
    - Normalize whitespace

    Args:
        input_file (str): Path to the raw JSON input file.
        output_file (str): Path to save the cleaned JSON output file.

    Returns:
        list: A list of cleaned article dictionaries, or an empty list on failure.
    """
    try:
        with open(input_file, 'r', encoding='utf-8') as f:
            articles = json.load(f)

        print(f"Reading {len(articles)} articles...")

        prefix_removed = 0
        cleaned_articles = []

        for article in articles:
            cleaned = clean_record(article)

            # Strip scraper artifact prefix from content
            content = cleaned.get('content', '')
            if content.startswith(SCRAPER_PREFIX):
                cleaned['content'] = content[len(SCRAPER_PREFIX):]
                prefix_removed += 1

            cleaned_articles.append(cleaned)

        os.makedirs(os.path.dirname(output_file), exist_ok=True)

        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(cleaned_articles, f, indent=4, ensure_ascii=False)

        print(f"✓ {len(cleaned_articles)} articles cleaned → {output_file}")
        print(f"  Scraper prefix removed from {prefix_removed} articles")
        return cleaned_articles

    except FileNotFoundError:
        print(f"Error: File '{input_file}' not found.")
        return []
    except json.JSONDecodeError as e:
        print(f"Error: Failed to parse JSON — {e}")
        return []
    except Exception as e:
        print(f"Unexpected error: {e}")
        return []


if __name__ == "__main__":
    INPUT_FILE = "../../data/raw_data/dataset_cs.json"
    OUTPUT_FILE = "../../data/interim/preprocessing/dataset_cs_cleaned.json"

    process_cs_data(INPUT_FILE, OUTPUT_FILE)