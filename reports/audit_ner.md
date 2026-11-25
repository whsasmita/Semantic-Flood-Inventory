# LAPORAN AUDIT KUALITAS BAGIAN B: NAMED ENTITY RECOGNITION (NER)

**Total Artikel Dianalisis:** 695 artikel
**Dataset Input:** `dataset_ner.json` (14.8 MB)

---

## 1. Statistik Track 1 vs Track 2 vs Track 3

| Metrik / Track | Jumlah Entitas | Persentase |
|:---|:---|:---|
| **Track 1 (Thai Gazetteer & Rule-based)** | **5024** | 100.0% |
| - *Curated Gazetteer Matches* | 3144 | 62.58% |
| - *RTGS Pattern Fallback Matches* | 1880 | 37.42% |
| **Track 2 (English BERT NER)** | **4714** | - |
| **Track 3 (Fused LOC Entities)** | **9085** | - |
| **TIME Entities (Waktu)** | **1064** | - |
| **QUANTITY / IMPACT Entities (Dampak)** | **1313** | - |

---

## 2. Audit Lengkap Hasil `RTGS_PATTERN` Fallback (695 Artikel)

* **Total Entitas dari Fallback:** 1880 mention (1033 pola teks unik)

### Klasifikasi Kategori Hasil Ekstraksi Fallback:

1. **Kategori 1: Toponim/Hidrologi Lokal Valid** (1012 unik, 1854 mention)
2. **Kategori 2: Klausa Kata Kerja / Tindakan** (4 unik, 8 mention)
3. **Kategori 3: Partikel & Konjungsi Kalimat** (1 unik, 1 mention)
4. **Kategori 4: Akronim / Lembaga Pemerintah** (0 unik, 0 mention)
5. **Kategori 5: Pola Ambigu / Fragmen Panjang** (16 unik, 17 mention)

### Rincian Top Hasil per Kategori:

#### A. Toponim Lokal Valid (Contoh Terbaik):
- `เมือง` → `Mueang District` (DISTRICT) — 75x (Art: `[85, 88, 103, 104, 146]`)
- `เสนา` → `Sena District` (DISTRICT) — 32x (Art: `[51, 53, 200, 203, 209]`)
- `บางบาล` → `Bangban District` (DISTRICT) — 28x (Art: `[126, 197, 209, 226, 237]`)
- `ผักไห่` → `Phakhai District` (DISTRICT) — 25x (Art: `[172, 199, 209, 264, 290]`)
- `ธรรมนัสพรหม` → `Thamnatphrahom District` (DISTRICT) — 17x (Art: `[64, 100, 105, 111, 127]`)
- `บางปะอิน` → `Bangpain District` (DISTRICT) — 17x (Art: `[185, 209, 264, 344, 350]`)
- `บางระกำ` → `Bangrakam District` (DISTRICT) — 16x (Art: `[196, 369, 382, 390, 416]`)
- `สรรพยา` → `Sapya District` (DISTRICT) — 15x (Art: `[211, 222, 230, 248, 276]`)
- `พรหมพิราม` → `Phrahomphiram District` (DISTRICT) — 14x (Art: `[250, 382, 390, 416, 421]`)
- `หัวเวียง` → `Huawiang Subdistrict` (SUBDISTRICT) — 13x (Art: `[53, 276, 290, 293, 294]`)
- `บางไทร` → `Bangthrai District` (DISTRICT) — 12x (Art: `[209, 264, 344, 350, 367]`)
- `แม่อาย` → `Maeai District` (DISTRICT) — 12x (Art: `[313, 455, 463, 506, 532]`)
- `บางหลวง` → `Bangluang Subdistrict` (SUBDISTRICT) — 11x (Art: `[222, 230, 248, 279, 290]`)
- `ศรีสำโรง` → `Srisamrong District` (DISTRICT) — 9x (Art: `[104, 382, 390, 416, 421]`)
- `ท่าดินแดง` → `Thadindaeng Subdistrict` (SUBDISTRICT) — 9x (Art: `[172, 276, 290, 293, 294]`)

#### B. False Positives (Kata Kerja & Partikel yang Perlu Difilter):
- `สร้างคอมรวม` → `Srangkhomruam District` (DISTRICT) — 5x (Art: `[390, 416, 421, 423, 457]`)
- `แจ้ง` → `Chaeng Subdistrict` (SUBDISTRICT) — 1x (Art: `[64]`)
- `สร้าง` → `Srang` (HYDRO_BODY) — 1x (Art: `[226]`)
- `รับได้` → `Rapdai` (HYDRO_BODY) — 1x (Art: `[563]`)
- `บริเวณซอยสุข` → `Briwensoisuk Village` (VILLAGE) — 1x (Art: `[12]`)

---

## 3. Audit Deteksi Artikel Luar Negeri (`is_foreign_article`)

* **Total Artikel Terdeteksi Foreign:** **7 artikel**

| Article ID | Kata Kunci Terdeteksi | Judul Thai | Judul English |
|:---|:---|:---|:---|
| `3` | `ประเทศจีน, กว่างซี, จีน, หนานหนิง` | ฝนถล่มกว่างซีจ้วง ทำอ่างเก็บน้ำแตก เมืองหนานหนิงเร... | Heavy rains in Zhejiang caused water reservoirs to... |
| `37` | `เปรู` | เฮลิคอปเตอร์ทหารเปรูตก ดับ 15 ระหว่างปฏิบัติภารกิจ... | A Peruvian military helicopter sank 15 during a fl... |
| `158` | `มาเลเซีย, อินโดนีเซีย` | ส.โรงแรมหาดใหญ่ โอดน้ำท่วมทำรายได้เหลือ 0 บาท นทท.... | C. Big beach hotels Ood flood making income left 0... |
| `300` | `ญี่ปุ่น` | ญี่ปุ่นเจอฝนตกหนักเป็นประวัติการณ์ น้ำท่วมกรุงโตเก... | Japan is experiencing record-breaking heavy rains ... |
| `322` | `สหรัฐ` | น้ำท่วมเท็กซัส ดับแล้ว 24 ราย ซัดค่ายฤดูร้อน เด็กส... | Texas flood drowned 24 summer camp kids missing 25... |
| `672` | `ลาว, อินโดนีเซีย` | ฝนตกหนักทำสุมาตราอ่วม ‘ลาวาเย็น-โคลน’ ถล่ม ดับแล้ว... | Heavy rains made a total of lava cold-clay collaps... |
| `692` | `สหรัฐ` | ยูเออีเผย มีผู้ป่วยจากน้ำปนเปื้อน หลังฝกตกน้ำท่วมห... | In the UAE, a person has become ill from contamina... |

---

## 4. Konsistensi Recall Gazetteer Provinsi

* **Total Provinsi Terlewat:** **0 kasus**
- **Sempurna:** 100% penyebutan nama provinsi resmi berhasil ditangkap oleh Track 1.

