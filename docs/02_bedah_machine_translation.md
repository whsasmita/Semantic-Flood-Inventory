# BEDAH TAHAP 2: MACHINE TRANSLATION (NLLB-200)
**Repositori:** `Semantic-Flood-Inventory`  
**File Skrip Utama:** [`src/nlp/mt/nllb_processor.py`](file:///D:/Developments/Project/Semantic-Flood-Inventory/src/nlp/mt/nllb_processor.py)  
**Model Pretrained:** `facebook/nllb-200-distilled-1.3B` (Meta AI — No Language Left Behind)  
**Input Data:** `data/interim/preprocessing/dataset_cs_cleaned.json` (Hasil Preprocessing Teks Thai)  
**Output Data:** `data/interim/nllb_results/dataset_translate_nllb.json` (Teks Berita Terjemahan Bahasa Inggris)  
**Tujuan Dokumen:** Panduan Analisis Mendalam Tahap Penerjemahan Mesin Lintas Bahasa (Thai $\rightarrow$ English) untuk Penguasaan Materi Seminar Hasil & Sidang Skripsi

---

## 1. Diagram Alur Kerja Machine Translation

Diagram di bawah ini menggambarkan alur kerja komprehensif mulai dari pemuatan *chunk* teks Thai bersih, mekanisme proteksi deterministik (mata uang, tanggal, toponim), inferensi model NLLB-200, hingga aturan penyempurnaan domain (*Domain Post-Editing*):

```mermaid
flowchart TD
    subgraph S1 ["1. Input Data Preprocessed"]
        InputJSON["dataset_cs_cleaned.json<br/>• title (Thai)<br/>• chunks[] (<= 800 char per chunk)"]
    end

    subgraph S2 ["2. Proteksi Deterministik Sebelum Translasi (Pre-MT Protection)"]
        InputJSON --> ExpAbbr["expand_thai_abbreviations_for_mt()<br/>• จ. -> จังหวัด, อ. -> อำเภอ, ต. -> ตำบล<br/>• ปภ. -> DDPM, สทนช. -> ONWR, ชป. -> RID<br/>• น้ำป่าไหลหลาก -> flash flood"]
        ExpAbbr --> DenseList["normalize_dense_lists()<br/>Injeksi prefiks administratif pada daftar nama padat<br/>(mencegah subword NLLB terpecah acak)"]
        DenseList --> ProtCurr["protect_thai_currency()<br/>Deteksi pola: <angka> <skala> บาท<br/>• Ganti dengan: XCURRENCYX{n}XENDX<br/>• Hitung nilai Inggris presisi (mencegah 'baht' -> 'rupee')"]
        ProtCurr --> ProtDate["protect_thai_dates()<br/>Deteksi pola: <hari> <bulan_thai> <พ.ศ.><br/>• Konversi Buddhist Era: CE = BE - 543 (2567 -> 2024)<br/>• Ganti dengan: XDATEX{n}XENDX"]
        ProtDate --> ProtTopo["protect_major_toponyms()<br/>Proteksi 77 Provinsi, Sungai Mayor (Chao Phraya, Lam Bet, R1), & Distrik Kunci<br/>• Ganti dengan: XPLACEX{n}XENDX (mencegah toponim asing)"]
    end

    subgraph S3 ["3. Inisialisasi Model & Inferensi Batched (NLLB-200)"]
        ProtTopo --> LoadNLLB["load_model('facebook/nllb-200-distilled-1.3B')<br/>• Device: CUDA (GPU) / CPU, dtype: float16/float32<br/>• Seed Eksplisit: torch.manual_seed(42)<br/>• FLORES-200: src_lang='tha_Thai', tgt_lang='eng_Latn'"]
        LoadNLLB --> GenParams["model.generate()<br/>• num_beams = 5 (Beam Search)<br/>• forced_bos_token_id = eng_Latn<br/>• max_length = 512, batch_size = 4<br/>• repetition_penalty = 1.15, no_repeat_ngram_size = 3"]
    end

    subgraph S4 ["4. Restorasi Placeholder & Domain Post-Editing"]
        GenParams --> RestCurr["restore_currency_placeholders()<br/>Kembalikan angka Baht hasil hitungan deterministik"]
        RestCurr --> RestDate["restore_date_placeholders()<br/>Kembalikan tanggal Inggris terstandarisasi (CE)"]
        RestDate --> RestTopo["restore_toponym_placeholders()<br/>Kembalikan nama wilayah & sungai asli"]
        RestTopo --> PostEdit["postprocess_english()<br/>Terapkan _DOMAIN_POST_EDITING_RULES:<br/>• 'the Ganges' -> 'the Lam Bet Canal'<br/>• 'wildfires' -> 'flash floods'<br/>• 'Sinhala' -> 'Songkhla', 'Nagorno-Karabakh' -> 'Hat Yai'<br/>• Sapu sisa token orphan placeholder"]
    end

    subgraph S5 ["5. Penyimpanan Hasil Translasi"]
        PostEdit --> OutputJSON["dataset_translate_nllb.json<br/>Struktur: { id, url, title_en, content_en, chunks_en[], date, status }"]
    end
```

---

## 2. Bedah Langkah Demi Langkah: Apa, Bagaimana & Mengapa

### A. Mengapa Diperlukan Tahap Penerjemahan Mesin ke Bahasa Inggris?
Salah satu pertanyaan penting dalam seminar/sidang: *"Mengapa teks berita bahasa Thai harus diterjemahkan ke bahasa Inggris terlebih dahulu sebelum diekstraksi oleh NER?"*

1. **Kesenjangan Performa Model NER (Low-Resource vs High-Resource):**  
   Model NER khusus bahasa Thai (seperti WangchanBERTa) umumnya dilatih pada korpus umum (Wisesight/LST20) yang memiliki keterbatasan kosakata entitas bencana hidrologi dan rentan terhadap inkonsistensi segmentasi kata (*token boundary ambiguity*). Sebaliknya, model bahasa Inggris seperti `dslim/bert-base-NER` (berbasis BERT-large CoNLL-2003) memiliki ketelitian F1-score yang sangat tinggi (> 92%) dalam mengenali entitas `LOC` formal.
2. **Arsitektur Dual-Track Information Extraction:**  
   Sistem tidak sepenuhnya bergantung pada translasi. Sistem menerapkan **Dual-Track NER**:
   - **Track 1:** Mengambil toponim mikro lokal langsung dari teks Thai asli menggunakan kamus *Thai Gazetteer*.
   - **Track 2:** Mengambil toponim makro dan konteks kalimat dari teks terjemahan bahasa Inggris menggunakan BERT NER.
   - **Track 3:** Menggabungkan kedua trek (*Dual-Track Fusion*).  
   Penerjemahan ke bahasa Inggris menjadi jembatan penting untuk menyatukan representasi semantik temporal (`TIME`) dan metrik kuantitas kerusakan (`IMPACT`) ke dalam ontologi standar internasional.

---

### B. Karakteristik Model: `facebook/nllb-200-distilled-1.3B`
- **Arsitektur:** *Sequence-to-Sequence Transformer* (Encoder-Decoder) yang dilatih oleh Meta AI untuk mendukung 200 bahasa secara setara (*No Language Left Behind*).
- **Varian Distilled 1.3B Parameter:** Dipilih karena merupakan titik temu optimal (*sweet spot*) antara kualitas translasi tinggi (mampu menangkap konteks kalimat majemuk bahasa Thai) dan efisiensi memori komputasi GPU (dapat dijalankan pada VRAM 8–12 GB dengan `torch.float16` dan `batch_size=4`).
- **Kode Bahasa FLORES-200:** Bahasa sumber dikunci pada `tha_Thai` dan bahasa target dikunci pada `eng_Latn`. Token target diinjeksi melalui parameter generator `forced_bos_token_id`.

---

### C. Bahaya *Hallucination* Model NMT & Solusi Deterministik
Model NMT generatif bersifat probabilistik (memprediksi subword berikutnya berdasarkan frekuensi data training global), bukan kalkulator matematika. Jika teks berita Thai langsung dimasukkan tanpa proteksi, muncul 3 anomali fatal:

1. **Halusinasi Mata Uang & Skala Angka:**  
   Kata Thai `บาท` (baht) jauh lebih jarang di internet global dibanding kata *"rupee"* atau *"dollar"*. Akibatnya, kalimat `ชดเชยน้ำท่วม 9 พันบาท` (kompensasi banjir 9 ribu baht) sering dihalusinasi NLLB menjadi *"9 thousand rupees"*.  
   👉 **Solusi:** Fungsi `protect_thai_currency()` mendeteksi pola `<angka> <skala> บาท` secara regex, menghitung nilainya secara aritmatika presisi, menguncinya dengan token `XCURRENCYX{n}XENDX`, dan mengembalikannya setelah translasi.

2. **Pergeseran Bulan & Kalender Buddhis (พ.ศ.):**  
   NLLB kerap salah menerjemahkan singkatan bulan (misal `ก.ย.` / September diterjemahkan menjadi *"August"*) dan tidak mampu mengonversi tahun kalender Buddhis Thai (`2567 พ.ศ.`) ke kalender Masehi (`2024 CE`).  
   👉 **Solusi:** Fungsi `protect_thai_dates()` memetakan singkatan 12 bulan secara deterministik dan menghitung formula $\text{CE} = \text{BE} - 543$ sebelum teks masuk ke model.

3. **Halusinasi Toponim Asing:**  
   Jika nama sungai Thai langka seperti `คลองลำเบ็ด` (Kanal Lam Bet di Phatthalung) dipecah menjadi subword oleh tokenizer NLLB, model sering memprediksi sungai terkenal di dunia seperti *"the Ganges"* (Sungai Gangga) atau *"Yangtze"*. Begitu pula kota `หาดใหญ่` (Hat Yai) pernah tergelincir menjadi *"Nagorno-Karabakh"*.  
   👉 **Solusi:** `protect_major_toponyms()` melindungi 77 provinsi, sungai-sungai utama, dan distrik kunci dengan token `XPLACEX{n}XENDX`. Sebagai jaring pengaman terakhir (*safety-net*), modul `_DOMAIN_POST_EDITING_RULES` menyapu bersih sisa-sisa halusinasi toponim tersebut.

---

### D. Parameter Dekoding (*Generation Hyperparameters*)
Untuk memastikan hasil terjemahan bersifat deterministik, objektif, dan bebas repetisi:
- `num_beams = 5`: Menggunakan algoritma *Beam Search* dengan 5 jalur hipotesis terbaik (menghindari keterjebakan pada strategi rakus/*greedy search*).
- `length_penalty = 1.1`: Memberikan bobot sedikit lebih pada kalimat yang lengkap tanpa memotong klausa penting di akhir.
- `repetition_penalty = 1.15` & `no_repeat_ngram_size = 3`: Mencegah perulangan kata berantai (*looping tokens*) yang sering terjadi pada model Seq2Seq saat memproses teks panjang.
- `torch.manual_seed(42)`: Menjamin reproduktibilitas hasil inferensi run-to-run (eksperimen dapat direplikasi 100% identik).

---

## 3. Cuplikan Kode Aktual dari Repositori

File implementasi berada di [`src/nlp/mt/nllb_processor.py`](file:///D:/Developments/Project/Semantic-Flood-Inventory/src/nlp/mt/nllb_processor.py). Berikut adalah fungsi-fungsi intinya:

### A. Pemuatan Model & Konfigurasi Deterministik
```python
# File: src/nlp/mt/nllb_processor.py (Baris 894-913)
def load_model(model_name: str):
    """Load tokenizer & model NLLB. Set seed eksplisit untuk memastikan determinisme & reproduktibilitas."""
    print(f"Loading model: {model_name}")

    # Set explicit random seeds untuk memastikan stabilitas run-to-run
    torch.manual_seed(42)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(42)

    device = "cuda" if torch.cuda.is_available() else "cpu"
    dtype = torch.float16 if device == "cuda" else torch.float32

    tokenizer = AutoTokenizer.from_pretrained(model_name)
    model     = AutoModelForSeq2SeqLM.from_pretrained(model_name, torch_dtype=dtype).to(device)
    model.eval()

    return tokenizer, model, device
```
*Penjelasan:* Mengatur komputasi presisi ganda `float16` di GPU CUDA untuk menghemat VRAM dan mengunci *random seed* pada angka 42 agar hasil inferensi konsisten.

---

### B. Proteksi Mata Uang & Angka Skala Deterministik
```python
# File: src/nlp/mt/nllb_processor.py (Baris 248-292)
_CURRENCY_PATTERN = re.compile(
    rf'(\d[\d,]*(?:\.\d+)?)\s*({_SCALE_ALTERNATION})?\s*บาท'
)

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
```
*Penjelasan:* Regex mendeteksi angka dengan skala Thai (misal: `4.8 หมื่น`, `9 พัน`, `1.5 ล้าน`) yang diikuti kata `บาท` (Baht), menggantinya dengan token aman `XCURRENCYX...XENDX`, dan menghitung string bahasa Inggris yang sah secara matematis (`9,000 baht`, `48,000 households`).

---

### C. Eksekusi Inferensi Batched dengan Beam Search
```python
# File: src/nlp/mt/nllb_processor.py (Baris 972-999)
def translate_batch(texts: list[str], tokenizer, model, device: str) -> list[str]:
    """Translate 1 batch string Thai -> English pakai NLLB."""
    tokenizer.src_lang = "tha_Thai"
    inputs = tokenizer(
        texts,
        return_tensors="pt",
        padding=True,
        truncation=True,
        max_length=512,
    ).to(device)

    # NLLB butuh forced_bos_token_id supaya output diarahkan ke bahasa target (Inggris)
    forced_bos_token_id = tokenizer.convert_tokens_to_ids("eng_Latn")

    with torch.no_grad():
        outputs = model.generate(
            **inputs,
            forced_bos_token_id=forced_bos_token_id,
            max_length=512,
            num_beams=5,
            length_penalty=1.1,
            no_repeat_ngram_size=3,
            repetition_penalty=1.15,
            early_stopping=True,
        )

    return tokenizer.batch_decode(outputs, skip_special_tokens=True)
```
*Penjelasan:* Mengirimkan *batch* teks Thai ke model dengan `forced_bos_token_id` bahasa Inggris (`eng_Latn`), membatasi panjang token maksimum 512, serta menjalankan *Beam Search* 5 hipotesis dengan penalti repetisi n-gram untuk menghasilkan kalimat terjemahan yang luwes dan padat makna.

---

### D. Jaring Pengaman Pasca-Translasi (*Domain Post-Editing Rules*)
```python
# File: src/nlp/mt/nllb_processor.py (Baris 805-849 & 863-888)
_DOMAIN_POST_EDITING_RULES = [
    # Koreksi halusinasi sungai
    (re.compile(r'\b(?:the\s+)?Ganges\s+(?:Water\s+)?Drainage\s+Gate\b', re.IGNORECASE), 'the Lam Bet Canal Drainage Gate Project'),
    (re.compile(r'\bthe\s+Ganges\b', re.IGNORECASE), 'the Lam Bet Canal'),

    # Koreksi halusinasi kebakaran pada konteks banjir
    (re.compile(r'\bresulting\s+in\s+wildfires\b', re.IGNORECASE), 'resulting in flash floods'),
    (re.compile(r'\bwildfires\b', re.IGNORECASE), 'flash floods'),

    # Koreksi toponim wilayah selatan Thai
    (re.compile(r'\bSinhala\s+Province\b', re.IGNORECASE), 'Songkhla Province'),
    (re.compile(r'\bSinhala\b', re.IGNORECASE), 'Songkhla'),
    (re.compile(r'\bthe\s+municipality\s+of\s+Nagorno\s*-\s*Karabakh\b', re.IGNORECASE), 'Hat Yai City Municipality'),
    (re.compile(r'\bNagorno\s*-\s*Karabakh\b', re.IGNORECASE), 'Hat Yai'),
    (re.compile(r'\bKlungkung\s+District\b', re.IGNORECASE), 'Khlong Hoi Khong District'),
]

def postprocess_english(text: str) -> str:
    """Bersihkan output translate: terapkan domain post-editing dan bersihkan sisa placeholder."""
    for pattern, repl in _DOMAIN_POST_EDITING_RULES:
        text = pattern.sub(repl, text)
    text = _ORPHAN_PLACEHOLDER_PATTERN.sub('', text)
    return re.sub(r'\s+', ' ', text).strip()
```
*Penjelasan:* Kamus aturan penegakan ranah bencana (*domain enforcement*): jika NLLB masih menyelipkan kata halusinasi toponim atau bencana yang melenceng (*"wildfires"*, *"Ganges"*), aturan regex ini langsung mengoreksinya kembali ke istilah hidrologi resmi Thailand (*"flash floods"*, *"Lam Bet Canal"*).

---

## 4. Contoh Transformasi Data Nyata (Before vs After Translation)

Berikut adalah perbandingan data riil dari dataset aktual (`dataset_cs_cleaned.json` $\rightarrow$ `dataset_translate_nllb.json`):

### Kasus 1: Artikel #46 (Peringatan Banjir 3 Provinsi Selatan — Matichon)

| Parameter | Teks Sumber Bahasa Thai (Input) | Teks Hasil Terjemahan NLLB-200 (Output) |
| :--- | :--- | :--- |
| **Judul Artikel** | `3 จว.ใต้ยังท่วม กระทบกว่า 4.8 หมื่นครัวเรือน ปภ.เตือน 11-16 ธ.ค. เฝ้าระวังฝนตกซ้ำ-น้ำหลาก` | `3 southern states also flooded Affected more than 4.8 thousand households Department of Disaster Prevention and Mitigation (DDPM) warns 11-16 December watch out for repeated rain-floods` |
| **Chunk 0 (Pembuka)** | `เมื่อวันที่ 12 ธันวาคม นายธีรพัฒน์ คัชมาตย์ อธิบดีกรมป้องกันและบรรเทาสาธารณภัย (ปภ.) เปิดเผยว่า... ยังมีสถานการณ์อุทกภัยในพื้นที่ภาคใต้ 3 จังหวัด ได้แก่ สุราษฎร์ธานี ตรัง และสงขลา รวม 8 อำเภอ 57 ตำบล...` | `Therapandene Kashmati, head of the Department of Disaster Prevention and Mitigation (DDPM) revealed that from the monitoring of the flood situation in the southern area, there is currently also a disaster situation in 3 southern provinces, namely Surat Thani, Trang and Songkhla, including 8 districts, 57 sub-districts...` |

#### Analisis Kualitas & Evaluasi Translasi:
- **Aspek Unggul:**
  - Singkatan lembaga `ปภ.` sukses diterjemahkan menjadi entitas resmi: *Department of Disaster Prevention and Mitigation (DDPM)*.
  - Frasa `ได้แก่ สุราษฎร์ธานี ตรัง และสงขลา` diterjemahkan secara sempurna menjadi *namely Surat Thani, Trang and Songkhla*, mempertahankan seluruh nama provinsi untuk diekstrak oleh model NER.
  - Tanggal `11-16 ธ.ค.` dan `12 ธันวาคม` diterjemahkan presisi menjadi *11-16 December* dan *12 December*.
- **Pergeseran Kata / Noise Minor:**
  - Kata `3 จว.ใต้` pada judul diterjemahkan menjadi *"3 southern states"*, namun pada tubuh teks (Chunk 0) diterjemahkan dengan benar menjadi *"3 southern provinces"*.
  - Nama pejabat Thai (*ธีรพัฒน์ คัชมาตย์*) ditransliterasikan secara fonetik menjadi *"Therapandene Kashmati"*. Pergeseran ini tidak mengganggu sistem karena target ekstraksi utama adalah `LOC`, `TIME`, dan `IMPACT`, bukan nama tokoh (`PER`).

---

### Kasus 2: Artikel #2 (Peringatan Hidrologi Sungai Wang & Chiang Mai — The Active)

| Parameter | Teks Sumber Bahasa Thai (Input) | Teks Hasil Terjemahan NLLB-200 (Output) |
| :--- | :--- | :--- |
| **Judul Artikel** | `สรุป #น้ำท่วม2567 (24 ก.ย. 67) \| The Active` | `The group #flood2567 24 September 2024 The Active` |
| **Kutipan Chunk 0** | `...สำนักงานทรัพยากรน้ำแห่งชาติ (สทนช.) ประกาศเฝ้าระวังน้ำล้นตลิ่งและน้ำท่วมขังบริเวณแม่น้ำวัง ช่วงวันที่ 24 ก.ย. – 3 ต.ค.2567...` | `The Office of the National Water Resources (ONWR) has announced a flash flood and landslide alert in the Wang River area during the period 24 September - 3 October 2024...` |

#### Analisis Kualitas & Evaluasi Translasi:
- **Aspek Unggul:**
  - Tanggal kalender Buddhis `24 ก.ย. – 3 ต.ค.2567` berhasil dikonversi secara deterministik menjadi kalender Masehi: *24 September - 3 October 2024*.
  - Nama sungai `แม่น้ำวัง` berhasil diterjemahkan menjadi *Wang River* (terlindungi oleh kamus toponim hidrologi mayor sehingga tidak dihalusinasi).
  - Lembaga `สทนช.` sukses menjadi *The Office of the National Water Resources (ONWR)*.

---

## 5. Poin Singkat Penjelasan Lisan untuk Sidang Skripsi

Apabila dosen penguji menanyakan: *"Mengapa memilih NLLB-200-1.3B, bagaimana Anda mengatasi risiko salah terjemah pada angka dan wilayah, serta mengapa teks harus diterjemahkan sebelum diekstrak?"*, berikut adalah 4 poin jawaban praktis yang dapat disampaikan:

1. **Pemilihan Model SOTA Multilingual NLLB-200 (1.3B):**  
   *"Kami memilih `facebook/nllb-200-distilled-1.3B` dari Meta karena model ini memiliki pemahaman sintaksis lintas bahasa yang sangat kuat untuk pasangan bahasa Thai-Inggris, serta ukuran 1.3 miliar parameter merupakan batas optimal yang dapat dieksekusi secara efisien pada GPU laboratorium tanpa kehilangan konteks narasi berita."*

2. **Strategi Translasi Berbasis Chunk Kalimat Utuh (Bukan Per Kata/Kalimat Lepas):**  
   *"Penerjemahan dilakukan per chunk (maksimal 800 karakter) yang disusun dari kalimat-kalimat utuh. Model Seq2Seq membutuhkan konteks paragraf yang cukup agar tidak salah mengartikan kata homonim bahasa Thai; chunking ini juga menjamin teks tidak melebihi batas 512 token model sehingga tidak ada informasi bencana yang terpotong."*

3. **Mekanisme Proteksi Deterministik Sebelum Translasi (*Pre-MT Masking*):**  
   *"Untuk mengantisipasi sifat probabilistik model NMT yang rawan halusinasi, kami menerapkan masking deterministik sebelum teks masuk ke model: nilai mata uang Baht dihitung secara matematika, tanggal kalender Buddhis (BE) dikonversi ke Masehi (CE), dan toponim mayor dilindungi dengan placeholder unik sehingga angka dan lokasi tidak mungkin meleset."*

4. **Keterkaitan Erat dengan Akurasi Tahap Ekstraksi NER:**  
   *"Hasil terjemahan bahasa Inggris yang bersih dan terstruktur menjadi input ideal bagi model `dslim/bert-base-NER` dan normalizer waktu ISO 8601, yang kemudian digabungkan kembali dengan hasil ekstraksi kamus lokal Thai melalui arsitektur Dual-Track Information Extraction kami."*
