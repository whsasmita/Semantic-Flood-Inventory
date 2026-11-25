# Dokumentasi Modul 1: Alur Preprocessing & Segmentasi Teks Berita (cs_preprocessing.py)

---

## 1. Latar Belakang & Tujuan Ilmiah
Data masukan sistem merupakan artikel berita mentah (*raw news scraped*) dari portal berita daring Thailand (seperti Cheerio / Apify crawler). Karakteristik teks bahasa Thai memiliki tantangan khusus bagi pemrosesan bahasa alami (NLP):
1. **Scriptio Continua (Tanpa Spasi Antar-Kata):** Bahasa Thai tidak memiliki spasi antar-kata reguler; spasi sering digunakan sebagai penanda batas klausa atau jeda nafas.
2. **Karakter Ilegal & Noise Web-Scraper:** Terdapat artefak web seperti zero-width space (`\u200B`), non-breaking space (`\u00A0`), soft hyphens (`\u00AD`), dan boilerplate teks agregator berita (misal: `"บริษัทในเครือติดตาม"`).
3. **Titik Singkatan yang Menipu Tokenizer Kalimat:** Singkatan administratif dan kelembagaan (seperti `จ.` untuk Provinsi/Changwat, `อ.` untuk Distrik/Amphoe, `ต.` untuk Subdistrik/Tambon, `ม.` untuk Desa/Moo, `พ.ศ.` untuk penanggalan kalender Buddhis) menggunakan tanda titik (`.`) yang secara keliru dipotong oleh algoritma segmentasi kalimat konvensional sebagai akhir kalimat.

**Tujuan Modul:** Melakukan pembersihan data (*noise removal*), proteksi singkatan berbasis placeholder kategori, segmentasi kalimat berbasis kamus (*pythainlp*), serta penggabungan fragmen gantung (*dangling connectives*) menjadi unit teks optimal (*chunk*) berukuran maksimal 800 karakter tanpa memutus konteks semantik.

---

## 2. Diagram Alur Preprocessing

```mermaid
flowchart TD
    A["Raw JSON Scraped Data<br/>(Apify/Cheerio Data)"] --> B["Normalisasi Field JSON<br/>(url, title, content)"]
    B --> C["Pembersihan Karakter Ilegal & Noise Scraper<br/>(Zero-width space, Boilerplate)"]
    C --> D["Proteksi Singkatan Bahasa Thai<br/>(Regex Masking ke Placeholder Unik)"]
    D --> E["Segmentasi Kalimat Cerdas<br/>(PyThaiNLP sent_tokenize + Safeguard)"]
    E --> F["Chunking & Penggabungan Fragmen Gantung<br/>(Dangling Conjunction Re-merging)"]
    F --> G["Restorasi Placeholder Singkatan<br/>(Kembali ke Bentuk Asli)"]
    G --> H["Output JSON Bersih & Terstruktur<br/>(dataset_cs_cleaned.json)"]
```

---

## 3. Sorotan Kode Kunci & Penjelasan Teknis

Implementasi modul ini berada pada berkas:
[`src/preprocessing/cs_preprocessing.py`](file:///D:/Developments/Project/Semantic-Flood-Inventory/src/preprocessing/cs_preprocessing.py)

### A. Konfigurasi Pembersihan Karakter Ilegal & Boilerplate

```python
# Pembersihan karakter sampah dan kontrol Unicode tersembunyi
ILLEGAL_CHARS_PATTERN = re.compile(
    r'['
    r'\u200B'                          # Zero-Width Space
    r'\u00A0'                          # Non-Breaking Space
    r'\u2981'                          # Z-Notation Spot (bullet noise)
    r'\u00AD'                          # Soft Hyphen
    r'\uFFFD'                          # Unicode Replacement Character
    r'\u203A\u2039'                    # Single Right/Left Angle Quotation Marks
    r'\x00-\x08\x0B\x0C\x0E-\x1F\x7F'  # Karakter kontrol ASCII
    r']',
    re.UNICODE
)

SCRAPER_PREFIX = 'บริษัทในเครือติดตาม'  # Boilerplate footer crawler yang dieliminasi
```

> **Penjelasan untuk Dosen:** Karakter-karakter tak kasat mata seperti `\u200B` dapat merusak representasi *word embedding* pada model bahasa (seperti BERT dan NLLB-200) karena dianggap sebagai token *out-of-vocabulary* (OOV). Pembersihan dengan regex terkompilasi dilakukan terlebih dahulu sebelum tokenisasi.

---

### B. Proteksi Singkatan Berbasis Masking Placeholder

```python
# Kamus proteksi singkatan administratif, instansi, hidrologi, satuan, dan kalender
THAI_ABBREVIATIONS = {
    # Administratif Wilayah
    '__ABBR_PROV__':     r'จ\.',
    '__ABBR_DIST__':     r'อ\.',
    '__ABBR_SUBDIST__':  r'ต\.',
    '__ABBR_MOO__':      r'ม\.',
    # Lembaga Pemerintah & Penanggulangan Bencana
    '__ABBR_ONWR__':     r'สทนช\.',   # Kantor Sumber Daya Air Nasional
    '__ABBR_DDPM__':     r'ปภ\.',     # Badan Penanggulangan Bencana Thailand
    '__ABBR_RID__':      r'ชป\.',     # Departemen Irigasi Kerajaan
    '__ABBR_FDOC__':     r'ศปช\.',    # Pusat Operasi Bantuan Banjir
    # Satuan & Penanggalan
    '__ABBR_CUMEC__':    r'ลบ\.ม\./วินาที', # Meter kubik per detik
    '__ABBR_CUBIC__':    r'ลบ\.ม\.',
    '__ABBR_KM__':       r'กม\.',
    '__ABBR_BE__':       r'พ\.ศ\.',   # Buddhist Era (BE)
    '__ABBR_CE__':       r'ค\.ศ\.',   # Common Era (CE)
}

# Injeksi singkatan 12 bulan (ม.ค. - ธ.ค.)
_MONTH_LIST = ['ม.ค.', 'ก.พ.', 'มี.ค.', 'เม.ย.', 'พ.ค.', 'มิ.ย.', 'ก.ค.', 'ส.ค.', 'ก.ย.', 'ต.ค.', 'พ.ย.', 'ธ.ค.']
for _idx, _m in enumerate(_MONTH_LIST, 1):
    THAI_ABBREVIATIONS[f'__ABBR_M{_idx}__'] = _m.replace('.', r'\.')
```

Fungsi masking dan de-masking:
```python
def mask_abbreviations(text: str) -> str:
    """Mengganti string singkatan menjadi placeholder agar tokenizer tidak memotong kalimat."""
    for placeholder, pattern in THAI_ABBREVIATIONS.items():
        text = re.sub(pattern, placeholder, text)
    return text

def unmask_abbreviations(text: str) -> str:
    """Mengembalikan placeholder kembali ke teks singkatan aslinya."""
    for placeholder, pattern in THAI_ABBREVIATIONS.items():
        raw_val = pattern.replace(r'\.', '.')
        text = text.replace(placeholder, raw_val)
    return text
```

> **Penjelasan untuk Dosen:** Jika teks `"จ.เชียงใหม่"` (Provinsi Chiang Mai) langsung dimasukkan ke `sent_tokenize`, algoritma akan melihat tanda titik (`.`) dan memotongnya menjadi dua kalimat terpisah: `"จ."` dan `"เชียงใหม่"`. Dengan masking menjadi `"__ABBR_PROV__เชียงใหม่"`, keutuhan semantik entitas spasial terjaga utuh.

---

### C. Chunking Cerdas & Penanganan Kata Penghubung Gantung (*Dangling Connectives*)

```python
_DANGLING_CONNECTIVES = r'(?:ว่า|ได้แก่|คือ|ดังนี้|โดย|ซึ่ง|และ|เนื่องจาก|ทั้งนี้|อาทิ|เช่น|หรือ|แต่|เพื่อ|ให้|มีปริมาณ|จำนวน|ประมาณ|รวม|เฉลี่ย|สูงถึง|ลึกถึง)'

def merge_dangling_fragments(sentences: list, max_chars: int = 800) -> list:
    """
    Menggabungkan kembali fragmen kalimat yang terputus di tengah kata penghubung
    atau angka kuantitas agar konteks sebab-akibat tidak terbelah antar-chunk.
    """
    merged = []
    buffer = ""

    for s in sentences:
        s_clean = s.strip()
        if not s_clean:
            continue

        # Jika buffer kosong, isi dengan kalimat pertama
        if not buffer:
            buffer = s_clean
            continue

        # Cek apakah kalimat sebelumnya berakhiran kata penghubung gantung
        ends_with_dangling = bool(re.search(rf'{_DANGLING_CONNECTIVES}\s*$', buffer))
        is_short_fragment = len(s_clean) < MIN_FRAGMENT_CHARS

        # Gabungkan jika masih di bawah limit dan merupakan lanjutan frasa
        if (ends_with_dangling or is_short_fragment) and (len(buffer) + len(s_clean) <= max_chars):
            buffer += " " + s_clean
        elif len(buffer) + len(s_clean) <= max_chars:
            buffer += " " + s_clean
        else:
            merged.append(buffer)
            buffer = s_clean

    if buffer:
        merged.append(buffer)

    return merged
```

---

## 4. Struktur Data Masukan & Keluaran

### Input Mentah (`data/raw_data/*.json`)
```json
[
  {
    "loadedUrl": "https://www.thairath.co.th/news/local/north/2818934",
    "pageTitle": "น้ำท่วมแม่สาย จ.เชียงราย ระดับน้ำสูงกว่า 1.5 เมตร",
    "text": "บริษัทในเครือติดตาม รายงานสถานการณ์น้ำท่วมเมื่อวันที่ 15 ต.ค. พ.ศ. 2567 ที่ อ.แม่สาย จ.เชียงราย พบว่าระดับน้ำสูง 1.5 เมตร..."
  }
]
```

### Output Bersih (`data/interim/preprocessing/dataset_cs_cleaned.json`)
```json
[
  {
    "id": 1,
    "url": "https://www.thairath.co.th/news/local/north/2818934",
    "title": "น้ำท่วมแม่สาย จ.เชียงราย ระดับน้ำสูงกว่า 1.5 เมตร",
    "content": "รายงานสถานการณ์น้ำท่วมเมื่อวันที่ 15 ต.ค. พ.ศ. 2567 ที่ อ.แม่สาย จ.เชียงราย พบว่าระดับน้ำสูง 1.5 เมตร...",
    "sentences": [
      "รายงานสถานการณ์น้ำท่วมเมื่อวันที่ 15 ต.ค. พ.ศ. 2567 ที่ อ.แม่สาย จ.เชียงราย",
      "พบว่าระดับน้ำสูง 1.5 เมตร..."
    ],
    "chunks": [
      "รายงานสถานการณ์น้ำท่วมเมื่อวันที่ 15 ต.ค. พ.ศ. 2567 ที่ อ.แม่สาย จ.เชียงราย พบว่าระดับน้ำสูง 1.5 เมตร..."
    ],
    "metadata": {
      "char_count": 98,
      "chunk_count": 1,
      "cleaned_at": "2026-10-29T06:00:00"
    }
  }
]
```

---

## 5. Poin Diskusi & Keunggulan Akademik untuk Dosen

1. **Efisiensi Memori & Window Limit Model:**
   * Model translasi NLLB-200 dan model NER mBERT memiliki batas input $512$ token.
   * Parameter `MAX_CHUNK_CHARS = 800` setara dengan $\approx 150 - 220$ token kata Thai, memberikan ruang yang sangat aman dan mencegah terpotongnya kalimat di tengah inferensi model.
2. **Eliminasi Hallucination Sejak Hulu:**
   * Menghapus *boilerplate* scraper di awal mencegah model NLP mengekstrak entitas palsu seperti nama jurnalis atau alamat kantor redaksi berita.
3. **Reproducibility:**
   * Script ini dapat dijalankan secara konsisten pada sistem lokal maupun lingkungan komputasi awan (Kaggle/Google Colab) tanpa merusak pengkodean huruf (*UTF-8 safe*).
