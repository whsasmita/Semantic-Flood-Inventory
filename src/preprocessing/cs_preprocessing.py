import json
import re
import os
import sys
import glob

# Ensure UTF-8 output on Windows consoles
if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass


BASE_DIR    = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
INPUT_GLOB  = os.path.join(BASE_DIR, "data", "raw_data", "*.json")
OUTPUT_DIR  = os.path.join(BASE_DIR, "data", "interim", "preprocessing")
OUTPUT_PATH = os.path.join(OUTPUT_DIR, "dataset_cs_cleaned.json")


# ==============================================================================
# KONFIGURASI
# ==============================================================================

FIELD_MAP = {
    "url":     ["url", "loadedUrl"],
    "title":   ["title", "pageTitle", "judul", "headline"],
    "content": ["content", "konten", "text"],
}

SCRAPER_PREFIX = 'บริษัทในเครือติดตาม'

ILLEGAL_CHARS_PATTERN = re.compile(
    r'['
    r'\u200B'
    r'\u00A0'
    r'\u2981'
    r'\u00AD'
    r'\uFFFD'
    r'\u203A\u2039'
    r'\x00-\x08\x0B\x0C\x0E-\x1F\x7F'
    r']',
    re.UNICODE
)

PERIOD_PLACEHOLDER = '\uE000'
MIN_FRAGMENT_CHARS = 12
MAX_CHUNK_CHARS = 800

try:
    from pythainlp.tokenize import sent_tokenize as _pythainlp_sent_tokenize
    HAS_PYTHAINLP = True
except ImportError:
    HAS_PYTHAINLP = False

# Kamus proteksi singkatan administratif, instansi, hidrologi, satuan, dan kalender
# Format placeholder dibuat unik per kategori agar sent_tokenize tidak memotong di titik singkatan
THAI_ABBREVIATIONS = {
    # Administratif
    '__ABBR_PROV__':     r'จ\.',
    '__ABBR_DIST__':     r'อ\.',
    '__ABBR_SUBDIST__':  r'ต\.',
    '__ABBR_MOO__':      r'ม\.',
    # Instansi Bencana & Pemerintahan
    '__ABBR_ONWR__':     r'สทนช\.',
    '__ABBR_DDPM__':     r'ปภ\.',
    '__ABBR_RID__':      r'ชป\.',
    '__ABBR_DPT__':      r'ยผ\.',
    '__ABBR_FDOC__':     r'ศปช\.',
    '__ABBR_CABINET__':  r'ครม\.',
    '__ABBR_GOV__':      r'ผวจ\.',
    '__ABBR_DRR__':      r'ทช\.',
    '__ABBR_PWA__':      r'กปภ\.',
    '__ABBR_PEA__':      r'กฟภ\.',
    '__ABBR_MS__':       r'น\.ส\.',
    # Satuan, Infrastruktur, & Kalender
    '__ABBR_CUMEC__':    r'ลบ\.ม\./วินาที',
    '__ABBR_CUBIC__':    r'ลบ\.ม\.',
    '__ABBR_KM__':       r'กม\.',
    '__ABBR_R1__':       r'ร\.1',
    '__ABBR_BE__':       r'พ\.ศ\.',
    '__ABBR_CE__':       r'ค\.ศ\.',
}

# Tambahkan singkatan 12 bulan (ม.ค. - ธ.ค.)
_MONTH_LIST = ['ม.ค.', 'ก.พ.', 'มี.ค.', 'เม.ย.', 'พ.ค.', 'มิ.ย.', 'ก.ค.', 'ส.ค.', 'ก.ย.', 'ต.ค.', 'พ.ย.', 'ธ.ค.']
for _idx, _m in enumerate(_MONTH_LIST, 1):
    THAI_ABBREVIATIONS[f'__ABBR_M{_idx}__'] = _m.replace('.', r'\.')

_MONTH_ABBR = r'(?:' + '|'.join(m.replace('.', r'\.') for m in _MONTH_LIST) + r')'
_ADMIN_ABBR = r'(?:จ\.|อ\.|ต\.|ม\.|สทนช\.|ปภ\.|ชป\.|ยผ\.|ศปช\.|น\.ส\.|พ\.ศ\.|ค\.ศ\.)'
_ABBR_PLACEHOLDER_PATTERN = r'__ABBR_[A-Z0-9]+__'

_DANGLING_CONNECTIVES = r'(?:ว่า|ได้แก่|คือ|ดังนี้|โดย|ซึ่ง|และ|เนื่องจาก|ทั้งนี้|อาทิ|เช่น|หรือ|แต่|เพื่อ|ให้|ให้ระบายน้ำได้|สามารถระบายน้ำได้|มีปริมาณ|จำนวน|ประมาณ|รวม|เฉลี่ย|สูงถึง|ลึกถึง)'
_DANGLING_NUM_SCALE = r'(?:\d[\d,]*(?:\.\d+)?\s*(?:ล้าน|พัน|ร้อย|แสน|หมื่น|เท่า|กว่า|เกือบ))'
_DANGLING_STANDALONE_ABBR = rf'(?:{_ADMIN_ABBR}|{_ABBR_PLACEHOLDER_PATTERN})'

_DANGLING_END_PATTERN = re.compile(
    r'(?:'
    rf'{_MONTH_ABBR}'
    r'|\([^)]{0,20}\)'
    rf'|{_DANGLING_CONNECTIVES}'
    rf'|{_DANGLING_NUM_SCALE}'
    rf'|{_DANGLING_STANDALONE_ABBR}'
    r')\s*$'
)


# ==============================================================================
# UTIL
# ==============================================================================

def get_field(article: dict, field_name: str, default=""):
    """Ambil nilai field dari raw article, coba beberapa kemungkinan nama key."""
    for key in FIELD_MAP.get(field_name, [field_name]):
        if key in article and article[key]:
            return article[key]
    return default


def load_raw_data(input_glob: str) -> list:
    """Baca dan gabungkan semua file *.json yang cocok dengan pola input_glob."""
    files = sorted(glob.glob(input_glob))
    if not files:
        print(f"[ERROR] Tidak ada file yang cocok dengan pola: {input_glob}")
        return []

    combined = []
    for path in files:
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except json.JSONDecodeError as e:
            print(f"[ERROR] Gagal parse JSON di {path}: {e}")
            continue

        if isinstance(data, list):
            combined.extend(data)
        else:
            combined.append(data)
        print(f"[INFO] Dibaca: {path} ({len(data) if isinstance(data, list) else 1} artikel)")

    return combined


# ==============================================================================
# CLEANING
# ==============================================================================

def remove_scraper_prefix(text: str) -> str:
    """Hapus prefiks artefak scraper dari awal konten."""
    if text.startswith(SCRAPER_PREFIX):
        return text[len(SCRAPER_PREFIX):]
    return text


def remove_illegal_chars(text: str) -> str:
    """Hapus karakter unicode tidak standar/tidak tercetak."""
    return ILLEGAL_CHARS_PATTERN.sub('', text)


def normalize_whitespace(text: str) -> str:
    """Rapikan newline, tab, dan spasi berlebih jadi satu spasi."""
    text = text.replace('\n', ' ').replace('\t', ' ').replace('\r', ' ')
    return re.sub(r'\s+', ' ', text).strip()


def remove_quotes(text: str) -> str:
    """Hapus tanda kutip tipografi dan ASCII."""
    return re.sub(r'[\u201c\u201d\u2018\u2019"\'`]', '', text)


def clean_content(text: str) -> str:
    """Pipeline pembersihan teks konten artikel."""
    if not text:
        return ""
    text = str(text)
    text = remove_scraper_prefix(text)
    text = remove_illegal_chars(text)
    text = remove_quotes(text)
    text = normalize_whitespace(text)
    return text


def clean_title(text: str) -> str:
    """Bersihkan judul artikel."""
    if not text:
        return ""
    text = str(text)
    text = remove_illegal_chars(text)
    return normalize_whitespace(text)


# ==============================================================================
# SENTENCE SPLITTING
# ==============================================================================

def _get_real_char_len(sent: str, mapping: dict = None) -> int:
    """Hitung panjang karakter teks Thai asli tanpa distorsi panjang string placeholder."""
    if not mapping:
        return len(sent)
    s = sent
    for placeholder, original in mapping.items():
        s = s.replace(placeholder, original)
    return len(s)


def _merge_short_fragments(sentences: list, mapping: dict = None) -> list:
    """Gabungkan fragmen hasil split yang terlalu pendek ke kalimat sebelumnya."""
    if not sentences:
        return []
    merged = [sentences[0]]
    for s in sentences[1:]:
        real_len = _get_real_char_len(s, mapping)
        if real_len < MIN_FRAGMENT_CHARS and merged:
            merged[-1] = (merged[-1].rstrip() + ' ' + s.lstrip()).strip()
        else:
            merged.append(s)
    return merged


def _merge_dangling_clauses(sentences: list, max_len_for_paren: int = 60) -> list:
    """Gabungkan kalimat yang berakhir menggantung dengan kalimat setelahnya."""
    if not sentences:
        return []
    result = []
    i = 0
    while i < len(sentences):
        current = sentences[i]
        while i + 1 < len(sentences):
            m = _DANGLING_END_PATTERN.search(current)
            if not m:
                break
            if current.rstrip().endswith(')') and len(current) > max_len_for_paren:
                break
            current = (current.rstrip() + ' ' + sentences[i + 1].lstrip()).strip()
            i += 1
        result.append(current)
        i += 1
    return result


def protect_abbreviations(text: str) -> tuple[str, dict]:
    """Ganti singkatan bertitik dengan placeholder unik sebelum tokenisasi kalimat."""
    mapping = {}
    sorted_items = sorted(THAI_ABBREVIATIONS.items(), key=lambda x: len(x[1]), reverse=True)
    for placeholder, pat in sorted_items:
        if re.search(pat, text):
            text = re.sub(pat, placeholder, text)
            mapping[placeholder] = pat.replace('\\.', '.')
    return text, mapping


def restore_abbreviations(sentences: list, mapping: dict) -> list:
    """Kembalikan placeholder singkatan ke teks aslinya setelah tokenisasi kalimat."""
    if not mapping:
        return sentences
    restored = []
    for s in sentences:
        for placeholder, original in mapping.items():
            s = s.replace(placeholder, original)
        restored.append(s)
    return restored


def tokenize_sentences(text: str) -> list:
    """Pecah teks Thai jadi daftar kalimat dengan proteksi singkatan administratif."""
    if not text:
        return []

    protected_text, abbr_map = protect_abbreviations(text)

    if HAS_PYTHAINLP:
        try:
            # Mask titik tersisa (angka desimal / ellipsis) yang bukan singkatan resmi
            masked = protected_text.replace('.', PERIOD_PLACEHOLDER)
            raw_sentences = _pythainlp_sent_tokenize(masked, engine='crfcut')
            sentences = [s.replace(PERIOD_PLACEHOLDER, '.').strip() for s in raw_sentences]
            sentences = [s for s in sentences if s]
            sentences = _merge_short_fragments(sentences, abbr_map)
            sentences = _merge_dangling_clauses(sentences)
            sentences = _merge_short_fragments(sentences, abbr_map)
            return restore_abbreviations(sentences, abbr_map)
        except Exception as e:
            print(f"  [WARN] pythainlp/crfcut gagal ({e}), pakai fallback regex. "
                  f"Install dengan: pip install pythainlp python-crfsuite")

    sentences = re.split(r'(?<=[.!?])\s+', protected_text)
    cleaned = [s.strip() for s in sentences if s.strip()]
    return restore_abbreviations(cleaned, abbr_map)


# ==============================================================================
# CHUNKING
# ==============================================================================

def _split_long_text(text: str, max_chars: int) -> list:
    """Pecah satu teks panjang jadi beberapa bagian tanpa memotong kata."""
    pieces = []
    while len(text) > max_chars:
        cut = text.rfind(' ', 0, max_chars)
        if cut <= 0:
            cut = max_chars
        pieces.append(text[:cut].strip())
        text = text[cut:].strip()
    if text:
        pieces.append(text)
    return pieces


def chunk_sentences(sentences: list, max_chars: int = MAX_CHUNK_CHARS) -> list:
    """Gabungkan kalimat jadi chunk yang tidak melebihi max_chars."""
    chunks = []
    current = ""
    for sent in sentences:
        candidate = (current + " " + sent).strip() if current else sent
        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current:
                chunks.append(current)
            if len(sent) <= max_chars:
                current = sent
            else:
                chunks.extend(_split_long_text(sent, max_chars))
                current = ""
    if current:
        chunks.append(current)
    return chunks


# ==============================================================================
# PIPELINE UTAMA
# ==============================================================================

def preprocess_article(article: dict, index: int) -> dict:
    """Preprocessing satu artikel jadi format terstruktur."""
    title_raw   = get_field(article, "title")
    content_raw = get_field(article, "content")

    content_clean = clean_content(content_raw)
    title_clean   = clean_title(title_raw)
    sentences     = tokenize_sentences(content_clean)
    chunks        = chunk_sentences(sentences)

    return {
        "id": index + 1,
        "url": get_field(article, "url"),
        "title": title_clean,
        "content": content_clean,
        "sentences": sentences,
        "chunks": chunks,
    }


def preprocess(input_glob: str, output_path: str) -> None:
    """Baca semua raw JSON, proses tiap artikel, simpan hasilnya ke satu file output."""
    print(f"[INFO] Mencari file input: {input_glob}")
    raw_data = load_raw_data(input_glob)
    if not raw_data:
        return

    print(f"[INFO] Jumlah artikel ditemukan: {len(raw_data)}")
    if not HAS_PYTHAINLP:
        print("[WARN] pythainlp tidak terpasang, tokenisasi kalimat pakai fallback regex. "
              "Install dengan: pip install pythainlp python-crfsuite")

    hasil = []
    skipped_empty = 0
    for i, article in enumerate(raw_data):
        processed = preprocess_article(article, i)

        if len(processed["content"]) < 10:
            skipped_empty += 1
            print(f"  [{i+1}/{len(raw_data)}] '{processed['title'][:60]}' -> SKIP (konten kosong)")
            continue

        hasil.append(processed)
        print(f"  [{i+1}/{len(raw_data)}] '{processed['title'][:60]}' "
              f"-> {len(processed['sentences'])} kalimat, {len(processed['chunks'])} chunk")

    for new_id, item in enumerate(hasil):
        item["id"] = new_id + 1

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(hasil, f, ensure_ascii=False, indent=2)

    print(f"\n[OK] Preprocessing selesai. Output disimpan di: {output_path}")
    print(f"     Total artikel di raw data : {len(raw_data)}")
    print(f"     Artikel di-skip (kosong)  : {skipped_empty}")
    print(f"     Total artikel di output   : {len(hasil)}")


if __name__ == "__main__":
    preprocess(INPUT_GLOB, OUTPUT_PATH)