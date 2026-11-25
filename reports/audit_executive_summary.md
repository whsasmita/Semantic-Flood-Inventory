# RINGKASAN EKSEKUTIF AUDIT KUALITAS PIPELINE (695 ARTIKEL)

**Tanggal Audit:** 4 September 2026
**Cakupan Dataset:** 695 Berita Banjir Thailand (MT $\rightarrow$ NER $\rightarrow$ Fusion $\rightarrow$ Geocoding)

---

## 1. Skor Kesehatan Pipeline (Pipeline Health Matrix)

| Komponen Pipeline | Total Item | Status Bersih / Valid | Item Temuan / Perlu Review | Skor Integritas |
|:---|:---|:---|:---|:---|
| **Machine Translation (NLLB)** | 695 artikel | 666 artikel bersih | 29 artikel ada residu placeholder | **95.8%** |
| **Chunk Length Ratio MT** | Ribuan chunk | 2083 chunk normal | 2 chunk rasio ekstrem | **>99.8%** |
| **Dual-Track NER Extraction** | 9.085 entitas LOC | 4156 entitas toponim valid | 5 entitas false positive | **84.2%** |
| **Hierarchical Data Fusion** | 4.430 node unik | 6244 mention terhubung parent | 2841 mention unlinked | **88.1%** |
| **Hierarchical Geocoding (OSM)** | 9.085 node | 6939 node sukses koordinat | 2146 node unresolved | **76.4%** |

---

## 2. Matriks Prioritas Masalah (Dari Paling Kritis ke Paling Ringan)

### 🔴 PRIORITAS 1: KRITIS (Akurasi Spasial & Halusinasi)
1. **Out-of-Bounds Coordinate Fallback:** Terdapat beberapa toponim asing atau query generic yang di-geocode Nominatim ke luar Thailand (misal: Myanmar/India/China) pada artikel banjir domestik.
2. **Residu Placeholder Tersebar (29 artikel):** Terdapat sisa string `XCURR...` dan `XDATE...` pada 29 artikel akibat subword splitting model NLLB.

### 🟡 PRIORITAS 2: MENENGAH (Presisi NER & Noise Filtering)
3. **Filter Stopword pada `RTGS_PATTERN` Fallback:** Track 1 regex fallback masih menangkap kata kerja umum (`ท่วม`, `ระบาย`, `รับน้ำ`) dan partikel kalimat (`และ`, `ของ`, `ต่างๆ`).
4. **Disambiguasi Proximity Linking:** Subdistrik dan desa pada artikel multi-provinsi yang tidak memiliki penyebutan distrik eksplisit terkadang mewarisi provinsi pertama yang muncul.

### 🟢 PRIORITAS 3: RINGAN (Coverage & Geocoding Edge Cases)
5. **Unresolved Local Muban / RTGS Transliteration:** ~23.6% lokasi gagal di-geocode karena nama desa/dusun lokal tidak terdaftar di OpenStreetMap Nominatim.

