import json
import os
import re
import time
from tqdm import tqdm
from transformers import AutoTokenizer, AutoModelForSeq2SeqLM
import torch


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

MODEL_NAME  = "Helsinki-NLP/opus-mt-th-en"
MAX_LENGTH  = 512
BATCH_SIZE  = 8

FIELDS_TO_TRANSLATE = ["title", "description", "content"]

# ---------------------------------------------------------------------------
# Thai content preprocessor
#
# Root causes identified from dataset inspection (131 records):
#
#   RC1 — Nav/menu junk (84 records, 54.9% of content was noise)
#          Thai scrapers capture the site navbar as one long concatenated string
#          e.g. "ข่าววิดีโอหนังสือพิมพ์ไทยรัฐทีวีไลฟ์สไตล์กีฬาบันเทิงดวงหวย..."
#          → Helsinki produces "U.S." / gibberish for this
#
#   RC2 — URLs in Thai content (15 records)
#          URLs like "https://flood68.disaster.go.thจากกรณี" (no space before Thai)
#          → Helsinki tries to translate the URL → "https: / Food. Dixaster.g.th"
#
#   RC3 — ALL-CAPS ASCII nav artifacts (13 records)
#          e.g. "MONEYMIRROR", "THAIRATH +LIVE" embedded in Thai content
#          → Helsinki produces "MOTROTHHHHH / LlVE" and similar garbage
#
#   RC4 — Thai numbered lists "1) อำเภอ... 2) อำเภอ..." (28 records)
#          Helsinki treats the entire list as one token sequence
#          → produces "11th, 11th, 11th, 11th..." (ordinal spam)
#          Fix: convert 1) → \n1. to force sentence boundary
#
#   RC5 — Scraper "Read more" trailing artifacts
#          GSS description fields end with "...Read more"
#          → pollutes translation output unnecessarily
# ---------------------------------------------------------------------------

def preprocess_thai(text: str) -> str:
    """
    Clean Thai text before feeding to Helsinki translator.
    Removes scraper artifacts that cause translation failures.
    """
    if not text or not isinstance(text, str):
        return text

    # RC2: Remove URLs — Helsinki cannot translate them, produces garbage output
    text = re.sub(r'https?://\S+', '', text)

    # RC1: Remove long concatenated Thai nav/menu strings (navbar scraping artifact)
    # Legitimate Thai sentences always have spaces; nav strings are space-free runs
    text = re.sub(r'[\u0E00-\u0E7F]{30,}', '', text)

    # RC3: Remove ALL-CAPS ASCII artifacts (site brand names mixed into content)
    text = re.sub(r'\b[A-Z]{4,}\b', '', text)
    text = re.sub(r'\+[A-Z]{2,}', '', text)

    # RC4: Thai numbered lists "1) item 2) item" → "1. item\n2. item"
    # Forces Helsinki to see list items as separate sentences, not one long sequence
    text = re.sub(r'(?<!\d)(\d{1,2})\)\s*(?=[\u0E00-\u0E7F])', r'\n\1. ', text)

    # RC5: Remove trailing "Read more" scraper artifact
    text = re.sub(r'\.{0,3}\s*Read more\.?\s*$', '', text.rstrip(), flags=re.IGNORECASE)

    # Normalize whitespace
    text = re.sub(r'\s+', ' ', text)
    return text.strip()


# ---------------------------------------------------------------------------
# Post-processing for translated English output
#
# Helsinki Thai→EN known artifacts in this dataset:
#   - "U.S." / "United States" for Thai media names (ไทยรัฐออนไลน์, etc.)
#   - "U.S.A.O.M.ROROHIX" style garbage for nav artifacts
#   - Repeated tokens "11th, 11th, 11th..." from list items
#   - Number sequences "1, 1, 2, 7, 7, 7..." from table data
# ---------------------------------------------------------------------------

# Regex for detecting low-quality translation output
_REPEAT_TOKEN   = re.compile(r'(\b\w+\b)(,?\s+\1){4,}')          # word repeated 5+ times
_NUMBER_SPAM    = re.compile(r'(?:\d+,?\s+){6,}')                 # 6+ consecutive numbers
_GARBAGE_CAPS   = re.compile(r'[A-Z]{2}[A-Z0-9.]{6,}')           # MONEYMIRROR-style caps


def postprocess_english(text: str) -> str:
    """
    Clean Helsinki output: remove known translation artifacts.
    If output is detected as garbage, return empty string.
    """
    if not text or not text.strip():
        return ""

    # Remove repeated token spam ("11th, 11th, 11th...")
    text = _REPEAT_TOKEN.sub(lambda m: m.group(1), text)

    # Remove number sequence spam ("1, 1, 2, 7, 7, 7...")
    text = _NUMBER_SPAM.sub('', text)

    # Remove garbage ALL-CAPS runs that survived translation
    text = _GARBAGE_CAPS.sub('', text)

    # Normalize whitespace
    text = re.sub(r'\s+', ' ', text).strip()

    # Quality gate: if >30% of chars are digits/commas → mark as empty
    if len(text) > 0:
        digit_ratio = len(re.findall(r'[\d,]', text)) / len(text)
        if digit_ratio > 0.30:
            return ""

    return text


# ---------------------------------------------------------------------------
# Model
# ---------------------------------------------------------------------------

def load_model(model_name: str):
    """Load Helsinki tokenizer and model. Uses GPU if available."""
    print(f"Loading model: {model_name}")
    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"Device: {device.upper()}")

    tokenizer = AutoTokenizer.from_pretrained(model_name)
    model     = AutoModelForSeq2SeqLM.from_pretrained(model_name).to(device)
    model.eval()

    print("Model loaded.\n")
    return tokenizer, model, device


# ---------------------------------------------------------------------------
# Chunking & translation
# ---------------------------------------------------------------------------

def split_into_chunks(text: str, tokenizer, max_tokens: int = MAX_LENGTH) -> list[str]:
    """
    Split text into chunks that fit within the model's token limit.
    Splits on sentence boundaries to minimize context loss at chunk edges.
    """
    tokens = tokenizer.encode(text, add_special_tokens=False)
    if len(tokens) <= max_tokens:
        return [text]

    # Split on Thai/English sentence endings + newlines from list fix
    sentences   = re.split(r'(?<=[.!?])\s+|\n', text)
    chunks      = []
    current     = []
    current_len = 0

    for sentence in sentences:
        sent_len = len(tokenizer.encode(sentence, add_special_tokens=False))
        if current_len + sent_len > max_tokens and current:
            chunks.append(' '.join(current))
            current, current_len = [], 0
        current.append(sentence)
        current_len += sent_len

    if current:
        chunks.append(' '.join(current))

    return chunks if chunks else [text]


def translate_batch(texts: list[str], tokenizer, model, device: str) -> list[str]:
    """Translate a batch of strings Thai → English."""
    inputs = tokenizer(
        texts,
        return_tensors="pt",
        padding=True,
        truncation=True,
        max_length=MAX_LENGTH,
    ).to(device)

    with torch.no_grad():
        outputs = model.generate(
            **inputs,
            max_length=MAX_LENGTH,
            num_beams=4,
            early_stopping=True,
        )

    return tokenizer.batch_decode(outputs, skip_special_tokens=True)


def translate_text(text: str, tokenizer, model, device: str) -> str:
    """
    Preprocess Thai → split into chunks → translate → postprocess English.
    Returns empty string if input is empty or output is detected as garbage.
    """
    # Step 1: Preprocess Thai (remove scraper noise)
    clean_text = preprocess_thai(text)
    if not clean_text:
        return ""

    # Step 2: Split into token-safe chunks
    chunks     = split_into_chunks(clean_text, tokenizer)
    translated = []

    # Step 3: Translate in batches
    for i in range(0, len(chunks), BATCH_SIZE):
        batch   = chunks[i : i + BATCH_SIZE]
        results = translate_batch(batch, tokenizer, model, device)
        translated.extend(results)

    # Step 4: Join and postprocess English output
    joined = " ".join(translated)
    return postprocess_english(joined)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def process_translation(input_file: str, output_file: str) -> list[dict]:
    """
    Load fused dataset, preprocess Thai content, translate to English,
    postprocess output, and save.

    Output adds _en fields for each translated field:
        title_en, description_en, content_en

    Thai original fields are preserved alongside.
    """
    try:
        with open(input_file, 'r', encoding='utf-8') as f:
            articles = json.load(f)
        print(f"Loaded {len(articles)} articles from {input_file}\n")
    except FileNotFoundError:
        print(f"Error: File '{input_file}' not found.")
        return []
    except json.JSONDecodeError as e:
        print(f"Error: Failed to parse JSON — {e}")
        return []

    tokenizer, model, device = load_model(MODEL_NAME)

    translated_articles = []
    start_time          = time.time()
    empty_before        = sum(1 for a in articles if not a.get('content', '').strip())

    print(f"Records with empty content (pre-translate): {empty_before}/{len(articles)}")
    print(f"Starting translation...\n")

    for i, article in enumerate(tqdm(articles, desc="Translating")):
        translated = dict(article)

        for field in FIELDS_TO_TRANSLATE:
            original = article.get(field, "")
            if original and isinstance(original, str):
                translated[f"{field}_en"] = translate_text(original, tokenizer, model, device)
            else:
                translated[f"{field}_en"] = ""

        translated_articles.append(translated)

        if (i + 1) % 10 == 0:
            elapsed   = time.time() - start_time
            avg       = elapsed / (i + 1)
            remaining = avg * (len(articles) - i - 1)
            print(f"  [{i+1}/{len(articles)}] "
                  f"Elapsed: {elapsed:.0f}s | ETA: {remaining:.0f}s")

    os.makedirs(os.path.dirname(output_file), exist_ok=True)
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(translated_articles, f, indent=4, ensure_ascii=False)

    total_time   = time.time() - start_time
    empty_after  = sum(1 for a in translated_articles if not a.get('content_en', '').strip())
    garbage_rate = empty_after / len(translated_articles) * 100

    print(f"\n✓ Translation complete → {output_file}")
    print(f"  Articles translated  : {len(translated_articles)}")
    print(f"  Fields translated    : {[f + '_en' for f in FIELDS_TO_TRANSLATE]}")
    print(f"  Empty content_en     : {empty_after} ({garbage_rate:.1f}%)")
    print(f"  Total time           : {total_time:.1f}s ({total_time/60:.1f} min)")

    return translated_articles


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    INPUT_FILE  = "../../data/interim/fusion_results/dataset_fusion.json"
    OUTPUT_FILE = "../../data/interim/helsinki_results/dataset_translate.json"

    process_translation(INPUT_FILE, OUTPUT_FILE)