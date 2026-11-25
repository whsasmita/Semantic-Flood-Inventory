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

    precisions = []
    for num, den in zip(p_numerators, p_denominators):
        if den == 0 or num == 0:
            precisions.append(1e-10)
        else:
            precisions.append(num / den)

    if total_cand_len > total_ref_len:
        bp = 1.0
    elif total_cand_len == 0:
        bp = 0.0
    else:
        bp = math.exp(1.0 - (total_ref_len / total_cand_len))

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
        candidate_en = s.get("translated_en", s.get("content_en", "")).lower()
        gold_ents = s.get("gold_entities", {})

        for cat in categories:
            items = gold_ents.get(cat, [])
            for item in items:
                stats[cat]["total_gold"] += 1
                norm_item = str(item).strip().lower()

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
        print("Silakan sediakan berkas anotasi acuan sesuai panduan format.")
        return

    with open(eval_file, "r", encoding="utf-8") as f:
        dataset = json.load(f)

    cands = [d.get("translated_en", d.get("content_en", "")) for d in dataset]
    refs = [d.get("reference_en", "") for d in dataset]

    bleu_res = compute_bleu(cands, refs)
    print("\nHASIL METRIK BLEU:")
    print(f"  * Brevity Penalty (BP) : {bleu_res['brevity_penalty']:.4f}")
    print(f"  * BLEU-1               : {bleu_res['BLEU-1']:.2f}")
    print(f"  * BLEU-2               : {bleu_res['BLEU-2']:.2f}")
    print(f"  * BLEU-3               : {bleu_res['BLEU-3']:.2f}")
    print(f"  * BLEU-4 (Cumulative)  : {bleu_res['BLEU-4']:.2f}")

    eip_res = evaluate_entity_preservation(dataset)
    print("\nHASIL ENTITY INFORMATION PRESERVATION (EIP):")
    for cat, rate in eip_res["retention_rates"].items():
        pres = eip_res["stats"][cat]["preserved"]
        tot = eip_res["stats"][cat]["total_gold"]
        print(f"  * {cat:<8} Retention Rate : {rate:.2f}% ({pres}/{tot})")

    print("\nEvaluasi selesai.")


if __name__ == "__main__":
    main()
