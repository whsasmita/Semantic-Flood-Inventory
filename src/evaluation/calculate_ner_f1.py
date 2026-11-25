"""
Script Penghitung Evaluasi NER: Precision, Recall, dan F1-Score.
Mendukung Exact String Match dan Partial/Fuzzy Match (--partial-match).

Format Input (gold_standard_ner_candidate.json):
[
  {
    "article_id": 1,
    "title_th": "...",
    "content_th": "...",
    "predicted_entities": {
      "LOC": [{"text_th": "...", "text_en": "...", "category": "...", "source": "..."}],
      "TIME": [...],
      "IMPACT": [...]
    },
    "gold_entities": {
      "LOC": [{"text_th": "...", "category": "..."}] atau ["text_th_1", "text_th_2"],
      "TIME": [...],
      "IMPACT": [...]
    }
  },
  ...
]
"""

import argparse
import json
import os
import re
import sys
from collections import defaultdict


def normalize_text(text: str) -> str:
    """Normalisasi whitespace dan case untuk perbandingan string."""
    if not text:
        return ""
    text = re.sub(r'\s+', ' ', str(text)).strip()
    return text


def extract_entity_string(entity_item) -> str:
    """Ekstrak representasi teks entitas (prioritas: text_th -> text_en -> string mentah)."""
    if isinstance(entity_item, str):
        return normalize_text(entity_item)
    if isinstance(entity_item, dict):
        th = entity_item.get("text_th", "").strip()
        if th:
            return normalize_text(th)
        en = entity_item.get("text_en", "").strip() or entity_item.get("word", "").strip()
        if en:
            return normalize_text(en)
    return ""


def is_partial_match(str1: str, str2: str) -> bool:
    """
    Cek apakah dua entitas cocok secara partial/fuzzy:
    - Substring containment (satu string adalah substring dari string lain)
    - Token overlap Jaccard similarity >= 0.5
    """
    s1 = normalize_text(str1).lower()
    s2 = normalize_text(str2).lower()
    if not s1 or not s2:
        return False
    if s1 == s2:
        return True
    if s1 in s2 or s2 in s1:
        return True
    
    # Token Jaccard overlap
    tokens1 = set(re.findall(r'\w+', s1))
    tokens2 = set(re.findall(r'\w+', s2))
    if tokens1 and tokens2:
        intersection = tokens1.intersection(tokens2)
        union = tokens1.union(tokens2)
        if len(intersection) / len(union) >= 0.5:
            return True
            
    return False


def evaluate_ner(dataset: list, use_partial_match: bool = False) -> dict:
    """
    Hitung metrik Precision, Recall, F1 per kategori (LOC, TIME, IMPACT)
    dan catat detail False Positives (FP) serta False Negatives (FN) per artikel.
    """
    categories = ["LOC", "TIME", "IMPACT"]
    stats = {cat: {"TP": 0, "FP": 0, "FN": 0, "gold_total": 0, "pred_total": 0} for cat in categories}
    article_errors = []

    total_gold_across_all = 0

    for article in dataset:
        art_id = article.get("article_id", "Unknown")
        predicted_dict = article.get("predicted_entities", {})
        gold_dict = article.get("gold_entities", {})

        art_error_report = {"article_id": art_id, "categories": {}}

        for cat in categories:
            raw_preds = predicted_dict.get(cat, [])
            raw_golds = gold_dict.get(cat, [])

            # Ekstrak list representasi string unik (dedup per artikel)
            pred_strs = list(dict.fromkeys([extract_entity_string(p) for p in raw_preds if extract_entity_string(p)]))
            gold_strs = list(dict.fromkeys([extract_entity_string(g) for g in raw_golds if extract_entity_string(g)]))

            stats[cat]["gold_total"] += len(gold_strs)
            stats[cat]["pred_total"] += len(pred_strs)
            total_gold_across_all += len(gold_strs)

            tp = 0
            matched_gold_indices = set()
            false_positives = []

            for p_str in pred_strs:
                matched = False
                for g_idx, g_str in enumerate(gold_strs):
                    if g_idx in matched_gold_indices:
                        continue
                    if not use_partial_match:
                        # Exact String Match
                        if p_str.lower() == g_str.lower():
                            matched = True
                            matched_gold_indices.add(g_idx)
                            tp += 1
                            break
                    else:
                        # Partial / Fuzzy Match
                        if is_partial_match(p_str, g_str):
                            matched = True
                            matched_gold_indices.add(g_idx)
                            tp += 1
                            break
                if not matched:
                    false_positives.append(p_str)

            false_negatives = [g_str for g_idx, g_str in enumerate(gold_strs) if g_idx not in matched_gold_indices]

            fp = len(false_positives)
            fn = len(false_negatives)

            stats[cat]["TP"] += tp
            stats[cat]["FP"] += fp
            stats[cat]["FN"] += fn

            if false_positives or false_negatives:
                art_error_report["categories"][cat] = {
                    "false_positives": false_positives,
                    "false_negatives": false_negatives
                }

        if art_error_report["categories"]:
            article_errors.append(art_error_report)

    # Hitung Precision, Recall, F1
    results = {}
    micro_tp, micro_fp, micro_fn = 0, 0, 0

    for cat in categories:
        tp = stats[cat]["TP"]
        fp = stats[cat]["FP"]
        fn = stats[cat]["FN"]

        micro_tp += tp
        micro_fp += fp
        micro_fn += fn

        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * prec * rec) / (prec + rec) if (prec + rec) > 0 else 0.0

        results[cat] = {
            "gold_count": stats[cat]["gold_total"],
            "pred_count": stats[cat]["pred_total"],
            "TP": tp,
            "FP": fp,
            "FN": fn,
            "precision": prec,
            "recall": rec,
            "f1": f1
        }

    overall_prec = micro_tp / (micro_tp + micro_fp) if (micro_tp + micro_fp) > 0 else 0.0
    overall_rec = micro_tp / (micro_tp + micro_fn) if (micro_tp + micro_fn) > 0 else 0.0
    overall_f1 = (2 * overall_prec * overall_rec) / (overall_prec + overall_rec) if (overall_prec + overall_rec) > 0 else 0.0

    results["OVERALL_MICRO"] = {
        "gold_count": sum(stats[c]["gold_total"] for c in categories),
        "pred_count": sum(stats[c]["pred_total"] for c in categories),
        "TP": micro_tp,
        "FP": micro_fp,
        "FN": micro_fn,
        "precision": overall_prec,
        "recall": overall_rec,
        "f1": overall_f1
    }

    return {
        "results": results,
        "total_gold_across_all": total_gold_across_all,
        "errors": article_errors,
        "use_partial_match": use_partial_match
    }


def print_evaluation_report(eval_output: dict):
    """Cetak tabel evaluasi dan audit error secara rapi di konsol."""
    results = eval_output["results"]
    total_gold = eval_output["total_gold_across_all"]
    use_partial = eval_output["use_partial_match"]
    errors = eval_output["errors"]

    match_mode_str = "PARTIAL / FUZZY MATCH (Token Overlap / Substring)" if use_partial else "EXACT STRING MATCH (Text TH / EN)"

    print("=" * 95)
    print(f"=== HASIL EVALUASI NER (Metode: {match_mode_str}) ===")
    print("=" * 95)

    if total_gold == 0:
        print("\n[PERINGATAN]: Field 'gold_entities' pada dataset masih KOSONG (0 anotasi gold standard).")
        print("Metrik Precision/Recall/F1 belum dapat dihitung secara valid.")
        print("Silakan isi anotasi manual pada 'gold_entities' di file gold_standard_ner_candidate.json terlebih dahulu.\n")
        print("Ringkasan Entitas Terprediksi (Predicted Entities yang Siap Diverifikasi):")
        for cat in ["LOC", "TIME", "IMPACT"]:
            print(f"  * Kategori {cat:<6}: {results[cat]['pred_count']:<4} entitas terprediksi")
        print(f"  * Total Semua : {results['OVERALL_MICRO']['pred_count']:<4} entitas terprediksi")
        print("=" * 95)
        return

    # Tabel Evaluasi
    header = f"{'Kategori':<12} | {'Gold':<6} | {'Pred':<6} | {'TP':<5} | {'FP':<5} | {'FN':<5} | {'Precision':<10} | {'Recall':<10} | {'F1-Score':<10}"
    print(header)
    print("-" * 95)

    for cat in ["LOC", "TIME", "IMPACT"]:
        r = results[cat]
        print(f"{cat:<12} | {r['gold_count']:<6} | {r['pred_count']:<6} | {r['TP']:<5} | {r['FP']:<5} | {r['FN']:<5} | {r['precision']:<10.4f} | {r['recall']:<10.4f} | {r['f1']:<10.4f}")

    print("-" * 95)
    ov = results["OVERALL_MICRO"]
    print(f"{'OVERALL':<12} | {ov['gold_count']:<6} | {ov['pred_count']:<6} | {ov['TP']:<5} | {ov['FP']:<5} | {ov['FN']:<5} | {ov['precision']:<10.4f} | {ov['recall']:<10.4f} | {ov['f1']:<10.4f}")
    print("=" * 95)

    # Rincian Kesalahan per Artikel (Error Audit)
    if errors:
        print(f"\n=== AUDIT POLA KESALAHAN ({len(errors)} Artikel Memiliki Selisih) ===")
        for art_err in errors:
            art_id = art_err["article_id"]
            print(f"\n[Artikel #{art_id}]")
            for cat, details in art_err["categories"].items():
                fps = details["false_positives"]
                fns = details["false_negatives"]
                if fps:
                    print(f"  * {cat} False Positives (Diprediksi tapi tidak ada di Gold):")
                    for fp in fps:
                        print(f"      - '{fp}'")
                if fns:
                    print(f"  * {cat} False Negatives (Ada di Gold tapi tidak terprediksi):")
                    for fn in fns:
                        print(f"      - '{fn}'")
        print("=" * 95)


def main():
    parser = argparse.ArgumentParser(description="Hitung Precision, Recall, dan F1-Score untuk model NER.")
    parser.add_argument(
        "--input",
        type=str,
        default="data/benchmark/gold_standard_ner_candidate.json",
        help="Path ke file gold standard JSON (default: data/benchmark/gold_standard_ner_candidate.json)"
    )
    parser.add_argument(
        "--partial-match",
        action="store_true",
        help="Gunakan pencocokan partial/fuzzy (token overlap / substring) sebagai pembanding exact match."
    )
    args = parser.parse_args()

    if not os.path.exists(args.input):
        print(f"Error: File input '{args.input}' tidak ditemukan.")
        sys.exit(1)

    with open(args.input, "r", encoding="utf-8") as f:
        dataset = json.load(f)

    eval_output = evaluate_ner(dataset, use_partial_match=args.partial_match)
    print_evaluation_report(eval_output)


if __name__ == "__main__":
    main()
