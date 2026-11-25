# PANDUAN KOMPREHENSIF ARSITEKTUR NLP, EKSTRAKSI ENTITAS, & DISAMBIGUASI PERAN SEMANTIK LOKASI
**Repositori:** `Semantic-Flood-Inventory`  
**Topik Khusus:** Alur Pemrosesan Teks Berita Bencana, Ekstraksi `LOC`-`TIME`-`IMPACT`, Normalisasi Temporal/Spasial, serta Disambiguasi Peran Semantik Lokasi (`FLOOD`, `EVACUATION`, `GENERAL`)  
**Tujuan Dokumen:** Bahan Materi Penguasaan Teknis untuk Seminar Hasil & Sidang Skripsi

---

## 1. Diagram Alur End-to-End Sistem

Berikut adalah representasi arsitektur pipa data (*pipeline*) mulai dari data mentah hasil *scraping* berita berbahasa Thai hingga menjadi *Knowledge Graph* terstruktur di Ontotext GraphDB:

```mermaid
flowchart TD
    %% Source
    RawData["1. Teks Berita Mentah (Thai)<br/>(Scraped News: Title & Content)"] --> Preprocess["2. Preprocessing & Chunking (cs_preprocessing.py)<br/>- Bersihkan karakter ilegal & boilerplate<br/>- Proteksi 36+ singkatan Thai (จ., อ., ต., ปภ., พ.ศ.)<br/>- Segmentasi kalimat PyThaiNLP<br/>- Chunking cerdas (maks. 800 karakter)"]
    
    %% Translation
    Preprocess --> MT["3. Machine Translation (NLLB-200)<br/>facebook/nllb-200-distilled-1.3B<br/>- Pre-MT: Ekspansi singkatan & hidrologi<br/>- tha_Thai -> eng_Latn<br/>- Output: dataset_translate_nllb.json"]
    
    %% Extraction
    MT --> NER["4. Ekstraksi Entitas Multi-Trek (Dual-Track NER)<br/>- LOC: Track 1 (Thai Gazetteer) + Track 2 (dslim/bert-base-NER)<br/>- TIME: Regex Bilingual + Konversi Buddhist Era (BE -> CE)<br/>- QUANTITY: Ekstraksi angka & metrik dampak bilingual"]
    
    %% Normalization & Cleaning
    NER --> Norm["5. Post-Processing & Normalisasi Khusus<br/>- temporal_normalizer.py: Anchor pub_date & format ISO 8601<br/>- impact_cleaner.py: Normalisasi skala (หมื่น->0,000) & kelas ontologi<br/>- geocoder.py: 5-Tier Geocoding (Cache 16k simpul + OSM) & Geofence"]
    
    %% Semantic Role Disambiguation
    Norm --> Disambig["6. Disambiguasi Peran Semantik Lokasi<br/>(_detect_sentence_semantic_role)<br/>Analisis Konteks Kalimat & Preposisi:<br/>• EVACUATION: Posko pengungsian / zona aman<br/>• FLOOD: Titik bencana / daerah tergenang<br/>• GENERAL: Asal relawan / instansi / wilayah non-terdampak"]
    
    %% Quality Gate
    Disambig --> Gate{"7. Completeness Quality Gate<br/>Apakah artikel memiliki:<br/>LOC >= 1 (WGS84)<br/>TIME >= 1 (ISO Date)<br/>IMPACT >= 1 (Kuantitatif)?"}
    
    %% Database and GraphDB
    Gate -->|Ya (39 Artikel)| PublishKG["8. Publikasi Knowledge Graph (GraphDB)<br/>- Bangun Triples RDF berstandar OWL<br/>- Pemetaan Predikat Semantik:<br/>  * flood:hasLocation_Flood<br/>  * flood:hasLocation_Evacuation<br/>  * flood:hasLocation_General<br/>- Status MySQL: PUBLISHED_TO_KG"]
    
    Gate -->|Tidak (11 Artikel)| HoldMySQL["9. Karantina Database (MySQL Only)<br/>- Data disimpan untuk perbaikan manual<br/>- Status MySQL: INCOMPLETE_ENTITIES<br/>- TIDAK mencemari GraphDB"]
```

---

## 2. Tahap Demi Tahap: Preprocessing & Translasi NLLB-200

### A. Preprocessing Teks Berita Thai (`src/preprocessing/cs_preprocessing.py`)
Teks berita Thai hasil web scraping mengandung banyak *noise* dan singkatan bertitik yang berbahaya bagi algoritma pemotong kalimat (*sentence tokenizer*). Jika titik pada singkatan seperti `จ.สงขลา` (Provinsi Songkhla) dipotong sembarangan, model translasi akan kehilangan konteks wilayah.

Langkah-langkah preprocessing:
1. **Pembersihan Noise & Karakter Ilegal:**
   Menghapus karakter nol-lebar (*zero-width space* `\u200B`), spasi non-breaking (`\u00A0`), dan teks boilerplate scraper (`บริษัทในเครือติดตาม`, `คลิกอ่านเพิ่มเติม`).
2. **Proteksi 36+ Singkatan Administratif & Instansi:**
   Mengganti titik singkatan dengan placeholder khusus sebelum tokenisasi kalimat:
   - Administratif: `จ.` $\rightarrow$ `__ABBR_PROV__`, `อ.` $\rightarrow$ `__ABBR_DIST__`, `ต.` $\rightarrow$ `__ABBR_SUBDIST__`.
   - Lembaga Bencana: `ปภ.` $\rightarrow$ `__ABBR_DDPM__`, `สทนช.` $\rightarrow$ `__ABBR_ONWR__`, `ชป.` $\rightarrow$ `__ABBR_RID__`.
   - Kalender & Waktu: `พ.ศ.` $\rightarrow$ `__ABBR_BE__`, `ค.ศ.` $\rightarrow$ `__ABBR_CE__`, serta singkatan 12 bulan (`ม.ค.` - `ธ.ค.`).
3. **Chunking Kalimat (Maksimal 800 Karakter):**
   Menggabungkan kalimat-kalimat utuh menjadi *chunk* tanpa memutus kata sambung gantung (*dangling connectives* seperti `ว่า`, `ได้แก่`, `โดย`, `ซึ่ง`, `และ`, `เนื่องจาก`).

### B. Translasi Berbasis NLLB-200 (`src/nlp/mt/nllb_processor.py`)
Menggunakan model *multilingual sequence-to-sequence* terdepan dari Meta: `facebook/nllb-200-distilled-1.3B` dengan kode bahasa FLORES-200: `tha_Thai` $\rightarrow$ `eng_Latn`.

#### Mengapa Ekspansi Istilah Dilakukan Sebelum Translasi?
Model NMT Barat sering berhalusinasi saat menemukan istilah hidrologi Thai yang jarang:
- Kata `น้ำป่าไหลหลาก` (banjir bandang) kerap diterjemahkan salah menjadi *"wildfires"* (kebakaran hutan).
- Kata `คลองลำเบ็ด` (Kanal Lam Bet di Phatthalung) dihalusinasi menjadi *"Ganges"* (Sungai Gangga di India).
- Singkatan `จ.สงขลา` diterjemahkan menjadi token rusak *"G. Songkhla"*.

Fungsi `expand_thai_abbreviations_for_mt()` melakukan perapian sebelum teks diserahkan ke NLLB:
```python
def expand_thai_abbreviations_for_mt(text: str) -> str:
    # 1. Ekspansi singkatan administratif agar NLLB mengenali entitas wilayah
    text = re.sub(r'(?:(?<=[\s\(\[\'\"\u0E00-\u0E7F])|^)จ\.([\u0E00-\u0E7F]+)', r' จังหวัด\1 ', text)
    text = re.sub(r'(?:(?<=[\s\(\[\'\"\u0E00-\u0E7F])|^)อ\.([\u0E00-\u0E7F]+)', r' อำเภอ\1 ', text)
    text = re.sub(r'(?:(?<=[\s\(\[\'\"\u0E00-\u0E7F])|^)ต\.([\u0E00-\u0E7F]+)', r' ตำบล\1 ', text)
    
    # 2. Disambiguasi istilah hidrologi & singkatan instansi pemerintah
    text = text.replace('น้ำป่าไหลหลาก', ' flash flood ')
    text = text.replace(' ปภ.', ' Department of Disaster Prevention and Mitigation (DDPM) ')
    text = text.replace('คลองลำเบ็ด', ' คลองลำเบ็ด (Lam Bet Canal) ')
    return text
```

#### Contoh Data Riil (Artikel #46 dari `dataset_translate_nllb.json`):
- **Judul Asli (Thai):**
  > `3 จว.ใต้ยังท่วม กระทบกว่า 4.8 หมื่นครัวเรือน ปภ.เตือน 11-16 ธ.ค. เฝ้าระวังฝนตกซ้ำ-น้ำหลาก`
- **Hasil Translasi NLLB-200 (English):**
  > `3 southern states also flooded Affected more than 4.8 thousand households Department of Disaster Prevention and Mitigation (DDPM) warns 11-16 December watch out for repeated rain-floods`

---

## 3. Ekstraksi Entitas & Normalisasi (`LOC`, `TIME`, `IMPACT`)

Sistem menerapkan prinsip **Dual-Track Information Extraction**: menggabungkan keunggulan ketelitian bahasa lokal (Thai Gazetteer) dengan kemampuan generalisasi model transformer bahasa Inggris (`dslim/bert-base-NER`).

### A. Ekstraksi Entitas Lokasi (`LOC`) & Geocoding
1. **Track 1 (Thai Gazetteer & Regex):**  
   Mendeteksi nama provinsi, distrik (*Amphoe*), sub-distrik (*Tambon*), desa (*Muban*), dan toponim hidrologi lokal langsung dari teks bahasa Thai.
2. **Track 2 (English BERT NER):**  
   Model `dslim/bert-base-NER` dijalankan pada teks hasil translasi bahasa Inggris dengan ambang batas *confidence score* $\ge 0.75$.
3. **Penyaringan Blacklist (`FORBIDDEN_NER_LOCS`):**  
   Menyaring kata-kata umum bahasa Inggris yang sering salah dikenali BERT sebagai lokasi (contoh: *"government"*, *"hospital"*, *"road"*), serta artifak halusinasi (contoh: *"Yangtze River"*, *"Great Wall"*).
4. **Track 3 (Dual-Track Fusion):**  
   Menyatukan entitas dari Track 1 dan Track 2 ke dalam struktur simpul hierarkis (*administrative containment*).
5. **5-Tier Geocoding Engine (`src/geocoder/geocoder.py`):**  
   Mencari koordinat geografis (WGS84) menggunakan cache lokal berkecepatan tinggi (16.522 entitas wilayah Thailand) dengan fallback ke OpenStreetMap Nominatim:
   - Level 1: `EXACT_HIERARCHICAL` (Desa/Jalan dalam distrik & provinsi yang cocok).
   - Level 2: `VILLAGE_SUBDISTRICT` (Pusat kelurahan/desa).
   - Level 3: `DISTRICT_CENTROID` (Sentroid kantor distrik).
   - Level 4: `PROVINCE_CENTROID` (Sentroid ibu kota provinsi).
   - Level 5: `REGIONAL_BASIN` (Cekungan sungai/wilayah regional).
   - Dilengkapi *Geofence Validation* (koordinat wajib berada di wilayah Thailand: Lat $5.5^\circ - 20.5^\circ$, Lng $97.0^\circ - 106.0^\circ$).

### B. Ekstraksi & Normalisasi Waktu (`TIME`)
Diekstrak menggunakan pola ekspresi reguler akademik dan dinormalisasi oleh `src/nlp/temporal_normalizer.py`:
1. **Konversi Kalender Buddhist Era (BE $\rightarrow$ CE):**
   Thailand menggunakan kalender Buddhis yang berselisih 543 tahun dari kalender Masehi.
   $$\text{Tahun Masehi (CE)} = \text{Tahun Buddhis (BE)} - 543$$
   Contoh: Tahun `2567 BE` dikonversi otomatis menjadi `2024 CE`.
2. **Anchor Date Fallback:**
   Jika berita menyebutkan ekspresi relatif seperti *"yesterday"*, *"this afternoon"*, atau *"11-16 December"* tanpa menyebutkan tahun, sistem menggunakan tanggal publikasi berita (`publish_date`) sebagai jangkar konteks kalender.
3. **Standarisasi ISO 8601:**
   Format akhir disimpan dalam standar `YYYY-MM-DD` (contoh: `2024-12-12`).

### C. Ekstraksi & Normalisasi Dampak Bencana (`IMPACT`)
Dibersihkan oleh modul `src/nlp/impact_cleaner.py`:
1. **Normalisasi Angka & Pengali Bahasa Thai:**
   Kata Thai `หมื่น` (puluh ribu / $10^4$) dan `แสน` (ratus ribu / $10^5$) dikonversi ke nilai numerik presisi.  
   Contoh: `4.8 หมื่นครัวเรือน` / `4.8 thousand households` $\rightarrow$ `quantity_value: 48000`, `unit: household`.
2. **Pemetaan ke Kelas Ontologi Bencana:**
   - `HumanImpact`: Korban jiwa (`dead`, `injured`), orang hilang (`missing`), korban terdampak (`affected_people`).
   - `StructuralImpact`: Rumah terendam (`households`, `houses`), sekolah, jembatan putus, jalan rusak.
   - `HydrologicalMetric`: Ketinggian air (`water_level` dalam meter/sentimeter), debit limpasan (`cubic_meter_per_second`).
   - `EconomicImpact`: Kerugian finansial (Baht/USD).

---

## 4. Disambiguasi Peran Semantik Lokasi (`FLOOD`, `EVACUATION`, `GENERAL`)
### **(Fokus Jawaban untuk Pertanyaan Dosen Pembimbing)**

### A. Skenario Uji Kasus Dosen
> *"Misal Daerah A terkena banjir, lalu ada relawan dari Daerah B menolong evakuasi korban dan mengungsikannya ke Daerah C. Apakah Daerah B dan C terdata sebagai lokasi banjir atau apa? Bagaimana sistem membedakannya?"*

### B. Jawaban Konseptual & Arsitektural
**Tidak semua lokasi yang disebut dalam teks berita dicatat sebagai titik bencana banjir.**  
Sistem menerapkan **Disambiguasi Peran Semantik Berbasis Konteks Kalimat (*Sentence-Level Semantic Role Disambiguation*)** melalui fungsi `_detect_sentence_semantic_role()` di `src/nlp_service/processor.py`.

Sistem mengklasifikasikan setiap lokasi ke dalam salah satu dari 3 peran semantik:
1. **`FLOOD` (Daerah A):**  
   Titik genangan atau wilayah yang mengalami bencana banjir secara langsung.
2. **`EVACUATION` (Daerah C):**  
   Fasilitas penampungan aman, pusat evakuasi, posko pengungsian, atau lokasi tujuan pemindahan korban.
3. **`GENERAL` (Daerah B):**  
   Daerah asal bantuan/relawan, pangkalan keberangkatan logistik, markas komando pusat, atau entitas wilayah administratif yang tidak terendam banjir.

---

### C. Logika Algoritma & Cuplikan Kode Aktual

Sistem menganalisis kalimat tempat nama lokasi ditemukan (*co-occurrence context*), memeriksa keberadaan kata kunci petunjuk (*semantic cues*), serta menghitung jarak posisi karakter (*character window proximity*):

```mermaid
flowchart TD
    Start["Lokasi Terdeteksi (Misal: 'Daerah A', 'Daerah B', 'Daerah C')"] --> CheckSent["Ambil Kalimat Tempat Lokasi Berada (Thai & English)"]
    
    CheckSent --> Step1{"Apakah ada kata kunci EVAKUASI?<br/>(ศูนย์พักพิง, จุดอพยพ, safe shelter, relocated to)<br/>ATAU dekat kata 'อพยพ' (jarak <= 40 karakter)?"}
    Step1 -->|Ya| RoleEvac["Peran: EVACUATION (Daerah C)<br/>Predikat RDF: flood:hasLocation_Evacuation"]
    
    Step1 -->|Tidak| Step2{"Apakah didahului preposisi ASAL BANTUAN?<br/>('จาก', 'มาจาก', 'from', 'volunteers from')<br/>(jarak <= 15 karakter)?"}
    Step2 -->|Ya| RoleGeneral["Peran: GENERAL (Daerah B)<br/>Predikat RDF: flood:hasLocation_General"]
    
    Step2 -->|Tidak| Step3{"Apakah ada kata kunci BENCANA BANJIR?<br/>(น้ำท่วม, จมน้ำ, เอ่อล้น, flash flood, submerged, inundated)?"}
    Step3 -->|Ya| RoleFlood["Peran: FLOOD (Daerah A)<br/>Predikat RDF: flood:hasLocation_Flood"]
    
    Step3 -->|Tidak| RoleFallback["Fallback: GENERAL<br/>Predikat RDF: flood:hasLocation_General"]
```

#### Cuplikan Kode Inti dari `src/nlp_service/processor.py`:
```python
ORIGIN_KEYWORDS_TH = ['จาก', 'เดินทางมาจาก', 'มาจาก', 'ส่งมาจาก']
ORIGIN_KEYWORDS_EN = ['from', 'originating from', 'volunteers from', 'relief from', 'deployed from']

EXTENDED_EVAC_KEYWORDS_TH = ['ศูนย์พักพิง', 'จุดอพยพ', 'พื้นที่ปลอดภัย', 'ย้ายไปที่']
EXTENDED_EVAC_KEYWORDS_EN = ['safe shelter', 'evacuation center', 'shelter facility', 'relocated to']

EXTENDED_FLOOD_KEYWORDS_TH = ['น้ำท่วม', 'จมน้ำ', 'เอ่อล้น', 'ระดับน้ำสูง', 'น้ำป่าไหลหลาก', 'จมบาดาล']
EXTENDED_FLOOD_KEYWORDS_EN = ['flood', 'flooded', 'flooding', 'inundated', 'submerged', 'water level', 'overflow']

def _detect_sentence_semantic_role(node: dict, sentences_th: list[str], sentences_en: list[str]) -> str:
    name_th = node.get("text_th", "")
    name_en = node.get("text_en", "")
    has_evac_cue = False
    has_flood_cue = False
    is_origin_cue = False

    # 1. Pindai dalam teks bahasa Thai
    if name_th and sentences_th:
        for s in sentences_th:
            if name_th in s:
                pos_loc = s.find(name_th)
                
                # Cek apakah ini posko pengungsian / tempat aman
                if any(kw in s for kw in EXTENDED_EVAC_KEYWORDS_TH):
                    has_evac_cue = True
                elif 'อพยพ' in s:
                    pos_evac = s.find('อพยพ')
                    if abs(pos_loc - pos_evac) <= 40:  # Batas kedekatan karakter
                        has_evac_cue = True

                # Cek apakah ini daerah asal relawan / pengirim bantuan
                for okw in ORIGIN_KEYWORDS_TH:
                    pos_origin = s.find(okw)
                    if pos_origin != -1 and 0 <= (pos_loc - (pos_origin + len(okw))) <= 15:
                        is_origin_cue = True
                        break

                # Cek apakah ini daerah tergenang banjir
                if any(kw in s for kw in EXTENDED_FLOOD_KEYWORDS_TH):
                    has_flood_cue = True

    # 2. Pindai dalam teks bahasa Inggris (Cross-lingual Verification)
    if not (has_evac_cue and has_flood_cue) and name_en and sentences_en:
        for s in sentences_en:
            m_loc = re.search(rf'\b{re.escape(name_en)}\b', s, re.IGNORECASE)
            if m_loc:
                if any(re.search(rf'\b{re.escape(kw)}\b', s, re.IGNORECASE) for kw in EXTENDED_EVAC_KEYWORDS_EN):
                    has_evac_cue = True
                for okw in ORIGIN_KEYWORDS_EN:
                    if re.search(rf'\b{re.escape(okw)}\s+{re.escape(name_en)}\b', s, re.IGNORECASE):
                        is_origin_cue = True
                        break
                if any(re.search(rf'\b{re.escape(kw)}\b', s, re.IGNORECASE) for kw in EXTENDED_FLOOD_KEYWORDS_EN):
                    has_flood_cue = True

    # 3. Hirarki Penentuan Keputusan (Decision Priority)
    if has_evac_cue:
        return "EVACUATION"
    if is_origin_cue and not has_evac_cue:
        return "GENERAL"
    if has_flood_cue:
        return "FLOOD"
    return "GENERAL"
```

---

### D. Pemetaan ke Predikat Ontologi RDF GraphDB

Hasil klasifikasi semantik di atas dipetakan langsung ke predikat ontologi OWL/RDF saat membangun *triples* Knowledge Graph:

```turtle
# 1. Lokasi Titik Bencana (FLOOD) - Contoh: Hat Yai District
res:event_47 flood:hasLocation_Flood res:loc_hat_yai_district .
res:loc_hat_yai_district a flood:District ;
    rdfs:label "Hat Yai District" ;
    geo:lat "7.00746"^^xsd:double ;
    geo:long "100.46898"^^xsd:double .

# 2. Lokasi Posko Pengungsian Aman (EVACUATION) - Contoh: Sala Lung Thong Village
res:event_47 flood:hasLocation_Evacuation res:loc_sala_lung_thong_village .
res:loc_sala_lung_thong_village a flood:Village ;
    rdfs:label "Sala Lung Thong Village" ;
    flood:category "SHELTER_FACILITY" ;
    geo:lat "6.94025"^^xsd:double ;
    geo:long "100.38540"^^xsd:double .

# 3. Lokasi Asal Bantuan / Non-Bencana (GENERAL) - Contoh: Bangkok
res:event_50 flood:hasLocation_General res:loc_thailand .
res:loc_thailand a flood:GeneralLocation ;
    rdfs:label "Thailand (Bank of Thailand HQ, Bangkok)" .
```

---

## 5. Completeness Quality Gate Sebelum Publikasi

Knowledge Graph memerlukan integritas data yang tinggi agar kueri inferensi dan SPARQL tidak menghasilkan kekosongan data (*null/dangling triplets*). Oleh karena itu, diterapkan **Completeness Quality Gate**:

$$\text{Status} = \begin{cases} \text{PUBLISHED\_TO\_KG}, & \text{jika } N(\text{LOC}) \ge 1 \land N(\text{TIME}) \ge 1 \land N(\text{IMPACT}) \ge 1 \\ \text{INCOMPLETE\_ENTITIES}, & \text{lainnya} \end{cases}$$

### Rekapitulasi pada 50 Data Artikel Aktual:
- **`PUBLISHED_TO_KG` (39 Artikel / 78.0%):**  
  Memiliki ketiga entitas inti lengkap, dibangun menjadi 6.413 *statements* di GraphDB.
- **`INCOMPLETE_ENTITIES` (11 Artikel / 22.0%):**  
  Artikel seperti #3, #6, #8, #10 kehilangan metrik `IMPACT` kuantitatif pada teks aslinya, sehingga ditahan di database MySQL dan tidak dimasukkan ke GraphDB untuk menjaga kemurnian ontologi.

---

## 6. Ringkasan Poin Kunci untuk Menjawab Ujian / Sidang

| Pertanyaan Dosen Penguji | Poin Jawaban Kunci Skripsi |
| :--- | :--- |
| **"Bagaimana teks Thai diproses sebelum diekstrak?"** | Dilakukan pembersihan karakter ilegal, proteksi 36+ singkatan bertitik agar *sentence tokenizer* tidak memotong kalimat di tengah singkatan, ekspansi singkatan administratif dan istilah hidrologi sebelum translasi NLLB-200 untuk mencegah halusinasi. |
| **"Mengapa menggunakan NLLB-200 dan dslim/BERT?"** | NLLB-200 (1.3B) sangat akurat menerjemahkan konteks berita Thai ke bahasa Inggris. `dslim/bert-base-NER` memiliki performa F1 tinggi untuk entitas `LOC` bahasa Inggris, yang kemudian digabungkan dengan *Thai Gazetteer* lokal (*Dual-Track Information Extraction*). |
| **"Bagaimana sistem membedakan daerah banjir, pengungsian, dan asal relawan?"** | Sistem tidak mengasumsikan semua lokasi adalah banjir. Melalui fungsi `_detect_sentence_semantic_role()`, sistem menganalisis jendela konteks kalimat: petunjuk evakuasi $\rightarrow$ `EVACUATION`, preposisi asal (*from/volunteers from*) $\rightarrow$ `GENERAL`, dan petunjuk genangan $\rightarrow$ `FLOOD`. |
| **"Bagaimana hasil peran semantik itu disimpan di Knowledge Graph?"** | Dipetakan ke predikat ontologi terpisah: `flood:hasLocation_Flood`, `flood:hasLocation_Evacuation`, dan `flood:hasLocation_General`, sehingga kueri spasial dan visualisasi peta GIS dapat membedakan marker merah (bahaya) dan hijau (posko aman). |
