import json
import re
import os


# Target only actual illegal/unwanted chars — NOT Thai characters
ILLEGAL_CHARS_PATTERN = re.compile(
    r'['
    r'\u203A'        # › Single Right-Pointing Angle Quotation Mark (in displayedUrl)
    r'\u2039'        # ‹ Single Left-Pointing Angle Quotation Mark
    r'\u00AD'        # Soft hyphen
    r'\uFFFD'        # Replacement character
    r'\u00A0'        # Non-breaking space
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


def process_gss_data(input_file, output_file):
    """
    Load, clean, and save GSS article data.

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

        cleaned_articles = [clean_record(article) for article in articles]

        os.makedirs(os.path.dirname(output_file), exist_ok=True)

        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(cleaned_articles, f, indent=4, ensure_ascii=False)

        print(f"✓ {len(cleaned_articles)} articles cleaned → {output_file}")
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
    INPUT_FILE = "../../data/raw_data/dataset_gss.json"
    OUTPUT_FILE = "../../data/interim/preprocessing/dataset_gss_cleaned.json"

    process_gss_data(INPUT_FILE, OUTPUT_FILE)