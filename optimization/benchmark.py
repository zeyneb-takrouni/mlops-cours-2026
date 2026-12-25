"""Extension « Inférence optimisée » — étapes 2 et 3 : benchmark et contrôle de qualité.

Compare, sur le jeu de test réel, le modèle servi en production à ses variantes
(optimization/onnx_optimize.py) et à deux réglages de session ONNX Runtime :
  - « défaut » : réglages d'origine de l'API (threads = nombre de cœurs vus par le processus) ;
  - « réglée » : optimisations de graphe maximales, 1 thread, exécution séquentielle.

Pour chaque variante : taille du fichier, temps de chargement, latence d'UNE demande
(P50/P95/P99), débit par lots, et qualité par rapport au modèle de production (écart
maximal de probabilité, part des décisions identiques au seuil, ROC AUC, coût métier).
Une optimisation qui change une seule décision de crédit n'est pas acceptable.

Usage (racine du repo) :
    uv run python -m optimization.benchmark
Sorties : reports/inference/benchmark.json + reports/inference/benchmark.md
"""

import json
import os
import platform
import time
from pathlib import Path

import numpy as np
import onnxruntime as ort
import pandas as pd
from sklearn.metrics import roc_auc_score

from optimization.onnx_optimize import OUT_DIR, build_variants
from src.dataset_config import load_config
from src.train import TEST_CSV

N_SINGLE = 2000  # demandes unitaires chronométrées (le jeu de test est rejoué en boucle)
N_WARMUP = 200  # demandes de chauffe, non comptées
N_BATCH_REPEAT = 50  # répétitions du lot complet (débit)
N_LOAD = 5  # chargements de session pour le temps de chargement moyen
API_P95_MS = 4.8  # P95 de bout en bout de l'API en production (analyse du canary, Lab 7)
METADATA = Path("packaging/model/metadata.json")


def make_session(path: Path, tuned: bool) -> ort.InferenceSession:
    options = ort.SessionOptions()
    if tuned:
        options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    return ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])


def make_feed(cfg, X: pd.DataFrame) -> dict[str, np.ndarray]:
    """Même encodage que l'API (packaging/app/serve.py) : une entrée ONNX par colonne."""
    feed = {c: X[[c]].to_numpy(dtype=np.float64) for c in cfg.numeric}
    feed |= {c: X[[c]].fillna("").astype(str).to_numpy(dtype=object) for c in cfg.categorical}
    return feed


def latency_ms(session: ort.InferenceSession, rows: list[dict]) -> np.ndarray:
    for i in range(N_WARMUP):
        session.run(["probabilities"], rows[i % len(rows)])
    times = np.empty(N_SINGLE)
    for i in range(N_SINGLE):
        start = time.perf_counter_ns()
        session.run(["probabilities"], rows[i % len(rows)])
        times[i] = (time.perf_counter_ns() - start) / 1e6
    return times


def throughput(session: ort.InferenceSession, feed: dict, n_rows: int) -> float:
    session.run(["probabilities"], feed)
    start = time.perf_counter()
    for _ in range(N_BATCH_REPEAT):
        session.run(["probabilities"], feed)
    return n_rows * N_BATCH_REPEAT / (time.perf_counter() - start)


def load_time_ms(path: Path, tuned: bool) -> float:
    times = []
    for _ in range(N_LOAD):
        start = time.perf_counter()
        make_session(path, tuned)
        times.append((time.perf_counter() - start) * 1e3)
    return float(np.mean(times))


def main() -> None:
    cfg = load_config()
    threshold = float(json.loads(METADATA.read_text())["threshold"])
    X, y = cfg.read_xy(TEST_CSV)
    y = np.asarray(y)
    paths = build_variants()
    feed_all = make_feed(cfg, X)
    rows = [make_feed(cfg, X.iloc[[i]]) for i in range(len(X))]

    configs = [
        ("original", False, "production actuelle"),
        ("original", True, "session réglée"),
        ("ort_optimise", True, "graphe optimisé par ORT + session réglée"),
        ("standard", True, "opérateurs standard + session réglée"),
        ("int8", True, "quantifié INT8 + session réglée"),
    ]
    reference = make_session(paths["original"], tuned=False).run(None, feed_all)[1][:, 1]
    ref_pred = (reference >= threshold).astype(int)

    results = []
    for name, tuned, label in configs:
        session = make_session(paths[name], tuned)
        proba = session.run(None, feed_all)[1][:, 1]
        pred = (proba >= threshold).astype(int)
        lat = latency_ms(session, rows)
        results.append(
            {
                "variante": name,
                "session": "réglée" if tuned else "défaut",
                "description": label,
                "taille_octets": paths[name].stat().st_size,
                "chargement_ms": round(load_time_ms(paths[name], tuned), 2),
                "p50_ms": round(float(np.percentile(lat, 50)), 4),
                "p95_ms": round(float(np.percentile(lat, 95)), 4),
                "p99_ms": round(float(np.percentile(lat, 99)), 4),
                "debit_lignes_par_s": round(throughput(session, feed_all, len(X))),
                "ecart_proba_max": float(np.abs(proba - reference).max()),
                "decisions_identiques": float((pred == ref_pred).mean()),
                "roc_auc": round(float(roc_auc_score(y, proba)), 4),
                "cout_metier": float(cfg.business_cost(y, pred)),
            }
        )

    base = results[0]
    exact = [r for r in results if r["decisions_identiques"] == 1.0 and r["ecart_proba_max"] < 1e-6]
    best = min(exact, key=lambda r: r["p95_ms"])
    report = {
        "machine": {
            "processeur": platform.processor() or platform.machine(),
            "coeurs_vus": os.cpu_count(),
            "onnxruntime": ort.__version__,
        },
        "seuil_decision": threshold,
        "n_test": len(X),
        "api_p95_ms_lab7": API_P95_MS,
        "part_du_modele_dans_p95_api": round(base["p95_ms"] / API_P95_MS, 4),
        "resultats": results,
        "recommandation": f"{best['variante']} / session {best['session']}",
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "benchmark.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    lines = [
        f"# Benchmark d'inférence — modèle servi, {len(X)} demandes de test",
        "",
        f"Machine : {report['machine']['coeurs_vus']} cœurs vus, onnxruntime "
        f"{ort.__version__}. Seuil de décision {threshold}. Latence : {N_SINGLE} demandes "
        f"unitaires ; débit : lot de {len(X)} demandes x {N_BATCH_REPEAT}.",
        "",
        "| Variante | Session | Taille (o) | Chargement (ms) | P50 (ms) | P95 (ms) | P99 (ms) "
        "| Débit (lignes/s) | Écart proba max | Décisions identiques | ROC AUC | Coût |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in results:
        lines.append(
            f"| {r['variante']} | {r['session']} | {r['taille_octets']} | {r['chargement_ms']} "
            f"| {r['p50_ms']} | {r['p95_ms']} | {r['p99_ms']} | {r['debit_lignes_par_s']} "
            f"| {r['ecart_proba_max']:.2e} | {r['decisions_identiques']:.2%} "
            f"| {r['roc_auc']} | {r['cout_metier']:.0f} |"
        )
    lines += [
        "",
        f"Part du modèle dans la latence de l'API : P95 modèle {base['p95_ms']} ms contre "
        f"P95 de bout en bout {API_P95_MS} ms (Lab 7), soit "
        f"{report['part_du_modele_dans_p95_api']:.1%}.",
        "",
        f"Variante la plus rapide parmi celles qui ne changent aucune décision : "
        f"**{report['recommandation']}**.",
    ]
    (OUT_DIR / "benchmark.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print(f"\n-> {OUT_DIR}/benchmark.json, {OUT_DIR}/benchmark.md")


if __name__ == "__main__":
    main()
