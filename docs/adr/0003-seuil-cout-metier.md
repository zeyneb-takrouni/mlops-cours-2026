# ADR-0003 — Fixer le seuil de décision par minimisation du coût métier (0,318) plutôt qu'à 0,5

- **Statut :** accepté
- **Date :** 2026-12-25
- **Auteur(s) :** @zeyneb-takrouni
- **Relu par :** @Fatmagarali
- **Périmètre :** socle (Lab 1, réutilisé aux Labs 4 à 8)
- **Liens :** `dataset.yaml` (`cost_matrix`), param `decision_threshold` du run MLflow du champion, `model-card/model-card.md`

## Contexte

Le modèle prédit P(`bad`), la probabilité d'être mauvais payeur. La matrice de coûts du jeu German
Credit (`dataset.yaml`) est asymétrique : **accorder un crédit à un mauvais payeur (faux négatif)
coûte 5 fois plus cher que refuser un bon payeur (faux positif)**. Le seuil 0,5 de `predict()`
suppose des erreurs de même coût. Le seuil choisi décide de chaque refus : il fait partie du
modèle et doit être servi tel quel par l'API.

## Options envisagées

| Option | Avantages | Inconvénients |
|---|---|---|
| Seuil 0,5 (`predict()`) | aucun réglage | ignore l'asymétrie des coûts : accepte trop de mauvais payeurs |
| Seuil maximisant le F1 ou l'indice de Youden | équilibre précision / rappel | métriques sans lien avec le coût réel d'une erreur |
| Seuil minimisant le coût métier (5 × FN + 1 × FP), choisi à l'entraînement | aligné sur l'objectif de la banque ; tracé dans MLflow | beaucoup de refus, dont des bons payeurs refusés à tort |

## Décision

Nous refusons une demande quand **P(bad) ≥ seuil minimisant le coût métier**, calculé à
l'entraînement et logué dans le run MLflow (`decision_threshold`), puis exporté dans
`packaging/model/metadata.json`. Pour le champion v14 : **seuil 0,3182** ; sur le jeu de test
(200 demandes) : coût métier 105, rappel 0,867 (8 mauvais payeurs acceptés sur 60), 58 % de refus
(chiffres de la Model Card, recalculés sur le champion).

**Formule** (`src/dataset_config.py`, `cost_threshold`) : pour des probabilités calibrées, le seuil
optimal est C_FP / (C_FP + C_FN) = 1/6 ≈ 0,167. L'entraînement avec `class_weight="balanced"`
multiplie les cotes par k = poids(bad) / poids(good) = 0,70 / 0,30 ≈ 2,33 (30 % de mauvais payeurs),
d'où **seuil = C_FP·k / (C_FP·k + C_FN) = 2,33 / (2,33 + 5) = 0,3182**.

## Conséquences

- **Positives :** décisions alignées sur le coût réel ; le même seuil est utilisé partout
  (API, audit d'équité du Lab 8, canary du Lab 7), car il est lu dans le run et `metadata.json`.
- **Négatives / dette acceptée :** 65 bons payeurs sur 140 refusés à tort ; le seuil bas accentue
  les écarts de taux de refus (ratio d'acceptation des moins de 25 ans : 0,70). À rouvrir si la
  matrice de coûts change, si le modèle n'est plus calibré, ou si l'audit d'équité l'exige.
- **Vérification :** `/metadata` et `ml_model_info` exposent le seuil servi ; l'audit Fairlearn et
  la Model Card sont calculés à ce seuil ; un nouvel entraînement recalcule et relogue le seuil.
