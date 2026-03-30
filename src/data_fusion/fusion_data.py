import json
import re
import os
import ast
from datetime import datetime, timezone


ILLEGAL_CHARS_PATTERN = re.compile(
    r'['
    r'\u200B'                        
    r'\u00A0'                        
    r'\u2981'                        
    r'\u00AD'                        
    r'\uFFFD'                        
    r'\u203A'                        
    r'\u2039'                        
    r'\x00-\x08\x0B\x0C\x0E-\x1F'  
    r'\x7F'
    r']',
    re.UNICODE,
)

CS_SCRAPER_PREFIX = 'บริษัทในเครือติดตาม'


def clean_text(text: str) -> str:
    if not text or not isinstance(text, str):
        return text

    text = ILLEGAL_CHARS_PATTERN.sub('', text)
    text = text.replace('\n', ' ').replace('\t', ' ').replace('\r', ' ')
    text = re.sub(r'\s+', ' ', text)
    return text.strip()


def clean_record(record):
    if isinstance(record, dict):
        return {k: clean_record(v) for k, v in record.items()}
    if isinstance(record, list):
        return [clean_record(item) for item in record]
    if isinstance(record, str):
        return clean_text(record)
    return record


def parse_list_field(value) -> list:
    if isinstance(value, list):
        return value
    if not value or not isinstance(value, str):
        return []
    value = value.strip()
    if not value or value in ('[]', 'null', 'None'):
        return []
    try:
        parsed = json.loads(value)
        return parsed if isinstance(parsed, list) else []
    except (json.JSONDecodeError, ValueError):
        pass
    try:
        parsed = ast.literal_eval(value)
        return parsed if isinstance(parsed, list) else []
    except (ValueError, SyntaxError):
        pass
    return []


def normalize_url(url: str) -> str:
    return url.rstrip('/') if url else url


def load_gss(input_file: str) -> dict[str, dict]:
    with open(input_file, 'r', encoding='utf-8') as f:
        raw = json.load(f)

    records: dict[str, dict] = {}
    for entry in raw:
        for result in entry.get('organicResults', []):
            cleaned = clean_record(result)
            url = normalize_url(cleaned.get('url', ''))
            if not url:
                continue

            records[url] = {
                'url':                  url,
                'title':                cleaned.get('title', ''),
                'description':          cleaned.get('description', ''),
                'date':                 cleaned.get('date', ''),
                'emphasized_keywords':  parse_list_field(cleaned.get('emphasizedKeywords', [])),
                'source':               'gss',
            }

    return records


def load_cs(input_file: str) -> dict[str, dict]:
    with open(input_file, 'r', encoding='utf-8') as f:
        raw = json.load(f)

    records: dict[str, dict] = {}
    for article in raw:
        cleaned = clean_record(article)
        url = normalize_url(cleaned.get('url', ''))
        if not url:
            continue

        content = cleaned.get('content', '')
        if content.startswith(CS_SCRAPER_PREFIX):
            content = content[len(CS_SCRAPER_PREFIX):]

        records[url] = {
            'url':     url,
            'title':   cleaned.get('pageTitle', ''),
            'content': content.strip(),
            'source':  'cs',
        }

    return records


def merge_records(gss_rec: dict, cs_rec: dict) -> dict:
    return {
        'url':                 gss_rec['url'],
        'title':               cs_rec['title'] or gss_rec['title'],
        'description':         gss_rec['description'],
        'content':             cs_rec['content'],
        'date':                gss_rec['date'],
        'emphasized_keywords': gss_rec['emphasized_keywords'],
        'source':              'gss+cs',
    }


def build_fusion(gss_records: dict, cs_records: dict) -> list[dict]:
    all_urls = set(gss_records) | set(cs_records)
    fused: list[dict] = []

    for url in all_urls:
        in_gss = url in gss_records
        in_cs  = url in cs_records

        if in_gss and in_cs:
            fused.append(merge_records(gss_records[url], cs_records[url]))
        elif in_gss:
            rec = gss_records[url].copy()
            rec['content'] = ''        
            fused.append(rec)
        else:
            rec = cs_records[url].copy()
            rec['description']         = ''
            rec['date']                = ''
            rec['emphasized_keywords'] = []
            fused.append(rec)

    def sort_key(r):
        raw = r.get('date', '')
        try:
            return datetime.fromisoformat(raw.replace('Z', '+00:00'))
        except (ValueError, AttributeError):
            return datetime.min.replace(tzinfo=timezone.utc)

    fused.sort(key=sort_key, reverse=True)
    return fused


def process_fusion(gss_file: str, cs_file: str, output_file: str) -> list[dict]:
    try:
        print("Loading GSS data...")
        gss_records = load_gss(gss_file)
        print(f"  {len(gss_records)} unique URLs from GSS")

        print("Loading CS data...")
        cs_records = load_cs(cs_file)
        print(f"  {len(cs_records)} unique URLs from CS")

        print("Fusing datasets...")
        fused = build_fusion(gss_records, cs_records)

        merged_count  = sum(1 for r in fused if r['source'] == 'gss+cs')
        gss_only      = sum(1 for r in fused if r['source'] == 'gss')
        cs_only       = sum(1 for r in fused if r['source'] == 'cs')
        duplicates    = len(gss_records) + len(cs_records) - len(fused)

        os.makedirs(os.path.dirname(output_file), exist_ok=True)
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(fused, f, indent=4, ensure_ascii=False)

        print(f"\n✓ Fusion complete → {output_file}")
        print(f"  Total articles : {len(fused)}")
        print(f"  Merged (gss+cs): {merged_count}")
        print(f"  GSS-only       : {gss_only}")
        print(f"  CS-only        : {cs_only}")
        print(f"  Duplicates removed: {duplicates}")
        return fused

    except FileNotFoundError as e:
        print(f"Error: {e}")
        return []
    except json.JSONDecodeError as e:
        print(f"Error: Failed to parse JSON — {e}")
        return []
    except Exception as e:
        print(f"Unexpected error: {e}")
        return []


if __name__ == "__main__":
    GSS_FILE    = "../../data/interim/preprocessing/dataset_gss_cleaned.json"
    CS_FILE     = "../../data/interim/preprocessing/dataset_cs_cleaned.json"
    OUTPUT_FILE = "../../data/interim/fusion_results/dataset_fusion.json"

    process_fusion(GSS_FILE, CS_FILE, OUTPUT_FILE)