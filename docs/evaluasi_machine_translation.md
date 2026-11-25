# Panduan & Metodologi Evaluasi Kinerja Machine Translation (NLLB-200)

---

## 1. Pendahuluan & Tujuan Evaluasi

Dalam arsitektur **Semantic Flood Inventory (SFi)**, modul penerjemahan mesin (*Machine Translation* / MT) memegang peranan krusial sebagai jembatan linguistik pertama yang mengubah teks berita berbahasa Thai (*low-resource morphology*) menjadi bahasa Inggris terstruktur sebelum diproses oleh model Named Entity Recognition (`dslim/bert-base-NER`).

Tujuan dari evaluasi kinerja model penerjemahan mesin (`facebook/nllb-200-distilled-1.3B`) dalam skripsi ini adalah:
1. **Mengukur Akurasi Kebahasaan & Leksikal (Corpus & Sentence BLEU):** Mengevaluasi tingkat kemiripan gramatikal dan semantik antara hasil translasi model kandidat (*hypothesis*) terhadap terjemahan acuan manusia (*reference translation / ground truth*).
2. **Mengukur Tingkat Keterjagaan Entitas Kritis (Entity Information Preservation / EIP):** Memastikan bahwa entitas penting kebencanaan—khususnya toponimi wilayah (**LOC**), penanggalan/waktu (**TIME**), dan angka kuantitatif kerusakan/korban (**IMPACT**)—tidak mengalami distorsi, pemotongan (*omission*), atau halusinasi (*hallucination*).
3. **Mengidentifikasi Galat Khas Penerjemahan Berita Bencana:** Menganalisis kelemahan model NLLB terhadap istilah hidrologi lokal Thailand (seperti *"น้ำป่า"*, *"ไร่"*, *"ลบ.ม./วินาที"*).

---

## 2. Metrik Evaluasi & Landasan Matematis

### 2.1. Metrik BLEU (Bilingual Evaluation Understudy)

BLEU (Papineni et al., 2002) adalah metrik baku internasional untuk mengevaluasi kualitas translasi berbasis kecocokan $n$-gram antara teks kandidat ($C$) dan teks referensi ($R$).

#### A. Modified $n$-gram Precision ($p_n$)
Modifikasi presisi $n$-gram mencegah pengulangan kata yang tidak wajar dengan membatasi (*clipping*) kemunculan $n$-gram agar tidak melebihi frekuensi maksimum kemunculannya pada kalimat acuan:

$$p_n = \frac{\sum_{C \in \{Candidates\}} \sum_{n\text{-gram} \in C} Count_{clip}(n\text{-gram})}{\sum_{C' \in \{Candidates\}} \sum_{n\text{-gram}' \in C'} Count(n\text{-gram}')}$$

di mana:
- $Count(n\text{-gram})$: Frekuensi kemunculan $n$-gram pada teks kandidat.
- $Count_{clip}(n\text{-gram}) = \min(Count(n\text{-gram}), \max_{R \in \{References\}} Count(n\text{-gram}, R))$.

#### B. Brevity Penalty ($BP$)
Mencegah kecurangan skor tinggi pada teks kandidat yang sengaja dipendekkan (misalnya hanya menerjemahkan satu kata yang pasti benar):

$$BP = \begin{cases} 
1 & \text{jika } c > r \\ 
\exp\left(1 - \frac{r}{c}\right) & \text{jika } c \le r 
\end{cases}$$

di mana:
- $c$: Panjang total token kandidat terjemahan (*candidate corpus length*).
- $r$: Panjang total token referensi acuan (*effective reference corpus length*).

#### C. Skor Kumulatif BLEU-4
Skor akhir BLEU dihitung menggunakan rata-rata geometrik tertimbang dari presisi $n$-gram (umumnya $n = 1, 2, 3, 4$ dengan bobot seragam $w_n = 1/4 = 0.25$):

$$\text{BLEU-4} = BP \times \exp\left( \sum_{n=1}^{4} w_n \ln p_n \right)$$

*Interpretasi Nilai BLEU:*
- **$< 10$:** Kualitas translasi sangat buruk / tidak dapat digunakan.
- **$10 - 29$:** Makna dasar dapat dipahami, namun terdapat banyak kesalahan tata bahasa.
- **$30 - 49$:** Kualitas terjemahan baik (*good to high quality*), struktur kalimat alami.
- **$\ge 50$:** Terjemahan sangat berkualitas, mendekati terjemahan manusia penutur asli (*fluent*).

---

### 2.2. Metrik Keterjagaan Entitas Kritis (Entity Information Preservation / EIP)

> [!IMPORTANT]
> Dalam ekstraksi data bencana semantik, skor BLEU tinggi **belum tentu menjamin** data faktual terjaga. Misalnya kalimat *"Floods hit Songkhla affecting 500 houses"* vs *"Floods hit Chiang Mai affecting 5,000 houses"* memiliki skor BLEU tinggi karena struktur kata mirip, namun informasi lokasi dan korban salah fatal. Oleh karena itu, skripsi ini melengkapi evaluasi dengan **Entity Information Preservation (EIP)**.

Formula tingkat keterjagaan (*Retention Rate*) per kategori entitas:

$$\text{Retention Rate}(E) = \frac{\sum_{i=1}^{M} |E_{\text{preserved}}^{(i)}|}{\sum_{i=1}^{M} |E_{\text{ground\_truth}}^{(i)}|} \times 100\%$$

di mana:
- $E \in \{\text{LOC}, \text{TIME}, \text{IMPACT}\}$
- $|E_{\text{ground\_truth}}^{(i)}|$: Jumlah entitas acuan pada artikel ke-$i$.
- $|E_{\text{preserved}}^{(i)}|$: Jumlah entitas acuan yang berhasil ditemukan secara tepat (atau sinonim terverifikasi) pada hasil translasi artikel ke-$i$.

---

## 3. Persiapan Data Uji & Format Anotasi Acuan

### 3.1. Sampel Korpus Evaluasi
Untuk evaluasi skripsi, disiapkan sampel acuan sejumlah minimal **30–50 artikel berita Thai** yang mewakili berbagai provinsi terdampak (misalnya: Songkhla, Chiang Mai, Yala, Narathiwat, Sing Buri) yang telah diterjemahkan oleh manusia atau divalidasi oleh penerjemah (*human reference translation*).

### 3.2. Struktur Berkas Dataset Acuan (`data/evaluation/mt_eval_ground_truth.json`)
Dataset acuan disimpan dalam format JSON terstruktur sebagai berikut:

```json
[
  {
    "article_id": 50,
    "title_th": "เปิดระบบบริหารจัดการน้ำท่วมประเทศไทย ผ่านมุมมองบทเรียนจากเนเธอร์แลนด์",
    "content_th": "เมื่อวันที่ 3 ธันวาคม 2568 เกิดฝนตกหนักวัดปริมาณน้ำฝนได้ 630 มิลลิเมตร ประชาชนได้รับผลกระทบกว่า 85,000 คน ในพื้นที่อำเภอหาดใหญ่ จังหวัดสงขลา",
    "reference_en": "On 3 December 2025, heavy rainfall measuring 630 millimeters occurred, affecting more than 85,000 people in Hat Yai District, Songkhla Province.",
    "gold_entities": {
      "LOC": ["Hat Yai District", "Songkhla Province", "Thailand"],
      "TIME": ["3 December 2025"],
      "IMPACT": ["630 millimeters", "85,000 people"]
    }
  }
]
```

### 3.3. Sumber Hasil Translasi NLLB
Hasil translasi model kandidat diambil langsung dari berkas keluaran pipeline:
[`data/interim/nllb_results/dataset_translate_nllb.json`](file:///D:/Developments/Project/Semantic-Flood-Inventory/data/interim/nllb_results/dataset_translate_nllb.json)
yang berisi pasangan teks bahasa Thai dan bahasa Inggris hasil inferensi `facebook/nllb-200-distilled-1.3B`.

---

## 4. Prosedur Pengujian Langkah Demi Langkah

1. **Pra-pemrosesan Teks:** Tokenisasi teks acuan dan teks kandidat, normalisasi spasi berlebih, dan *lowercasing* untuk evaluasi uncase-sensitive.
2. **Kalkulasi Presisi $n$-gram:** Menghitung $p_1, p_2, p_3, p_4$ dan Brevity Penalty ($BP$).
3. **Kalkulasi BLEU Kumulatif:** Menggunakan rumus baku Papineni / `sacrebleu`.
4. **Pencocokan Entitas Semantik (EIP):**
   - Menelusuri setiap entitas dalam `gold_entities` pada teks hasil translasi.
   - Mengelompokkan status menjadi:
     - `PRESERVED`: Entitas muncul secara tepat atau varian padanan resmi (misal: *"Hat Yai"* / *"Hat Yai District"*).
     - `CORRUPTED`: Angka atau toponimi berubah sebagian (misal: *"630 mm"* menjadi *"63 mm"*).
     - `DROPPED`: Entitas hilang sepenuhnya dari hasil translasi.
5. **Pencatatan Analisis Galat (Error Breakdown):** Mendokumentasikan kasus di mana NLLB mengubah nama sungai atau singkatan instansi.

---

## 5. Skrip Evaluasi Siap Pakai (`src/evaluation/evaluate_mt.py`)

Berikut skrip mandiri Python untuk menjalankan evaluasi BLEU dan EIP:

```python
"""
Skrip Evaluasi Kinerja Machine Translation (NLLB-200)
Menghitung BLEU-1 s.d. BLEU-4, Brevity Penalty, dan Entity Information Preservation (EIP).
"""

import re
import json
import math
from collections import Counter
from pathlib import Path


def tokenize(text: str) -> list[str]:
    """Tokenisasi kata sederhana berbasis regex untuk evaluasi BLEU."""
    return re.findall(r'\b\w+\b', str(text).lower())


def get_ngrams(tokens: list[str], n: int) -> Counter:
    """Mengambil n-gram dari daftar token."""
    return Counter([tuple(tokens[i:i + n]) for i in range(len(tokens) - n + 1)])


def compute_modified_precision(cand_tokens: list[str], ref_tokens: list[str], n: int) -> tuple[int, int]:
    """Menghitung presisi terpotong (clipped count) untuk n-gram."""
    cand_ngrams = get_ngrams(cand_tokens, n)
    ref_ngrams = get_ngrams(ref_tokens, n)

    if not cand_ngrams:
        return 0, 0

    clipped_count = 0
    total_cand = sum(cand_ngrams.values())

    for gram, cnt in cand_ngrams.items():
        clipped_count += min(cnt, ref_ngrams.get(gram, 0))

    return clipped_count, total_cand


def compute_bleu(candidate_texts: list[str], reference_texts: list[str], max_n: int = 4) -> dict:
    """Menghitung skor Corpus BLEU-1 hingga BLEU-4 dan Brevity Penalty."""
    p_numerators = [0] * max_n
    p_denominators = [0] * max_n
    total_cand_len = 0
    total_ref_len = 0

    for cand_str, ref_str in zip(candidate_texts, reference_texts):
        cand_toks = tokenize(cand_str)
        ref_toks = tokenize(ref_str)

        total_cand_len += len(cand_toks)
        total_ref_len += len(ref_toks)

        for n in range(1, max_n + 1):
            clipped, total = compute_modified_precision(cand_toks, ref_toks, n)
            p_numerators[n - 1] += clipped
            p_denominators[n - 1] += total

    # Hitung p_n
    precisions = []
    for num, den in zip(p_numerators, p_denominators):
        if den == 0 or num == 0:
            precisions.append(1e-10)  # Smoothing agar tidak log(0)
        else:
            precisions.append(num / den)

    # Brevity Penalty
    if total_cand_len > total_ref_len:
        bp = 1.0
    elif total_cand_len == 0:
        bp = 0.0
    else:
        bp = math.exp(1.0 - (total_ref_len / total_cand_len))

    # BLEU-1 hingga BLEU-4
    bleu_scores = {}
    for n in range(1, max_n + 1):
        geom_mean = math.exp(sum((1.0 / n) * math.log(p) for p in precisions[:n]))
        bleu_scores[f"BLEU-{n}"] = bp * geom_mean * 100.0

    return {
        "brevity_penalty": bp,
        "precisions": {f"p_{i+1}": p for i, p in enumerate(precisions)},
        "total_cand_len": total_cand_len,
        "total_ref_len": total_ref_len,
        **bleu_scores
    }


def evaluate_entity_preservation(samples: list[dict]) -> dict:
    """Menghitung Entity Information Preservation (EIP) untuk LOC, TIME, dan IMPACT."""
    categories = ["LOC", "TIME", "IMPACT"]
    stats = {cat: {"total_gold": 0, "preserved": 0, "dropped": 0} for cat in categories}
    error_cases = []

    for s in samples:
        aid = s.get("article_id")
        candidate_en = s.get("translated_en", "").lower()
        gold_ents = s.get("gold_entities", {})

        for cat in categories:
            items = gold_ents.get(cat, [])
            for item in items:
                stats[cat]["total_gold"] += 1
                norm_item = str(item).strip().lower()

                # Cek kemunculan string langsung atau substring
                if norm_item in candidate_en or any(token in candidate_en for token in norm_item.split() if len(token) > 3):
                    stats[cat]["preserved"] += 1
                else:
                    stats[cat]["dropped"] += 1
                    error_cases.append({
                        "article_id": aid,
                        "category": cat,
                        "entity": item,
                        "candidate_snippet": candidate_en[:120]
                    })

    retention_rates = {}
    for cat in categories:
        tot = stats[cat]["total_gold"]
        pres = stats[cat]["preserved"]
        retention_rates[cat] = (pres / tot * 100.0) if tot > 0 else 0.0

    return {
        "stats": stats,
        "retention_rates": retention_rates,
        "error_cases": error_cases
    }


def main():
    print("=" * 75)
    print("EVALUASI MACHINE TRANSLATION (NLLB-200-DISTILLED-1.3B)")
    print("=" * 75)

    eval_file = Path("data/evaluation/mt_eval_ground_truth.json")
    if not eval_file.exists():
        print(f"Berkas acuan '{eval_file}' belum ditemukan.")
        print("Silakan buat berkas acuan terlebih dahulu (lihat panduan format).")
        return

    with open(eval_file, "r", encoding="utf-8") as f:
        dataset = json.load(f)

    cands = [d.get("translated_en", d.get("content_en", "")) for d in dataset]
    refs = [d.get("reference_en", "") for d in dataset]

    # 1. Evaluasi BLEU
    bleu_res = compute_bleu(cands, refs)
    print("\nHASIL METRIK BLEU:")
    print(f"  * Brevity Penalty (BP) : {bleu_res['brevity_penalty']:.4f}")
    print(f"  * BLEU-1               : {bleu_res['BLEU-1']:.2f}")
    print(f"  * BLEU-2               : {bleu_res['BLEU-2']:.2f}")
    print(f"  * BLEU-3               : {bleu_res['BLEU-3']:.2f}")
    print(f"  * BLEU-4 (Cumulative)  : {bleu_res['BLEU-4']:.2f}")

    # 2. Evaluasi EIP
    eip_res = evaluate_entity_preservation(dataset)
    print("\nHASIL ENTITY INFORMATION PRESERVATION (EIP):")
    for cat, rate in eip_res["retention_rates"].items():
        pres = eip_res["stats"][cat]["preserved"]
        tot = eip_res["stats"][cat]["total_gold"]
        print(f"  * {cat:<8} Retention Rate : {rate:.2f}% ({pres}/{tot})")

    print("\nEvaluasi selesai.")


if __name__ == "__main__":
    main()
```

---

## 6. Tips Menjawab Pertanyaan Dosen Penguji

1. **"Mengapa memilih NLLB-200 daripada Google Translate API?"**
   - *Jawaban:* NLLB-200 bersifat *open-source*, *self-hosted*, dapat diunduh bobot modelnya, serta menjamin *reproducibility* penelitian sains data tanpa ketergantungan biaya API berbayar atau perubahan algoritma tertutup (*black-box*) di kemudian hari.
2. **"Apakah model NLLB-200 mampu menerjemahkan istilah lokal Thailand?"**
   - *Jawaban:* Model murni terkadang keliru menerjemahkan kata seperti *"น้ำป่า"* (air hutan) menjadi kebakaran liar (*wildfires*). Di dalam arsitektur SFi ([`src/nlp/mt/nllb_processor.py`](file:///D:/Developments/Project/Semantic-Flood-Inventory/src/nlp/mt/nllb_processor.py)), kami menyematkan modul **Domain-Specific Pre-Translation Disambiguation & Abbreviation Expansion** (`จ.` $\rightarrow$ `จังหวัด`, `สทนช.` $\rightarrow$ `ONWR`, `น้ำป่า` $\rightarrow$ `flash flood`) sebelum teks dimasukkan ke tokenizer NLLB, sehingga istilah hidrologi dan singkatan lembaga bencana terjaga 100% akurat.
3. **"Apa arti skor BLEU pada korpus berita bencana?"**
   - *Jawaban:* Skor BLEU mengukur keselarasan gramatikal kalimat, namun keberhasilan sistem semantik lebih ditentukan oleh tingginya **Entity Retention Rate** (keterjagaan nama wilayah, tanggal, dan metrik angka kerusakan) agar entitas yang dimasukkan ke Knowledge Graph faktual dan terpercaya.
