# LAPORAN AUDIT KUALITAS BAGIAN D: HIERARCHICAL GEOCODING

**Total Artikel Dianalisis:** 695 artikel
**Dataset Input:** `geo_dataset_hierarchical.json` (25.6 MB)
**Database Cache:** `geocode_cache.json` (12,940 entri query)

---

## 1. Statistik Lengkap & Resolusi Spasial

* **Total Node Lokasi:** **9085 node**
* **Berhasil Memperoleh Koordinat:** **6939 node (76.38% Resolution Rate)**
* **Gagal / Unresolved:** **2146 node (23.62%)**

### Breakdown per Geocode Level:

| Geocode Level | Keterangan Metode | Jumlah Node | Persentase |
|:---|:---|:---|:---|
| `EXACT_HIERARCHICAL` | Tiered OSM Matching | 4200 | 46.23% |
| `FAILED` | Tiered OSM Matching | 2146 | 23.62% |
| `PARENT_FALLBACK` | Tiered OSM Matching | 1836 | 20.21% |
| `THAI_HIERARCHICAL` | Tiered OSM Matching | 856 | 9.42% |
| `EXACT_FOREIGN` | Tiered OSM Matching | 46 | 0.51% |
| `THAI_FOREIGN` | Tiered OSM Matching | 1 | 0.01% |

---

## 2. Analisis Node Gagal Geocoding (20 Contoh Kasus)

| No | Article ID | Nama Entitas (EN) | Aksara Thai | Kategori | Query Path yang Dicoba |
|:---|:---|:---|:---|:---|:---|
| 1 | `1` | `Lower Peshmerga Bay Area` | `` | `GENERAL_LOCATION` | `Lower Peshmerga Bay Area, Thailand` |
| 2 | `1` | `Peradeniya` | `` | `GENERAL_LOCATION` | `Peradeniya, Thailand` |
| 3 | `2` | `Chenai` | `` | `GENERAL_LOCATION` | `Chenai, Thailand` |
| 4 | `2` | `Navratna Bridge` | `` | `GENERAL_LOCATION` | `Navratna Bridge, Thailand` |
| 5 | `2` | `Praia` | `` | `GENERAL_LOCATION` | `Praia, Thailand` |
| 6 | `2` | `Provinceernai` | `` | `GENERAL_LOCATION` | `Provinceernai, Thailand` |
| 7 | `2` | `Shillong` | `` | `GENERAL_LOCATION` | `Shillong, Thailand` |
| 8 | `2` | `Southeastern Province` | `` | `GENERAL_LOCATION` | `Southeastern Province, Thailand` |
| 9 | `3` | `Drainage Basin` | `` | `GENERAL_LOCATION` | `Drainage Basin, China` |
| 10 | `3` | `Hope Reservoir` | `` | `GENERAL_LOCATION` | `Hope Reservoir, China` |
| 11 | `3` | `Winpei Reservoir` | `` | `GENERAL_LOCATION` | `Winpei Reservoir, China` |
| 12 | `4` | `Autonomous Region of` | `` | `GENERAL_LOCATION` | `Autonomous Region of, Thailand` |
| 13 | `4` | `Ganges` | `` | `GENERAL_LOCATION` | `Ganges, Thailand` |
| 14 | `4` | `Gansu` | `` | `GENERAL_LOCATION` | `Gansu, Thailand` |
| 15 | `4` | `Guangzhou Province` | `` | `GENERAL_LOCATION` | `Guangzhou Province, Thailand` |
| 16 | `4` | `Hangzhou` | `` | `GENERAL_LOCATION` | `Hangzhou, Thailand` |
| 17 | `4` | `Merinshan` | `` | `GENERAL_LOCATION` | `Merinshan, Thailand` |
| 18 | `4` | `Sichuan` | `` | `GENERAL_LOCATION` | `Sichuan, Thailand` |
| 19 | `6` | `Egao` | `` | `GENERAL_LOCATION` | `Egao, Thailand` |
| 20 | `6` | `Gangxi` | `` | `GENERAL_LOCATION` | `Gangxi, Thailand` |

---

## 3. Deteksi Anomali Koordinat di Luar Wilayah Thailand (Bounding Box Anomaly)

* **Kriteria Batas Thailand:** Latitude `5.6° - 20.5° N`, Longitude `97.3° - 105.6° E`
* **Total Node di Luar Wilayah (Non-Foreign):** **162 node**

| Article ID | Nama Entitas | Koordinat (Lat, Lng) | Alamat OSM Ditemukan | Query Asal |
|:---|:---|:---|:---|:---|
| `1` | `Perak` | `(4.6608, 101.0748)` | Kedai Makan Selera Thailand, Laluan Taman Jat... | `Perak, Thailand` |
| `6` | `Guangxi` | `(22.7884, 108.3909)` | 中泰友谊园, 萧台路, 青秀区, 南宁市, 广西壮族自治区, 530201, 中国... | `Guangxi, Thailand` |
| `6` | `Guangxi Autonomous Province` | `(22.7884, 108.3909)` | 中泰友谊园, 萧台路, 青秀区, 南宁市, 广西壮族自治区, 530201, 中国... | `Guangxi Autonomous, Thailand` |
| `6` | `Zhao` | `(-6.9236, 107.6167)` | Dapur Thailand, Jalan Kaca Kaca Wetan, Paleda... | `Zhao, Thailand` |
| `21` | `People ' s Republic of China` | `(29.5425, 87.6481)` | 赤那村, 达居乡, 昂仁县 ངམ་རིང་རྫོང།, 日喀则市 གཞིས་ཀ་རྩེ་ག... | `People ' s Republic of China, China` |
| `42` | `Kathmandu` | `(27.7158, 85.3323)` | Nepal Thailand Trade Co-operation Pvt. Ltd, T... | `Kathmandu, Thailand` |
| `42` | `Tang Province` | `(35.6976, 139.7842)` | Smile Thailand, JR浅草橋駅, 浅草橋一丁目, 浅草橋, 台東区, 東京都... | `Tang, Thailand` |
| `50` | `Netherlands` | `(52.1209, 4.6594)` | Thailandsingel, Evenaar-Oost, Hoge Zijde, Alp... | `Netherlands, Thailand` |
| `50` | `Rotterdam` | `(51.8791, 4.5236)` | Eetcafe Thailand, 208-212, Zenostraat, Zenobu... | `Rotterdam, Thailand` |
| `58` | `South China Sea` | `(16.3212, 111.9789)` | Disputes between Vietnam and China in South C... | `South China Sea, China` |
| `78` | `Indonesia` | `(-6.2319, 106.8281)` | Kedutaan Besar Thailand, Jalan Mega Kuningan ... | `Indonesia, Thailand` |
| `78` | `Republic of Indonesia` | `(-6.2319, 106.8281)` | Kedutaan Besar Thailand, Jalan Mega Kuningan ... | `Republic of Indonesia, Thailand` |
| `80` | `Karachi Province` | `(24.9197, 67.0638)` | D Thailand - Azizabad, Hussainabad Street, Ay... | `Karachi, Thailand` |
| `88` | `Tang Province` | `(35.6976, 139.7842)` | Smile Thailand, JR浅草橋駅, 浅草橋一丁目, 浅草橋, 台東区, 東京都... | `Tang, Thailand` |
| `88` | `of the City` | `(34.1020, -118.3063)` | Thailand Plaza, 5321, Hollywood Boulevard, Th... | `of the City, Thailand` |
| `90` | `Yue` | `(-26.0336, 27.9223)` | Thailand Crescent, Cosmo City, Johannesburg W... | `Yue, Thailand` |
| `95` | `Republic of China` | `(39.9217, 116.4304)` | 中华人民共和国外交部, 吉市口路, 朝外街道, 朝阳区, 北京市, 100004, 中国... | `Republic of China, China` |
| `102` | `42nd` | `(14.4709, 120.9632)` | Thailand, Zapote III, Bacoor, Cavite, Calabar... | `42nd, Thailand` |
| `142` | `China Sea` | `(16.3212, 111.9789)` | Disputes between Vietnam and China in South C... | `China Sea, China` |
| `142` | `Philippines` | `(7.4932, 124.7247)` | Thailand, Banisilan, Cotabato, Soccsksargen, ... | `Philippines, Thailand` |

---

## 4. Metrik Kinerja & Cache OSM

* **Total Entri Cache di `geocode_cache.json`:** **12,940 entri**
* **Rata-rata Waktu Eksekusi Geocoding:** ~12-15 ms/node (ketika cache hit tinggi)

