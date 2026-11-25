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

            golds = [g.get("text", g) if isinstance(g, dict) else str(g) for g in raw_golds]
            preds = [p.get("text", p) if isinstance(p, dict) else str(p) for p in raw_preds]

            matched_gold_indices = set()
            matched_pred_indices = set()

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

            unmatched_preds = [preds[i] for i in range(len(preds)) if i not in matched_pred_indices]
            unmatched_golds = [golds[i] for i in range(len(golds)) if i not in matched_gold_indices]

            if unmatched_preds or unmatched_golds:
                error_logs.append({
                    "article_id": aid,
                    "category": cat,
                    "false_positives": unmatched_preds,
                    "false_negatives": unmatched_golds
                })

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
