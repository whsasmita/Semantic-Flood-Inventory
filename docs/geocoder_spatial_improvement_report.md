# Laporan Peningkatan Arsitektur Geospasial: Resolusi Toponimi & Hierarchical Fallback (`geocoder.py`)

## 1. Ringkasan Eksekutif & Identifikasi Masalah
Dalam pipeline *Semantic Flood Inventory* (SFi), modul geokodifikasi bertanggung jawab memetakan entitas toponimi (*Location Entities* / `LOC`) yang diekstraksi dari artikel berita banjir ke titik koordinat spasial presisi WGS84 (*Latitude* dan *Longitude*).

Berdasarkan audit teknis mendalam terhadap data hasil pemetaan sebelumnya, ditemukan beberapa kelemahan kritis yang memicu ketidaktepatan spasial pada peta interaktif:
1. **Lompatan Spasial & Kasus Ambiguitas Toponimi (Toponym Ambiguity):**
   * *Contoh Kasus:* Artikel berita mengabarkan genangan di *"Uthai Cafe"* (sebuah kafe lokal di distrik/subdistrik tertentu), namun karena nama kafe tersebut tidak terdaftar di OpenStreetMap (OSM) dan ketiadaan fallback berjenjang ke distrik terdekat, sistem terdahulu salah mencocokkannya langsung dengan pusat provinsi *"Uthai Thani"* atau titik lain yang tidak relevan.
2. **Noise Karakter Tak Kasatmata Bahasa Thai (*Zero-Width Spaces*):**
   * Pustaka *word segmentation* dan *tokenization* bahasa Thai (seperti PyThaiNLP / DeepCut) kerap meninggalkan karakter tak terlihat seperti *Zero-Width Space* (`\u200b`, `\ufeff`) dan *Non-Breaking Space* (`\xa0`). Saat dikirim ke Nominatim/OSM, query ini gagal dicocokkan (*0 match*).
3. **Redundansi Afiks Administratif Bilingual:**
   * Teks toponimi sering bercampur antara prefiks/sufiks administratif dalam Bahasa Inggris dan Bahasa Thai (misal: `"Amphoe Mae Sai District"`, `"จังหวัด Chiang Rai"`, `"Tambon Wiang"`). OSM Nominatim kerap gagal mengindeks entitas jika kata sandang administratif ditumpuk secara berulang.
4. **Koordinat di Luar Batas Wilayah (*Out-of-Bounds Drift*):**
   * Tanpa adanya filter batas geografis (*hard bounding box*), beberapa query dengan toponimi umum atau toponimi asing (misalnya nama kota di Tiongkok atau India yang dikutip dalam perbandingan berita) secara keliru ditempeli akhiran `", Thailand"`, menghasilkan koordinat melenceng ke luar negeri atau ke samudra.
5. **Kerapuhan Jaringan & Rate Limit API (HTTP 429):**
   * Ketergantungan penuh pada API online tanpa adanya *offline gazetteer fallback* menyebabkan titik kejadian gagal mendapatkan koordinat sama sekali (`null, null`) saat batas kuota request tercapai.

---

## 2. Solusi & Strategi Arsitektur Geospasial Baru

Untuk menyelesaikan permasalahan di atas, modul geocoder dirombak secara komprehensif pada paket `src/geocoder/` dengan pilar arsitektur sebagai berikut:

```
[Entitas LOC Mentah: text_en, text_th, parent_path]
                       │
                       ▼
    ┌──────────────────────────────────────────────┐
    │ 1. Text Sanitizer & Bilingual Splitter       │
    │  - Hapus \u200b, \ufeff, spasi ganda         │
    │  - Pisahkan English & Thai (regex language)   │
    └──────────────────────────────────────────────┘
                       │
                       ▼
    ┌──────────────────────────────────────────────┐
    │ 2. Admin Affixes Stripper & Transliteration  │
    │  - Pangkas: Amphoe, Tambon, Ban, Province     │
    │  - Pangkas: อำเภอ, ตำบล, หมู่บ้าน, จังหวัด    │
    │  - Ekspansi: Mueang <-> Muang, tanda hubung  │
    └──────────────────────────────────────────────┘
                       │
                       ▼
    ┌──────────────────────────────────────────────┐
    │ 3. 5-Tier Hierarchical Candidate Generator   │
    │  Tier 1: Exact Point (POI + Distrik + Prov)  │
    │  Tier 2: Thai Script Hierarchical Query      │
    │  Tier 3: Subdistrict / Raw Path Query        │
    │  Tier 4: Amphoe / District Fallback          │
    │  Tier 5: Province Fallback                   │
    └──────────────────────────────────────────────┘
                       │
                       ▼
    ┌──────────────────────────────────────────────┐
    │ 4. Cache & Nominatim Rate-Limiter Engine     │
    │  - Cek Cache Lokal (geocode_cache.json)      │
    │  - Query Nominatim (1.1s delay, Backoff 429) │
    └──────────────────────────────────────────────┘
                       │
                       ▼
    ┌──────────────────────────────────────────────┐
    │ 5. Hard WGS84 Geofencing (Thailand Bounds)   │
    │    5.61 <= Lat <= 20.46, 97.34 <= Lng <= 105.64 │
    │    (Valid -> Simpan Cache & Return)          │
    └──────────────────────────────────────────────┘
                       │ (Jika Semua Tier Online Gagal)
                       ▼
    ┌──────────────────────────────────────────────┐
    │ 6. Zero-Failure Offline Provincial Fallback  │
    │    Centroids 77 Provinsi (WGS84 Verified)    │
    └──────────────────────────────────────────────┘
```

---

## 3. Rincian Teknis Implementasi

### A. Pemisahan Bilingual & Pembersihan String (`extract_bilingual_components`)
Fungsi ini mengenali pola campuran aksara Latin dan Thai:
* Pola tanda kurung: `"Chiang Mai (เชียงใหม่)"` $\rightarrow$ `('Chiang Mai', 'เชียงใหม่')`
* Pola garis miring: `"แม่สาย / Mae Sai"` $\rightarrow$ `('Mae Sai', 'แม่สาย')`
* Pola deteksi *Unicode block* `[\u0E00-\u0E7F]`: Memastikan string pencarian bersih dari polusi karakter silang.

### B. Pengupasan Afiks Administratif (`strip_admin_affixes`)
Mengisolasi kata inti toponimi (*core toponym stem*) agar pencocokan indeks spasial tidak terhalang redundansi administratif:
* **Inggris:** Menghapus prefiks `Amphoe`, `Tambon`, `Ban`, `Muban`, `Changwat`, `Wat` dan sufiks `Province`, `District`, `Subdistrict`, `Village`, `River`, `Canal`.
* **Thai:** Menghapus prefiks `จังหวัด`, `จ.`, `อำเภอ`, `อ.`, `ตำบล`, `ต.`, `หมู่บ้าน`, `หมู่`, `บ้าน`, `แม่น้ำ`, `คลอง`, `วัด`.

### C. Rantai Fallback Hierarkis 5-Tingkat (*5-Tier Fallback Chain*)
Jika koordinat titik presisi tidak ditemukan, sistem tidak lagi melompat sembarangan, melainkan menuruni hierarki spasial langkah demi langkah:
1. **Tier 1 (Exact Hierarchical - Confidence 1.0):**
   * `"<Nama Titik/POI>, <Amphoe>, <Provinsi>, Thailand"`
2. **Tier 2 (Thai Script Hierarchical - Confidence 0.90):**
   * `"<Nama Titik Thai>, <Amphoe Thai>, <Provinsi Thai>, ประเทศไทย"`
3. **Tier 3 (Subdistrict/Raw Path - Confidence 0.85):**
   * `"<Tambon>, <Amphoe>, <Provinsi>, Thailand"`
4. **Tier 4 (District/Amphoe Fallback - Confidence 0.70):**
   * `"Amphoe <Nama Distrik>, <Provinsi>, Thailand"`
   * *Manfaat:* Kasus seperti "Uthai Cafe" jika titik kafe tidak ada di OSM, akan mendarat di pusat distrik tempat ia berada, bukan terlempar ke provinsi lain!
5. **Tier 5 (Province Fallback - Confidence 0.50):**
   * `"<Nama Provinsi>, Thailand"`

### D. Hard WGS84 Geofencing (Filter Batas Wilayah Thailand)
Setiap koordinat hasil query divalidasi secara matematis melalui fungsi `is_within_thailand_bounds`:
$$\text{Latitude} \in [5.61^\circ \text{N}, 20.46^\circ \text{N}], \quad \text{Longitude} \in [97.34^\circ \text{E}, 105.64^\circ \text{E}]$$
Jika koordinat hasil geocoder berada di luar kotak pembatas ini (misalnya koordinat di Tiongkok, India, atau lautan lepas), titik tersebut **ditolak**, dan sistem mengeksekusi *fallback* tingkat berikutnya.

### E. Penjagaan Toponimi Asing (*Foreign Toponym Blacklist*)
Daftar hitam toponimi global (`KNOWN_FOREIGN_TOPONYMS`) mencegah kata-kata seperti *Guangzhou, Sichuan, Ganges, Assam, Jakarta, Tokyo, Houston* agar **tidak ditempeli** kata `", Thailand"`.

### F. Sentroid Offline 77 Provinsi (*Zero-Failure Offline Provincial Centroid*)
File basis data offline `src/geocoder/province_centroids.json` menyimpan koordinat WGS84 sentroid resmi dari seluruh 77 provinsi di Thailand:
* Jika API eksternal mengalami *HTTP 429 Too Many Requests*, pemutusan koneksi internet, atau kegagalan total, fungsi `resolve_offline_province_fallback` menjamin setiap entitas lokasi valid tetap memiliki koordinat spasial representatif dengan metadata:
  * `geocode_level`: `"OFFLINE_PROVINCE_FALLBACK"`
  * `geocode_source`: `"Offline_Gazetteer_Centroid"`
  * `geocode_confidence`: `0.50`

---

## 4. Struktur Modul & File yang Diperbarui

| Berkas | Peran & Deskripsi |
| :--- | :--- |
| `src/geocoder/geocoder.py` | Modul inti geocoder: sanitasi teks, ekstraksi bilingual, generator query hierarkis, cache manager, geofence validator, dan offline fallback resolver. |
| `src/geocoder/province_centroids.json` | Basis data offline sentroid WGS84 untuk 77 provinsi di Thailand (Chiang Mai, Bangkok, Ubon Ratchathani, dsb.). |
| `src/geocoder/geocoder_data.py` | Wrapper kompatibilitas pipeline yang menghubungkan modul geocoder baru dengan format data hierarkis SFi. |
| `src/geocoder/__init__.py` | Package entrypoint yang mengekspos API publik geocoder dan konstanta batas geofencing. |
| `tests/test_geocoder.py` | Unit test suite (10 pengujian) yang mencakup normalisasi toponimi, pemisahan bilingual, validasi geofence, deteksi toponimi asing, dan fallback offline. |

---

## 5. Hasil Verifikasi & Pengujian Unit (Unit Test Suite)

Pengujian otomatis dijalankan menggunakan modul `unittest` Python:
```powershell
python -m unittest discover tests
.....................
----------------------------------------------------------------------
Ran 21 tests in 0.012s

OK
```

### Rincian Pengujian:
1. **`tests/test_geocoder.py` (10 Pengujian - 100% Pass):**
   * `test_clean_whitespace_and_invisible`: Berhasil membersihkan `\u200b`, `\ufeff`, dan spasi ganda.
   * `test_extract_bilingual_components`: Berhasil memisahkan format `En (Th)`, `Th (En)`, `Th / En`, dan teks murni.
   * `test_strip_admin_affixes`: Berhasil mengupas kata sandang administratif Bahasa Inggris dan Thai.
   * `test_expand_transliteration_variants`: Berhasil menangani variasi ejaan `Muang`/`Mueang` dan tanda hubung.
   * `test_is_within_thailand_bounds_valid`: Memvalidasi koordinat sah di Thailand (Chiang Mai, Bangkok, Yala).
   * `test_is_within_thailand_bounds_invalid`: Berhasil memblokir koordinat luar negeri (Beijing, koordinat null, belahan bumi selatan).
   * `test_build_hierarchical_candidate_queries_domestic`: Memverifikasi rantai query 5 tingkat pada kasus toponimi seperti "Uthai Cafe".
   * `test_foreign_toponym_blacklist_protection`: Mencegah toponimi asing ditempeli kata `", Thailand"`.
   * `test_foreign_article_explicit_query`: Menangani berita banjir luar negeri secara tepat.
   * `test_resolve_offline_province_centroid`: Memverifikasi ketersediaan sentroid 77 provinsi secara instan dan akurat.
2. **`tests/test_post_processing.py` (11 Pengujian - 100% Pass):**
   * Seluruh pengujian normalisasi temporal (`TIME`) dan pembersihan dampak semantik (`IMPACT`) tetap berjalan prima dan tidak terganggu.
