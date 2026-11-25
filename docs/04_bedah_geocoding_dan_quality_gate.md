# 🌐 Bedah Geocoding, Validasi/Karantina Entitas, & Completeness Quality Gate Menuju GraphDB

> **Kategori:** Dokumentasi Teknis Sistem / Geospatial Semantic Engineering  
> **Repositori:** `Semantic-Flood-Inventory`  
> **Modul Utama:** `src/geocoder/geocoder.py`, `pipeline_master_reset_and_sync_50.py`, `src/ontology/build_rdf_graph.py`, `src/nlp_service/processor.py`  
> **Target Pengguna:** Pengembang, Peneliti, & Dewan Penguji Sidang Skripsi  

---

## 📌 Daftar Isi
1. [Prinsip Arsitektur: Mengapa Data Tidak Lengkap Ditahan di MySQL?](#1-prinsip-arsitektur-mengapa-data-tidak-lengkap-ditahan-di-mysql)
2. [Alur End-to-End: Dari Ekstraksi Mentah Menuju GraphDB](#2-alur-end-to-end-dari-ekstraksi-mentah-menuju-graphdb)
3. [Bedah Mekanisme Geocoding & Geofencing WGS84](#3-bedah-mekanisme-geocoding--geofencing-wgs84)
   - [3.1 Hierarki Pencarian 5-Tier](#31-hierarki-pencarian-5-tier)
   - [3.2 Normalisasi Nama & Stripping Afiks Administratif](#32-normalisasi-nama--stripping-afiks-administratif)
   - [3.3 Mekanisme Cache & Rate Limiting Nominatim](#33-mekanisme-cache--rate-limiting-nominatim)
   - [3.4 Geofencing Koordinat Thailand & Filter Entitas Asing](#34-geofencing-koordinat-thailand--filter-entitas-asing)
4. [Completeness Quality Gate (Filter Ontologis Triple)](#4-completeness-quality-gate-filter-ontologis-triple)
   - [4.1 Formulasi Kelulusan Quality Gate](#41-formulasi-kelulusan-quality-gate)
   - [4.2 Mengapa `N(IMPACT) >= 1` Menjadi Penahan Terbesar?](#42-mengapa-nimpact--1-menjadi-penahan-terbesar)
   - [4.3 Bahaya Semantik Dangling Nodes & False Hazard](#43-bahaya-semantik-dangling-nodes--false-hazard)
5. [Cuplikan Kode Aktual Implementasi](#5-cuplikan-kode-aktual-implementasi)
   - [5.1 Geofencing & 5-Tier Query di `geocoder.py`](#51-geofencing--5-tier-query-di-geocoderpy)
   - [5.2 Evaluasi Quality Gate di `pipeline_master_reset_and_sync_50.py`](#52-evaluasi-quality-gate-di-pipeline_master_reset_and_sync_50py)
6. [Studi Kasus Empiris 50 Artikel (Lolos vs Dikarantina)](#6-studi-kasus-empiris-50-artikel-lolos-vs-dikarantina)
   - [Kasus 1: Artikel #46 (Lolos Sempurna ke GraphDB)](#kasus-1-artikel-46-lolos-sempurna-ke-graphdb)
   - [Kasus 2: Artikel #30 (Dikarantina karena Dampak Bersih/Noise Filter)](#kasus-2-artikel-30-dikarantina-karena-dampak-bersihnoise-filter)
   - [Kasus 3: Artikel #3 (Dikarantina karena Entitas Asing & Dampak Nihil)](#kasus-3-artikel-3-dikarantina-karena-entitas-asing--dampak-nihil)
   - [Kasus 4: Artikel #44 (Dikarantina karena Tidak Memiliki Entitas Lokasi)](#kasus-4-artikel-44-dikarantina-karena-tidak-memiliki-entitas-lokasi)
7. [Tabel Komparasi 11 Artikel Berstatus `INCOMPLETE_ENTITIES`](#7-tabel-komparasi-11-artikel-berstatus-incomplete_entities)
8. [Panduan Jawaban Praktis untuk Sidang Skripsi](#8-panduan-jawaban-praktis-untuk-sidang-skripsi)

---

## 1. Prinsip Arsitektur: Mengapa Data Tidak Lengkap Ditahan di MySQL?

Dalam rekayasa *Semantic Web* dan *Knowledge Graph*, ada dikotomi fundamental antara basis data relasional (MySQL) dan basis data graf/triplestore (Ontotext GraphDB):

| Aspek | MySQL (`flood_inventory_db`) | Ontotext GraphDB (`flood-events-db`) |
| :--- | :--- | :--- |
| **Peran Sistem** | *System of Record & Staging Storage* | *System of Truth & Semantic Reasoning* |
| **Sifat Data** | Menyimpan seluruh data historis, data mentah NLP, log audit, entitas berstatus `PENDING`, `APPROVED`, maupun `REJECTED`. | Hanya memuat graf pengetahuan yang terverifikasi, lengkap, dan siap dianalisis melalui inferensi OWL & query SPARQL. |
| **Toleransi Nilai Null** | Mentolerir nilai `NULL` (misal kolom `lat`, `lng`, atau metrik dampak yang belum terlacak). | **Zero Tolerance** terhadap *dangling relations* yang merusak integritas ontologi. |
| **Status Artikel** | `SCRAPED`, `PROCESSED`, `INCOMPLETE_ENTITIES`, `PUBLISHED_TO_KG`. | Hanya instans yang berasal dari artikel `PUBLISHED_TO_KG`. |

> [!IMPORTANT]
> **Keputusan Desain Kritis:**  
> Menahan artikel yang tidak memiliki kelengkapan triple ontologis (`LOC` + `TIME` + `IMPACT`) di MySQL dengan status `INCOMPLETE_ENTITIES` adalah bentuk penerapan prinsip **High Precision & Data Integrity**. Sistem **tidak boleh** memaksakan artikel berita peringatan dini atau artikel koordinasi administratif tanpa data kuantitatif korban/kerusakan masuk ke Knowledge Graph, karena akan memicu titik banjir palsu (*false positive hazard*) pada visualisasi peta spasial.

---

## 2. Alur End-to-End: Dari Ekstraksi Mentah Menuju GraphDB

Berikut adalah diagram alur komprehensif mulai dari entitas lokasi mentah diekstrak hingga keputusan akhir apakah artikel dipublikasikan ke Ontotext GraphDB atau dikarantina di MySQL:

```mermaid
flowchart TD
    subgraph STAGE_EXTRACT["1. Kandidat Entitas Mentah"]
        RAW_LOC["Entitas Lokasi (LOC)<br/>(Dual-Track: Thai Gazetteer + BERT)"]
        RAW_TIME["Entitas Waktu (TIME)<br/>(Regex + Temporal Normalizer)"]
        RAW_IMP["Entitas Dampak (IMPACT)<br/>(Keyword Matching + Impact Cleaner)"]
    end

    subgraph STAGE_GEO["2. Geocoding & Geofencing Engine"]
        NORM["Normalisasi Toponim<br/>(Strip Afiks: Tambon, Amphoe, Wat)"]
        CACHE{"Cek Cache Lokal?<br/>(geocode_cache.json)"}
        TIER1["Tier 1: Exact Hierarchical Query<br/>(Village/POI + District + Province)"]
        TIER2["Tier 2: Thai Script Query"]
        TIER3["Tier 3: Raw Path Fallback"]
        TIER4["Tier 4: District Fallback"]
        TIER5["Tier 5: Province Centroid (Offline)"]
        OSM["OpenStreetMap / Nominatim API<br/>(RateLimiter: 1.1s delay)"]
        GEOFENCE{"Geofence WGS84 Thailand?<br/>Lat: 5.61 - 20.46<br/>Lng: 97.34 - 105.64"}
        LOC_OK["Koordinat Valid<br/>lat, lng != NULL"]
        LOC_REJ["Status: REJECTED<br/>(NULL_COORDINATES / FOREIGN_TOPONYM)"]
    end

    subgraph STAGE_MYSQL["3. Penampungan Staging MySQL"]
        TBL_ART["Tabel articles<br/>(status: PROCESSED)"]
        TBL_LOC["Tabel article_locations<br/>(valid vs rejected)"]
        TBL_IMP["Tabel article_impacts<br/>(valid vs rejected)"]
        TBL_TIME["Tabel article_times<br/>(normalized ISO 8601)"]
    end

    subgraph STAGE_GATE["4. Completeness Quality Gate"]
        CHECK{"Evaluasi Kriteria Triple:<br/>N(Valid LOC) >= 1 &&<br/>(N(TIME) >= 1 || publish_date) &&<br/>N(Valid IMPACT) >= 1 ?"}
        PASS["Status: PUBLISHED_TO_KG<br/>(Lolos Gate: 39 Artikel)"]
        HOLD["Status: INCOMPLETE_ENTITIES<br/>(Dikarantina: 11 Artikel)"]
    end

    subgraph STAGE_OUTPUT["5. Percabangan Target Publikasi"]
        RDF_BUILD["Generator Turtle (.ttl)<br/>(Prefixes: flood, res, geo, xsd)"]
        GRAPHDB["Ontotext GraphDB<br/>Repository: flood-events-db<br/>(6.413 Triples Aktif)"]
        MYSQL_STAY["Tetap Tersimpan di MySQL<br/>(Audit Trail & Investigasi Sidang)"]
    end

    RAW_LOC --> NORM --> CACHE
    CACHE -- Hit --> GEOFENCE
    CACHE -- Miss --> TIER1 --> OSM
    OSM -- Gagal --> TIER2 --> OSM
    OSM -- Gagal --> TIER3 --> OSM
    OSM -- Gagal --> TIER4 --> OSM
    OSM -- Gagal --> TIER5
    OSM & TIER5 --> GEOFENCE
    GEOFENCE -- Ya --> LOC_OK
    GEOFENCE -- Tidak --> LOC_REJ

    LOC_OK --> TBL_LOC
    LOC_REJ --> TBL_LOC
    RAW_TIME --> TBL_TIME
    RAW_IMP --> TBL_IMP
    TBL_ART & TBL_LOC & TBL_IMP & TBL_TIME --> CHECK

    CHECK -- Lolos --> PASS --> RDF_BUILD --> GRAPHDB
    CHECK -- Tidak Lolos --> HOLD --> MYSQL_STAY
```

---

## 3. Bedah Mekanisme Geocoding & Geofencing WGS84

Implementasi resolusi toponim dan geocoding berada di berkas [`src/geocoder/geocoder.py`](file:///D:/Developments/Project/Semantic-Flood-Inventory/src/geocoder/geocoder.py). Sistem menerapkan arsitektur *fault-tolerant* dengan toleransi tinggi terhadap kegagalan jaringan eksternal dan variasi ejaan.

### 3.1 Hierarki Pencarian 5-Tier
Setiap entitas lokasi dievaluasi menggunakan fungsi `build_hierarchical_candidate_queries()` yang menghasilkan kandidat query terurut berdasarkan tingkat keyakinan (*confidence score*):

| Tier | Strategi Query | Contoh Query String | Nilai Confidence |
| :---: | :--- | :--- | :---: |
| **Tier 1** | *Exact Point Hierarchical Query* | `Sala Lung Thong, Hat Yai, Songkhla, Thailand` | **1.00** |
| **Tier 2** | *Thai Script Hierarchical Query* | `ศาลาลุงทอง, หาดใหญ่, สงขลา, ประเทศไทย` | **0.90** |
| **Tier 3** | *Direct Raw Path String* | `Hat Yai, Songkhla, Thailand` | **0.85** |
| **Tier 4** | *District / Amphoe Fallback* | `Amphoe Hat Yai, Songkhla, Thailand` | **0.70** |
| **Tier 5** | *Provincial Centroid Fallback* | `Songkhla, Thailand` | **0.50** |

Jika seluruh panggilan online ke Nominatim OpenStreetMap mengalami kegagalan atau timeout, sistem beralih ke **Tier 5 Offline Fallback** menggunakan basis data lokal 77 centroid provinsi Thailand ([src/geocoder/province_centroids.json](file:///D:/Developments/Project/Semantic-Flood-Inventory/src/geocoder/province_centroids.json)), memastikan titik administratif level provinsi tidak pernah menghasilkan koordinat kosong.

### 3.2 Normalisasi Nama & Stripping Afiks Administratif
Mesin pencari seperti OpenStreetMap kerap gagal mencocokkan nama jika toponim memuat gelar afiks yang tidak konsisten. Fungsi `strip_admin_affixes()` membersihkan imbuhan administratif bilingual:
* **Afiks Bahasa Inggris:** Menghapus akhiran (*Suffixes*) `Province`, `District`, `Subdistrict`, `Village`, `Municipality`, `River`, `Canal`, serta awalan (*Prefixes*) `Amphoe`, `Tambon`, `Muban`, `Changwat`, `Khlong`.
* **Afiks Bahasa Thai:** Menghapus awalan `จังหวัด`, `จ.`, `อำเภอ`, `อ.`, `ตำบล`, `ต.`, `หมู่บ้าน`, `ม.`, `แม่น้ำ`, `คลอง`.
* **Variasi Transliterasi:** Menangani ejaan ganda umum Thailand seperti *Muang* $\leftrightarrow$ *Mueang*, serta tanda hubung (*Mae-Sai* $\leftrightarrow$ *Mae Sai*).

### 3.3 Mekanisme Cache & Rate Limiting Nominatim
Untuk mematuhi kebijakan penggunaan *OpenStreetMap Nominatim Usage Policy* dan mempercepat eksekusi batch:
1. **RateLimiter:** Diberikan batas delay minimum **1,1 detik per request** (`min_delay_seconds=1.1`, `max_retries=3`).
2. **Double-Key Cache:** Koordinat disimpan di [`data/processed/geocoder/geocode_cache.json`](file:///D:/Developments/Project/Semantic-Flood-Inventory/data/processed/geocoder/geocode_cache.json) dengan dua kunci: berdasarkan `node_id` entitas dan berdasarkan string query yang dinormalisasi `q:<query_string>`.
3. **Invalidasi Cache Otomatis:** Jika entitas di dalam cache memiliki koordinat lama yang berada di luar batas Thailand (*Out-of-Bounds*), cache untuk node tersebut otomatis dibatalkan (*invalidated*) dan dicari ulang.

### 3.4 Geofencing Koordinat Thailand & Filter Entitas Asing
Sistem menerapkan batasan koordinat tegas (*Bounding Box Geofence*) untuk wilayah kedaulatan Thailand:

$$\text{Latitude} \in [5.61^\circ\text{N}, 20.46^\circ\text{N}], \quad \text{Longitude} \in [97.34^\circ\text{E}, 105.64^\circ\text{E}]$$

Fungsi `is_within_thailand_bounds(lat, lng)` memvalidasi setiap titik yang dikembalikan geocoder:
1. **Koordinat Melenceng / Luar Negeri:** Jika koordinat berada di luar kotak pembatas, koordinat ditolak (*OOB Rejected*) dan status validasi diubah menjadi `REJECTED` dengan alasan `FOREIGN_TOPONYM_REJECTED` atau `NULL_COORDINATES`.
2. **Foreign Toponym Guard (`KNOWN_FOREIGN_TOPONYMS`):** Lokasi internasional seperti *Hunan*, *Zhejiang*, *Guangdong*, *Taiwan*, *Sri Lanka*, *Netherlands*, dll., dicegah agar tidak digabungkan secara salah dengan string `", Thailand"`.

> [!NOTE]
> Dari 50 artikel dalam database, tercatat **81 lokasi ditolak (`REJECTED`)**:
> - **61 lokasi** berstatus `NULL_COORDINATES` (nama generik seperti *Ram Bet Canal*, *Drainage Basin*, atau frasa gabungan yang tidak ditemukan titik pastinya).
> - **20 lokasi** berstatus `FOREIGN_TOPONYM_REJECTED` (toponim luar negeri seperti *Hunan*, *Jiangsu*, *Arequipa*, *Netherlands*, yang berhasil dideteksi dan dicegah agar tidak mencemari peta Thailand).

---

## 4. Completeness Quality Gate (Filter Ontologis Triple)

### 4.1 Formulasi Kelulusan Quality Gate
Tahap ini diimplementasikan pada skrip master reset dan sinkronisasi ([pipeline_master_reset_and_sync_50.py](file:///D:/Developments/Project/Semantic-Flood-Inventory/pipeline_master_reset_and_sync_50.py#L350-L405)). Suatu artikel $A_i$ dinyatakan **LOLOS (`PUBLISHED_TO_KG`)** dan dipublikasikan ke GraphDB jika dan hanya jika memenuhi ketiga kondisi keharusan (*necessary conditions*):

$$\text{Status}(A_i) = \begin{cases} 
\text{PUBLISHED\_TO\_KG}, & \text{jika } N(\text{LOC}_{\text{valid}}) \ge 1 \ \land \ [N(\text{TIME}) \ge 1 \lor \text{PublishDate} \ne \emptyset] \ \land \ N(\text{IMPACT}_{\text{valid}}) \ge 1 \\
\text{INCOMPLETE\_ENTITIES}, & \text{lainnya}
\end{cases}$$

Di mana:
* $N(\text{LOC}_{\text{valid}})$ adalah jumlah lokasi berstatus `validation_status != 'REJECTED'` dan memiliki `lat IS NOT NULL` serta `lng IS NOT NULL`.
* $N(\text{IMPACT}_{\text{valid}})$ adalah jumlah entitas dampak berstatus `validation_status != 'REJECTED'`.

### 4.2 Mengapa `N(IMPACT) >= 1` Menjadi Penahan Terbesar?
Berdasarkan audit aktual pada database `semantic_flood_db`:
* Total artikel yang **LOLOS** ke GraphDB: **39 artikel** (78%).
* Total artikel yang **DITAHAN** di MySQL: **11 artikel** (22%).
* **10 dari 11 artikel** tertahan murni karena $N(\text{IMPACT}) = 0$.

Hal ini membuktikan efektivitas modul pembersih `impact_cleaner.py`. Pada artikel-artikel peringatan cuaca, artikel koordinasi politik, atau panduan rekayasa lalu lintas:
* Angka hotline darurat `1784`, angka nomor jalan `Rama 2`, persentase debit air waduk `85%`, atau angka target anggaran berhasil disaring sebagai *noise*.
* Akibatnya, artikel tersebut **tidak memiliki metrik dampak korban/kerusakan riil**, sehingga secara otomatis dikarantina dan tidak diizinkan masuk ke GraphDB.

### 4.3 Bahaya Semantik Dangling Nodes & False Hazard
Mengapa sistem tidak mengizinkan artikel tanpa dampak masuk ke GraphDB dengan nilai dampak `0` atau `null`?
1. **Pencegahan *Dangling Nodes* pada Graf:**  
   Dalam ontologi RDF bencana (`flood-events-db`), sebuah kejadian banjir (`res:event_{id}`) dimodelkan memiliki relasi objektif ke lokasi (`flood:hasLocation_Flood`), waktu (`flood:hasTime`), dan dampak (`flood:hasImpact_Casualty`, `flood:hasImpact_Damage`). Jika entitas dampak tidak ada, relasi ontologi menjadi rumpang (*dangling/incomplete ontology path*), yang merusak skema inferensi SPARQL.
2. **Pencegahan *False Hazard Warning* pada Web GIS:**  
   Pada tampilan peta `sfi-frontend`, setiap marker yang di-query dari SPARQL merepresentasikan kejadian banjir aktif beserta ringkasan dampaknya. Jika berita koordinasi atau imbauan lalu lintas dimasukkan ke GraphDB, peta akan memunculkan marker titik banjir di lokasi yang sebenarnya **tidak mengalami bencana fisik**, sehingga menurunkan kredibilitas sistem bagi Badan Penanggulangan Bencana.

---

## 5. Cuplikan Kode Aktual Implementasi

### 5.1 Geofencing & 5-Tier Query di `geocoder.py`
Cuplikan kode berikut diambil langsung dari [`src/geocoder/geocoder.py`](file:///D:/Developments/Project/Semantic-Flood-Inventory/src/geocoder/geocoder.py#L37-L83):

```python
# File: src/geocoder/geocoder.py (Baris 37-41, 78-83)

# Thailand WGS84 Bounding Box (Geofence)
THAI_LAT_MIN = 5.61
THAI_LAT_MAX = 20.46
THAI_LNG_MIN = 97.34
THAI_LNG_MAX = 105.64

def is_within_thailand_bounds(lat: Optional[float], lng: Optional[float]) -> bool:
    """Validate whether WGS84 coordinates fall strictly within Thailand geographic borders."""
    if lat is None or lng is None:
        return False
    return (THAI_LAT_MIN <= lat <= THAI_LAT_MAX) and (THAI_LNG_MIN <= lng <= THAI_LNG_MAX)
```

Dan logika fallback eksekusi query bertingkat ([src/geocoder/geocoder.py](file:///D:/Developments/Project/Semantic-Flood-Inventory/src/geocoder/geocoder.py#L391-L417)):

```python
# File: src/geocoder/geocoder.py (Baris 391-417)

        # 3. Query OpenStreetMap Nominatim API
        try:
            loc = geocode_api(q_str)
            if loc:
                res_lat = loc.latitude
                res_lng = loc.longitude

                # Geofence validation for domestic Thailand articles
                if not is_foreign and not is_within_thailand_bounds(res_lat, res_lng):
                    logger.warning(f"    ✗ [OOB REJECTED] '{q_str}' → ({res_lat:.4f}, {res_lng:.4f}) outside Thailand!")
                    continue

                result = {
                    "lat": res_lat,
                    "lng": res_lng,
                    "formatted_address": loc.address,
                    "geocode_confidence": base_conf,
                    "geocode_level": level,
                    "geocode_source": "Nominatim_OSM",
                    "source_query": q_str,
                }
                cache[node_id] = result
                cache[q_cache_key] = result
                save_cache(cache, cache_file)
                logger.info(f"    ✓ [{level}] '{q_str}' → ({loc.latitude:.5f}, {loc.longitude:.5f})")
                return result
```

### 5.2 Evaluasi Quality Gate di `pipeline_master_reset_and_sync_50.py`
Cuplikan kode berikut mendemonstrasikan evaluasi ketat yang memisahkan antara artikel lolos dan artikel tertahan ([pipeline_master_reset_and_sync_50.py](file:///D:/Developments/Project/Semantic-Flood-Inventory/pipeline_master_reset_and_sync_50.py#L350-L402)):

```python
# File: pipeline_master_reset_and_sync_50.py (Baris 350-402)

            cur.execute(
                """SELECT * FROM article_locations 
                   WHERE article_id = %s 
                     AND validation_status != 'REJECTED' 
                     AND lat IS NOT NULL AND lng IS NOT NULL""",
                (aid,)
            )
            valid_locs = cur.fetchall()

            cur.execute(
                "SELECT * FROM article_impacts WHERE article_id = %s AND validation_status != 'REJECTED'",
                (aid,)
            )
            valid_impacts = cur.fetchall()

            cur.execute("SELECT * FROM article_times WHERE article_id = %s", (aid,))
            times = cur.fetchall()

            has_loc = len(valid_locs) >= 1
            has_time = len(times) >= 1 or bool(art.get("publish_date"))
            has_impact = len(valid_impacts) >= 1

            if has_loc and has_time and has_impact:
                # PASSED -> PUBLISHED_TO_KG
                cur.execute("UPDATE articles SET status = 'PUBLISHED_TO_KG' WHERE id = %s", (aid,))
                cur.execute(
                    """UPDATE article_locations SET validation_status = 'APPROVED'
                       WHERE article_id = %s AND validation_status = 'PENDING' AND lat IS NOT NULL AND lng IS NOT NULL""",
                    (aid,)
                )
                article_lines = build_article_turtle(art, valid_locs, valid_impacts, times)
                all_turtle_triples.extend(article_lines)
                passed_articles.append({"id": aid, "title": art["title_en"][:55]})
            else:
                # HELD BACK -> INCOMPLETE_ENTITIES
                cur.execute("UPDATE articles SET status = 'INCOMPLETE_ENTITIES' WHERE id = %s", (aid,))
                missing = []
                if not has_loc: missing.append("LOC")
                if not has_time: missing.append("TIME")
                if not has_impact: missing.append("IMPACT")
                held_articles.append({"id": aid, "missing": missing})
```

---

## 6. Studi Kasus Empiris 50 Artikel (Lolos vs Dikarantina)

### Kasus 1: Artikel #46 (Lolos Sempurna ke GraphDB)
* **Judul:** *"Southern floods have not resolved in 3 provinces, affecting 48,978 households, 3 dead"*
* **Status Entitas:**
  - $N(\text{LOC}_{\text{valid}}) = 13$ titik lokasi (tersebar di Narathiwat, Pattani, Yala).
  - $N(\text{TIME}) = 1$ ekspresi waktu normal (`2024-11-30`).
  - $N(\text{IMPACT}_{\text{valid}}) = 11$ metrik kuantitatif (48.978 rumah tangga terdampak, 3 orang meninggal).
* **Keputusan Quality Gate:** **PASSED $\rightarrow$ `PUBLISHED_TO_KG`**.
* **Dampak RDF:** Terbentuk triple lengkap yang memetakan relasi `flood:hasLocation_Flood`, `flood:hasTime`, dan `flood:hasImpact_Casualty`/`Damage` ke GraphDB.

---

### Kasus 2: Artikel #30 (Dikarantina karena Dampak Bersih/Noise Filter)
* **Judul:** *"Traffic Centre to indicate routes to avoid High tide on Rama 2 road"*
* **Analisis Ekstraksi:**
  - Teks menyebut banjir pasang air laut di ruas Jalan Rama 2 (*Rama 2 Road*).
  - Model NER mendeteksi angka "2" sebagai kandidat dampak.
  - Modul `impact_cleaner.py` mendeteksi bahwa angka "2" terikat pada nama jalan tol/arteri (*Route Pattern*), sehingga membatalkannya sebagai dampak bencana.
* **Status Entitas:**
  - $N(\text{LOC}_{\text{valid}}) = 8$ lokasi jalan/kecamatan.
  - $N(\text{TIME}) = 1$ waktu publikasi.
  - $N(\text{IMPACT}_{\text{valid}}) = 0$ (karena seluruh angka noise disaring).
* **Keputusan Quality Gate:** **HELD BACK $\rightarrow$ `INCOMPLETE_ENTITIES`** (Kekurangan `IMPACT`).
* **Justifikasi Sidang:** Keputusan ini tepat karena artikel tersebut adalah berita rekayasa lalu lintas, bukan bencana banjir yang menelan korban jiwa atau merusak pemukiman warga.

---

### Kasus 3: Artikel #3 (Dikarantina karena Entitas Asing & Dampak Nihil)
* **Judul:** *"Heavy rains in Zhejiang caused water reservoirs to overflow"*
* **Analisis Ekstraksi:**
  - Berita mengenai jebolnya waduk di Provinsi Zhejiang dan Hunan, Tiongkok.
  - Entitas lokasi *Zhejiang* ($\text{lat}=29.00, \text{lng}=120.00$) dan *Hunan* ($\text{lat}=27.66, \text{lng}=111.74$) ditandai oleh sistem geocoder sebagai `FOREIGN_TOPONYM_REJECTED` karena berada di luar koordinat geofence Thailand.
  - Metrik dampak korban riil di Thailand bernilai 0.
* **Keputusan Quality Gate:** **HELD BACK $\rightarrow$ `INCOMPLETE_ENTITIES`**.
* **Justifikasi Sidang:** Mencegah peristiwa bencana di luar negeri terplot pada peta spasial nasional Thailand.

---

### Kasus 4: Artikel #44 (Dikarantina karena Tidak Memiliki Entitas Lokasi)
* **Judul:** *"'Bhadra' Thank you for the village electricity, moving forward to flood areas"*
* **Analisis Ekstraksi:**
  - Berita ucapan terima kasih dan laporan umum pemulihan infrastruktur listrik desa, tanpa menyebutkan nama spesifik provinsi, distrik, atau desa terdampak secara jelas.
* **Status Entitas:**
  - $N(\text{LOC}_{\text{valid}}) = 0$.
  - $N(\text{TIME}) = 1$.
  - $N(\text{IMPACT}_{\text{valid}}) = 2$ (menyebut metrik unit gardu/daya listrik).
* **Keputusan Quality Gate:** **HELD BACK $\rightarrow$ `INCOMPLETE_ENTITIES`** (Kekurangan `LOC`).
* **Justifikasi Sidang:** Tanpa titik koordinat lokasi yang valid, data dampak tidak dapat dikaitkan ke koordinat geografis mana pun di peta GIS.

---

## 7. Tabel Komparasi 11 Artikel Berstatus `INCOMPLETE_ENTITIES`

Berdasarkan inspeksi langsung pada basis data `semantic_flood_db`, berikut adalah rekapitulasi lengkap 11 artikel yang sengaja ditahan oleh *Quality Gate*:

| ID | Judul Berita (Bahasa Inggris) | Valid LOC | Valid IMPACT | Valid TIME | Alasan Karantina (Missing Core) | Keterangan & Karakteristik Berita |
| :---: | :--- | :---: | :---: | :---: | :---: | :--- |
| **#3** | *Heavy rains in Zhejiang caused water reservoirs to...* | 1 | **0** | 2 | `IMPACT` | Berita luar negeri (Zhejiang, China); dampak di TH nihil. |
| **#10** | *Minister of Agriculture plans 5 areas for disaster...* | 1 | **0** | 1 | `IMPACT` | Berita rapat koordinasi rencana mitigasi; belum ada korban. |
| **#14** | *Yashchanan pointed out that El Niño made 43 provin...* | 2 | **0** | 1 | `IMPACT` | Berita analisis iklim El Niño makro; tidak ada data banjir riil. |
| **#16** | *Big Jazz Louis himself brought in a ditch digging...* | 5 | **0** | 1 | `IMPACT` | Berita aksi pengerukan parit drainase pencegahan banjir. |
| **#25** | *Summer storms, heavy rains, cities overwhelmed wit...* | 3 | **0** | 1 | `IMPACT` | Berita peringatan dini badai musim panas; tanpa data korban. |
| **#29** | *Bangkok does not stop worrying Send a full-powered...* | 3 | **0** | 2 | `IMPACT` | Berita kesiapsiagaan pompa air BMA di Bangkok; nihil dampak. |
| **#30** | *Traffic Centre to indicate routes to avoid High ti...* | 8 | **0** | 1 | `IMPACT` | Berita pengalihan lalu lintas Jl. Rama 2; noise tersaring. |
| **#32** | *Japan is in full support! technology dealing with...* | 3 | **0** | 1 | `IMPACT` | Berita kerjasama bilateral teknologi penanggulangan banjir. |
| **#33** | *In the throne-queen decree of the silver republic...* | 2 | **0** | 1 | `IMPACT` | Berita seremonial bantuan kerajaan; metrik dampak rumpang. |
| **#38** | *National floodplain dental spot near Chao Phraya r...* | 5 | **0** | 1 | `IMPACT` | Berita pemantauan debit Sungai Chao Phraya; belum banjir. |
| **#44** | *'Bhadra' Thank you for the village electricity, mo...* | **0** | 2 | 1 | `LOC` | Berita pemulihan tiang listrik desa; toponim tidak spesifik. |

---

## 8. Panduan Jawaban Praktis untuk Sidang Skripsi

Berikut adalah panduan taktis menjawab pertanyaan dewan penguji terkait geocoding dan penahanan data:

### Q1: *"Mengapa dari 50 artikel berita yang di-scrape, hanya 39 artikel yang muncul di Knowledge Graph dan peta?"*
> **Jawaban Penguji:**  
> *"Sistem kami menerapkan prinsip **Completeness Quality Gate** demi menjaga integritas ontologi. Sebuah kejadian bencana hanya sah dimasukkan ke Knowledge Graph jika memiliki triple lengkap: **Di mana (`LOC`)**, **Kapan (`TIME`)**, dan **Seberapa parah dampaknya (`IMPACT`)**. 11 artikel yang tidak ter-publish adalah berita peringatan dini cuaca, pengalihan lalu lintas, atau rapat koordinasi pemerintah yang tidak memuat korban jiwa atau kerusakan fisik. Menahan 11 artikel tersebut di MySQL memastikan bahwa Knowledge Graph dan peta spasial 100% bebas dari titik bencana fiktif (*false positive hazards*)."*

### Q2: *"Bagaimana Anda menjamin titik koordinat hasil geocoding tidak melenceng keluar dari Thailand?"*
> **Jawaban Penguji:**  
> *"Kami menerapkan dua lapis pengamanan spasial: Pertama, **Hard Geofencing WGS84** pada rentang Latitude 5.61°–20.46° N dan Longitude 97.34°–105.64° E. Setiap koordinat dari OpenStreetMap yang jatuh di luar batas tersebut otomatis ditolak dengan status `REJECTED`. Kedua, sistem dilengkapi daftar cekal toponim internasional (`KNOWN_FOREIGN_TOPONYMS`) seperti Hunan, Zhejiang, atau Sri Lanka, sehingga sistem tidak akan memaksakan pencarian toponim luar negeri ke wilayah Thailand."*

### Q3: *"Apa keuntungannya menahan data tidak lengkap di MySQL daripada tetap memasukkannya ke GraphDB dengan relasi kosong?"*
> **Jawaban Penguji:**  
> *"Dalam Semantic Web, memasukkan node dengan relasi kosong akan menciptakan **Dangling Nodes** yang melanggar batasan kardinalitas ontologi OWL dan memperberat query SPARQL dengan hasil null. Dengan memisahkan MySQL sebagai **System of Record (Staging)** dan GraphDB sebagai **System of Truth (Knowledge Graph)**, data yang tidak lengkap tetap tersimpan rapi untuk kebutuhan audit dan penelusuran riwayat, sementara GraphDB hanya menyajikan data yang siap diinferensi secara semantik."*
