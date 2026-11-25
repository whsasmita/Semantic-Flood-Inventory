# Panduan & Metodologi Evaluasi Kinerja Model Named Entity Recognition (NER)

---

## 1. Pendahuluan & Tujuan Evaluasi

Modul Named Entity Recognition (NER) dalam sistem **Semantic Flood Inventory (SFi)** bertugas mengekstrak tiga entitas inti kebencanaan (*Triplet Core Entities*) dari teks berita:
1. **LOC (Lokasi Geografis & Titik Bahaya):** Provinsi, distrik, subdistrik, desa, sungai/saluran air, jalan, atau landmark terdampak banjir.
2. **TIME (Waktu Kejadian):** Tanggal spesifik, hari, bulan, penanggalan Kalender Buddhis (*Buddhist Era* / BE), maupun ekspresi temporal relatif.
3. **IMPACT (Dampak Bencana Kuantitatif):** Metrik korban jiwa, pengungsi, rumah tangga terdampak, bangunan rusak, luas lahan terendam (*rai*), tinggi air (cm/meter), curah hujan (mm), debit air ($m^3/s$), dan kerugian/bantuan moneter (baht).

### Tujuan Evaluasi:
- **Mengukur Ketepatan Ekstraksi:** Menilai seberapa presisi model mengenali entitas tanpa memasukkan kata benda umum (*non-entity noise*).
- **Mengukur Daya Temu Kembali (*Coverage / Recall*):** Memastikan seluruh informasi bencana yang disebutkan pada teks berita berhasil ditangkap.
- **Memvalidasi Efektivitas Pendekatan Hibrida (*Hybrid Architecture*):** Membuktikan keunggulan penggabungan model Transformer Pre-trained (`dslim/bert-base-NER`) dengan *Thai Gazetteer Matching* serta *Span-Aware Regex + Normalizer* dibandingkan model *off-the-shelf* tunggal.

---

## 2. Format Anotasi & Standar Evaluasi (`seqeval` vs Span-Level)

Dalam pustaka evaluasi NLP internasional, terdapat dua pendekatan baku untuk mengevaluasi model ekstraksi entitas:

### 2.1. Standar Evaluasi BIO Tagging (`seqeval`)
`seqeval` adalah standar evaluasi berbasis urutan token (*token-level sequence labeling*) dengan skema anotasi BIO (Beginning, Inside, Outside):
- `B-LOC`: Token pertama dari entitas lokasi (contoh: *"Songkhla"*).
- `I-LOC`: Token lanjutan dari entitas lokasi majemuk (contoh: *"Province"* pada *"Songkhla Province"*).
- `B-TIME` / `I-TIME`: Token awal dan lanjutan entitas waktu (contoh: *"3"* $\rightarrow$ `B-TIME`, *"December"* $\rightarrow$ `I-TIME`, *"2025"* $\rightarrow$ `I-TIME`).
- `B-IMPACT` / `I-IMPACT`: Token awal dan lanjutan entitas dampak kuantitatif (contoh: *"630"* $\rightarrow$ `B-IMPACT`, *"millimeters"* $\rightarrow$ `I-IMPACT`).
- `O`: Token di luar entitas (*Outside*).

### 2.2. Standar Evaluasi Berbasis Rentang (*Span-Level Evaluation*)
Pada teks terjemahan atau ekstraksi berbasis gazetteer & regex, evaluasi berbasis entitas utuh (*entity span*) sering kali lebih representatif dan realistis:
1. **Exact Match (Ketat):** Suatu prediksi dihitung sebagai **True Positive (TP)** jika dan hanya jika label kelasnya sama dan rentang string teksnya cocok 100% dengan anotasi acuan (*ground truth*).
2. **Relaxed / Partial Match (Fleksibel):** Suatu prediksi dihitung sebagai kecocokan parsial jika label kelasnya sama dan terdapat tumpang tindih kata (*token overlap Jaccard* $\ge 0.5$ atau relasi *substring containment*), misalnya prediksi *"Hat Yai District"* cocok dengan acuan *"Hat Yai"*.

---

## 3. Landasan Matematis & Metrik Evaluasi

Evaluasi dihitung berdasarkan tabel kontingensi untuk setiap kelas entitas $c \in \{\text{LOC}, \text{TIME}, \text{IMPACT}\}$:

| Simbol | Definisi Teknis |
| :---: | :--- |
| **$TP_c$** | **True Positive:** Entitas kelas $c$ yang dianotasi acuan dan **berhasil diekstrak secara benar** oleh sistem. |
| **$FP_c$** | **False Positive:** Entitas yang diekstrak oleh sistem sebagai kelas $c$, namun **tidak ada dalam anotasi acuan** (halusinasi / over-ekstraksi). |
| **$FN_c$** | **False Negative:** Entitas kelas $c$ yang ada dalam anotasi acuan, namun **terlewat / gagal diekstrak** oleh sistem (*omission*). |

### 3.1. Precision ($P_c$)
Proporsi entitas yang diprediksi benar dari seluruh entitas yang diekstrak oleh sistem:

$$\text{Precision}_c = \frac{TP_c}{TP_c + FP_c}$$

### 3.2. Recall ($R_c$)
Proporsi entitas acuan yang berhasil ditangkap oleh sistem:

$$\text{Recall}_c = \frac{TP_c}{TP_c + FN_c}$$

### 3.3. F1-Score ($F1_c$)
Rata-rata harmonik antara Precision dan Recall:

$$F1_c = 2 \times \frac{\text{Precision}_c \times \text{Recall}_c}{\text{Precision}_c + \text{Recall}_c} = \frac{2 \cdot TP_c}{2 \cdot TP_c + FP_c + FN_c}$$

### 3.4. Agregasi Rata-rata: Macro-Average vs Micro-Average

- **Macro-Averaged F1 (Memberi bobot setara pada setiap kelas entitas):**
  Direkomendasikan dalam evaluasi skripsi karena memperlakukan kelas yang jarang muncul (seperti `IMPACT`) setara dengan kelas yang sering muncul (`LOC`):

  $$\text{Macro-F1} = \frac{1}{|C|} \sum_{c \in C} F1_c \quad \text{di mana } C = \{\text{LOC}, \text{TIME}, \text{IMPACT}\}$$

- **Micro-Averaged F1 (Agregasi global seluruh token/entitas):**
  
  $$\text{Micro-F1} = \frac{2 \cdot \sum_{c} TP_c}{2 \cdot \sum_{c} TP_c + \sum_{c} FP_c + \sum_{c} FN_c}$$

---

## 4. Metodologi Analisis Galat (Error Analysis)

Untuk pembahasan bab hasil dan evaluasi skripsi, seluruh galat dikelompokkan ke dalam 4 kategori galat utama:

```mermaid
pie title Distribusi Tipikal Galat NER
    "Boundary Toponym Error" : 35
    "Unattached Metric Unit" : 25
    "Temporal BE Conversion" : 20
    "Negative Gazetteer Leakage" : 20
```

1. **Boundary Toponym Error (Galat Batas Toponimi):**
   - *Penyebab:* Model transformer hanya mengekstrak kata inti tanpa penanda administratif, misalnya mengekstrak *"Muang"* bukan *"Muang Songkhla District"*.
   - *Solusi SFi:* Menggabungkan hasil BERT dengan *Thai Gazetteer Linking* pada [`src/data_fusion/fusion_data.py`](file:///D:/Developments/Project/Semantic-Flood-Inventory/src/data_fusion/fusion_data.py) yang menautkan kembali ke hierarki induk resmi.
2. **Unattached Metric Unit (Pemisahan Angka dan Satuan Dampak):**
   - *Penyebab:* Teks bahasa Inggris hasil translasi memisahkan angka dengan satuan (misal: *"transferred 9 thousand"* ... kalimat selanjutnya *"baht per household"*).
   - *Solusi SFi:* Menerapkan *bilingual extraction* langsung ke teks Thai asli menggunakan pola `THAI_QUANTITY_MAPPINGS` pada [`src/nlp/ner/ner_processor.py`](file:///D:/Developments/Project/Semantic-Flood-Inventory/src/nlp/ner/ner_processor.py).
3. **Temporal Buddhist Era Misclassification:**
   - *Penyebab:* Tahun 2567 disalahartikan sebagai angka kuantitatif atau tahun masehi masa depan.
   - *Solusi SFi:* Fungsi `enrich_be_years()` yang mendeteksi rentang tahun $2400 \le BE \le 2599$ dan mengonversinya secara otomatis ($BE - 543$).
4. **Negative Gazetteer Leakage (Kata Benda Umum):**
   - *Penyebab:* Kata seperti *"road"*, *"hospital"*, *"Yangtze River"* sempat terdeteksi sebagai lokasi banjir lokal.
   - *Solusi SFi:* Memperketat `EXPANDED_FOREIGN_PROBE_CITIES` dan `FORBIDDEN_NER_LOCS` pada modul geocoder dan ontology builder.

---

## 5. Persiapan Dataset Acuan Anotasi (`data/evaluation/gold_standard_ner.json`)

Dataset uji acuan disimpan dalam format JSON:

```json
[
  {
    "article_id": 1,
    "text_th": "ฝนตกหนักน้ำท่วมอำเภอหาดใหญ่ จังหวัดสงขลา บ้านเรือนเสียหายกว่า 300 หลัง เมื่อ 3 ธ.ค. 2568",
    "text_en": "Heavy rain caused flooding in Hat Yai District, Songkhla Province, damaging over 300 homes on 3 Dec 2025.",
    "gold_entities": {
      "LOC": [
        {"text": "Hat Yai District", "admin_level": 2},
        {"text": "Songkhla Province", "admin_level": 1}
      ],
      "TIME": [
        {"text": "3 Dec 2025", "normalized": "2025-12-03"}
      ],
      "IMPACT": [
        {"text": "300 homes", "quantity": 300, "unit": "houses", "type": "StructuralImpact"}
      ]
    }
  }
]
```

---

## 6. Skrip Evaluasi Siap Pakai (`src/evaluation/evaluate_ner.py`)

Skrip ini mandiri (tanpa dependensi wajib eksternal), menghitung Precision, Recall, F1-Score per kelas, serta Macro Average:

```python
"""
Skrip Evaluasi Kinerja NER Pipeline (LOC, TIME, IMPACT)
Menghitung True Positives, False Positives, False Negatives, Precision, Recall, F1, dan Macro Average.
"""

import json
import re
import sys
from pathlib import Path


def normalize_str(s: str) -> str:
    if not s:
        return ""
    return re.sub(r'\s+', ' ', str(s)).strip().lower()


def is_match(pred: str, gold: str, mode: str = "exact") -> bool:
    p = normalize_str(pred)
    g = normalize_str(gold)
    if not p or not g:
        return False
    if p == g:
        return True
    if mode == "partial":
        if p in g or g in p:
            return True
        toks_p = set(p.split())
        toks_g = set(g.split())
        if toks_p and toks_g:
            inter = toks_p.intersection(toks_g)
            union = toks_p.union(toks_g)
            if len(inter) / len(union) >= 0.5:
                return True
    return False


def evaluate_ner_predictions(dataset: list[dict], match_mode: str = "exact") -> dict:
    categories = ["LOC", "TIME", "IMPACT"]
    stats = {cat: {"TP": 0, "FP": 0, "FN": 0} for cat in categories}
    error_logs = []

    for article in dataset:
        aid = article.get("article_id")
        gold_dict = article.get("gold_entities", {})
        pred_dict = article.get("predicted_entities", {})

        for cat in categories:
            raw_golds = gold_dict.get(cat, [])
            raw_preds = pred_dict.get(cat, [])

            # Ekstrak string murni
            golds = [g.get("text", g) if isinstance(g, dict) else str(g) for g in raw_golds]
            preds = [p.get("text", p) if isinstance(p, dict) else str(p) for p in raw_preds]

            matched_gold_indices = set()
            matched_pred_indices = set()

            # Cari kecocokan TP
            for p_idx, p_val in enumerate(preds):
                for g_idx, g_val in enumerate(golds):
                    if g_idx not in matched_gold_indices:
                        if is_match(p_val, g_val, mode=match_mode):
                            matched_gold_indices.add(g_idx)
                            matched_pred_indices.add(p_idx)
                            break

            tp = len(matched_pred_indices)
            fp = len(preds) - tp
            fn = len(golds) - len(matched_gold_indices)

            stats[cat]["TP"] += tp
            stats[cat]["FP"] += fp
            stats[cat]["FN"] += fn

            # Catat contoh galat
            unmatched_preds = [preds[i] for i in range(len(preds)) if i not in matched_pred_indices]
            unmatched_golds = [golds[i] for i in range(len(golds)) if i not in matched_gold_indices]

            if unmatched_preds or unmatched_golds:
                error_logs.append({
                    "article_id": aid,
                    "category": cat,
                    "false_positives": unmatched_preds,
                    "false_negatives": unmatched_golds
                })

    # Hitung Metrik P, R, F1
    results = {}
    f1_list = []
    p_list = []
    r_list = []

    for cat in categories:
        tp = stats[cat]["TP"]
        fp = stats[cat]["FP"]
        fn = stats[cat]["FN"]

        p = (tp / (tp + fp)) if (tp + fp) > 0 else 0.0
        r = (tp / (tp + fn)) if (tp + fn) > 0 else 0.0
        f1 = (2 * p * r / (p + r)) if (p + r) > 0 else 0.0

        results[cat] = {
            "TP": tp,
            "FP": fp,
            "FN": fn,
            "Precision": p * 100.0,
            "Recall": r * 100.0,
            "F1-Score": f1 * 100.0
        }
        p_list.append(p)
        r_list.append(r)
        f1_list.append(f1)

    macro_avg = {
        "Precision": (sum(p_list) / len(p_list)) * 100.0,
        "Recall": (sum(r_list) / len(r_list)) * 100.0,
        "F1-Score": (sum(f1_list) / len(f1_list)) * 100.0
    }

    return {
        "match_mode": match_mode,
        "per_category": results,
        "macro_average": macro_avg,
        "error_logs": error_logs
    }


def main():
    print("=" * 80)
    print("EVALUASI MODEL NER & EKSTRAKSI (LOC, TIME, IMPACT)")
    print("=" * 80)

    gt_path = Path("data/evaluation/gold_standard_ner.json")
    if not gt_path.exists():
        print(f"Berkas acuan '{gt_path}' belum ditemukan.")
        print("Silakan sediakan berkas anotasi acuan sesuai panduan format.")
        return

    with open(gt_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    for mode in ["exact", "partial"]:
        print(f"\n--- EVALUASI: {mode.upper()} MATCH ---")
        eval_res = evaluate_ner_predictions(data, match_mode=mode)

        print(f"{'Category':<12} | {'TP':<6} | {'FP':<6} | {'FN':<6} | {'Precision (%)':<14} | {'Recall (%)':<12} | {'F1-Score (%)':<12}")
        print("-" * 80)
        for cat, m in eval_res["per_category"].items():
            print(f"{cat:<12} | {m['TP']:<6} | {m['FP']:<6} | {m['FN']:<6} | {m['Precision']:<14.2f} | {m['Recall']:<12.2f} | {m['F1-Score']:<12.2f}")
        print("-" * 80)
        macro = eval_res["macro_average"]
        print(f"{'MACRO AVG':<12} | {'—':<6} | {'—':<6} | {'—':<6} | {macro['Precision']:<14.2f} | {macro['Recall']:<12.2f} | {macro['F1-Score']:<12.2f}")


if __name__ == "__main__":
    main()
```

---

## 7. Tips Menjawab Pertanyaan Dosen Penguji

1. **"Mengapa tidak menggunakan spaCy atau Stanford NER standar?"**
   - *Jawaban:* Model NER standar bahasa Inggris dilatih pada berita umum (CoNLL/Ontonotes) dan tidak memiliki pengenali entitas penanggalan Kalender Buddhis Thailand (`BE 2567`) maupun satuan kerusakan lokal (`rai`, `baht/household`, `cubic meters/sec`). Arsitektur hibrida kami mempertahankan ketepatan toponimi Thai melalui Gazetteer resmi dan menangkap metrik hidrologi melalui *bilingual extraction*.
2. **"Apa perbedaan Exact Match vs Partial Match?"**
   - *Jawaban:* Pada evaluasi toponimi, jika ground truth mencatat *"Hat Yai"* dan sistem memprediksi *"Hat Yai District"*, pada *Exact Match* ini dianggap FP dan FN (karena perbedaan 1 kata), padahal secara semantik dan geospasial entitas tersebut merujuk pada objek geografis yang sama persis. Oleh karena itu, skripsi menyajikan kedua metrik secara transparan.
3. **"Mengapa metrik Macro Average lebih tepat daripada Micro Average?"**
   - *Jawaban:* Entitas `LOC` muncul jauh lebih banyak (frekuensi tinggi) dibanding `IMPACT`. Jika hanya menggunakan Micro Average, skor akan didominasi oleh kelas lokasi, mengaburkan performa ekstraksi dampak. Macro Average memastikan performa pada entitas dampak diperlakukan secara setara.
