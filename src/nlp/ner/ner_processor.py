import sys
import json
import re
import logging
from pathlib import Path

# Setup paths for root and local package resolution
BASE_DIR = Path(__file__).resolve().parents[3]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))
NER_DIR = Path(__file__).resolve().parent
if str(NER_DIR) not in sys.path:
    sys.path.insert(0, str(NER_DIR))

import torch
from transformers import AutoTokenizer, pipeline

try:
    from src.nlp.ner.thai_gazetteer import extract_thai_locations
except ImportError:
    from thai_gazetteer import extract_thai_locations

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

INPUT_FILE  = BASE_DIR / "data" / "interim" / "nllb_results" / "dataset_translate_nllb.json"
OUTPUT_FILE = BASE_DIR / "data" / "processed" / "nlp_results" / "dataset_ner.json"

MODEL_NAME          = "dslim/bert-base-NER"
MAX_TEXT_LENGTH     = 512
LOC_SCORE_THRESHOLD = 0.75

# ---------------------------------------------------------------------------
# Buddhist Era (BE) ↔ Common Era (CE) conversion
# ---------------------------------------------------------------------------

BE_OFFSET = 543
BE_MIN    = 2400
BE_MAX    = 2599


def be_to_ce(be_year: int) -> int:
    return be_year - BE_OFFSET


def ce_to_be(ce_year: int) -> int:
    return ce_year + BE_OFFSET


def is_be_year(year: int) -> bool:
    return BE_MIN <= year <= BE_MAX


# ---------------------------------------------------------------------------
# Blacklist — Helsinki (Thai→EN) mistranslation artifacts
#
# NOTE: dslim/bert-base-NER is trained on CoNLL-2003 (Western news), so it
# happily tags any capitalized noun phrase as LOC — including proper nouns
# that Helsinki-NLP invented because it couldn't translate an OOV Thai
# toponym. Example seen in real data: "คลองยะกัง" (a local canal in
# Narathiwat) was mistranslated as "Yangtze River" / "Yangtze Gorge".
# This list is a living blacklist — keep adding terms as you spot them
# during manual review of the NER output.
# ---------------------------------------------------------------------------

FORBIDDEN_NER_LOCS = {
    "u.s", "u.s.", "u.s.a", "u.s.a.", "united states", "america", "american",
    "u. s", "u. s.",
    "road", "street", "floor", "river", "canal", "building", "office",
    "hospital", "school", "market", "mall", "center",
    "north", "south", "east", "west", "northern", "southern", "eastern", "western", "central",
    "government", "ministry", "department", "bureau", "committee", "parliament", "senate", "cabinet",
    # Macro / non-specific regions & oceans
    "thailand", "kingdom of thailand", "gulf of thailand", "andaman sea", "pacific ocean",
    "indian ocean", "south china sea", "northern province", "southern province",
    "northern thailand", "southern thailand", "central thailand", "northeast thailand",
    "northeastern thailand", "isan", "drainage basin", "melwater areas", "old town",
    "2nd ward", "seventh street", "central court house", "oolong conference hall",
    "autonomous region", "autonomous region of",
    # Known NLLB / Helsinki-NLP mistranslation & foreign artifacts:
    "yangtze", "yangtze river", "yangtze gorge", "great wall", "beijing",
    "china", "the great wall", "xiamen", "guangdong", "chongqing", "jiangsu",
    "nanjing", "jining", "zhejiang", "taipei", "taiwan", "nagano", "nagano prefecture",
    "naga county", "punanegara", "punanegara county", "pyongyang", "ostrava", "ossetia",
    "sri lanka", "maharashtra", "hue", "tabrik", "panjiang", "lunglung", "bonbon",
}

# ---------------------------------------------------------------------------
# TIME regex patterns (English + Buddhist Era) — STRICT & ACADEMIC v3
# ---------------------------------------------------------------------------

_MONTHS = (
    r'(?:January|February|March|April|May|June|July|August|'
    r'September|October|November|December)'
)
_MONTHS_SHORT = r'(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)'
_WEEKDAYS     = r'(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)'
_ORD          = r'(?:st|nd|rd|th)'   # ordinal suffix

TIME_PATTERNS = [
    # Full date with year (Common Era): e.g. "25-29 September 2024", "24 September 2024", "September 24, 2024"
    rf'\b\d{{1,2}}(?:\s*[-–—]\s*\d{{1,2}})?{_ORD}?\s+{_MONTHS}\s+\d{{4}}\b',
    rf'\b{_MONTHS}\s+\d{{1,2}}(?:\s*[-–—]\s*\d{{1,2}})?{_ORD}?,?\s+\d{{4}}\b',
    rf'\b\d{{1,2}}(?:\s*[-–—]\s*\d{{1,2}})?{_ORD}?\s+{_MONTHS_SHORT}\.?\s+\d{{4}}\b',
    rf'\b{_MONTHS_SHORT}\.?\s+\d{{1,2}}(?:\s*[-–—]\s*\d{{1,2}})?{_ORD}?,?\s+\d{{4}}\b',

    # Buddhist Era date: e.g. "24 September 2567", "25-29 September 2567", "September 2567"
    rf'\b\d{{1,2}}(?:\s*[-–—]\s*\d{{1,2}})?{_ORD}?\s+{_MONTHS}\s+(?:B\.?E\.?\s*)?(?:25\d{{2}})\b',
    rf'\b{_MONTHS}\s+\d{{1,2}}(?:\s*[-–—]\s*\d{{1,2}})?{_ORD}?,?\s+(?:B\.?E\.?\s*)?(?:25\d{{2}})\b',
    rf'\b{_MONTHS}\s+25\d{{2}}\b',
    rf'\b{_MONTHS_SHORT}\.?\s+25\d{{2}}\b',

    # Month + Day without year: e.g. "25-29 September", "24 September", "September 24"
    rf'\b\d{{1,2}}(?:\s*[-–—]\s*\d{{1,2}})?{_ORD}?\s+{_MONTHS}\b',
    rf'\b{_MONTHS}\s+\d{{1,2}}(?:\s*[-–—]\s*\d{{1,2}})?{_ORD}?\b',
    rf'\b\d{{1,2}}(?:\s*[-–—]\s*\d{{1,2}})?{_ORD}?\s+{_MONTHS_SHORT}\.?\b',
    rf'\b{_MONTHS_SHORT}\.?\s+\d{{1,2}}(?:\s*[-–—]\s*\d{{1,2}})?{_ORD}?\b',

    # Relative expressions
    r'\b(?:yesterday|today|this\s+morning|last\s+night)\b',

    # Weekdays
    rf'\b{_WEEKDAYS}\b',

    # ISO date
    r'\b\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}:\d{2}(?:Z|[+-]\d{2}:\d{2}))?\b',

    # Explicit BE Year mention (e.g. "year 2567", "B.E. 2567", "#flood2567")
    r'\b(?:year\s+|B\.?E\.?\s*|#flood)(?:25\d{2})\b',
]

# ---------------------------------------------------------------------------
# QUANTITY regex patterns (Strict Flood Impact Entities — No Distance/Dam %/Provinces)
# ---------------------------------------------------------------------------

QUANTITY_PATTERNS = [
    # Hydrological depth & water level (cm, meters)
    r'\b\d[\d.,]*\s*(?:cm|centimeters?)\b',
    r'\b\d[\d.,]*\s*(?:meters?)\b',
    r'\b\d[\d.,]*\s*(?:mm|millimeters?)\b',
    r'\b\d[\d.,]*\s*(?:cubic\s+meters?(?:\s*per\s+second)?|m3/s|m3)\b',
    # Human impact (people, residents, casualties, displaced, fatalities)
    r'\b\d[\d.,]*\s*(?:people|persons|residents|villagers|victims|evacuees|refugees|fatalities|casualties|dead|deaths|injured|killed)\b',
    r'\b\d[\d.,]*\s*(?:families|households|hh|family)\b',
    # Structural impact (houses, villages, inundated buildings, roads)
    r'\b\d[\d.,]*\s*(?:houses|homes|buildings|structures|villages|communities|schools|temples|bridges|roads|units)\b',
    # Economic impact (losses and relief in currency)
    r'\b\d[\d.,]*\s*(?:million|billion|thousand)\s*(?:baht|thb|usd|dollars?|฿)\b',
    r'\b\d[\d.,]*\s*(?:baht|thb|usd|dollars?|฿)(?:\s*(?:per\s+(?:household|family|hh|person)))?\b',
    r'\b฿\s*\d[\d.,]*(?:\s*(?:million|billion|thousand))?\b',
    # Agricultural land area
    r'\b\d[\d.,]*\s*(?:rai|hectares?|acres?)\b',
]

THAI_QUANTITY_MAPPINGS = [
    (r'(\d+[\d.,]*)\s*บาทต่อครัวเรือน', r'\1 baht per household'),
    (r'(\d+[\d.,]*)\s*ล้านบาท', r'\1 million baht'),
    (r'(\d+[\d.,]*)\s*บาท', r'\1 baht'),
    (r'(\d+[\d.,]*)\s*ไร่', r'\1 rai'),
    (r'(\d+[\d.,]*)\s*(?:ครัวเรือน|ครอบครัว)', r'\1 households'),
    (r'(\d+[\d.,]*)\s*(?:หลัง|หลังคาเรือน)', r'\1 houses'),
    (r'(\d+[\d.,]*)\s*(?:หมู่บ้าน|ชุมชน)', r'\1 villages'),
    (r'(\d+[\d.,]*)\s*(?:เซนติเมตร|ซม\.)', r'\1 cm'),
    (r'(\d+[\d.,]*)\s*เมตร', r'\1 meters'),
    (r'(\d+[\d.,]*)\s*(?:มิลลิเมตร|มม\.)', r'\1 mm'),
    (r'(\d+[\d.,]*)\s*(?:ลูกบาศก์เมตรต่อวินาที|ลบ\.ม\./วินาที)', r'\1 cubic meters per second'),
    (r'(?:เสียชีวิต|ตาย|ศพ)\s*(\d+[\d.,]*)\s*(?:คน|ราย|ชีวิต)?', r'\1 deaths'),
    (r'(\d+[\d.,]*)\s*(?:คน|ราย|ชีวิต)\s*(?:เสียชีวิต|ตาย)', r'\1 deaths'),
    (r'(\d+[\d.,]*)\s*คน', r'\1 people'),
]


def extract_quantities_bilingual(text_en: str, text_th: str = "") -> list:
    """
    Extracts quantitative impact expressions from English text and authentic Thai text.
    Bilingual extraction ensures local Thai metrics (rai, baht/household, mm, cu.m./s) are accurately captured.
    """
    results = extract_by_regex(text_en, QUANTITY_PATTERNS, "QUANTITY") if text_en else []
    seen = {r["word"].lower() for r in results}

    if text_th:
        for th_pat, en_tmpl in THAI_QUANTITY_MAPPINGS:
            for m in re.finditer(th_pat, text_th):
                val = m.group(1) if m.groups() else ""
                if val:
                    normalized = re.sub(th_pat, en_tmpl, m.group(0)).strip()
                    if normalized.lower() not in seen:
                        seen.add(normalized.lower())
                        results.append({
                            "word": normalized,
                            "entity_group": "QUANTITY",
                            "score": 1.0,
                            "start": m.start(),
                            "end": m.end(),
                            "source": "thai_gazetteer"
                        })
    return results

# ---------------------------------------------------------------------------
# Translation quality check
# ---------------------------------------------------------------------------

def is_good_translation(content_en: str, content_th: str) -> bool:
    if not content_en or not content_en.strip():
        return False
    if content_th and len(content_th) > 100:
        if len(content_en) / len(content_th) < 0.15:
            return False
    digit_ratio = len(re.findall(r'[\d,]', content_en)) / max(len(content_en), 1)
    return digit_ratio <= 0.25


# ---------------------------------------------------------------------------
# Regex extractor — with span-aware dedup (longest match wins)
# ---------------------------------------------------------------------------

def extract_by_regex(text: str, patterns: list, label: str) -> list:
    raw_matches = []
    for pat in patterns:
        for match in re.finditer(pat, text, re.IGNORECASE):
            raw_matches.append({
                "word":         match.group().strip(),
                "entity_group": label,
                "score":        1.0,
                "start":        match.start(),
                "end":          match.end(),
            })

    raw_matches.sort(key=lambda x: (x["start"], -(x["end"] - x["start"])))

    results, last_end = [], -1
    for m in raw_matches:
        if m["start"] >= last_end:
            results.append(m)
            last_end = m["end"]
        elif m["end"] > last_end and (m["end"] - m["start"]) > (results[-1]["end"] - results[-1]["start"]):
            results[-1] = m
            last_end = m["end"]

    return results


# ---------------------------------------------------------------------------
# BE year enrichment for TIME entities
# ---------------------------------------------------------------------------

def enrich_be_years(time_entities: list) -> list:
    enriched = []
    for ent in time_entities:
        word = ent["word"]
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
# LOC post-processing
# ---------------------------------------------------------------------------

def fix_remaining_subwords(entities: list) -> list:
    """
    Safety net only: with aggregation_strategy="simple" the HF pipeline
    already reconstructs wordpieces (no leading "##" in `word`). This function
    should rarely do anything in practice, but is kept in case the pipeline
    config ever changes to "none"/"first".
    """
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


def _canonical_loc_key(name: str) -> str:
    """Space-, hyphen-, and affix-insensitive key for deduplicating Track 1 vs Track 2 toponyms."""
    if not name:
        return ""
    s = re.sub(
        r'\b(?:province|district|subdistrict|village|community|municipality|metropolitan|'
        r'city|county|prefecture|amphoe|amphur|tambon|muban|ban|mueang|muang|river|canal|basin)\b',
        '',
        name,
        flags=re.I,
    )
    return re.sub(r'[^a-z0-9]', '', s.lower())


def clean_track2_span(word: str) -> str:
    """Clean punctuation artifacts, trailing noise markers, and glued facility suffixes from BERT NER spans."""
    if not word:
        return ""
    w = re.sub(r"\s*'\s*s\b", "'s", word.strip())
    w = re.sub(r'[#*@]+', '', w)
    w = re.sub(r'\s+[XZ]\s*$', '', w)
    w = re.sub(r'^(?:the|at|in|of|from)\s+', '', w, flags=re.I)
    w = re.sub(r'\s+(?:of|in|at|after|before)$', '', w, flags=re.I)
    w = re.sub(r'\s+', ' ', w).strip(' .,;:-/()[]"\'')
    return w


def fuse_dual_track_locations(thai_text: str, track2_locs: list) -> tuple[list, list, list]:
    """
    Dual-Track Entity Fusion (Track 3):
    - Track 1 (Thai): Lokasi diekstrak langsung dari teks Thai asli via gazetteer + transliterasi RTGS.
    - Track 2 (English): Lokasi diekstrak via dslim/bert-base-NER dari teks terjemahan Inggris.
    - Track 3 (Fusion): Menggabungkan kedua track secara ketat (space/hyphen-insensitive) dengan memprioritaskan Track 1.
    """
    track1_ents = extract_thai_locations(thai_text)
    fused = []
    seen_keys = set()

    # 1. Prioritaskan seluruh entitas Track 1 Thai Gazetteer
    for ent in track1_ents:
        en_name = ent["text_en"]
        norm_key = _canonical_loc_key(en_name)
        if norm_key:
            seen_keys.add(norm_key)
        fused.append({
            "word":         en_name,
            "text_th":      ent["text_th"],
            "category":     ent["category"],
            "entity_group": "LOC",
            "score":        round(float(ent["confidence"]), 4),
            "source":       ent["source"],
            "track":        "TRACK_1_THAI_GAZETTEER",
        })

    # 2. Tambahkan entitas Track 2 English BERT NER yang bersih & non-duplikat
    for ent in track2_locs:
        word = clean_track2_span(ent["word"])
        if not word or word.lower() in FORBIDDEN_NER_LOCS:
            continue
        norm_word = _canonical_loc_key(word)
        if not norm_word or len(norm_word) < 3 or norm_word in seen_keys:
            continue
        # Skip merged spans that already contain an extracted Track 1 stem + province
        if any(len(k) >= 5 and k in norm_word for k in seen_keys):
            continue
        seen_keys.add(norm_word)
        fused.append({
            "word":         word,
            "text_th":      "",
            "category":     "GENERAL_LOCATION",
            "entity_group": "LOC",
            "score":        round(float(ent.get("score", 0.8)), 4),
            "source":       "BERT_NER",
            "track":        "TRACK_2_ENGLISH_NER",
        })

    return fused, track1_ents, track2_locs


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
        self._schema_warned = False

    def _check_schema(self, record: dict) -> None:
        """Warn once per run if the expected translation fields are missing,
        so a broken upstream pipeline doesn't silently degrade NER quality."""
        if self._schema_warned:
            return
        missing = [k for k in ("content_en", "description_en") if k not in record]
        if missing:
            logger.warning(
                f"Input records are missing field(s) {missing}. "
                f"Falling back to 'sentences_en' / 'title_en' — this uses much "
                f"less text per article than full content_en and will reduce "
                f"NER recall. Check your translation step's output schema."
            )
            self._schema_warned = True

    def _build_text(self, record: dict) -> tuple[str, bool]:
        content_en = record.get("content_en", "").strip()
        content_th = record.get("content", "").strip()

        # Preferred: full translated content
        if content_en and is_good_translation(content_en, content_th):
            return content_en[:MAX_TEXT_LENGTH * 4], True

        # Fallback 1: reconstruct full text from translated sentence list.
        sentences_en = record.get("sentences_en") or []
        if sentences_en:
            joined = " ".join(s.strip() for s in sentences_en if s and s.strip())
            if joined and is_good_translation(joined, content_th):
                return joined[:MAX_TEXT_LENGTH * 4], True

        # Fallback 2: title + description only
        title    = record.get("title_en", "").strip()
        desc     = record.get("description_en", "").strip()
        fallback = f"{title}. {desc}".strip(". ")
        return fallback, False

    def _run_ner(self, text: str) -> list:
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
        Load translated dataset, run Dual-Track NER (Thai Gazetteer + English BERT), enrich BE years, and save.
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

        logger.info(f"Processing {len(records)} records with Dual-Track Entity Extraction from {input_file}\n")

        # Load raw dataset fallback for authentic anchor dates
        raw_dates = {}
        raw_file = BASE_DIR / "data" / "raw_data" / "dataset_raw_50.json"
        if raw_file.exists():
            try:
                with open(raw_file, "r", encoding="utf-8") as rf:
                    raw_items = json.load(rf)
                    for r_idx, r_item in enumerate(raw_items):
                        r_date = r_item.get("tanggal") or r_item.get("date") or ""
                        raw_dates[r_idx + 1] = r_date
                        if r_item.get("url"):
                            raw_dates[r_item["url"]] = r_date
            except Exception as e:
                logger.warning(f"Could not load raw dates lookup: {e}")

        results, used_content, used_sentences, used_fallback = [], 0, 0, 0

        for i, record in enumerate(records):
            self._check_schema(record)
            text, is_content = self._build_text(record)

            thai_text = f"{record.get('title', '')} {record.get('content', '')}".strip()

            if is_content:
                source_used = "content_en" if record.get("content_en", "").strip() else "sentences_en"
            else:
                source_used = "fallback"

            rec_id = record.get("id", str(i + 1))
            rec_url = record.get("url", "")
            rec_date = (
                record.get("date")
                or record.get("publish_date")
                or raw_dates.get(int(rec_id) if str(rec_id).isdigit() else i + 1)
                or raw_dates.get(rec_url, "")
            )

            out = {
                "id":                  rec_id,
                "url":                 rec_url,
                "title":               record.get("title_en", "") or record.get("title", ""),
                "title_th":            record.get("title", ""),
                "title_en":            record.get("title_en", ""),
                "description":         record.get("description_en", "") or record.get("description", ""),
                "description_th":      record.get("description", ""),
                "description_en":      record.get("description_en", ""),
                "content":             record.get("content_en", "") or record.get("content", ""),
                "content_th":          record.get("content", ""),
                "content_en":          record.get("content_en", ""),
                "sentences":           record.get("sentences", []),
                "sentences_en":        record.get("sentences_en", []),
                "date":                rec_date,
                "emphasized_keywords": record.get("emphasized_keywords", []),
                "source":              record.get("source", ""),
                "used_content_source": source_used,
            }

            if not text.strip() and not thai_text.strip():
                logger.warning(f"  [{i+1}] Empty text, skipping NER: {out['url']}")
                out["ner_entities"] = {"LOC": [], "TIME": [], "QUANTITY": []}
                results.append(out)
                continue

            # Track 2: English BERT NER
            raw_ner = self._run_ner(text)
            track2_locs = process_loc_entities(raw_ner)

            # Track 3: Dual-Track Fusion (Track 1 Thai Gazetteer + Track 2 English BERT)
            fused_locs, track1_locs, _ = fuse_dual_track_locations(thai_text, track2_locs)

            # TIME & QUANTITY extraction (Bilingual)
            time_ents_raw = extract_by_regex(text, TIME_PATTERNS, "TIME")
            time_ents     = enrich_be_years(time_ents_raw)
            qty_ents      = extract_quantities_bilingual(text, thai_text)

            out["ner_entities"] = {
                "LOC":      fused_locs,
                "TIME":     time_ents,
                "QUANTITY": qty_ents,
            }
            out["track_stats"] = {
                "track_1_thai_gazetteer_count": len(track1_locs),
                "track_2_english_ner_count":    len(track2_locs),
                "track_3_fused_loc_count":      len(fused_locs),
            }
            results.append(out)

            used_content   += source_used == "content_en"
            used_sentences += source_used == "sentences_en"
            used_fallback  += source_used == "fallback"

            logger.info(
                f"  [{i+1}/{len(records)}] [{source_used}] "
                f"{out['title'][:50]} → "
                f"LOC: {len(fused_locs)} (T1: {len(track1_locs)}, T2: {len(track2_locs)}) | "
                f"TIME: {len(time_ents)} | QTY: {len(qty_ents)}"
            )

        Path(output_file).parent.mkdir(parents=True, exist_ok=True)
        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(results, f, indent=2, ensure_ascii=False)

        logger.info(f"\n✓ Done → {output_file}")
        logger.info(f"  Total records         : {len(results)}")
        logger.info(f"  NER from content_en    : {used_content}")
        logger.info(f"  NER from sentences_en  : {used_sentences}")
        logger.info(f"  NER from fallback only : {used_fallback}")
        return results


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    processor = EnglishBERTNERProcessor()
    processor.process(INPUT_FILE, OUTPUT_FILE)