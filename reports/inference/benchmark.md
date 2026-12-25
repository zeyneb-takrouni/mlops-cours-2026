# Benchmark d'inférence — modèle servi, 200 demandes de test

Machine : 12 cœurs vus, onnxruntime 1.30.0. Seuil de décision 0.3182. Latence : 2000 demandes unitaires ; débit : lot de 200 demandes x 50.

| Variante | Session | Taille (o) | Chargement (ms) | P50 (ms) | P95 (ms) | P99 (ms) | Débit (lignes/s) | Écart proba max | Décisions identiques | ROC AUC | Coût |
|---|---|---|---|---|---|---|---|---|---|---|---|
| original | défaut | 11326 | 17.3 | 0.1183 | 0.2304 | 0.4864 | 295434 | 0.00e+00 | 100.00% | 0.8026 | 105 |
| original | réglée | 11326 | 6.97 | 0.0834 | 0.1711 | 0.3116 | 307806 | 0.00e+00 | 100.00% | 0.8026 | 105 |
| ort_optimise | réglée | 12522 | 5.72 | 0.085 | 0.176 | 0.3489 | 226878 | 0.00e+00 | 100.00% | 0.8026 | 105 |
| standard | réglée | 11347 | 9.02 | 0.0882 | 0.1888 | 0.3757 | 261906 | 0.00e+00 | 100.00% | 0.8026 | 105 |
| int8 | réglée | 15027 | 8.72 | 0.0908 | 0.2929 | 0.7103 | 282189 | 3.96e-03 | 100.00% | 0.8026 | 105 |

Part du modèle dans la latence de l'API : P95 modèle 0.2304 ms contre P95 de bout en bout 4.8 ms (Lab 7), soit 4.8%.

Variante la plus rapide parmi celles qui ne changent aucune décision : **original / session réglée**.
