import json
import os
import time
from tqdm import tqdm
from transformers import AutoTokenizer, AutoModelForSeq2SeqLM
import torch


MODEL_NAME   = "Helsinki-NLP/opus-mt-th-en"
MAX_LENGTH   = 512          
BATCH_SIZE   = 8            
CHUNK_OVERLAP = 20          

FIELDS_TO_TRANSLATE = ["title", "description", "content"]


def load_model(model_name: str):
    print(f"Loading model: {model_name}")
    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"Device: {device.upper()}")

    tokenizer = AutoTokenizer.from_pretrained(model_name)
    model     = AutoModelForSeq2SeqLM.from_pretrained(model_name).to(device)
    model.eval()

    print("Model loaded.\n")
    return tokenizer, model, device


def split_into_chunks(text: str, tokenizer, max_tokens: int = MAX_LENGTH) -> list[str]:
    tokens = tokenizer.encode(text, add_special_tokens=False)
    if len(tokens) <= max_tokens:
        return [text]

    sentences  = text.replace('。', '. ').split('. ')
    chunks     = []
    current    = []
    current_len = 0

    for sentence in sentences:
        sent_tokens = len(tokenizer.encode(sentence, add_special_tokens=False))
        if current_len + sent_tokens > max_tokens and current:
            chunks.append('. '.join(current) + '.')
            current     = []
            current_len = 0
        current.append(sentence)
        current_len += sent_tokens

    if current:
        chunks.append('. '.join(current))

    return chunks if chunks else [text]


def translate_batch(texts: list[str], tokenizer, model, device: str) -> list[str]:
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
    if not text or not text.strip():
        return ""

    chunks      = split_into_chunks(text, tokenizer)
    translated  = []

    for i in range(0, len(chunks), BATCH_SIZE):
        batch       = chunks[i : i + BATCH_SIZE]
        results     = translate_batch(batch, tokenizer, model, device)
        translated.extend(results)

    return " ".join(translated)


def process_translation(input_file: str, output_file: str) -> list[dict]:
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
    start_time = time.time()

    for i, article in enumerate(tqdm(articles, desc="Translating articles")):
        translated = dict(article) 

        for field in FIELDS_TO_TRANSLATE:
            original = article.get(field, "")
            if original and isinstance(original, str):
                translated[f"{field}_en"] = translate_text(original, tokenizer, model, device)
            else:
                translated[f"{field}_en"] = ""

        translated_articles.append(translated)

        if (i + 1) % 10 == 0:
            elapsed = time.time() - start_time
            avg     = elapsed / (i + 1)
            remaining = avg * (len(articles) - i - 1)
            print(f"  [{i+1}/{len(articles)}] "
                  f"Elapsed: {elapsed:.0f}s | "
                  f"ETA: {remaining:.0f}s")

    os.makedirs(os.path.dirname(output_file), exist_ok=True)
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(translated_articles, f, indent=4, ensure_ascii=False)

    total_time = time.time() - start_time
    print(f"\n✓ Translation complete → {output_file}")
    print(f"  Articles translated : {len(translated_articles)}")
    print(f"  Fields translated   : {[f + '_en' for f in FIELDS_TO_TRANSLATE]}")
    print(f"  Total time          : {total_time:.1f}s ({total_time/60:.1f} min)")

    return translated_articles


if __name__ == "__main__":
    INPUT_FILE  = "../../data/interim/fusion_results/dataset_fusion.json"
    OUTPUT_FILE = "../../data/interim/helsinki_results/dataset_translate.json"

    process_translation(INPUT_FILE, OUTPUT_FILE)