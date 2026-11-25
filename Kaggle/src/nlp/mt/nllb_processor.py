import argparse
import json
import os
import re
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path
from tqdm import tqdm
from transformers import AutoTokenizer, AutoModelForSeq2SeqLM
import torch



# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
#
# NLLB-200 (No Language Left Behind) — model pretrained multilingual dari Meta,
# support 200 bahasa termasuk Thai. Tidak perlu fine-tuning, tinggal set
# src_lang/tgt_lang pakai kode FLORES-200 ("tha_Thai" -> "eng_Latn").
#
# Butuh dependency tambahan: pip install sentencepiece protobuf --break-system-packages
#
# Model 1.3B parameter — di GPU dgn VRAM terbatas (<12GB), turunkan BATCH_SIZE
# atau pakai checkpoint yang lebih kecil (facebook/nllb-200-distilled-600M).

MODEL_NAME  = "facebook/nllb-200-distilled-1.3B"
SRC_LANG    = "tha_Thai"
TGT_LANG    = "eng_Latn"
MAX_LENGTH  = 512
BATCH_SIZE  = 4   # lebih kecil dari Helsinki (model jauh lebih besar, lebih boros VRAM)

BASE_DIR = Path(__file__).resolve().parents[3]
INPUT_FILE  = BASE_DIR / "data" / "interim" / "preprocessing" / "dataset_cs_cleaned.json"
OUTPUT_FILE = BASE_DIR / "data" / "interim" / "nllb_results" / "dataset_translate_nllb.json"

# Diterjemahkan per CHUNK (bukan per sentence lagi). Alasan: NLLB (dan NMT pada
# umumnya) menghasilkan terjemahan lebih baik dengan lebih banyak konteks —
# kalimat pendek yang diterjemahkan sendirian kehilangan konteks kalimat
# sekitarnya. `sentences` tetap ada di dataset karena itu sudah dipakai di
# tahap preprocessing untuk menyusun `chunks` (supaya tidak asal potong di
# tengah kalimat) — perannya selesai di situ, tidak perlu diterjemahkan lagi
# secara terpisah.
FIELDS_TO_TRANSLATE = ["title", "chunks"]

# ---------------------------------------------------------------------------
# Thai content preprocessor (sama seperti versi Helsinki — noise scraper ini
# bukan spesifik ke satu model, jadi tetap relevan dibersihkan sebelum
# translate model manapun)
# ---------------------------------------------------------------------------

# Target pembersihan footer/boilerplate berita hasil scraping
_NEWS_FOOTER_PATTERNS = [
    # Atribusi sumber: "ที่มา: ...", "ที่มา : ...", "Source: ...", atau "ที่มา <nama kantor berita>" di akhir teks
    # Menggunakan regex khusus agar TIDAK memotong kalimat narasi yang mengandung "มีที่มาจาก..." / "เป็นที่มาของ..."
    re.compile(
        r'(?:'
        r'(?:[\s.(]|^)(?:ที่มา\s*[:：]|source\s*[:：])\s*[\s\S]+'
        r'|'
        r'\s+(?:ที่มา|source)\s+(?!(?:จาก|ของ|แห่ง|คือ|ว่า|และ|จึง|ได้|การ|ที่|เกิด))\S[\s\S]*'
        r')$',
        re.IGNORECASE
    ),
    re.compile(r'คลิกอ่าน(?:ข่าว|เพิ่มเติม)[\s\S]*$', re.IGNORECASE),
    re.compile(r'อ่านข่าว(?:ที่เกี่ยวข้อง|เพิ่มเติม)[\s\S]*$', re.IGNORECASE),
    re.compile(r'กองบรรณาธิการ\s+[\s\S]+$', re.IGNORECASE),
    re.compile(r'\.{0,3}\s*Read more\.?\s*$', re.IGNORECASE),
]

def expand_thai_abbreviations_for_mt(text: str) -> str:
    """Ekspansi singkatan administratif & istilah hidrologi sebelum masuk NLLB."""
    if not text:
        return text

    # 1. Ekspansi singkatan administratif (จ., อ., ต.) agar NLLB mengenali entitas wilayah
    #    dan tidak menerjemahkannya sebagai 'G.', 'J.', atau token rusak.
    text = re.sub(r'(?:(?<=[\s\(\[\'\"\u0E00-\u0E7F])|^)จ\.([\u0E00-\u0E7F]+)', r' จังหวัด\1 ', text)
    text = re.sub(r'(?:(?<=[\s\(\[\'\"\u0E00-\u0E7F])|^)อ\.([\u0E00-\u0E7F]+)', r' อำเภอ\1 ', text)
    text = re.sub(r'(?:(?<=[\s\(\[\'\"\u0E00-\u0E7F])|^)ต\.([\u0E00-\u0E7F]+)', r' ตำบล\1 ', text)

    # 2. Ekspansi notasi kilometer stasiun proyek (mis. กม.4+100)
    text = re.sub(r'กม\.(\d+(?:\+\d+)?)', r' กิโลเมตรที่ \1 ', text)

    # 3. Disambiguasi istilah hidrologi majemuk & nama instansi agar tidak di-halusinasi NLLB
    #    (mis. 'น้ำป่าไหลหลาก' kerap dihalusinasi 'wildfires', 'คลองลำเบ็ด' jadi 'Ganges')
    text = text.replace('สทนช.', ' Office of the National Water Resources (ONWR) ')
    text = text.replace('(ชป.)', ' (Royal Irrigation Department - RID) ')
    text = text.replace(' ชป.', ' Royal Irrigation Department (RID) ')
    text = text.replace('(ปภ.)', ' (Department of Disaster Prevention and Mitigation - DDPM) ')
    text = text.replace(' ปภ.', ' Department of Disaster Prevention and Mitigation (DDPM) ')
    text = text.replace('(ยผ.)', ' (Department of Public Works and Town & Country Planning - DPT) ')
    text = text.replace('(ศปช.)', ' (Flood and Disaster Relief Operations Center) ')
    text = text.replace('น้ำป่าไหลหลาก', ' flash flood ')
    text = text.replace('น้ำป่า', ' flash flood ')
    text = text.replace('คลองลำเบ็ด', ' คลองลำเบ็ด (Lam Bet Canal) ')

    return text


def normalize_dense_lists(text: str) -> str:
    """
    Normalisasi daftar nama distrik/tempat padat dalam tanda kurung tanpa tanda baca
    (misal: '(อ.เมืองปาน แจ้ห่ม เมืองลำปาง แม่เมาะ วังเหนือ งาว และสบปราบ)')
    dengan menyisipkan koma di antara tiap nama serta menginjeksi prefix administratif
    lengkap (อำเภอ/ตำบล/เขต) ke setiap elemen agar tokenizer NLLB mengenali entitas
    wilayah dan tidak memecah subword menjadi halusinasi toponim asing.
    """
    if not text or not isinstance(text, str):
        return text

    pattern = re.compile(r'\((?:อ\.|อำเภอ|เขต|ตำบล|ต\.|บ้าน|หมู่บ้าน)\s*([^)]+)\)')

    def _replace_dense_list(m: re.Match) -> str:
        inner = m.group(0)
        prefix_m = re.match(r'^\((อ\.|อำเภอ|เขต|ตำบล|ต\.|บ้าน|หมู่บ้าน)\s*', inner)
        if not prefix_m:
            return inner
        prefix_raw = prefix_m.group(1)
        body = inner[len(prefix_m.group(0)):-1].strip()

        if prefix_raw in ('อ.', 'อำเภอ'):
            admin_word = 'อำเภอ'
        elif prefix_raw in ('ต.', 'ตำบล'):
            admin_word = 'ตำบล'
        elif prefix_raw == 'เขต':
            admin_word = 'เขต'
        elif prefix_raw in ('บ้าน', 'หมู่บ้าน'):
            admin_word = 'บ้าน'
        else:
            admin_word = prefix_raw

        raw_tokens = [t.strip().rstrip(',') for t in re.split(r'[\s,]+', body) if t.strip()]
        if len(raw_tokens) < 1:
            return inner

        tokens = []
        for tok in raw_tokens:
            if tok.startswith('และ') and len(tok) > 3:
                tokens.append('และ')
                tokens.append(tok[3:])
            elif tok.startswith('หรือ') and len(tok) > 4:
                tokens.append('หรือ')
                tokens.append(tok[4:])
            else:
                tokens.append(tok)

        formatted_tokens = []
        for i, tok in enumerate(tokens):
            if tok in ('และ', 'หรือ'):
                formatted_tokens.append(f', {tok} ')
                continue

            elem = tok
            if admin_word == 'อำเภอ':
                if elem.startswith('อ.'):
                    elem = f'อำเภอ{elem[2:]}'
                elif not elem.startswith('อำเภอ'):
                    elem = f'อำเภอ{elem}'
            elif admin_word == 'ตำบล':
                if elem.startswith('ต.'):
                    elem = f'ตำบล{elem[2:]}'
                elif not elem.startswith('ตำบล'):
                    elem = f'ตำบล{elem}'
            elif admin_word == 'เขต':
                if not elem.startswith('เขต'):
                    elem = f'เขต{elem}'
            elif admin_word == 'บ้าน':
                if not elem.startswith(('บ้าน', 'หมู่บ้าน')):
                    elem = f'บ้าน{elem}'

            if not formatted_tokens:
                formatted_tokens.append(elem)
            elif formatted_tokens[-1].endswith(('และ ', 'หรือ ')):
                formatted_tokens.append(elem)
            else:
                formatted_tokens.append(f', {elem}')

        formatted_body = ''.join(formatted_tokens)
        return f'({formatted_body})'

    return pattern.sub(_replace_dense_list, text)



def preprocess_thai(text: str) -> str:
    """Bersihkan teks Thai dari artefak scraper sebelum diterjemahkan."""
    if not text or not isinstance(text, str):
        return text

    # Hapus URL — model translate tidak bisa menerjemahkan URL dgn baik
    text = re.sub(r'https?://\S+', '', text)

    # Hapus artefak ALL-CAPS ASCII (nama brand situs yg kebawa scraping)
    text = re.sub(r'\b[A-Z]{4,}\b', '', text)
    text = re.sub(r'\+[A-Z]{2,}', '', text)

    # Ubah list bernomor Thai "1) item 2) item" -> "1. item\n2. item"
    # supaya model melihatnya sebagai kalimat terpisah, bukan 1 urutan token panjang
    text = re.sub(r'(?<!\d)(\d{1,2})\)\s*(?=[\u0E00-\u0E7F])', r'\n\1. ', text)

    # Normalisasi daftar padat nama tempat dalam tanda kurung (mis. list 30+ distrik)
    text = normalize_dense_lists(text)

    # Pisahkan daftar enumerasi provinsi padat menjadi kalimat terpisah
    # agar model NLLB tidak kewalahan memproses rentetan entitas dalam 1 chunk panjang
    text = re.sub(r'\)\s*(?=จ\.|จังหวัด|ภาค|\()', r').\n', text)

    # Hapus artefak footer berita & 'Read more' dari scraper
    for pat in _NEWS_FOOTER_PATTERNS:
        text = pat.sub('', text.rstrip())

    # Ekspansi singkatan & proteksi istilah hidrologi
    text = expand_thai_abbreviations_for_mt(text)

    text = re.sub(r'\s+', ' ', text)
    return text.strip()



# ---------------------------------------------------------------------------
# Proteksi angka & mata uang Thai — JANGAN percayakan angka/skala/mata uang ke
# NLLB. Model translate itu statistik, bukan kalkulator: dia memprediksi kata
# yang paling mungkin muncul berdasar pola training, bukan "mengerti" nilai
# angkanya. Kata "บาท" (baht) jauh lebih jarang di data training NLLB dibanding
# "rupee" (berita finansial Asia Selatan jauh lebih banyak di internet),
# sehingga kombinasi "angka besar + kata skala (ล้าน/พันล้าน) + บาท" kadang
# ke-hallucinate jadi currency/skala yang salah (mis. "billion rupees").
#
# Solusi: deteksi & konversi pola ini secara DETERMINISTIK (regex + aritmatika)
# SEBELUM teks masuk ke model, ganti dengan placeholder yang tidak akan
# diterjemahkan, lalu kembalikan nilai yang sudah benar setelah translate selesai.
# ---------------------------------------------------------------------------

_THAI_SCALE_MULTIPLIER = {
    None:        1,
    'ล้านล้าน':   1_000_000_000_000,
    'แสนล้าน':    100_000_000_000,
    'หมื่นล้าน':   10_000_000_000,
    'พันล้าน':    1_000_000_000,
    'ล้าน':       1_000_000,
}
# urutan alternasi regex HARUS dari kata skala terpanjang -> terpendek, supaya
# "พันล้าน" tidak ke-match sebagai "ล้าน" duluan (substring)
_SCALE_ALTERNATION = '|'.join(sorted(_THAI_SCALE_MULTIPLIER.keys() - {None}, key=len, reverse=True))

_CURRENCY_PATTERN = re.compile(
    rf'(\d[\d,]*(?:\.\d+)?)\s*({_SCALE_ALTERNATION})?\s*บาท'
)

_ENGLISH_SCALE_THRESHOLDS = [
    (1_000_000_000_000, 'trillion'),
    (1_000_000_000, 'billion'),
    (1_000_000, 'million'),
    (1_000, 'thousand'),
]


def _format_currency_en(number_str: str, scale_word: str | None) -> str:
    """Konversi angka+skala Thai jadi string bahasa Inggris yang BENAR
    (dihitung, bukan diterjemahkan)."""
    raw = float(number_str.replace(',', ''))
    total = raw * _THAI_SCALE_MULTIPLIER.get(scale_word, 1)

    for threshold, label in _ENGLISH_SCALE_THRESHOLDS:
        if total >= threshold:
            value = total / threshold
            value_str = f'{value:.2f}'.rstrip('0').rstrip('.')
            return f'{value_str} {label} baht'

    value_str = f'{total:,.0f}' if total == int(total) else f'{total:,.2f}'
    return f'{value_str} baht'


def protect_thai_currency(text: str) -> tuple[str, dict]:
    """Ganti tiap kemunculan pola <angka>(<skala>)?บาท dengan placeholder unik
    (token tanpa spasi, tidak akan dipecah/diterjemahkan model), simpan nilai
    Inggris yang benar untuk dikembalikan setelah translate."""
    placeholders: dict[str, str] = {}
    counter = [0]

    def _replace(m: re.Match) -> str:
        number_str, scale_word = m.group(1), m.group(2)
        key = f'XCURRENCYX{counter[0]}XENDX'
        counter[0] += 1
        placeholders[key] = _format_currency_en(number_str, scale_word)
        return f' {key} '

    protected_text = _CURRENCY_PATTERN.sub(_replace, text)
    return protected_text, placeholders


def restore_currency_placeholders(text: str, placeholders: dict) -> str:
    """Kembalikan placeholder jadi nilai Inggris yang benar setelah translate.
    Menggunakan regex toleran mutilasi token universal (misal: XCURIERENCy, XCULRENcY, XCURIERCY)."""
    if not text:
        return text

    if not placeholders:
        return re.sub(r'\bX[\s\-_]*(?:CURR|CURI|CULR|CUR)[A-Za-z0-9_\-]*\b', '', text, flags=re.IGNORECASE).strip()

    # 1. Direct string exact replacement
    for key, value in placeholders.items():
        if key in text:
            text = text.replace(key, value)

    # 2. Universal tolerant indexed pattern matching (handles mutilation like XCURIERENCyX1XENDx, XCULRENcYX1xENDX)
    for key, value in placeholders.items():
        m = re.search(r'\d+', key)
        if not m:
            continue
        idx = m.group()
        pat_a = re.compile(
            rf'\bX[\s\-_]*[A-Za-z0-9_\-]*?{idx}[A-Za-z0-9_\-]*?\b',
            re.IGNORECASE
        )
        if pat_a.search(text):
            text = pat_a.sub(value, text, count=1)

    # 3. Positional fallback: sequential matching of any mangled currency token
    for key, value in placeholders.items():
        if value not in text:
            pat_any_curr = re.compile(r'\bX[\s\-_]*(?:CURR|CURI|CULR|CUR)[A-Za-z0-9_\-]*\b', re.IGNORECASE)
            if pat_any_curr.search(text):
                text = pat_any_curr.sub(value, text, count=1)

    # 4. Final safety net: purge any remaining orphan currency tokens
    orphan_pat = re.compile(r'\bX[\s\-_]*(?:CURR|CURI|CULR|CUR)[A-Za-z0-9_\-]*\b', re.IGNORECASE)
    text = orphan_pat.sub('', text)

    return re.sub(r'\s+', ' ', text).strip()


# ---------------------------------------------------------------------------
# Proteksi tanggal Thai — JANGAN percayakan tanggal & tahun Thai ke NLLB.
# Model NLLB kerap salah menerjemahkan singkatan bulan (mis. "ก.ค." / Juli
# diterjemahkan jadi "August") dan tidak otomatis mengonversi tahun Buddhist Era
# (พ.ศ.) ke Common Era (Masehi).
#
# Solusi: deteksi pola tanggal Thai secara DETERMINISTIK, konversi bulan ke Inggris
# via kamus mapping eksplisit, hitung tahun CE (พ.ศ. - 543), ganti dengan
# placeholder XDATEXnXENDX, lalu kembalikan string tanggal Inggris setelah translate.
# ---------------------------------------------------------------------------

_THAI_MONTHS = {
    # Singkatan (12 bulan)
    'ม.ค.': ('January', 1),
    'ก.พ.': ('February', 2),
    'มี.ค.': ('March', 3),
    'เม.ย.': ('April', 4),
    'พ.ค.': ('May', 5),
    'มิ.ย.': ('June', 6),
    'ก.ค.': ('July', 7),
    'ส.ค.': ('August', 8),
    'ก.ย.': ('September', 9),
    'ต.ค.': ('October', 10),
    'พ.ย.': ('November', 11),
    'ธ.ค.': ('December', 12),
    # Nama Lengkap (12 bulan)
    'มกราคม': ('January', 1),
    'กุมภาพันธ์': ('February', 2),
    'มีนาคม': ('March', 3),
    'เมษายน': ('April', 4),
    'พฤษภาคม': ('May', 5),
    'มิถุนายน': ('June', 6),
    'กรกฎาคม': ('July', 7),
    'สิงหาคม': ('August', 8),
    'กันยายน': ('September', 9),
    'ตุลาคม': ('October', 10),
    'พฤศจิกายน': ('November', 11),
    'ธันวาคม': ('December', 12),
}

_MONTH_PATTERNS = sorted(_THAI_MONTHS.keys(), key=len, reverse=True)
_MONTH_REGEX_STR = '|'.join(re.escape(m) for m in _MONTH_PATTERNS)

def convert_be_to_ce(year_val: int | str) -> int:
    """Konversi tahun Buddhist Era (พ.ศ.) ke Common Era (Masehi)."""
    y = int(year_val)
    if y < 100:  # 2 digit year misal 67 -> 2567 BE -> 2024 CE; 69 -> 2569 BE -> 2026 CE
        y += 2500
    if 2400 <= y <= 2600:
        return y - 543
    return y


# Regex patterns untuk variasi format tanggal Thai
_MONTH_RANGE_WITH_YEAR = re.compile(
    rf'(?:ใน)?เดือน({_MONTH_REGEX_STR})\s*(?:[-–—]|ถึง)\s*เดือน({_MONTH_REGEX_STR})\s*(\d{{2,4}})'
)
_RANGE_FULL = re.compile(
    rf'(?:ช่วงวันที่|วันที่)?\s*(\d{{1,2}})?\s*({_MONTH_REGEX_STR})\s*(\d{{2,4}})?\s*(?:[-–—]|ถึง|ไปจนถึง)\s*(?:ช่วงวันที่|วันที่)?\s*(\d{{1,2}})\s*({_MONTH_REGEX_STR})\s*(\d{{2,4}})?'
)
_RANGE_SAME_MONTH = re.compile(
    rf'(?:ช่วงวันที่|วันที่)?\s*(\d{{1,2}})\s*[-–—]\s*(\d{{1,2}})\s*({_MONTH_REGEX_STR})\s*(\d{{2,4}})?'
)
_SINGLE_DATE_WITH_YEAR = re.compile(
    rf'(?:เมื่อวันที่|ช่วงวันที่|วันที่)?\s*\(?\s*(\d{{1,2}})\s*({_MONTH_REGEX_STR})\s*(\d{{2,4}})\s*\)?'
)
_SINGLE_DATE_NO_YEAR = re.compile(
    rf'(?:เมื่อวันที่|ช่วงวันที่|วันที่)\s*(\d{{1,2}})\s*({_MONTH_REGEX_STR})(?!\s*\d)'
    rf'|'
    rf'\((\d{{1,2}})\s*({_MONTH_REGEX_STR})\)'
    rf'|'
    rf'(?<!\d)(\d{{1,2}})\s*({_MONTH_REGEX_STR})(?!\s*\d)'
)
_YEAR_RANGE = re.compile(rf'(?:ปี|พ\.ศ\.)\s*(25\d{{2}})\s*[-–—]\s*(25\d{{2}})')
_STANDALONE_YEAR = re.compile(rf'(?:ปี|พ\.ศ\.)\s*(25\d{{2}})')


def protect_thai_dates(text: str) -> tuple[str, dict]:
    """Ganti pola tanggal Thai dengan placeholder unik XDATEXnXENDX dan simpan nilai Inggris yang benar."""
    placeholders: dict[str, str] = {}
    counter = [0]

    def _add_placeholder(formatted_en: str) -> str:
        key = f'XDATEX{counter[0]}XENDX'
        counter[0] += 1
        placeholders[key] = formatted_en
        return f' {key} '

    # 1. Rentang bulan dengan tahun (misal: 'ในเดือนกันยายน ถึง เดือนตุลาคม 2567')
    def _rep_month_range(m):
        m1, m2, yr = m.group(1), m.group(2), m.group(3)
        en_m1 = _THAI_MONTHS[m1][0]
        en_m2 = _THAI_MONTHS[m2][0]
        ce_yr = convert_be_to_ce(yr)
        return _add_placeholder(f'{en_m1} to {en_m2} {ce_yr}')
    text = _MONTH_RANGE_WITH_YEAR.sub(_rep_month_range, text)

    # 2. Rentang tanggal lengkap lintas bulan / tahun (misal: '24 ก.ย. – 3 ต.ค.2567', 'ตุลาคม 2567 ถึง 30 กันยายน 2568')
    def _rep_range_full(m):
        d1, m1, y1, d2, m2, y2 = m.group(1), m.group(2), m.group(3), m.group(4), m.group(5), m.group(6)
        en_m1 = _THAI_MONTHS[m1][0]
        en_m2 = _THAI_MONTHS[m2][0]
        res = f'{d1} {en_m1}' if d1 else en_m1
        if y1:
            res += f' {convert_be_to_ce(y1)}'
        res += f' to {d2} {en_m2}'
        if y2:
            res += f' {convert_be_to_ce(y2)}'
        return _add_placeholder(res)
    text = _RANGE_FULL.sub(_rep_range_full, text)

    # 3. Rentang tanggal dalam bulan sama (misal: '25–29 ก.ย. 67')
    def _rep_range_same(m):
        d1, d2, mo, yr = m.group(1), m.group(2), m.group(3), m.group(4)
        en_mo = _THAI_MONTHS[mo][0]
        if yr:
            ce_yr = convert_be_to_ce(yr)
            return _add_placeholder(f'{d1}-{d2} {en_mo} {ce_yr}')
        return _add_placeholder(f'{d1}-{d2} {en_mo}')
    text = _RANGE_SAME_MONTH.sub(_rep_range_same, text)

    # 4. Tanggal tunggal dengan tahun (misal: '4 ก.ค.69', '13 ธันวาคม 2567', '(23 ก.ย. 67)')
    def _rep_single_with_yr(m):
        d, mo, yr = m.group(1), m.group(2), m.group(3)
        en_mo = _THAI_MONTHS[mo][0]
        ce_yr = convert_be_to_ce(yr)
        return _add_placeholder(f'{d} {en_mo} {ce_yr}')
    text = _SINGLE_DATE_WITH_YEAR.sub(_rep_single_with_yr, text)

    # 5. Rentang tahun พ.ศ. (misal: 'ปี 2561-2570')
    def _rep_year_range(m):
        y1, y2 = m.group(1), m.group(2)
        return _add_placeholder(f'{convert_be_to_ce(y1)}-{convert_be_to_ce(y2)}')
    text = _YEAR_RANGE.sub(_rep_year_range, text)

    # 6. Tahun พ.ศ. berdiri sendiri (misal: 'ปี 2568')
    def _rep_standalone_yr(m):
        y = m.group(1)
        return _add_placeholder(f'{convert_be_to_ce(y)}')
    text = _STANDALONE_YEAR.sub(_rep_standalone_yr, text)

    # 7. Tanggal tunggal tanpa tahun (misal: 'เมื่อวันที่ 13 ธันวาคม', '7 ก.ค.')
    def _rep_single_no_yr(m):
        d = m.group(1) or m.group(3) or m.group(5)
        mo = m.group(2) or m.group(4) or m.group(6)
        en_mo = _THAI_MONTHS[mo][0]
        return _add_placeholder(f'{d} {en_mo}')
    text = _SINGLE_DATE_NO_YEAR.sub(_rep_single_no_yr, text)

    return text, placeholders


def restore_date_placeholders(text: str, placeholders: dict) -> str:
    """Kembalikan placeholder tanggal jadi nilai Inggris yang benar setelah translate.
    Menggunakan regex toleran mutilasi token universal (misal: XATEX0XENDX, XDATX, XDATEX)."""
    if not text:
        return text

    if not placeholders:
        return re.sub(r'\bX[\s\-_]*(?:DATE|DAT|ATE)[A-Za-z0-9_\-]*\b', '', text, flags=re.IGNORECASE).strip()

    # 1. Direct string exact replacement
    for key, value in placeholders.items():
        if key in text:
            text = text.replace(key, value)

    # 2. Universal tolerant indexed pattern matching (handles mutilation like XATEX0XENDX)
    for key, value in placeholders.items():
        m = re.search(r'\d+', key)
        if not m:
            continue
        idx = m.group()
        pat_a = re.compile(
            rf'\bX[\s\-_]*[A-Za-z0-9_\-]*?{idx}[A-Za-z0-9_\-]*?\b',
            re.IGNORECASE
        )
        if pat_a.search(text):
            text = pat_a.sub(value, text, count=1)

    # 3. Positional fallback: sequential matching of any mangled date token
    for key, value in placeholders.items():
        if value not in text:
            pat_any_date = re.compile(r'\bX[\s\-_]*(?:DATE|DAT|ATE)[A-Za-z0-9_\-]*\b', re.IGNORECASE)
            if pat_any_date.search(text):
                text = pat_any_date.sub(value, text, count=1)

    # 4. Final safety net: purge any remaining orphan date tokens
    orphan_pat = re.compile(r'\bX[\s\-_]*(?:DATE|DAT|ATE)[A-Za-z0-9_\-]*\b', re.IGNORECASE)
    text = orphan_pat.sub('', text)

    return re.sub(r'\s+', ' ', text).strip()


# ---------------------------------------------------------------------------
# Proteksi toponim mayor Thailand (Ibukota, 77 Provinsi, Sungai Utama, dll.)
# JANGAN serahkan nama entitas geografis mayor ke model NLLB tanpa proteksi,
# untuk mencegah halusinasi toponim asing (mis. Bangkok -> Guangzhou, Chao Phraya -> Yangtze).
# ---------------------------------------------------------------------------

def _build_major_toponyms_map() -> dict[str, str]:
    toponyms = {
        # 1. Bangkok & Capital region aliases
        'กรุงเทพมหานคร': 'Bangkok',
        'กรุงเทพฯ': 'Bangkok',
        'กรุงเทพ': 'Bangkok',
        'กทม.': 'Bangkok',
        'กทม': 'Bangkok',
        'ตลาดน้อย': 'Talat Noi',

        # 2. Major Thai Rivers & Hydrological Features
        'แม่น้ำเจ้าพระยา': 'Chao Phraya River',
        'เจ้าพระยา': 'Chao Phraya',
        'แม่น้ำปิง': 'Ping River',
        'แม่น้ำวัง': 'Wang River',
        'แม่น้ำยม': 'Yom River',
        'แม่น้ำน่าน': 'Nan River',
        'แม่น้ำมูล': 'Mun River',
        'แม่น้ำชี': 'Chi River',
        'แม่น้ำแม่กลอง': 'Mae Klong River',
        'แม่น้ำท่าจีน': 'Tha Chin River',
        'แม่น้ำป่าสัก': 'Pasak River',
        'แม่น้ำสะแกกรัง': 'Sakae Krang River',
        'แม่น้ำปัตตานี': 'Pattani River',
        'แม่น้ำตรัง': 'Trang River',
        'แม่น้ำสายบุรี': 'Sai Buri River',
        'แม่น้ำบางนรา': 'Bang Nara River',
        'แม่น้ำสุไหงโก-ลก': 'Su-ngai Kolok River',
        'แม่น้ำโขง': 'Mekong River',
        'น้ำโขง': 'Mekong River',
        'แม่น้ำสาละวิน': 'Salween River',
        'แม่น้ำเมย': 'Moei River',
        'แม่น้ำกก': 'Kok River',
        'แม่น้ำสาย': 'Sai River',
        'คลองแสนแสบ': 'Saen Saep Canal',
        'คลองเปรมประชากร': 'Prem Prachakon Canal',
        'คลองลาดพร้าว': 'Lat Phrao Canal',
        'คลองบางกอกใหญ่': 'Bangkok Yai Canal',
        'คลองบางกอกน้อย': 'Bangkok Noi Canal',
        'คลองบางกอก': 'Bangkok Canal',
        'คลองมหาสวัสดิ์': 'Maha Sawat Canal',
        'มหาสวัสดิ์': 'Maha Sawat Canal',
        'คลองหัววัง-พนังตัก': 'Hua Wang-Phanang Tak Canal',
        'คลองระบายน้ำลำเบ็ด': 'Lam Bet Drainage Canal',
        'คลองลำเบ็ด': 'Lam Bet Canal',
        'คลองระบายน้ำ ร.1': 'R1 Drainage Canal',
        'คลองสะตอ': 'Sato Canal',
        'คลองชุมพร': 'Khlong Chumphon Canal',
        'กว๊านพะเยา': 'Kwan Phayao',
        'บึงบอระเพ็ด': 'Bueng Boraphet',
        'เขื่อนภูมิพล': 'Bhumibol Dam',
        'เขื่อนสิริกิติ์': 'Sirikit Dam',
        'เขื่อนป่าสักชลสิทธิ์': 'Pasak Jolasid Dam',
        'เขื่อนเจ้าพระยา': 'Chao Phraya Dam',
        'เขื่อนอุบลรัตน์': 'Ubol Ratana Dam',
        'เขื่อนสิรินธร': 'Sirindhorn Dam',
        'เขื่อนจุฬาภรณ์': 'Chulabhorn Dam',
        'เขื่อนกิ่วลม': 'Kiew Lom Dam',
        'เขื่อนกิ่วคอหมา': 'Kiew Koh Ma Dam',
        'เขื่อนแม่งัดสมบูรณ์ชล': 'Mae Ngat Somboon Chon Dam',
        'เขื่อนแม่กวงอุดมธารา': 'Mae Kuang Udom Thara Dam',

        # 3. Mekong border & neighboring international regions
        'หลวงพระบาง': 'Luang Prabang',
        'เชียงคาน': 'Chiang Khan',
        'เวียงจันทน์': 'Vientiane',
        'จำปาสัก': 'Champasak',
        'สะหวันนะเขต': 'Savannakhet',
        'คำม่วน': 'Khammouane',
        'บอลิคำไซ': 'Bolikhamsai',
        'เชียงขวาง': 'Xieng Khouang',
        'อัตตะปือ': 'Attapeu',
        'ไชยสมบูรณ์': 'Xaisomboun',
        'พนมเปญ': 'Phnom Penh',
        'เสียมราฐ': 'Siem Reap',
        'กำปงชนัง': 'Kampong Chhnang',
        'กำปงสปือ': 'Kampong Speu',
        'มณฑลคีรี': 'Mondulkiri',
        'สตึงเตรง': 'Stung Treng',
        'รัตนคีรี': 'Ratanakiri',
        'ย่างกุ้ง': 'Yangon',
        'เนปิดอว์': 'Naypyidaw',
        'มัณฑะเลย์': 'Mandalay',
        'ท่าขี้เหล็ก': 'Tachileik',
        'เมียวดี': 'Myawaddy',

        # 4. Major High-frequency Thai Amphoe/Districts
        'หาดใหญ่': 'Hat Yai',
        'หัวไทร': 'Hua Sai',
        'บ่อไร่': 'Bo Rai',
        'เขาสมิง': 'Khao Saming',
        'เวียงป่าเป้า': 'Wiang Pa Pao',
        'เสนา': 'Sena',
        'ผักไห่': 'Phak Hai',
        'บางบาล': 'Bang Ban',
        'บางปะอิน': 'Bang Pa-in',
        'บางไทร': 'Bang Sai',
        'บางระกำ': 'Bang Rakam',
        'พรหมพิราม': 'Phrom Phiram',
        'สรรพยา': 'Saphyaya',
        'ศรีสำโรง': 'Si Samrong',
        'สวรรคโลก': 'Sawankhalok',
        'สุไหงโก-ลก': 'Su-ngai Kolok',
        'ปากพนัง': 'Pak Phanang',
        'แม่สาย': 'Mae Sai',
        'แม่อาย': 'Mae Ai',
        'ฝาง': 'Fang',
        'เชียงดาว': 'Chiang Dao',
        'ฮอด': 'Hot',
        'จอมทอง': 'Chom Thong',
        'สารภี': 'Saraphi',
        'หางดง': 'Hang Dong',
        'สันป่าตอง': 'San Pa Tong',
        'สันทราย': 'San Sai',
        'ดอยสะเก็ด': 'Doi Saket',
        'เทิง': 'Thoeng',
        'ขุนตาล': 'Khun Tan',
        'พญาเม็งราย': 'Phaya Mengrai',
        'เวียงแก่น': 'Wiang Kaen',
        'เชียงของ': 'Chiang Khong',
        'เชียงแสน': 'Chiang Saen',
        'แม่จัน': 'Mae Chan',
        'แม่ฟ้าหลวง': 'Mae Fa Luang',
    }

    # Add 77 Thai provinces
    thai_provinces = {
        'กรุงเทพมหานคร': 'Bangkok', 'สมุทรปราการ': 'Samut Prakan', 'นนทบุรี': 'Nonthaburi',
        'ปทุมธานี': 'Pathum Thani', 'พระนครศรีอยุธยา': 'Phra Nakhon Si Ayutthaya', 'อ่างทอง': 'Ang Thong',
        'ลพบุรี': 'Lopburi', 'สิงห์บุรี': 'Sing Buri', 'ชัยนาท': 'Chai Nat', 'สระบุรี': 'Saraburi',
        'ชลบุรี': 'Chonburi', 'ระยอง': 'Rayong', 'จันทบุรี': 'Chanthaburi', 'ตราด': 'Trat',
        'ฉะเชิงเทรา': 'Chachoengsao', 'ปราจีนบุรี': 'Prachinburi', 'นครนายก': 'Nakhon Nayok',
        'สระแก้ว': 'Sa Kaeo', 'นครราชสีมา': 'Nakhon Ratchasima', 'บุรีรัมย์': 'Buriram',
        'สุรินทร์': 'Surin', 'ศรีสะเกษ': 'Sisaket', 'อุบลราชธานี': 'Ubon Ratchathani',
        'ยโสธร': 'Yasothon', 'ชัยภูมิ': 'Chaiyaphum', 'อำนาจเจริญ': 'Amnat Charoen',
        'บึงกาฬ': 'Bueng Kan', 'หนองบัวลำภู': 'Nong Bua Lamphu', 'ขอนแก่น': 'Khon Kaen',
        'อุดรธานี': 'Udon Thani', 'เลย': 'Loei', 'หนองคาย': 'Nong Khai',
        'มหาสารคาม': 'Maha Sarakham', 'ร้อยเอ็ด': 'Roi Et', 'กาฬสินธุ์': 'Kalasin',
        'สกลนคร': 'Sakon Nakhon', 'นครพนม': 'Nakhon Phanom', 'มุกดาหาร': 'Mukdahan',
        'เชียงใหม่': 'Chiang Mai', 'ลำพูน': 'Lamphun', 'ลำปาง': 'Lampang',
        'อุตรดิตถ์': 'Uttaradit', 'แพร่': 'Phrae', 'น่าน': 'Nan',
        'พะเยา': 'Phayao', 'เชียงราย': 'Chiang Rai', 'แม่ฮ่องสอน': 'Mae Hong Son',
        'นครสวรรค์': 'Nakhon Sawan', 'อุทัยธานี': 'Uthai Thani', 'กำแพงเพชร': 'Kamphaeng Phet',
        'ตาก': 'Tak', 'สุโขทัย': 'Sukhothai', 'พิษณุโลก': 'Phitsanulok',
        'พิจิตร': 'Phichit', 'เพชรบูรณ์': 'Phetchabun', 'ราชบุรี': 'Ratchaburi',
        'กาญจนบุรี': 'Kanchanaburi', 'สุพรรณบุรี': 'Suphan Buri', 'นครปฐม': 'Nakhon Pathom',
        'สมุทรสาคร': 'Samut Sakhon', 'สมุทรสงคราม': 'Samut Songkhram', 'เพชรบุรี': 'Phetchaburi',
        'ประจวบคีรีขันธ์': 'Prachuap Khiri Khan', 'นครศรีธรรมราช': 'Nakhon Si Thammarat',
        'กระบี่': 'Krabi', 'พังงา': 'Phang Nga', 'ภูเก็ต': 'Phuket',
        'สุราษฎร์ธานี': 'Surat Thani', 'ระนอง': 'Ranong', 'ชุมพร': 'Chumphon',
        'สงขลา': 'Songkhla', 'สตูล': 'Satun', 'ตรัง': 'Trang',
        'พัทลุง': 'Phatthalung', 'ปัตตานี': 'Pattani', 'ยะลา': 'Yala',
        'นราธิวาส': 'Narathiwat'
    }

    for p_th, p_en in thai_provinces.items():
        toponyms[f'จังหวัด{p_th}'] = f'{p_en} Province'
        toponyms[f'จ.{p_th}'] = f'{p_en} Province'
        if p_th not in toponyms:
            toponyms[p_th] = p_en

    # Dynamically merge all entries from KNOWN_ADMIN_GAZETTEER (77 entities)
    try:
        from src.nlp.ner.thai_gazetteer import KNOWN_ADMIN_GAZETTEER
        for k, v in KNOWN_ADMIN_GAZETTEER.items():
            if k not in toponyms:
                toponyms[k] = v['en']
    except Exception:
        try:
            from thai_gazetteer import KNOWN_ADMIN_GAZETTEER
            for k, v in KNOWN_ADMIN_GAZETTEER.items():
                if k not in toponyms:
                    toponyms[k] = v['en']
        except Exception:
            pass

    return toponyms

_MAJOR_TOPONYMS_MAP = _build_major_toponyms_map()
_SORTED_TOPONYM_KEYS = sorted(_MAJOR_TOPONYMS_MAP.keys(), key=len, reverse=True)
_TOPONYM_REGEX = re.compile('|'.join(re.escape(k) for k in _SORTED_TOPONYM_KEYS))


def protect_major_toponyms(text: str) -> tuple[str, dict]:
    """Ganti toponim mayor Thailand dengan placeholder XPLACEXnXENDX."""
    if not text:
        return text, {}

    placeholders: dict[str, str] = {}
    counter = [0]

    def _replace(m: re.Match) -> str:
        key = f'XPLACEX{counter[0]}XENDX'
        counter[0] += 1
        placeholders[key] = _MAJOR_TOPONYMS_MAP[m.group(0)]
        return f' {key} '

    protected_text = _TOPONYM_REGEX.sub(_replace, text)
    return protected_text, placeholders


def restore_toponym_placeholders(text: str, placeholders: dict) -> str:
    """Kembalikan placeholder toponim jadi nilai Inggris yang benar setelah translate.
    Menggunakan regex hyper-tolerant terhadap mutilasi token NLLB (misal: EXPLACEx4XENDx, XPLACAX4XendX, XPRACX1xENDX, XPERCEX15, XPRACK)."""
    if not text:
        return text

    if not placeholders:
        return _ORPHAN_PLACEHOLDER_PATTERN.sub('', text).strip()

    # 1. Direct string exact replacement
    for key, value in placeholders.items():
        if key in text:
            text = text.replace(key, value)

    # 2. Tolerant indexed pattern matching (handles mutilation like EXPLACEx4XENDx, XPLACAX4XendX, XPLACOX9XENDX, XPRACX1xENDX, XPRACX3xENDX, XPERCEX15)
    for key, value in placeholders.items():
        m = re.search(r'\d+', key)
        if not m:
            continue
        idx = m.group()
        pat_a = re.compile(
            rf'\b(?:E?X|X)[\s\-_]*[A-Za-z0-9_\-]*?{idx}[A-Za-z0-9_\-]*?\b',
            re.IGNORECASE
        )
        if pat_a.search(text):
            text = pat_a.sub(value, text, count=1)

    # 3. Positional fallback: sequential matching of any remaining mangled XPLAC/XPLACE/XPRAC token
    for key, value in placeholders.items():
        if value not in text:
            pat_any_place = re.compile(
                r'\b(?:E?X|X)[\s\-_]*(?:PLACE|PLAC|PRAC|PRC|PERC|PLA|PL|PRACK)[A-Za-z0-9_\-]*\b',
                re.IGNORECASE
            )
            if pat_any_place.search(text):
                text = pat_any_place.sub(value, text, count=1)

    # 4. Final safety net: purge any remaining orphan XPLACE tokens
    text = _ORPHAN_PLACEHOLDER_PATTERN.sub('', text)

    return re.sub(r'\s+', ' ', text).strip()



# ---------------------------------------------------------------------------
# Post-processing untuk output terjemahan Inggris
#
# CATATAN: threshold ini awalnya di-tuning dari pola halusinasi Helsinki
# (mis. "U.S." untuk nama media, spam "11th, 11th, 11th"). NLLB punya
# karakteristik model berbeda (biasanya lebih tahan terhadap noise berkat
# training multilingual besar-besaran) jadi pola halusinasinya bisa beda.
# Setelah dapat hasil translate NLLB, cek ulang & sesuaikan regex di bawah
# kalau ternyata pola gagalnya berbeda dari Helsinki.
# ---------------------------------------------------------------------------

_REPEAT_TOKEN   = re.compile(r'(\b\w+\b)(,?\s+\1){4,}')          # kata terulang 5x+
_NUMBER_SPAM    = re.compile(r'(?:\d+,?\s+){6,}')                 # 6+ angka berurutan
_GARBAGE_CAPS   = re.compile(r'\b[A-Z]{15,}\b')                  # 15+ huruf kapital berturut-turut tanpa spasi
# ---------------------------------------------------------------------------
# Safety-net dictionary untuk mengatasi sisa halusinasi entitas asing atau token toponim rusak.
#
# KNOWN LIMITATION & FUTURE ROADMAP:
# Aturan regex di bawah ini bertindak sebagai safety-net cepat (interim post-editing)
# untuk kasus-kasus spesifik yang teridentifikasi pada sampel artikel.
# Pendekatan literal/rule-based ini tidak sepenuhnya menggeneralisasi ke skala penuh
# (1.604 artikel). Solusi jangka panjang yang komprehensif untuk mengeliminasi
# halusinasi entitas langka dan mistranslasi toponim adalah domain adaptation
# melalui parameter-efficient fine-tuning (LoRA) pada korpus paralel hidrologi
# Thailand di Fase 4.
# ---------------------------------------------------------------------------
_DOMAIN_POST_EDITING_RULES = [
    # A1: Halusinasi Ganges / Sungai India pada proyek pintu air Lam Bet
    (re.compile(r'\b(?:the\s+)?Ganges\s+(?:Water\s+)?Drainage\s+Gate(?:\s+Project)?\b', re.IGNORECASE), 'the Lam Bet Canal Drainage Gate Project'),
    (re.compile(r'\bGangbed\s+Water\s+Drainage\s+Gate\s+Project\b', re.IGNORECASE), 'the Lam Bet Canal Drainage Gate Project'),
    (re.compile(r'\bthe\s+Ganges\b', re.IGNORECASE), 'the Lam Bet Canal'),

    # A1: Halusinasi Wildfires pada teks banjir
    (re.compile(r'\bresulting\s+in\s+wildfires\b', re.IGNORECASE), 'resulting in flash floods'),
    (re.compile(r'\bcausing\s+wildfires\b', re.IGNORECASE), 'causing flash floods'),
    (re.compile(r'\bwildfires\b', re.IGNORECASE), 'flash floods'),

    # Mistranslasi Toponim Selatan Utama
    (re.compile(r'\bSinhala\s+Province\b', re.IGNORECASE), 'Songkhla Province'),
    (re.compile(r'\bSinhala\b', re.IGNORECASE), 'Songkhla'),
    (re.compile(r'\bSangla\s+Province\b', re.IGNORECASE), 'Songkhla Province'),
    (re.compile(r'\bSangla\b', re.IGNORECASE), 'Songkhla'),
    (re.compile(r'\bStul\s+Province\b', re.IGNORECASE), 'Satun Province'),
    (re.compile(r'\bStul\b', re.IGNORECASE), 'Satun'),
    (re.compile(r'\bPatlung\s+Province\b', re.IGNORECASE), 'Phatthalung Province'),
    (re.compile(r'\bPatlung\b', re.IGNORECASE), 'Phatthalung'),
    (re.compile(r'\bKlungkung\s+District\b', re.IGNORECASE), 'Khlong Hoi Khong District'),
    (re.compile(r'\bKlungkung\b', re.IGNORECASE), 'Khlong Hoi Khong'),
    (re.compile(r'\bthe\s+municipality\s+of\s+Nagorno\s*-\s*Karabakh\b', re.IGNORECASE), 'Hat Yai City Municipality'),
    (re.compile(r'\bNagorno\s*-\s*Karabakh\b', re.IGNORECASE), 'Hat Yai'),

    # A2: Token toponim rusak akibat singkatan จ. / อ.
    (re.compile(r'\bG\.?\s*Nrathivas\b', re.IGNORECASE), 'Narathiwat Province'),
    (re.compile(r'\bG\.?\s*Narathivas\b', re.IGNORECASE), 'Narathiwat Province'),
    (re.compile(r'\bG\.?\s*Putlung\b', re.IGNORECASE), 'Phatthalung Province'),
    (re.compile(r'\bG\.?\s*Patlung\b', re.IGNORECASE), 'Phatthalung Province'),
    (re.compile(r'\bJ\.?\s*Jhunjhunu\b', re.IGNORECASE), 'Chumphon Province'),
    (re.compile(r'\bJ\.?\s*Sanjala\b', re.IGNORECASE), 'Songkhla Province'),
    (re.compile(r'\bPatlung\s+Province\s*\(Spanish:\s*Provincia\s+de\s+Patlung\)', re.IGNORECASE), 'Phatthalung Province'),
    (re.compile(r'\bProvince\s+of\s+Tarad\b', re.IGNORECASE), 'Trat Province'),
    (re.compile(r'\bTarad\s+Province\b', re.IGNORECASE), 'Trat Province'),
    (re.compile(r'\bthe\s+municipality\s+of\s+Farina\b', re.IGNORECASE), 'Bo Rai District'),
    (re.compile(r'\bthe\s+municipality\s+of\s+Fares\b', re.IGNORECASE), 'Bo Rai District'),
    (re.compile(r'\bthe\s+municipality\s+of\s+Siming\s+Province\b', re.IGNORECASE), 'Khao Saming District, Trat Province'),
    (re.compile(r'\bSamming\s+Mountain\s+Municipality\b', re.IGNORECASE), 'Khao Saming District'),
    (re.compile(r'\bKhufu-Puncak\s+Palace\s+Complex\b', re.IGNORECASE), 'Hua Wang-Phanang Tak Canal'),
    (re.compile(r'\bJiangsu\s+City,\s+Guangzhou\s+Autonomous\s+Region\b', re.IGNORECASE), 'Guangxi Zhuang Autonomous Region'),
    (re.compile(r'\bDeputy\s+Secretary\s+Stanch\b', re.IGNORECASE), 'Deputy Secretary of the Office of the National Water Resources (ONWR)'),
    (re.compile(r'\bSt\.?\s*Chang\b', re.IGNORECASE), 'Office of the National Water Resources (ONWR)'),
    (re.compile(r'\bStansh\b', re.IGNORECASE), 'Office of the National Water Resources (ONWR)'),
]


_ORPHAN_PLACEHOLDER_PATTERN = re.compile(
    r'\b(?:E?X|X)[\s\-_]*(?:CURR|CURI|CULR|CUR|DATE|DAT|ATE|PLACE|PLAC|PRAC|PRC|PERC|PLA|PL|PRACK)[A-Za-z0-9_\-]*\b'
    r'|'
    r'\b(?:E?X)?[A-Z0-9_\-]{0,20}(?:ENDX|ENDAX|ENX|EXEND|ACK)\b'
    r'|'
    r'\bX[A-Z0-9_\-]*X\b',
    re.IGNORECASE
)



def postprocess_english(text: str) -> str:
    """Bersihkan output translate: hapus artefak yang dikenal, domain post-editing,
    bersihkan sisa orphan placeholder, atau kosongkan kalau outputnya terdeteksi sampah."""
    if not text or not text.strip():
        return ""

    text = _REPEAT_TOKEN.sub(lambda m: m.group(1), text)
    text = _NUMBER_SPAM.sub('', text)
    text = _GARBAGE_CAPS.sub('', text)

    # Terapkan aturan domain post-editing safety-net
    for pattern, repl in _DOMAIN_POST_EDITING_RULES:
        text = pattern.sub(repl, text)

    # Bersihkan sisa token placeholder yang mungkin tertinggal (Kriteria C safety net)
    text = _ORPHAN_PLACEHOLDER_PATTERN.sub('', text)

    text = re.sub(r'\s+', ' ', text).strip()

    if len(text) > 0:
        digit_ratio = len(re.findall(r'[\d,]', text)) / len(text)
        if digit_ratio > 0.30:
            return ""

    return text


# ---------------------------------------------------------------------------
# Model
# ---------------------------------------------------------------------------

def load_model(model_name: str):
    """Load tokenizer & model NLLB. Set seed eksplisit untuk memastikan determinisme & reproduktibilitas."""
    print(f"Loading model: {model_name}")

    # Set explicit random seeds untuk memastikan stabilitas run-to-run (A3)
    torch.manual_seed(42)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(42)

    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"Device: {device.upper()}")

    dtype = torch.float16 if device == "cuda" else torch.float32

    tokenizer = AutoTokenizer.from_pretrained(model_name)
    model     = AutoModelForSeq2SeqLM.from_pretrained(model_name, torch_dtype=dtype).to(device)
    model.eval()

    print("Model loaded.\n")
    return tokenizer, model, device


# ---------------------------------------------------------------------------
# Chunking & translation
# ---------------------------------------------------------------------------

def split_into_chunks(text: str, tokenizer, max_tokens: int = MAX_LENGTH) -> list[str]:
    """Pecah teks jadi chunk yang muat dalam limit token model, dipecah di
    batas kalimat supaya tidak kehilangan konteks di tengah chunk.
    (Dipakai untuk translate_text/title — teks bebas yang belum di-chunk.)"""
    tokens = tokenizer.encode(text, add_special_tokens=False)
    if len(tokens) <= max_tokens:
        return [text]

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


def _ensure_chunk_within_token_limit(chunk: str, tokenizer, max_tokens: int = MAX_LENGTH) -> list[str]:
    """Safety-net: `chunks` dari preprocessing dibatasi ~800 KARAKTER, mendekati
    batas token model. Untuk teks Thai, rasio token/karakter subword tokenizer
    bisa lebih boros dari perkiraan, jadi di sini di-cek ulang pakai tokenizer
    NLLB yang sebenarnya. Kalau ternyata masih kelebihan token, dipecah lagi di
    SPASI terdekat (bukan sentence-regex seperti split_into_chunks di atas,
    karena teks Thai umumnya tidak mengandung tanda baca akhir kalimat yang
    reliable — regex sentence-split tidak akan menemukan titik potong yang berguna)."""
    tokens = tokenizer.encode(chunk, add_special_tokens=False)
    if len(tokens) <= max_tokens:
        return [chunk]

    mid = len(chunk) // 2
    cut = chunk.rfind(' ', 0, mid)
    if cut <= 0:
        cut = mid  # tidak ada spasi di tengah -> terpaksa potong (jarang terjadi)

    left, right = chunk[:cut].strip(), chunk[cut:].strip()
    result = []
    for piece in (left, right):
        if piece:
            result.extend(_ensure_chunk_within_token_limit(piece, tokenizer, max_tokens))
    return result


def translate_batch(texts: list[str], tokenizer, model, device: str) -> list[str]:
    """Translate 1 batch string Thai -> English pakai NLLB."""
    tokenizer.src_lang = SRC_LANG
    inputs = tokenizer(
        texts,
        return_tensors="pt",
        padding=True,
        truncation=True,
        max_length=MAX_LENGTH,
    ).to(device)

    # NLLB butuh forced_bos_token_id supaya output diarahkan ke bahasa target (Inggris)
    forced_bos_token_id = tokenizer.convert_tokens_to_ids(TGT_LANG)

    with torch.no_grad():
        outputs = model.generate(
            **inputs,
            forced_bos_token_id=forced_bos_token_id,
            max_length=MAX_LENGTH,
            num_beams=5,
            length_penalty=1.1,
            no_repeat_ngram_size=3,
            repetition_penalty=1.15,
            early_stopping=True,
        )

    return tokenizer.batch_decode(outputs, skip_special_tokens=True)


def translate_text(text: str, tokenizer, model, device: str) -> str:
    """Preprocess -> lindungi angka mata uang, tanggal, & toponim mayor -> split jadi chunk -> translate
    -> kembalikan mata uang, tanggal, & toponim -> postprocess."""
    clean_text = preprocess_thai(text)
    if not clean_text:
        return ""

    protected_text, curr_placeholders = protect_thai_currency(clean_text)
    protected_text, date_placeholders = protect_thai_dates(protected_text)
    protected_text, topo_placeholders = protect_major_toponyms(protected_text)

    chunks     = split_into_chunks(protected_text, tokenizer)
    translated = []

    for i in range(0, len(chunks), BATCH_SIZE):
        batch   = chunks[i : i + BATCH_SIZE]
        results = translate_batch(batch, tokenizer, model, device)
        translated.extend(results)

    joined = " ".join(translated)
    joined = restore_currency_placeholders(joined, curr_placeholders)
    joined = restore_date_placeholders(joined, date_placeholders)
    joined = restore_toponym_placeholders(joined, topo_placeholders)
    return postprocess_english(joined)


def translate_chunks(chunks: list[str], tokenizer, model, device: str) -> list[str]:
    """Translate list `chunks` (hasil preprocessing, sudah dikelompokkan per
    ~800 karakter tanpa motong kalimat) Thai -> Inggris. Angka mata uang, tanggal,
    dan toponim mayor dilindungi (deterministic placeholder) sebelum translate, tiap chunk
    dicek ulang token-nya (safety-net), lalu placeholder dikembalikan setelah translate."""
    if not chunks:
        return []

    cleaned_chunks = [preprocess_thai(c) for c in chunks]
    cleaned_chunks = [c for c in cleaned_chunks if c]
    if not cleaned_chunks:
        return []

    # Lindungi angka mata uang, tanggal, dan toponim mayor per-chunk SEBELUM dipecah lebih jauh
    protected_chunks   = []
    chunk_curr_holders = []
    chunk_date_holders = []
    chunk_topo_holders = []
    for c in cleaned_chunks:
        prot, curr_pl = protect_thai_currency(c)
        prot, date_pl = protect_thai_dates(prot)
        prot, topo_pl = protect_major_toponyms(prot)
        protected_chunks.append(prot)
        chunk_curr_holders.append(curr_pl)
        chunk_date_holders.append(date_pl)
        chunk_topo_holders.append(topo_pl)

    # Safety-net: pecah lagi kalau ada chunk yang ternyata masih > MAX_LENGTH token,
    # sambil lacak placeholder dict mana yang jadi milik tiap potongan hasil pecah
    safe_chunks     = []
    safe_chunk_owner = []  # index ke chunk_*_holders
    for idx, c in enumerate(protected_chunks):
        pieces = _ensure_chunk_within_token_limit(c, tokenizer)
        for p in pieces:
            safe_chunks.append(p)
            safe_chunk_owner.append(idx)

    translated_chunks = []
    for i in range(0, len(safe_chunks), BATCH_SIZE):
        batch     = safe_chunks[i : i + BATCH_SIZE]
        owner_ids = safe_chunk_owner[i : i + BATCH_SIZE]
        results   = translate_batch(batch, tokenizer, model, device)
        for result, owner_id in zip(results, owner_ids):
            restored = restore_currency_placeholders(result, chunk_curr_holders[owner_id])
            restored = restore_date_placeholders(restored, chunk_date_holders[owner_id])
            restored = restore_toponym_placeholders(restored, chunk_topo_holders[owner_id])
            translated_chunks.append(postprocess_english(restored))

    return [c for c in translated_chunks if c]


# Untuk downstream tools yang masih ingin granularitas per-kalimat (mis. rencana
# role classifier lokasi banjir vs lokasi evakuasi): kalimat bahasa Inggris JAUH
# lebih reliable dipecah pakai tanda baca (titik/!/?) dibanding bahasa Thai, jadi
# re-split sederhana ini cukup aman dipakai di sisi output.
# CATATAN PENTING: hasil `sentences_en` di sini TIDAK selaras 1:1 secara index
# dengan `sentences` (Thai) di dataset asli, karena beberapa kalimat Thai sudah
# digabung jadi 1 chunk sebelum diterjemahkan. Kalau butuh alignment persis per
# kalimat asli, translate `sentences` satu-satu (kualitas terjemahan sedikit
# lebih rendah karena konteksnya lebih sempit) — bukan `chunks`.
def reconstruct_sentences_en(chunks_en: list[str]) -> list[str]:
    """Pecah ulang teks Inggris hasil translate jadi kalimat per titik/!/?."""
    joined = " ".join(chunks_en)
    sentences = re.split(r'(?<=[.!?])\s+', joined)
    return [s.strip() for s in sentences if s.strip()]


# ---------------------------------------------------------------------------
# Checkpoint & Resume Helpers
# ---------------------------------------------------------------------------

def load_checkpoint_status(checkpoint_file: str | Path) -> tuple[dict, dict, set, set]:
    """
    Baca file checkpoint JSONL (jika ada) dan kelompokkan status artikel.

    Returns:
        completed_records : dict {art_id: article_dict}
        failed_records    : dict {art_id: failure_info_dict}
        completed_ids     : set(art_id)
        completed_urls    : set(url)
    """
    completed_records = {}
    failed_records = {}
    completed_ids = set()
    completed_urls = set()

    ckpt_path = Path(checkpoint_file)
    if not ckpt_path.exists():
        return completed_records, failed_records, completed_ids, completed_urls

    try:
        with open(ckpt_path, "r", encoding="utf-8") as f:
            for line_idx, line in enumerate(f, start=1):
                line = line.strip()
                if not line:
                    continue
                try:
                    record = json.loads(line)
                    status = record.get("_checkpoint_status", "success")
                    art_id = record.get("id") or record.get("article_id")
                    url = record.get("url", "")

                    if status == "success":
                        if art_id is not None:
                            completed_records[art_id] = record
                            completed_ids.add(art_id)
                        if url:
                            completed_urls.add(url)
                    elif status == "failed":
                        if art_id is not None:
                            failed_records[art_id] = record
                except json.JSONDecodeError as err:
                    print(f"  [WARN] Corrupted line {line_idx} in checkpoint: {err}")
    except Exception as e:
        print(f"  [WARN] Error reading checkpoint file '{checkpoint_file}': {e}")

    return completed_records, failed_records, completed_ids, completed_urls


def append_checkpoint_record(checkpoint_file: str | Path, record: dict) -> None:
    """Tulis satu baris JSONL ke checkpoint file secara atomic & flush langsung."""
    ckpt_path = Path(checkpoint_file)
    ckpt_path.parent.mkdir(parents=True, exist_ok=True)
    with open(ckpt_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
        f.flush()


def record_failed_article(
    checkpoint_file: str | Path,
    error_log_file: str | Path,
    article: dict,
    error_msg: str,
    traceback_str: str = ""
) -> dict:
    """Catat artikel gagal ke checkpoint JSONL dan error_log_file."""
    art_id = article.get("id") or article.get("article_id") or "unknown"
    failed_record = {
        "_checkpoint_status": "failed",
        "article_id": art_id,
        "url": article.get("url", ""),
        "error": error_msg,
        "traceback": traceback_str,
        "timestamp": datetime.now().isoformat()
    }
    append_checkpoint_record(checkpoint_file, failed_record)

    # Simpan/update error_log_file
    if error_log_file:
        err_path = Path(error_log_file)
        err_path.parent.mkdir(parents=True, exist_ok=True)
        current_errors = []
        if err_path.exists():
            try:
                with open(err_path, "r", encoding="utf-8") as f:
                    current_errors = json.load(f)
                    if not isinstance(current_errors, list):
                        current_errors = []
            except Exception:
                current_errors = []
        current_errors.append(failed_record)
        with open(err_path, "w", encoding="utf-8") as f:
            json.dump(current_errors, f, indent=4, ensure_ascii=False)

    return failed_record


def finalize_checkpoint_to_json(
    checkpoint_file: str | Path,
    output_json_file: str | Path,
    error_log_file: str | Path = None
) -> dict:
    """
    Baca file checkpoint JSONL, satukan semua artikel sukses jadi format array JSON
    standar (dataset_translate_nllb.json), dan buat laporan ringkasan eksekusi.
    """
    ckpt_path = Path(checkpoint_file)
    if not ckpt_path.exists():
        print(f"Error: Checkpoint file '{checkpoint_file}' not found.")
        return {"total_in_checkpoint": 0, "success_count": 0, "failed_count": 0, "failed_ids": []}

    completed_records, failed_records, _, _ = load_checkpoint_status(checkpoint_file)

    # Bersihkan internal tag _checkpoint_status untuk output final
    clean_articles = []
    for art_id, record in completed_records.items():
        clean_item = {k: v for k, v in record.items() if k != "_checkpoint_status"}
        clean_articles.append(clean_item)

    # Sort berdasarkan ID jika integer/bisa disort
    try:
        clean_articles.sort(key=lambda x: int(x.get("id", 0)))
    except Exception:
        pass

    out_path = Path(output_json_file)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(clean_articles, f, indent=4, ensure_ascii=False)

    failed_ids = list(failed_records.keys())
    if failed_ids and error_log_file:
        err_path = Path(error_log_file)
        err_path.parent.mkdir(parents=True, exist_ok=True)
        with open(err_path, "w", encoding="utf-8") as f:
            json.dump(list(failed_records.values()), f, indent=4, ensure_ascii=False)

    summary = {
        "total_in_checkpoint": len(completed_records) + len(failed_records),
        "success_count": len(clean_articles),
        "failed_count": len(failed_ids),
        "failed_ids": failed_ids,
        "output_file": str(out_path)
    }

    print("\n" + "=" * 70)
    print("=== FINALISASI CHECKPOINT NLLB KE JSON ===")
    print("=" * 70)
    print(f"Checkpoint input   : {checkpoint_file}")
    print(f"Output JSON        : {output_json_file} ({len(clean_articles)} artikel sukses)")
    print(f"Total sukses       : {len(clean_articles)}")
    print(f"Total gagal        : {len(failed_ids)}")
    if failed_ids:
        print(f"Daftar ID gagal    : {failed_ids} (lihat error log di '{error_log_file}')")
    print("=" * 70 + "\n")

    return summary


def translate_single_article(article: dict, tokenizer, model, device: str) -> dict:
    """Translate satu artikel (title, chunks, content_en, sentences_en)."""
    if not isinstance(article, dict):
        raise TypeError(f"Article must be a dict, got {type(article).__name__}")

    translated = dict(article)

    # Validasi tipe chunks jika ada
    if "chunks" in article and article["chunks"] is not None and not isinstance(article["chunks"], list):
        raise TypeError(f"Field 'chunks' must be a list, got {type(article['chunks']).__name__}")

    for field in FIELDS_TO_TRANSLATE:
        original = article.get(field, "")
        if field == "chunks":
            if isinstance(original, list):
                translated[f"{field}_en"] = translate_chunks(original, tokenizer, model, device)
            else:
                translated[f"{field}_en"] = []
        elif isinstance(original, str) and original.strip():
            translated[f"{field}_en"] = translate_text(original, tokenizer, model, device)
        elif original is not None and not isinstance(original, str) and original != "":
            raise TypeError(f"Field '{field}' must be a string, got {type(original).__name__}")
        else:
            translated[f"{field}_en"] = ""

    translated["content_en"] = " ".join(translated.get("chunks_en", []))
    translated["sentences_en"] = reconstruct_sentences_en(translated.get("chunks_en", []))

    return translated


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def process_translation(
    input_file: str | Path = INPUT_FILE,
    output_file: str | Path = OUTPUT_FILE,
    checkpoint_file: str | Path = None,
    error_log_file: str | Path = None,
    batch_size: int = BATCH_SIZE,
    max_articles: int = None,
    auto_finalize: bool = True
) -> list[dict]:
    """
    Load dataset hasil preprocessing, translate title & chunks ke Inggris
    pakai NLLB-200-distilled-1.3B dengan dukungan CHECKPOINT / RESUME per-artikel.

    Fitur Checkpoint:
    - Menulis tiap artikel langsung ke format JSONL segera setelah selesai diterjemahkan.
    - Otomatis men-skip artikel yang sudah sukses ada di checkpoint (aman restart notebook/sesi).
    - Error pada 1 artikel dicatat ke checkpoint ('status': 'failed') dan error_log.json tanpa menghentikan batch.
    - Mengonversi JSONL ke JSON array di akhir proses (auto-finalize).
    """
    input_path = Path(input_file)
    output_path = Path(output_file)

    if checkpoint_file is None:
        checkpoint_file = output_path.parent / "checkpoint_translate_nllb.jsonl"
    if error_log_file is None:
        error_log_file = output_path.parent / "translation_error_log.json"

    ckpt_path = Path(checkpoint_file)
    err_path = Path(error_log_file)

    try:
        with open(input_path, 'r', encoding='utf-8') as f:
            articles = json.load(f)
        print(f"Loaded {len(articles)} articles from {input_path}")
    except FileNotFoundError:
        print(f"Error: File '{input_path}' not found.")
        return []
    except json.JSONDecodeError as e:
        print(f"Error: Failed to parse JSON — {e}")
        return []

    if max_articles and max_articles > 0:
        articles = articles[:max_articles]
        print(f"Max articles limit active: processing {len(articles)} articles.")

    # 1. Load Checkpoint Status
    completed_records, failed_records, completed_ids, completed_urls = load_checkpoint_status(ckpt_path)
    total_articles = len(articles)
    already_done = len(completed_ids)
    print(f"Checkpoint Status: {already_done} completed, {len(failed_records)} failed.")

    # Cek apakah semua artikel sudah selesai
    all_needed_ids = [a.get("id") or a.get("article_id") for a in articles]
    if all_needed_ids and all(aid in completed_ids for aid in all_needed_ids):
        print("\nAll articles already translated in checkpoint!")
        if auto_finalize:
            finalize_checkpoint_to_json(ckpt_path, output_path, err_path)
        return [r for r in completed_records.values() if r.get("_checkpoint_status") == "success"]

    # 2. Load Model
    tokenizer, model, device = load_model(MODEL_NAME)

    session_start_time = time.time()
    processed_in_this_session = 0
    recent_durations = []

    print(f"Starting translation (NLLB-200-distilled-1.3B)...")
    print(f"Checkpoint file : {ckpt_path}")
    print(f"Error log file  : {err_path}\n")

    for i, article in enumerate(articles, start=1):
        art_id = article.get("id") or article.get("article_id") or i
        url = article.get("url", "")

        # Skip jika sudah sukses di checkpoint
        if art_id in completed_ids or (url and url in completed_urls):
            print(f"[{i}/{total_articles}] (SKIP) article_id={art_id} already translated in checkpoint.")
            continue

        print(f"[{i}/{total_articles}] Translating article_id={art_id}...", end="", flush=True)
        t0 = time.time()

        try:
            translated = translate_single_article(article, tokenizer, model, device)

            # Tulis ke checkpoint JSONL segera per-artikel
            record = dict(translated)
            record["_checkpoint_status"] = "success"
            append_checkpoint_record(ckpt_path, record)

            completed_records[art_id] = record
            completed_ids.add(art_id)
            if url:
                completed_urls.add(url)

            duration = time.time() - t0
            recent_durations.append(duration)
            processed_in_this_session += 1

            # Hitung estimasi waktu tersisa
            avg_time = sum(recent_durations) / len(recent_durations)
            remaining_count = total_articles - len(completed_ids)
            eta_seconds = remaining_count * avg_time
            eta_str = f"{eta_seconds:.0f}s" if eta_seconds < 60 else f"{eta_seconds/60:.1f}m"

            print(f" done in {duration:.1f}s (checkpoint saved) | Remaining: {remaining_count} | ETA: {eta_str}")

        except Exception as e:
            duration = time.time() - t0
            err_msg = str(e)
            tb_str = traceback.format_exc()
            print(f" FAILED in {duration:.1f}s ({err_msg})")

            # Catat kegagalan ke checkpoint & error log
            failed_rec = record_failed_article(ckpt_path, err_path, article, err_msg, tb_str)
            failed_records[art_id] = failed_rec

    total_session_time = time.time() - session_start_time
    print(f"\nSession finished in {total_session_time:.1f}s ({total_session_time/60:.1f} min).")
    print(f"Articles processed this session: {processed_in_this_session}")

    if auto_finalize:
        finalize_checkpoint_to_json(ckpt_path, output_path, err_path)

    return [r for r in completed_records.values() if r.get("_checkpoint_status") == "success"]


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="NLLB Translation Processor with Checkpoint & Resume support.")
    parser.add_argument("--input", type=str, default=str(INPUT_FILE), help="Input preprocessed JSON file")
    parser.add_argument("--output", type=str, default=str(OUTPUT_FILE), help="Final output translated JSON file")
    parser.add_argument("--checkpoint", type=str, default=None, help="Checkpoint JSONL file path")
    parser.add_argument("--error-log", type=str, default=None, help="Error log JSON file path")
    parser.add_argument("--batch-size", type=int, default=BATCH_SIZE, help="Batch size for NLLB translation")
    parser.add_argument("--max-articles", type=int, default=None, help="Limit number of articles to process (for testing)")
    parser.add_argument("--finalize-only", action="store_true", help="Only finalize existing checkpoint to JSON without translating")
    args = parser.parse_args()

    if args.finalize_only:
        ckpt = args.checkpoint or Path(args.output).parent / "checkpoint_translate_nllb.jsonl"
        err_log = args.error_log or Path(args.output).parent / "translation_error_log.json"
        finalize_checkpoint_to_json(ckpt, args.output, err_log)
    else:
        process_translation(
            input_file=args.input,
            output_file=args.output,
            checkpoint_file=args.checkpoint,
            error_log_file=args.error_log,
            batch_size=args.batch_size,
            max_articles=args.max_articles,
            auto_finalize=True
        )


if __name__ == "__main__":
    main()