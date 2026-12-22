# Model Card — `scoring-model` v14 (scoring de crédit, german-credit)

Rédigée le 22/12/2026 par Zeyneb Takrouni, relue par Fatma Garali (binôme). Tableaux générés par `governance/model_card.py` depuis les rapports de `reports/` : relancer le script à chaque nouveau champion.

> **Statut : prototype pédagogique, non autorisé pour de vraies décisions de crédit.** Utilisé pour de vrais demandeurs, ce système serait **à haut risque** au sens de l'AI Act (annexe III, point 5 b : évaluation de la solvabilité et score de crédit des personnes physiques).

## 1. Détails du modèle

| Élément | Valeur |
|---|---|
| Nom, version, alias | `scoring-model` v14, alias `@champion` (Registry MLflow) |
| Run MLflow | `34b62d8345864238aa13c8f37afe8373` |
| Type | Pipeline scikit-learn : prétraitement de `dataset.yaml` (imputation, standardisation de 7 variables numériques, one-hot de 13 catégorielles) + `LogisticRegression` (C = 0,1, `class_weight=balanced`) |
| Sortie | P(`bad`) = probabilité de mauvais payeur ; **refus si P ≥ 0,3182** (seuil minimisant le coût métier, faux négatif = 5.0, faux positif = 1.0) |
| Artefact servi | ONNX opset 17, SHA-256 `3f91fab8cb91e85d…`, exporté le 2026-11-17 ; Registry : format skops (MLflow 3) |
| Images | prod : `ghcr.io/zeyneb-takrouni/mlops-cours-2026/scoring-api:2.1.11` (Lab 7) ; durcie : `localhost:5001/scoring-api:1.0.0-distroless`, digest `sha256:cbe5d45ee8d8…dcb5c8` |
| Traçabilité | données versionnées par DVC (Lab 1), run et paramètres dans MLflow, image étiquetée avec la version du modèle, déploiement par commit GitOps (Lab 6) |
| Licences | données CC BY 4.0 (UCI) ; code du cours |

## 2. Usage prévu

- **Usage primaire** : démonstration d'une chaîne MLOps gouvernée (cours) ; au mieux, **aide à la décision** pour un chargé de crédit qui reste décisionnaire.
- **Utilisateurs prévus** : étudiants, enseignants, auditeurs du cours. Aucun demandeur réel.
- **Usages interdits** :
  - refuser (ou accorder) automatiquement un crédit sans examen humain réel (RGPD art. 22) ;
  - fixer un taux d'intérêt, un plafond, une durée ou des garanties à partir du score ;
  - appliquer le modèle à une autre population (autre pays, autre époque, autre monnaie que le Deutsche Mark des données) ;
  - utiliser les attributs sensibles (`age`, `personal_status`, `foreign_worker`) ou le score pour cibler, exclure ou démarcher un groupe ;
  - réutiliser le modèle pour l'assurance, le logement, l'emploi ou tout autre domaine ;
  - présenter les contributions SHAP comme des causes (elles décrivent le modèle).

## 3. Facteurs

Attributs sensibles déclarés dans `dataset.yaml` (tous présents dans les features) :

| Attribut | Groupes | Proxy : AUC pour deviner le groupe sans la colonne | Variables les plus révélatrices |
|---|---|---|---|
| `age` | <25, >=25 | 0,77 | `housing` (0,69), `personal_status` (0,67), `employment` (0,63) |
| `personal_status` | female div/dep/mar, male div/sep, male mar/wid, male single | 0,71 | `age` (0,64), `housing` (0,61), `employment` (0,61) |
| `foreign_worker` | no, yes | 0,78 | `duration` (0,77), `property_magnitude` (0,67), `purpose` (0,67) |

Facteurs d'environnement : données allemandes des années 1970 en Deutsche Mark ; une dérive de population (Lab 7 : âge × 0,6, montant × 2,5) fait monter le taux de refus de 58 % à 67 % et déclenche l'alerte de drift (PSI > 0,25).

## 4. Métriques

Métriques globales du champion v14, recalculées sur le jeu de test (200 demandes) au seuil de décision 0,3182 :

| ROC AUC | Average precision | Précision | Rappel | F1 | Accuracy | Taux de refus | Coût métier |
|---|---|---|---|---|---|---|---|
| 0,803 | 0,624 | 0,444 | 0,867 | 0,588 | 0,635 | 58 % | 105 |

Matrice de confusion : 75 bons payeurs acceptés, **65 bons payeurs refusés à tort**, **8 mauvais payeurs acceptés**, 52 mauvais payeurs refusés. Le seuil bas (coût d'un faux négatif = 5 × celui d'un faux positif) privilégie le rappel au prix de nombreux refus.

Métriques par groupe (`reports/fairness_baseline.json`), IC 95 % bootstrap du taux de refus :

#### age

| Groupe | n | Défaut réel | Refus [IC 95 %] | TPR | FPR | Coût/demande |
|---|---|---|---|---|---|---|
| <25 | 39 | 49 % | 69 % [55 % ; 83 %] | 89 % | 50 % | 0,51 |
| >=25 | 161 | 25 % | 56 % [47 % ; 63 %] | 85 % | 46 % | 0,53 |

Écart de parité (refus) 0,133 · ratio d'acceptation 0,70 (règle des 4/5 : ≥ 0,80) · écart equalized odds 0,042 · groupe le plus refusé : <25.

#### personal_status

| Groupe | n | Défaut réel | Refus [IC 95 %] | TPR | FPR | Coût/demande |
|---|---|---|---|---|---|---|
| female div/dep/mar | 61 | 33 % | 70 % [57 % ; 80 %] | 95 % | 59 % | 0,48 |
| male div/sep | 9 | 33 % | 67 % [33 % ; 100 %] | 100 % | 50 % | 0,33 |
| male mar/wid | 12 | 25 % | 58 % [25 % ; 88 %] | 67 % | 56 % | 0,83 |
| male single | 118 | 29 % | 52 % [42 % ; 60 %] | 82 % | 39 % | 0,53 |

Écart de parité (refus) 0,188 · ratio d'acceptation 0,61 (règle des 4/5 : ≥ 0,80) · écart equalized odds 0,333 · groupe le plus refusé : female div/dep/mar · moins de 30 demandes : male div/sep, male mar/wid.

#### foreign_worker

| Groupe | n | Défaut réel | Refus [IC 95 %] | TPR | FPR | Coût/demande |
|---|---|---|---|---|---|---|
| no | 6 | 17 % | 33 % [0 % ; 84 %] | 100 % | 20 % | 0,17 |
| yes | 194 | 30 % | 59 % [51 % ; 66 %] | 86 % | 47 % | 0,54 |

Écart de parité (refus) 0,259 · ratio d'acceptation 0,61 (règle des 4/5 : ≥ 0,80) · écart equalized odds 0,274 · groupe le plus refusé : yes · moins de 30 demandes : no.

## 5. Données d'évaluation

- Jeu de test : **200 demandes** (20 % du jeu), séparées avant tout entraînement (`random_state` 42), jamais vues par le modèle ; taux réel de mauvais payeurs 30 %.
- Effectifs par groupe : `age` : <25 39, >=25 161; `personal_status` : female div/dep/mar 61, male div/sep 9, male mar/wid 12, male single 118; `foreign_worker` : no 6, yes 194.
- **Limites** : 200 demandes ne suffisent pas pour conclure sur les petits groupes (`personal_status` : male div/sep, male mar/wid ; `foreign_worker` : no). Leurs taux sont présentés avec leur IC et ne doivent pas être interprétés seuls.

## 6. Données d'entraînement

- Source : Statlog German Credit (UCI 144, licence CC BY 4.0), 800 demandes d'entraînement, 20 variables, cible `credit_risk` (classe positive `bad`, 30 % des demandes).
- Période et lieu : crédits accordés par une banque allemande dans les années 1970 (Grömping, 2019) ; montants en Deutsche Mark.
- Représentativité : population très ancienne ; 30 % de mauvais payeurs (sur-représentés par construction) ; travailleurs non étrangers quasi absents (environ 4 %).
- Qualité : la documentation du jeu corrigé « South German Credit » (UCI 522) signale des erreurs de codage ; en particulier, le sexe **ne peut pas** être déduit de `personal_status`, dont les libellés male/female sont probablement faux.
- Versionnement : DVC (Lab 1) ; la référence de dérive (Lab 7) est cette même version.

## 7. Analyse quantitative

**Disparités** (étape 3) : les moins de 25 ans sont refusés à 69 % contre 56 % (ratio d'acceptation 0,70 < 0,80). Une partie de l'écart reflète un risque réel plus élevé (49 % de défaut contre 25 %), mais parmi les bons payeurs ils restent plus souvent refusés à tort (FPR 50 % contre 46 %). Pour `personal_status`, le groupe female div/dep/mar est le plus refusé (70 %, FPR 59 %) ; pour `foreign_worker`, rien n'est mesurable (6 demandes « no »). Absence de preuve ≠ preuve d'absence.

**Atténuation** (`reports/fairness_mitigated.txt`, attribut `age`) :

| Stratégie | Coût | Δ coût | Écart de parité | Ratio d'acceptation | Écart EO | Attribut en production |
|---|---|---|---|---|---|---|
| Champion (référence) | 105 | — | 0,133 | 0,70 | 0,042 | oui |
| Sans la colonne | 111 | +5,7% | 0,154 | 0,60 | 0,094 | non |
| ThresholdOptimizer, objectif accuracy | 248 | +136,2% | 0,040 | 0,96 | 0,037 | oui |
| ThresholdOptimizer, objectif coût | 120 | +14,3% | 0,013 | 0,97 | 0,117 | oui |
| ExponentiatedGradient, objectif coût | 116 | +10,5% | 0,065 | 0,83 | 0,118 | non |

**Atténuation** (`reports/fairness_mitigated.txt`, attribut `personal_status`) :

| Stratégie | Coût | Δ coût | Écart de parité | Ratio d'acceptation | Écart EO | Attribut en production |
|---|---|---|---|---|---|---|
| Champion (référence) | 105 | — | 0,188 | 0,61 | 0,333 | oui |
| Sans la colonne | 119 | +13,3% | 0,172 | 0,49 | 0,389 | non |
| ThresholdOptimizer, objectif accuracy | 154 | +46,7% | 0,199 | 0,74 | 0,529 | oui |
| ThresholdOptimizer, objectif coût | 100 | -4,8% | 0,194 | 0,53 | 0,333 | oui |
| ExponentiatedGradient, objectif coût | 118 | +12,4% | 0,140 | 0,64 | 0,333 | non |

**Atténuation** (`reports/fairness_mitigated.txt`, attribut `foreign_worker`) :

| Stratégie | Coût | Δ coût | Écart de parité | Ratio d'acceptation | Écart EO | Attribut en production |
|---|---|---|---|---|---|---|
| Champion (référence) | 105 | — | 0,259 | 0,61 | 0,274 | oui |
| Sans la colonne | 107 | +1,9% | 0,129 | 0,74 | 0,119 | non |
| ThresholdOptimizer, objectif accuracy | 178 | +69,5% | 0,034 | 0,96 | 0,559 | oui |
| ThresholdOptimizer, objectif coût | 103 | -1,9% | 0,077 | 0,85 | 0,136 | oui |
| ExponentiatedGradient, objectif coût | 110 | +4,8% | 0,144 | 0,71 | 0,141 | non |

Lecture (attribut `age`) :

1. **Retirer la colonne aggrave l'équité** (ratio 0,70 → 0,60, écart EO 0,042 → 0,094) et coûte +5,7 % : l'âge se devine encore (AUC 0,77 via logement, statut, emploi), mais le modèle ne peut plus en corriger l'effet.
2. **ThresholdOptimizer, objectif accuracy** : piège (7 % de refus, coût +136 %).
3. **ThresholdOptimizer, objectif coût** : parité quasi parfaite (ratio 0,97) mais écart EO triplé, +14 % de coût et **un seuil différent selon l'âge** : traitement explicitement différencié, indéfendable pour un crédit en Europe.
4. **ExponentiatedGradient** : ratio 0,83 (> 0,80) sans l'âge en production, mais +10,5 % de coût, écart EO dégradé (0,118) et décisions tirées au sort.

- **Décision** : **aucune atténuation déployée** dans ce prototype. Le champion v14 a déjà le plus faible écart equalized odds sur l'âge (0,042) ; aucune stratégie ne l'améliore sans contrepartie majeure. Recommandations : collecter davantage de demandes de moins de 25 ans et de travailleurs non étrangers, retirer ou recoder `personal_status` (mal codé, 6e variable la plus influente), puis ré-évaluer un ré-entraînement sous contrainte. Décision prise par le binôme, à valider par un comité d'éthique avant tout usage réel.

**SHAP** (`LinearExplainer`, contributions en log-odds) : importance globale (|SHAP| moyen) :

| Rang | Variable | Importance |
|---|---|---|
| 1 | `checking_status` | 0,534 |
| 2 | `savings_status` | 0,278 |
| 3 | `installment_commitment` | 0,253 |
| 4 | `credit_history` | 0,247 |
| 5 | `purpose` | 0,230 |
| 6 | `personal_status` (attribut sensible) | 0,229 |
| 7 | `other_payment_plans` | 0,196 |
| 8 | `duration` | 0,171 |
| 9 | `credit_amount` | 0,142 |
| 10 | `own_telephone` | 0,139 |
| 11 | `employment` | 0,137 |
| 12 | `property_magnitude` | 0,133 |
| 13 | `housing` | 0,110 |
| 14 | `existing_credits` | 0,056 |
| 15 | `num_dependents` | 0,049 |
| 16 | `foreign_worker` (attribut sensible) | 0,042 |
| 17 | `age` (attribut sensible) | 0,037 |
| 18 | `other_parties` | 0,023 |
| 19 | `residence_since` | 0,017 |
| 20 | `job` | 0,007 |

![Importance globale](../reports/shap_summary_bar.png)

Explications locales (`reports/explanations_local.md`) :

- **Refus net** (demande 230, P = 0,884) : motifs financiers (compte courant < 0, autre crédit bancaire, aucun bien) ; aucun attribut sensible ne fait basculer la décision.
- **Acceptation nette** (demande 160, P = 0,032) : pas de compte courant, faible taux d'effort ; décision robuste.
- **Cas limite** (demande 807, P = 0,318, accordé de justesse) : le principal élément favorable est `foreign_worker = no` ; la décision **basculerait en refus** en changeant un seul attribut sensible (`age` → <25, `personal_status` → female div/dep/mar ou male div/sep, `foreign_worker` → yes). Traitement différencié direct à justifier ou corriger avant tout usage réel.

## 8. Considérations éthiques

- **Biais historiques** : le modèle apprend les décisions et les défauts d'une banque des années 1970 ; il reproduit les inégalités d'accès au crédit de cette époque.
- **Discrimination** : `age`, `personal_status` (lié à l'état civil et présenté comme lié au sexe) et `foreign_worker` (nationalité) sont des critères protégés ; le modèle les utilise directement, et le test contrefactuel montre qu'ils peuvent seuls changer une décision.
- **Coût social** : au seuil retenu, 65 bons payeurs sur 140 sont refusés à tort ; un refus de crédit a des effets durables (logement, projet professionnel). Le choix FN = 5 × FP protège la banque au détriment des demandeurs.
- **Explicabilité** : chaque refus doit pouvoir être expliqué en clair (motifs SHAP) et contesté devant un humain.

## 9. Mises en garde

- Ne jamais utiliser ce modèle pour décider seul d'un crédit réel.
- Les chiffres par groupe de moins de 30 demandes sont non concluants.
- SHAP décrit le comportement du modèle, pas des causes ; un motif SHAP n'est pas un conseil au demandeur.
- Prérequis d'un usage réel : données récentes et représentatives, attributs sensibles correctement codés (ou retirés), validation par un comité d'éthique, AIPD (RGPD art. 35), analyse d'impact sur les droits fondamentaux (AI Act art. 27), supervision humaine outillée, suivi du drift et de l'équité en production (Lab 7).

## 10. Sécurité de la chaîne

| Contrôle | Résultat | Preuve |
|---|---|---|
| Trivy, image du Lab 4 (`python:3.12-slim`) | 67 CVE HIGH/CRITICAL (0 CRITICAL), dont 14 corrigeables | `reports/trivy_critical.txt` |
| Trivy, image durcie (DHI Python 3.12, distroless) | 21 CVE HIGH/CRITICAL (0 CRITICAL), soit −69% ; 109 Mo, utilisateur 65532, sans shell | `reports/trivy_distroless.txt` |
| ModelScan | pickle piégé détecté (CRITICAL, `posix.system`, code 1) ; pickle sain code 0 ; ONNX non lu (code 3, aucun code à exécuter) | `reports/modelscan_*.txt` |
| skops (Registry) | seul type non standard : `numpy.dtype` (autorisé au Lab 1) | étape 2 |
| RBAC | `scoring-sa` : create pods **no**, list secrets **no**, get s3-credentials **yes**, autre namespace **no** ; aucun jeton d'API monté | `k8s/rbac-scoring.yaml` |
| Secrets | identifiants S3 synchronisés par External Secrets Operator v2.11.0 depuis le « coffre » (namespace storage) ; aucune valeur secrète dans Git | `k8s/mlflow-creds-source.yaml` |

## 11. Cadre réglementaire

- **AI Act** (règlement (UE) 2024/1689) : en usage réel, système **à haut risque** (annexe III, point 5 b). Obligations applicables au 2 décembre 2027 depuis le report du Digital Omnibus (règlement (UE) 2026/1744). Détail : `reports/compliance-ai-act.md`.
- **RGPD** : art. 22 (décision exclusivement automatisée : intervention humaine, droit de contester ; CJUE C-634/21 SCHUFA), art. 15 et explication compréhensible de la logique (CJUE C-203/22), art. 35 (AIPD).
- **Directive (UE) 2023/2225** sur le crédit aux consommateurs (applicable depuis le 20 novembre 2026) : droit à une intervention humaine en cas d'évaluation automatisée de la solvabilité.
