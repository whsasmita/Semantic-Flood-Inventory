# Dokumentasi Modul 5: Post-Processing & Normalisasi Semantik (temporal_normalizer.py & impact_cleaner.py)

---

## 1. Latar Belakang & Urgensi Kualitas Data

Berdasarkan audit hasil ekstraksi NLP/NER dari korpus berita bencana banjir di Thailand, ditemukan dua anomali kritis yang dapat merusak integritas basis data dan Knowledge Graph:
1. **Inkompletensi Temporal (`TIME`):**
   * Berita naratif kerap kali hanya menyebutkan tanggal dan bulan tanpa tahun eksplisit (misal: `"19 October"`), nama hari saja (misal: `"Saturday"`), atau kata relatif (misal: `"yesterday"`, `"next day"`). Jika disimpan langsung, data kehilangan koordinat kronologis historisnya.
2. **Ketidakakuratan & Halusinasi Dampak (`IMPACT` / `QUANTITY`):**
   * Nilai kuantitatif numerik sering kali salah dikategorikan (misal: angka kerugian mata uang *Baht* salah masuk ke kategori ketinggian air *meter*).
   * Angka-angka non-dampak seperti nomor darurat bencana (hotline DDPM `1784`, nomor polisi `191`), nomor rute jalan tol (*Highway 118*), atau tahun kalender murni (*2024*) secara keliru masuk sebagai jumlah korban.

**Tujuan Modul:** Menjadi gerbang kurasi (*post-processing gatekeeper*) yang memvalidasi, menormalisasi, dan mengklasifikasikan entitas sebelum diekspor ke basis data relasional dan RDF Knowledge Graph.

---

## 2. Diagram Alur Mesin Post-Processing

```mermaid
flowchart TD
    A["Raw Extracted Entities<br/>(LOC, TIME, QUANTITY dari NER)"] --> B["1. Temporal Normalizer Engine<br/>(temporal_normalizer.py)"]
    A --> C["2. Impact Cleaner & Anti-Hallucination<br/>(impact_cleaner.py)"]
    
    subgraph S1["Normalisasi Temporal"]
        B --> B1["Parsing Tanggal Publikasi Artikel (Anchor Date)"]
        B1 --> B2{"Apakah Format Waktu Lengkap?"}
        B2 -- "Hanya Hari (e.g. 'Saturday')" --> B3["Hitung Selisih Hari Mundur dari Publish Date"]
        B2 -- "Tanggal & Bulan (e.g. '19 Oct')" --> B4["Injeksi Tahun Publish Date + Validasi Kronologi"]
        B2 -- "Relatif ('yesterday'/'next day')" --> B5["Kalkulasi Delta Tanggal (+/- 1 Day)"]
        B3 --> B6["Format ISO-8601 Terstandar (YYYY-MM-DD)"]
        B4 --> B6
        B5 --> B6
    end
    
    subgraph S2["Pembersihan & Kategorisasi Dampak"]
        C --> C1["Filter Pola Noise & Halusinasi<br/>(Reject Hotline, Route No, Standalone Year)"]
        C1 --> C2["Ekstraksi Angka Numerik & Uji Batas Fisik<br/>(e.g. Max Water Depth <= 25m)"]
        C2 --> C3["Klasifikasi Ontologi 4 Pilar:<br/>HumanImpact | StructuralImpact | HydrologicalMetric | EconomicImpact"]
    end
    
    B6 --> D["Entitas Terstandarisasi Siap RDF Graph<br/>(clean_times, clean_impacts)"]
    C3 --> D
```

---

## 3. Sorotan Kode Kunci & Penjelasan Teknis

Implementasi modul ini berada pada berkas:
[`src/nlp/temporal_normalizer.py`](file:///D:/Developments/Project/Semantic-Flood-Inventory/src/nlp/temporal_normalizer.py) dan [`src/nlp/impact_cleaner.py`](file:///D:/Developments/Project/Semantic-Flood-Inventory/src/nlp/impact_cleaner.py)

### A. Algoritma Normalisasi Waktu Berbasis Tanggal Jangkar (*Anchor Date*)

```python
def normalize_temporal_entity(
    time_expr: str,
    anchor_date_str: Optional[str] = None,
    original_calendar: Optional[str] = None
) -> Dict[str, Any]:
    """
    Menormalisasi ekspresi temporal teks bebas menjadi format ISO-8601 (YYYY-MM-DD)
    dengan bersandar pada tanggal publikasi artikel (anchor date).
    """
    clean_expr = time_expr.strip()
    anchor_dt = parse_anchor_date(anchor_date_str) or datetime.now()

    # 1. Kasus Relatif: 'yesterday', 'today', 'next day'
    lower = clean_expr.lower()
    if 'yesterday' in lower:
        target_dt = anchor_dt - timedelta(days=1)
        return {"standardized_date": target_dt.strftime("%Y-%m-%d"), "confidence": "HIGH_RELATIVE"}
    elif 'today' in lower:
        return {"standardized_date": anchor_dt.strftime("%Y-%m-%d"), "confidence": "HIGH_ANCHOR"}

    # 2. Kasus Hari dalam Seminggu: 'Saturday', 'Monday'
    for day_name, day_idx in WEEKDAYS_MAP.items():
        if day_name in lower:
            # Mencari hari Sabtu terdekat sebelum tanggal rilis berita
            delta = (anchor_dt.weekday() - day_idx) % 7
            if delta == 0:
                delta = 7  # Asumsi merujuk ke minggu sebelumnya jika hari sama
            target_dt = anchor_dt - timedelta(days=delta)
            return {"standardized_date": target_dt.strftime("%Y-%m-%d"), "confidence": "INFERRED_WEEKDAY"}

    # 3. Kasus Tanggal Parsial: '19 October' (Tanpa Tahun)
    match_partial = re.search(r'(\d{1,2})\s+([a-zA-Z]+)', clean_expr)
    if match_partial:
        day = int(match_partial.group(1))
        month_name = match_partial.group(2).lower()
        if month_name in MONTHS_MAP:
            month = MONTHS_MAP[month_name]
            year = anchor_dt.year
            # Uji logika: jika tanggal melebihi tanggal rilis, fallback ke tahun sebelumnya
            candidate = datetime(year, month, day)
            if candidate > anchor_dt + timedelta(days=30):
                year -= 1
            return {"standardized_date": f"{year:04d}-{month:02d}-{day:02d}", "confidence": "INFERRED_YEAR"}

    return {"standardized_date": anchor_dt.strftime("%Y-%m-%d"), "confidence": "FALLBACK_ANCHOR"}
```

> **Penjelasan untuk Dosen:** Tanggal publikasi berita (*publish date*) adalah fakta tak terbantahkan (*ground truth anchor*). Dengan mengaitkan ekspresi temporal naratif ke tanggal publikasi, kita memecahkan ambiguitas waktu tanpa perlu menebak-nebak secara acak.

---

### B. Filter Pola Halusinasi & Noise Dampak

```python
REJECT_PATTERNS = [
    # Hotline darurat bencana Thailand
    r'\b(?:hotline|tel|call|phone)\b',
    r'\b(?:1784|191|199|1193|1155)\b',
    # Nomor rute jalan raya / marka KM
    r'\b(?:route|highway|road\s+no|km\s+marker)\s+\d+\b',
    # Nomor bab/pasal undang-undang atau laporan
    r'\b(?:section|article|clause|paragraph|item|vol)\.?\s+\d+\b',
    # Jam dalam hari yang menyerupai kuantitas (misal: 14.30)
    r'^\s*\d{1,2}[:.]\d{2}\s*(?:am|pm|hrs?)?\s*$',
]

# Rentang tahun kalender murni yang ditolak agar tidak dianggap sebagai jumlah orang
REJECT_YEAR_RANGES = [
    (1980, 2035),  # Common Era
    (2520, 2580),  # Buddhist Era
]
```

---

### C. Klasifikasi Ontologis Dampak 4 Pilar

Setiap dampak numerik dipetakan ke kelas ontologi RDF yang tepat:

```python
def classify_impact_ontology(raw_text: str, val: float) -> Optional[str]:
    """Mengklasifikasikan ekspresi dampak ke dalam 4 kelas ontologi spesifik."""
    lower = raw_text.lower()

    # 1. flood:HumanImpact (Korban jiwa, pengungsi, rumah tangga terdampak)
    if any(k in lower for k in HUMAN_KEYWORDS):
        return "HumanImpact"

    # 2. flood:HydrologicalMetric (Ketinggian air, debit air)
    if any(k in lower for k in HYDRO_KEYWORDS):
        # Physical Sanity Check: ketinggian air banjir di atas 25 meter ditolak sebagai anomali
        if val > 25.0 and ('meter' in lower or ' m' in lower):
            return None
        return "HydrologicalMetric"

    # 3. flood:StructuralImpact (Rumah rusak, jembatan putus, sawah terendam)
    if any(k in lower for k in STRUCTURAL_KEYWORDS):
        return "StructuralImpact"

    # 4. flood:EconomicImpact (Kerugian finansial Baht/USD)
    if any(k in lower for k in ECONOMIC_KEYWORDS):
        return "EconomicImpact"

    return "GeneralImpact"
```

---

## 4. Struktur Data Masukan & Keluaran

### Input Mentah dari Ekstraksi NER
```json
{
  "publish_date": "2024-10-20T08:00:00Z",
  "times": [
    { "word": "Saturday" },
    { "word": "19 October" }
  ],
  "quantities": [
    { "word": "1784" },
    { "word": "1.5 meters deep" },
    { "word": "500 households" },
    { "word": "50 million baht" }
  ]
]
```

### Output Terstandarisasi Pasca Post-Processing
```json
{
  "publish_date": "2024-10-20",
  "normalized_times": [
    {
      "raw_expression": "Saturday",
      "standardized_date": "2024-10-19",
      "confidence": "INFERRED_WEEKDAY",
      "calendar_system": "CommonEra"
    },
    {
      "raw_expression": "19 October",
      "standardized_date": "2024-10-19",
      "confidence": "INFERRED_YEAR",
      "calendar_system": "CommonEra"
    }
  ],
  "cleaned_impacts": [
    {
      "raw_expression": "1.5 meters deep",
      "quantity_value": 1.5,
      "unit": "meter",
      "impact_type": "HydrologicalMetric",
      "ontology_class": "flood:HydrologicalMetric"
    },
    {
      "raw_expression": "500 households",
      "quantity_value": 500,
      "unit": "household",
      "impact_type": "HumanImpact",
      "ontology_class": "flood:HumanImpact"
    },
    {
      "raw_expression": "50 million baht",
      "quantity_value": 50000000,
      "unit": "baht",
      "impact_type": "EconomicImpact",
      "ontology_class": "flood:EconomicImpact"
    }
  ]
}
```
*(Catatan: Nilai `"1784"` tereliminasi secara otomatis karena cocok dengan pola blacklist hotline).*

---

## 5. Poin Diskusi & Keunggulan Akademik untuk Dosen

1. **Jaminan Integritas Knowledge Graph (Zero-Garbage In):**
   * Knowledge Graph berbasis RDF OWL sangat sensitif terhadap data inkonsisten. Filter ini menjamin bahwa setiap triple yang masuk ke predikat `flood:hasImpact` dan `flood:hasTime` memiliki tipe data valid (`xsd:date`, `xsd:float`, `xsd:integer`).
2. **Uji Validitas Fisik (*Physical Sanity Check*):**
   * Bencana hidrologi memiliki batasan dunia nyata. Filter memastikan nilai seperti genangan air tidak tembus ratusan meter akibat salah baca satuan angka proyek.
3. **Penyelarasan Linimasa Kronologis:**
   * Memungkinkan analisis deret waktu (*time-series analysis*) dan *event ordering* di GraphDB tanpa adanya titik data kosong (*null timeline*).
