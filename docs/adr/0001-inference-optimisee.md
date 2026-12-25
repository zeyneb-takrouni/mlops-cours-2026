# ADR — Inférence optimisée : réglage de la session ONNX Runtime plutôt que quantification

- **Date** : 25/12/2026
- **Statut** : accepté
- **Autrice** : Zeyneb Takrouni (extension personnelle, relue par Fatma Garali)

## Contexte

L'extension « Inférence optimisée » vise un modèle plus léger et plus rapide, sans changer les
décisions de crédit. La technique proposée est la quantification INT8 du modèle ONNX.

Inspection du modèle servi (`packaging/model/model.onnx`, champion v14) : 11 326 octets dont
325 octets de poids ; classifieur `LinearClassifier` du domaine `ai.onnx.ml`. La quantification
dynamique d'ONNX Runtime ne traite que des opérateurs standard (MatMul, Gemm) : appliquée telle
quelle, elle ne quantifie rien.

## Options étudiées

1. Session ONNX Runtime réglée (même modèle) : optimisations de graphe maximales, 1 thread,
   exécution séquentielle.
2. Graphe pré-optimisé par ONNX Runtime et sauvegardé sur disque.
3. Réécriture du `LinearClassifier` en opérateurs standard (MatMul, Add, Sigmoid, ArgMax).
4. Option 3 puis quantification dynamique INT8 des MatMul.

## Mesures (`optimization/benchmark.py`, jeu de test, 2 000 demandes unitaires)

| Variante | Taille | Chargement | P50 | P95 | P99 | Décisions identiques |
|---|---|---|---|---|---|---|
| Production actuelle (session par défaut) | 11 326 o | 17,3 ms | 0,118 ms | 0,230 ms | 0,486 ms | référence |
| 1. Session réglée | 11 326 o | 7,0 ms | 0,083 ms | 0,171 ms | 0,312 ms | 100 % |
| 2. Graphe pré-optimisé | 12 522 o | 5,7 ms | 0,085 ms | 0,176 ms | 0,349 ms | 100 % |
| 3. Opérateurs standard | 11 347 o | 9,0 ms | 0,088 ms | 0,189 ms | 0,376 ms | 100 % |
| 4. Quantifié INT8 | 15 027 o | 8,7 ms | 0,091 ms | 0,293 ms | 0,710 ms | 100 % (écart proba 0,004) |

ROC AUC (0,803) et coût métier (105) inchangés pour toutes les variantes.

## Décision

**Option 1 retenue** : réglages de session dans `packaging/app/serve.py` (variable
`ORT_INTRA_OP_THREADS`, 1 par défaut). Gains : P95 −26 %, P99 −36 %, chargement −60 %, avec un
risque nul sur les décisions puisque le modèle ne change pas.

**Quantification rejetée** : sur un modèle linéaire de 325 octets de poids, les nœuds de
quantification coûtent plus qu'ils ne rapportent (fichier +33 %, P95 +71 % et P99 +128 % par
rapport à l'option 1) et les probabilités sont modifiées. Aucune décision n'a changé sur les 200
demandes de test, mais rien ne le garantit sur d'autres : inacceptable pour un modèle de crédit.

Options 2 et 3 non retenues : aucun gain par rapport à l'option 1.

## Conséquences

- Le modèle n'occupe que 4,8 % du P95 de l'API (0,23 ms sur 4,8 ms, Lab 7) : le gain de bout en
  bout est faible ; l'essentiel de la latence vient de la validation, du JSON et du HTTP.
- Un thread unique évite la contention quand ONNX Runtime voit tous les cœurs du nœud (12 ici)
  alors que le pod dispose de peu de CPU ; valeur réglable par `ORT_INTRA_OP_THREADS`.
- Les tests `tests/test_inference_optimization.py` vérifient dans la CI que la réécriture
  standard reste identique et que la variante INT8 est bien quantifiée.
- À revoir si le modèle devient volumineux (forêt, réseau de neurones) : la quantification et la
  pré-optimisation du graphe pourraient alors devenir rentables.
