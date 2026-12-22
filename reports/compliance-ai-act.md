# Rapport de conformité AI Act / RGPD — modèle de scoring de crédit

Rédigé le 22/12/2026 par Zeyneb Takrouni (binôme : Fatma Garali). Modèle audité :
`scoring-model` v14 (Registry MLflow, run `34b62d8345864238aa13c8f37afe8373`), seuil 0,3182.
Dates vérifiées à la source le jour de la rédaction (voir Sources).

## 1. Classification du risque

- **Usage pédagogique actuel** : aucune obligation AI Act (rien n'est mis sur le marché ni mis
  en service pour de vrais demandeurs).
- **Usage réel (octroi de crédits à des personnes physiques)** : système **à haut risque**,
  annexe III, point 5 b du règlement (UE) 2024/1689 (évaluation de la solvabilité et score de
  crédit, hors détection de fraude).
- **Calendrier** : interdictions (art. 5) depuis le 2 février 2025 ; modèles d'IA à usage
  général depuis le 2 août 2025 ; transparence (art. 50) depuis le 2 août 2026. Le Digital
  Omnibus (règlement (UE) 2026/1744, publié au JO le 24 juillet 2026, en vigueur le
  27 juillet 2026) reporte les obligations des systèmes à haut risque de l'annexe III au
  **2 décembre 2027** (2 août 2028 pour l'annexe I).
- **Indépendamment de l'AI Act** : RGPD art. 22 (depuis 2018) et directive (UE) 2023/2225 sur
  le crédit aux consommateurs (applicable depuis le 20 novembre 2026) s'appliquent déjà à toute
  évaluation automatisée de la solvabilité.

## 2. Checklist AI Act (exigences des systèmes à haut risque)

| Obligation | Comment on la remplit ici | Preuve |
|---|---|---|
| Gestion des risques (art. 9) | risques identifiés : discrimination (âge, statut, nationalité), dérive de population, sécurité de la chaîne ; mesures : audit d'équité, alertes de drift, image durcie | Model Card §7-§10, Lab 7 |
| Données et gouvernance des données (art. 10) | source, licence, période, représentativité et erreurs de codage documentées ; données versionnées (DVC) ; biais mesurés par groupe | Model Card §5-§6, `reports/fairness_baseline.*` |
| Documentation technique (art. 11, annexe IV) | Model Card en 11 sections, générée depuis les rapports | `model-card/model-card.md` |
| Journalisation (art. 12) | chaque prédiction journalisée (JSON, Loki, rétention 72 h), métriques Prometheus, runs MLflow, historique Git des déploiements | Lab 7, MLflow, Git |
| Transparence (art. 13) | usage prévu, usages interdits, limites et seuil documentés ; motifs de refus rédigés | Model Card §2, §9 ; `reports/explanations_local.md` |
| Contrôle humain (art. 14) | modèle limité à l'aide à la décision ; promotions par PR relue ; canary analysé ; ré-entraînement non promu automatiquement (`CT_AUTO_PROMOTE=0`) | Labs 6-7, Model Card §2 |
| Exactitude, robustesse, cybersécurité (art. 15) | ROC AUC = 0,80 au seuil métier ; alertes de drift ; Trivy (67 → 21 CVE HIGH), ModelScan, ONNX, RBAC minimal, secrets gérés par ESO | Model Card §4, §10 |

## 3. Preuves produites

- Sécurité : `reports/trivy_full.txt`, `trivy_critical.txt`, `trivy_distroless.txt` ;
  `reports/modelscan_pickle.txt`, `modelscan_pickle.json`, `modelscan_onnx.txt` ;
  `packaging/Dockerfile.distroless`.
- Équité : `reports/fairness_baseline.txt` / `.json` (avant), `reports/fairness_mitigated.txt` /
  `.json` (stratégies comparées, tests de proxy).
- Explicabilité : `reports/shap_summary_bar.png`, `shap_beeswarm.png`, `shap_importance.json`,
  trois `shap_waterfall_*.png`, `explanations_local.md`.
- Documentation : `model-card/model-card.md`, ce rapport.
- Kubernetes : `k8s/rbac-scoring.yaml` (ServiceAccount minimal, sans jeton), patch de l'overlay
  de production, `k8s/mlflow-creds-source.yaml` (SecretStore + ExternalSecret).

## 4. Écarts

Ce qui ne peut pas être prouvé automatiquement par le dépôt :

- **Supervision humaine effective** : procédure de revue des refus, formation des chargés de
  crédit, droit de contestation outillé.
- **Comité d'éthique** : aucune validation formelle de la décision de ne pas déployer
  d'atténuation.
- **Conservation de la documentation 10 ans** (art. 18) : non organisée (dépôt de cours).
- **Analyses d'impact** : ni AIPD (RGPD art. 35) ni analyse d'impact sur les droits
  fondamentaux (AI Act art. 27).
- **Qualité des attributs sensibles** : `personal_status` mal codé ; groupes trop petits pour
  conclure (`foreign_worker = no` : 6 demandes en test).
- **Système de gestion de la qualité** (art. 17), déclaration UE de conformité et marquage CE.

## 5. Recommandations

Pour passer d'un prototype à un système à haut risque réellement déployable :

1. Réaliser une **AIPD** (RGPD art. 35) et l'**analyse d'impact sur les droits fondamentaux**
   (AI Act art. 27, obligatoire pour les déployeurs d'un système de scoring de crédit).
2. **Enregistrer** le système dans la base de données de l'UE avant sa mise en service.
3. Remplacer les données par un jeu **récent, représentatif et correctement codé** ; retirer
   ou recoder `personal_status` ; collecter davantage de jeunes et de travailleurs non
   étrangers.
4. Mettre en place une **supervision humaine** outillée : explications en clair (motifs SHAP)
   remises au demandeur, procédure de contestation, revue des cas proches du seuil.
5. Automatiser la gouvernance dans la CI : Model Card régénérée à chaque champion, gate
   d'équité (ratio d'acceptation ≥ 0,8 pour tout groupe d'au moins 30 demandes), Trivy en
   échec sur toute CVE CRITICAL corrigeable, image signée (Cosign) et SBOM.
6. **Auditer chaque année** le modèle, et suivre l'équité en production (taux d'acceptation
   par groupe exportés dans Prometheus, Lab 7).

## Sources

- Règlement (UE) 2024/1689 (AI Act), annexe III point 5 b, art. 9 à 15, 17, 18, 27 :
  https://eur-lex.europa.eu/eli/reg/2024/1689/oj
- Règlement (UE) 2026/1744 (Digital Omnibus on AI), publié au JO le 24/07/2026 ; synthèse :
  https://www.whitecase.com/insight-alert/eu-ai-omnibus-enters-force-amending-ai-act
- Règlement (UE) 2016/679 (RGPD), art. 15, 22, 35 :
  https://eur-lex.europa.eu/eli/reg/2016/679/oj
- CJUE, C-634/21, SCHUFA Holding (Scoring), 7 décembre 2023 :
  https://curia.europa.eu/juris/liste.jsf?num=C-634/21
- CJUE, C-203/22, Dun & Bradstreet Austria, 27 février 2025 :
  https://curia.europa.eu/juris/liste.jsf?num=C-203/22
- Directive (UE) 2023/2225 relative aux contrats de crédit aux consommateurs :
  https://eur-lex.europa.eu/eli/dir/2023/2225/oj
- Grömping, U. (2019), South German Credit Data: Correcting a Widely Used Data Set (UCI 522).
