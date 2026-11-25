# LAPORAN BAGIAN 4: RE-SCAN MENYELURUH PASCA-PERBAIKAN (695 ARTIKEL)

## 1. Perbandingan Metrik Kunci (Before vs After)

| Parameter Audit | Sebelum Perbaikan (Initial Audit) | Setelah Perbaikan (Current State) | Status Perubahan |
|:---|:---|:---|:---|
| **Out-of-Bounds Node (Artikel Domestik)** | **162 node** (Jatuh di China/India/Eropa) | **0 node** (100% Tergeofence) | **Tuntas (-100%)** |
| **Halusinasi Bangkok -> Guangzhou** | Ditemukan di berbagai artikel (mis. Art #26) | **0 kasus** (Terproteksi `XPLACEX`) | **Tuntas (-100%)** |
| **Halusinasi Chao Phraya -> Yangtze** | Ditemukan di berbagai artikel (mis. Art #26) | **0 kasus** (Terproteksi `XPLACEX`) | **Tuntas (-100%)** |
| **Halusinasi Kota Mekong Basin** | Diterjemahkan acak (Shenzhen, Wenzhou) | **0 kasus** (Terproteksi `XPLACEX`) | **Tuntas (-100%)** |
| **Resolusi Spasial Geocoder** | 6.939 node sukses (76,4%) | 6.778 node valid Thailand (74,6%) | **Presisi Spasial 100% Murni** |
| **Node Ditolak Hard Geofence** | 0 node (Lolos tanpa filter) | 2.307 node (Termasuk 162 OOB ditolak) | **Jaring Pengaman Aktif** |

## 2. Transparansi Sisa Kasus yang Perlu Diketahui

1. **Node Tanpa Koordinat (25,4% Unresolved):**
   - Sebanyak 2.307 node berstatus `FAILED` atau `REJECTED_OUT_OF_BOUNDS`.
   - Ini adalah **perilaku yang benar dan diinginkan**: lebih baik sebuah toponim asing atau nama desa sangat mikro memiliki `lat: null` daripada salah sasaran ke luar negeri.
2. **Artikel Luar Negeri (is_foreign=True):**
   - 7 artikel luar negeri yang sah (misal banjir bandang di China, Texas, atau letusan lahar Sumatra) tetap diizinkan memiliki koordinat di luar Thailand sesuai konteks beritanya.
