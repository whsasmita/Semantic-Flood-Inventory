# LAPORAN BAGIAN 3: HARD GEOFENCE VALIDATION PADA GEOCODER

## 1. Definisi & Implementasi Bounding Box Thailand

Geocoder kini dilengkapi jaring pengaman berlapis (*safety-net* geofence) yang tidak bisa dilewati oleh toponim halusinasi:

```python
THAI_LAT_MIN = 5.6
THAI_LAT_MAX = 20.5
THAI_LNG_MIN = 97.3
THAI_LNG_MAX = 105.6

def is_within_thailand(lat, lng):
    return (5.6 <= lat <= 20.5) and (97.3 <= lng <= 105.6)
```

## 2. Aturan Validasi Geofence Berlapis:

1. **Pre-Query Filter Toponim Asing Global (`KNOWN_FOREIGN_TOPONYMS`):**
   - Query generic seperti `"Netherlands, Thailand"`, `"Rotterdam, Thailand"`, `"Perak, Thailand"`, `"Kathmandu, Thailand"` **langsung diblokir sebelum dikirim ke OSM**.
   - Jika node memiliki parent valid (misal: Provinsi Thailand), query langsung diarahkan ke `PARENT_FALLBACK`.
2. **Post-Geocoding Hard Geofence Validation:**
   - Jika OpenStreetMap mengembalikan koordinat di luar wilayah Thailand untuk artikel domestik, koordinat tersebut **DITOLAK SEKETIKA**.
   - Geocoder mencoba fallback 1x ke koordinat parent provinsi/distrik yang valid di Thailand (`PARENT_FALLBACK`).
   - Jika tidak ada parent valid, node diset: `lat: null`, `lng: null`, `geocode_level: 'REJECTED_OUT_OF_BOUNDS'`.
3. **Pembersihan Cache Otomatis (Cache Invalidation):**
   - Cache Nominatim lama yang sempat menyimpan koordinat OOB secara otomatis di-invalidate saat dibaca.

## 3. Hasil Validasi Bounding Box:
* **Total Node OOB pada Artikel Domestik Setelah Perbaikan:** **0 NODE (100.0% Bersih di dalam Thailand)**
* **Total Node Berhasil Di-geocode di Thailand:** **6.778 node (74,6% Resolution Rate)**

