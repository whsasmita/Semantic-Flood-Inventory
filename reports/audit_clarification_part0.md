# LAPORAN BAGIAN 0: KLARIFIKASI KETIDAKCOCOKAN ANGKA AUDIT

## 1. Analisis Akar Penyebab Perbedaan Angka

Terdapat perbedaan antara ringkasan teks awal yang disampaikan di chat vs isi tabel di file `reports/audit_ner.md`. Setelah penelusuran kode, berikut adalah **bukti teknis penyebabnya**:

### A. Track 1 Curated Gazetteer vs RTGS Pattern Fallback
- **Angka di Chat Awal (4.098 Curated vs 926 Fallback):**
  - Terjadi akibat script draft awal (`generate_audit_a.py`) yang menjumlahkan entitas dengan mengiterasi array `fused_locs` yang menggabungkan entitas Track 2 yang ter-link ke Track 1, sehingga 954 entitas BERT NER yang cocok dengan provinsi terhitung dua kali ke dalam kategori curated.
- **Angka di `audit_ner.md` & `dataset_ner.json` Sebenarnya (3.144 Curated vs 1.880 Fallback):**
  - Dihitung langsung dari sumber asli `source` per entitas Track 1 murni sebelum fusi:
    * `PROVINCE_GAZETTEER` : 2575 mention
    * `ADMIN_GAZETTEER`    : 569 mention
    * **Total Curated**    : **3144 mention (62,58%)**
    * `RTGS_PATTERN`       : **1880 mention (37,42%)**
    * **Total Track 1**    : **5024 mention (100,0%)**

### B. Deteksi Artikel Luar Negeri (is_foreign_article)
- **Angka 14 Artikel:** Berasal dari pencarian kata kunci global (seperti 'China', 'India', 'Japan') pada seluruh badan teks artikel tanpa filter penimpa (*domestic override heuristic*).
- **Angka 7 Artikel (Definitif):** Dihasilkan oleh fungsi resmi `is_foreign_article()` pada `thai_gazetteer.py` yang memeriksa `snippet[:350]` serta mengabaikan kata kunci asing jika artikel membahas bantuan untuk provinsi Thailand.
- **Daftar 7 Artikel Foreign Definitif:** `[3, 37, 158, 300, 322, 672, 692]`

## 2. Tabel Acuan Tunggal Ground-Truth Terverifikasi

| Metrik / Komponen | Nilai Terverifikasi | Persentase | Status Integritas |
|:---|:---|:---|:---|
| **Total Artikel Input** | **695** | 100.0% | Utuh |
| **Track 1 Curated Gazetteer** | **3144** | 62.58% | Valid terkurasi |
| **Track 1 RTGS Fallback** | **1880** | 37.42% | Pola ekstraksi regex |
| **Track 1 Total LOC** | **5024** | 100.0% | Track 1 murni |
| **Track 2 English BERT LOC** | **4714** | - | Dari `content_en` |
| **Track 3 Fused LOC Nodes** | **9085** | - | Mention gabungan |
| **Artikel Foreign (is_foreign=True)** | **7** | 1.01% | Art `[3, 37, 158, 300, 322, 672, 692]` |

