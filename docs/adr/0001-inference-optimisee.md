# ADR-0001 — Optimiser l'inférence par le réglage de la session ONNX Runtime plutôt que par la quantification

- **Statut :** accepté
- **Date :** 2026-12-25
- **Auteur(s) :** @zeyneb-takrouni
- **Relu par :** @Fatmagarali
- **Périmètre :** extension ext/inference-optimisee
- **Liens :** PR #17 (extension), PR #18 (canary de production), `reports/inference/benchmark.md`, `reports/inference/canary-2.1.17.md`

## Contexte

L'extension vise un modèle plus léger et une inférence plus rapide **sans changer une seule
décision de crédit**. La technique proposée est la quantification INT8. Inspection du modèle servi
(champion v14) : 11 326 octets dont 325 octets de poids ; classifieur `LinearClassifier` du domaine
`ai.onnx.ml`, que la quantification dynamique d'ONNX Runtime ne traite pas (elle ne vise que
MatMul/Gemm). Contraintes : poste sans GPU, API à 4,8 ms de P95 de bout en bout (Lab 7).

## Options envisagées

| Option | Avantages | Inconvénients |
|---|---|---|
| Session ORT réglée (1 thread, optimisations de graphe maximales), même modèle | P95 −26 %, P99 −36 %, chargement −60 % ; décisions identiques par construction | gain absolu faible (≈ 0,06 ms) |
| Graphe pré-optimisé par ORT, sauvegardé | décisions identiques | aucun gain par rapport à la session réglée ; fichier +10 % |
| Réécriture en opérateurs standard puis quantification INT8 | rend la quantification possible | fichier +33 %, P95 +71 %, P99 +128 % ; probabilités modifiées (écart max 0,004) |
| Statu quo | aucun travail | latence extrême plus élevée (P99 0,486 ms) ; 12 threads pour un calcul minuscule |

## Décision

Nous réglons la session ONNX Runtime de l'API (`packaging/app/serve.py` : 1 thread, réglable par
`ORT_INTRA_OP_THREADS`, optimisations de graphe maximales, exécution séquentielle) et **rejetons la
quantification**. Chiffres obtenus par `uv run python -m optimization.benchmark` (2 000 demandes
unitaires, jeu de test) : P95 0,230 → 0,171 ms, P99 0,486 → 0,312 ms, 100 % de décisions
identiques, ROC AUC 0,803 et coût métier 105 inchangés. Sur un modèle de 325 octets de poids, les
nœuds de quantification coûtent plus qu'ils ne rapportent, et une probabilité approchée n'est pas
acceptable pour une décision de crédit.

## Conséquences

- **Positives :** latence extrême réduite d'un tiers, chargement plus rapide, pas de contention de
  threads quand ORT voit tous les cœurs du nœud ; aucun risque sur les décisions (même modèle).
- **Négatives / dette acceptée :** le modèle ne pèse que 4,8 % du P95 de l'API : le gain de bout en
  bout est faible ; la quantification serait à rouvrir si le modèle devient volumineux (forêt,
  réseau de neurones) ou si l'on vise un matériel contraint.
- **Vérification :** `tests/test_inference_optimization.py` dans la CI ; canary de la 2.1.17 en
  production analysé par `monitoring/canary_analysis.py` (6/6 PASS à 10 % puis 50 %, PSI des scores
  0,013), puis promotion.
