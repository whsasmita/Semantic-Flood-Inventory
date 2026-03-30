import json
import re
import logging
from pathlib import Path

import torch
from transformers import AutoTokenizer, pipeline

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

INPUT_FILE  = "../../data/interim/helsinki_results/dataset_translate.json"
OUTPUT_FILE = "../../data/processed/nlp_results/ner_dataset.json"

MODEL_NAME          = "dslim/bert-base-NER"
MAX_TEXT_LENGTH     = 512
LOC_SCORE_THRESHOLD = 0.75

# ---------------------------------------------------------------------------
# Buddhist Era (BE) ↔ Common Era (CE) conversion
#
# Thailand officially uses the Buddhist Era calendar (พุทธศักราช / พ.ศ.)
# BE = CE + 543  →  CE = BE - 543
#
# Valid BE range in this dataset context: 2500–2599 (CE 1957–2056)
# Years like 2006 in EN content = Helsinki mistranslated 2549 BE → 2006 CE
# We detect BE years and attach the CE equivalent for clarity.
# ---------------------------------------------------------------------------

BE_OFFSET   = 543
BE_MIN      = 2400   # sanity lower bound
BE_MAX      = 2599   # sanity upper bound


def be_to_ce(be_year: int) -> int:
    """Convert Buddhist Era year to Common Era year."""
    return be_year - BE_OFFSET


def ce_to_be(ce_year: int) -> int:
    """Convert Common Era year to Buddhist Era year."""
    return ce_year + BE_OFFSET


def is_be_year(year: int) -> bool:
    """Return True if the year integer looks like a Buddhist Era year."""
    return BE_MIN <= year <= BE_MAX


# ---------------------------------------------------------------------------
# Blacklist — Helsinki (Thai→EN) mistranslation artifacts
#
# Known root causes from dataset inspection:
#   "ไทยรัฐออนไลน์" → "U.S." / "according to the U.S."
#   "ภาคเหนือ/ภาคใต้" → "northern/southern regions of the United States"
# ---------------------------------------------------------------------------

FORBIDDEN_NER_LOCS = {
    # Helsinki artifacts
    "u.s", "u.s.", "u.s.a", "u.s.a.", "united states", "america", "american",
    "u. s", "u. s.",
    # Generic non-place words
    "road", "street", "floor", "river", "canal", "building", "office",
    "hospital", "school", "market", "mall", "center",
    "north", "south", "east", "west", "northern", "southern", "eastern", "western", "central",
    # Thai institutional terms mis-tagged as places
    "government", "ministry", "department", "bureau", "committee", "parliament", "senate", "cabinet",
}

# ---------------------------------------------------------------------------
# TIME regex patterns (English + Buddhist Era)
# ---------------------------------------------------------------------------

_MONTHS = (r'(?:January|February|March|April|May|June|July|August|'
           r'September|October|November|December)')
_MONTHS_SHORT = (r'(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)')
_WEEKDAYS = r'(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)'

TIME_PATTERNS = [
    # Standard CE dates: "January 12, 2026" / "12 January 2026"
    rf'\b{_MONTHS}\s+\d{{1,2}},?\s+\d{{4}}\b',
    rf'\b\d{{1,2}}\s+{_MONTHS}\s+\d{{4}}\b',
    # Short month: "Nov 21" / "21 Nov 2025"
    rf'\b{_MONTHS_SHORT}\.?\s+\d{{1,2}},?\s*\d{{0,4}}\b',
    # Weekdays
    rf'\b{_WEEKDAYS}\b',
    # Clock time
    r'\bat\s+\d{1,2}[:.]\d{2}\s*(?:AM|PM|am|pm)?\b',
    # ISO date
    r'\b\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}:\d{2}(?:Z|[+-]\d{2}:\d{2}))?\b',
    # Buddhist Era year standalone: "2568" / "in 2568" / "year 2568"
    r'\b(?:in\s+|year\s+|B\.?E\.?\s*)?(?:25[0-9]{2})\b',
    # Month + BE year: "November 2568"
    rf'\b{_MONTHS}\s+25[0-9]{{2}}\b',
    rf'\b{_MONTHS_SHORT}\.?\s+25[0-9]{{2}}\b',
    # Thai fiscal/rainy season references
    r'\brainy\s+season\s+(?:of\s+)?(?:25[0-9]{2}|\d{4})\b',
    r'\b(?:fiscal|budget)\s+year\s+(?:25[0-9]{2}|\d{4})\b',
]

# ---------------------------------------------------------------------------
# QUANTITY regex patterns
# ---------------------------------------------------------------------------

QUANTITY_PATTERNS = [
    # Water level / depth
    r'\b(?:up\s+to|as\s+high\s+as|depth\s+of|about|approximately|nearly|reaching|around)'
    r'\s+\d[\d.,]*\s*(?:cm|centimeter|meter|meters|m|km|kilometer|kilometers)\b',
    r'\b\d[\d.,]*\s*(?:cm|centimeter|meter|meters)\s*(?:deep|high|tall)?\b',
    # People / households
    r'\b\d[\d.,]*\s*(?:people|persons|residents|victims|evacuees|refugees)\b',
    r'\b\d[\d.,]*\s*(?:families|households|HH)\b',
    # Properties
    r'\b\d[\d.,]*\s*(?:houses|buildings|units|structures|villages)\b',
    # Admin areas
    r'\b\d[\d.,]*\s*(?:districts|subdistricts|provinces|counties|municipalities)\b',
    # Money (Baht / international)
    r'\b\d[\d.,]*\s*(?:million|billion|thousand)\s*(?:baht|THB|USD|dollars?|฿)?\b',
    r'\b฿\s*\d[\d.,]*(?:\s*(?:million|billion|thousand))?\b',
    # Percentages
    r'\b\d[\d.,]*\s*(?:percent|%)\b',
    # Land area
    r'\b\d[\d.,]*\s*(?:rai|hectares?|acres?|sq\.?\s*km|square\s*kilometers?)\b',
]

# ---------------------------------------------------------------------------
# Translation quality check
# ---------------------------------------------------------------------------

def is_good_translation(content_en: str, content_th: str) -> bool:
    """
    Reject content_en if:
    - Length ratio vs Thai source < 15% (truncated/failed translation)
    - >25% of chars are digits/commas (number spam from Helsinki chunking bug)
    """
    if not content_en or not content_en.strip():
        return False
    if content_th and len(content_th) > 100:
        if len(content_en) / len(content_th) < 0.15:
            return False
    digit_ratio = len(re.findall(r'[\d,]', content_en)) / max(len(content_en), 1)
    return digit_ratio <= 0.25


# ---------------------------------------------------------------------------
# Regex extractor
# ---------------------------------------------------------------------------

def extract_by_regex(text: str, patterns: list, label: str) -> list:
    """Extract entities using regex patterns, dedup overlapping matches."""
    results = []
    seen_spans = set()
    for pat in patterns:
        for match in re.finditer(pat, text, re.IGNORECASE):
            span = (match.start(), match.end())
            if span in seen_spans:
                continue
            seen_spans.add(span)
            results.append({
                "word":         match.group().strip(),
                "entity_group": label,
                "score":        1.0,
                "start":        match.start(),
                "end":          match.end(),
            })
    return sorted(results, key=lambda x: x["start"])


# ---------------------------------------------------------------------------
# BE year enrichment for TIME entities
# ---------------------------------------------------------------------------

def enrich_be_years(time_entities: list) -> list:
    """
    For each TIME entity containing a Buddhist Era year (25xx),
    attach the CE equivalent and flag it.

    Example:
      word="2568" → word="2568 BE (2025 CE)"
    """
    enriched = []
    for ent in time_entities:
        word = ent["word"]
        # Find all 4-digit numbers that look like BE years
        be_matches = re.findall(r'\b(25\d{2})\b', word)
        if be_matches:
            new_word = word
            for be_str in be_matches:
                be_year = int(be_str)
                if is_be_year(be_year):
                    ce_year = be_to_ce(be_year)
                    new_word = new_word.replace(be_str, f"{be_str} BE ({ce_year} CE)", 1)
            enriched.append({**ent, "word": new_word, "calendar": "BE"})
        else:
            enriched.append(ent)
    return enriched


# ---------------------------------------------------------------------------
# LOC post-processing (mirrors IndoBERT pipeline structure)
# ---------------------------------------------------------------------------

def fix_remaining_subwords(entities: list) -> list:
    """Merge leftover ## subword tokens from BERT tokenization."""
    if not entities:
        return []
    fixed   = []
    current = dict(entities[0])
    current["word"] = current["word"].replace("##", "")

    for ent in entities[1:]:
        word = ent["word"]
        if word.startswith("##"):
            current["word"] += word[2:]
            current["end"]   = ent["end"]
            current["score"] = round((current["score"] + ent["score"]) / 2, 4)
        else:
            fixed.append(current)
            current = dict(ent)
            current["word"] = current["word"].replace("##", "")

    fixed.append(current)
    return fixed


def dedup_by_span(entities: list) -> list:
    """Remove overlapping spans, keeping the higher-scored entity."""
    if not entities:
        return []
    sorted_ents = sorted(entities, key=lambda e: e["start"])
    deduped, last_end = [], -1

    for ent in sorted_ents:
        if ent["start"] < last_end:
            if deduped and ent["score"] > deduped[-1]["score"]:
                deduped[-1] = ent
                last_end    = ent["end"]
        else:
            deduped.append(ent)
            last_end = ent["end"]

    return deduped


def filter_loc_entities(entities: list) -> list:
    """Filter low-quality, forbidden, or artifact LOC entities."""
    clean = []
    for ent in entities:
        word = ent["word"].strip()
        if "##" in word:
            continue
        if ent["score"] < LOC_SCORE_THRESHOLD:
            continue
        if len(word) <= 2:
            continue
        if word.isdigit():
            continue
        if word.lower().rstrip('.,;') in FORBIDDEN_NER_LOCS:
            continue
        clean.append(ent)
    return clean


def process_loc_entities(raw_ner: list) -> list:
    """Full LOC pipeline: extract → fix subwords → quality filter → dedup → format."""
    loc_raw      = [e for e in raw_ner if e.get("entity_group") in {"LOC", "GPE", "PLC"}]
    loc_fixed    = fix_remaining_subwords(loc_raw)
    loc_filtered = filter_loc_entities(loc_fixed)
    loc_deduped  = dedup_by_span(loc_filtered)

    return [
        {
            "word":         ent["word"].strip(),
            "entity_group": "LOC",
            "score":        round(float(ent["score"]), 4),
            "start":        ent["start"],
            "end":          ent["end"],
        }
        for ent in loc_deduped
    ]


# ---------------------------------------------------------------------------
# NER Processor
# ---------------------------------------------------------------------------

class EnglishBERTNERProcessor:
    def __init__(self, model_name: str = MODEL_NAME):
        device = 0 if torch.cuda.is_available() else -1
        logger.info(f"Loading model: {model_name} (device={'GPU' if device == 0 else 'CPU'})")
        self.tokenizer    = AutoTokenizer.from_pretrained(model_name)
        self.ner_pipeline = pipeline(
            "ner",
            model=model_name,
            tokenizer=self.tokenizer,
            aggregation_strategy="simple",
            device=device,
        )
        logger.info("Model loaded.\n")

    def _build_text(self, record: dict) -> tuple[str, bool]:
        """
        Select best English text for NER.
        Returns (text, is_content_quality).

        Priority:
          1. content_en — if translation quality passes heuristic check
          2. title_en + description_en — fallback
        """
        content_en = record.get("content_en", "").strip()
        content_th = record.get("content", "").strip()

        if content_en and is_good_translation(content_en, content_th):
            return content_en[:MAX_TEXT_LENGTH * 4], True

        title    = record.get("title_en", "").strip()
        desc     = record.get("description_en", "").strip()
        fallback = f"{title}. {desc}".strip(". ")
        return fallback, False

    def _run_ner(self, text: str) -> list:
        """Run NER with chunking to stay within the model's token limit."""
        if not text or not text.strip():
            return []

        step         = MAX_TEXT_LENGTH * 3
        all_entities = []

        for i in range(0, len(text), step):
            chunk = text[i : i + step + 100]
            if not chunk.strip():
                continue
            try:
                raw = self.ner_pipeline(chunk)
                for ent in raw:
                    ent["start"] += i
                    ent["end"]   += i
                all_entities.extend(raw)
            except Exception as e:
                logger.warning(f"NER chunk failed (offset={i}): {e}")

        return all_entities

    def process(self, input_file: str, output_file: str) -> list:
        """
        Load translated dataset, run NER, enrich BE years, and save.

        Output record schema:
        {
            "url":                 str,
            "title":               str,   <- English (title_en promoted)
            "description":         str,   <- English (description_en promoted)
            "content":             str,   <- English (content_en promoted)
            "date":                str,
            "emphasized_keywords": list,
            "source":              str,
            "ner_entities": {
                "LOC":      [{"word", "entity_group", "score", "start", "end"}],
                "TIME":     [{"word", "entity_group", "score", "start", "end", "calendar"?}],
                "QUANTITY": [{"word", "entity_group", "score", "start", "end"}]
            }
        }
        Note: Thai original fields dropped; _en fields promoted to base names.
        TIME entities containing BE years include "calendar": "BE" and
        the word is formatted as "2568 BE (2025 CE)" for clarity.
        """
        try:
            with open(input_file, "r", encoding="utf-8") as f:
                records = json.load(f)
        except FileNotFoundError:
            logger.error(f"File not found: {input_file}")
            return []
        except json.JSONDecodeError as e:
            logger.error(f"JSON parse error: {e}")
            return []

        logger.info(f"Processing {len(records)} records from {input_file}\n")

        results, used_content, used_fallback = [], 0, 0

        for i, record in enumerate(records):
            text, is_content = self._build_text(record)

            # Build clean output — English only, Thai fields dropped
            out = {
                "url":                 record.get("url", ""),
                "title":               record.get("title_en", ""),
                "description":         record.get("description_en", ""),
                "content":             record.get("content_en", ""),
                "date":                record.get("date", ""),
                "emphasized_keywords": record.get("emphasized_keywords", []),
                "source":              record.get("source", ""),
            }

            if not text.strip():
                logger.warning(f"  [{i+1}] Empty text, skipping NER: {out['url']}")
                out["ner_entities"] = {"LOC": [], "TIME": [], "QUANTITY": []}
                results.append(out)
                continue

            # NER — model-based LOC
            raw_ner      = self._run_ner(text)
            n_raw_loc    = len([e for e in raw_ner if e.get("entity_group") in {"LOC", "GPE", "PLC"}])
            loc_entities = process_loc_entities(raw_ner)

            # Regex-based TIME + BE year enrichment
            time_ents_raw = extract_by_regex(text, TIME_PATTERNS, "TIME")
            time_ents     = enrich_be_years(time_ents_raw)

            # Regex-based QUANTITY
            qty_ents = extract_by_regex(text, QUANTITY_PATTERNS, "QUANTITY")

            out["ner_entities"] = {
                "LOC":      loc_entities,
                "TIME":     time_ents,
                "QUANTITY": qty_ents,
            }
            results.append(out)

            used_content  += is_content
            used_fallback += not is_content

            logger.info(
                f"  [{i+1}/{len(records)}] {'[content]' if is_content else '[fallback]'} "
                f"{out['title'][:55]} → "
                f"{len(loc_entities)} LOC (raw {n_raw_loc}) | "
                f"{len(time_ents)} TIME | {len(qty_ents)} QTY"
            )

        Path(output_file).parent.mkdir(parents=True, exist_ok=True)
        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(results, f, indent=2, ensure_ascii=False)

        logger.info(f"\n✓ Done → {output_file}")
        logger.info(f"  Total records    : {len(results)}")
        logger.info(f"  NER from content : {used_content}")
        logger.info(f"  NER from fallback: {used_fallback}")
        return results


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    processor = EnglishBERTNERProcessor()
    processor.process(INPUT_FILE, OUTPUT_FILE)