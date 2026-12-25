# Extension « Inférence optimisée » (Zeyneb Takrouni, ★★)

**Problème.** L'API exécute le modèle ONNX à chaque demande. Objectif : un modèle plus léger
et une inférence plus rapide, sans changer une seule décision de crédit.

**Démarche.** Inspecter avant d'optimiser : le modèle (11 Ko, 325 octets de poids) utilise un
`LinearClassifier` (`ai.onnx.ml`) que la quantification d'ONNX Runtime ignore. Trois variantes
(`optimization/onnx_optimize.py`) : opérateurs standard, quantification INT8, graphe
pré-optimisé, comparées au modèle servi par `optimization/benchmark.py` (taille, chargement,
P50/P95/P99, débit, décisions identiques au seuil 0,318, ROC AUC, coût métier).

**Résultats.**

| Variante | Taille | P95 | P99 | Décisions identiques |
|---|---|---|---|---|
| Production (session par défaut) | 11 326 o | 0,230 ms | 0,486 ms | référence |
| **Session réglée (retenue)** | 11 326 o | **0,171 ms** | **0,312 ms** | **100 %** |
| Quantifié INT8 | 15 027 o | 0,293 ms | 0,710 ms | 100 % (probabilités modifiées) |

**Décision** (ADR 0001). Session réglée appliquée dans l'API : P95 −26 %, P99 −36 %,
chargement −60 %, même modèle donc aucun risque. Quantification rejetée : fichier plus gros,
inférence plus lente, probabilités approchées.

**Intégration au socle.** Tests dans la CI (`tests/test_inference_optimization.py`) ; la
modification de `serve.py` passe par la CI (image testée, publiée) puis par Argo CD.

**Limites.** Le modèle ne pèse que 4,8 % du temps de réponse de l'API : gain de bout en bout
modeste. Mesures sur un seul poste, à confirmer dans le cluster. L'API en ligne vient du repo
de référence (Fatma Garali) ; l'optimisation est intégrée et testée dans ce repo-ci.

**Reproduire.** `uv run python -m optimization.benchmark` (résultats dans `reports/inference/`).
