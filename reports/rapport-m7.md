# Rapport — Lab 7 : monitoring en production du modèle de scoring

Binôme : Fatma Garali · Date : 21/12/2026 · Modèle servi : `scoring-model` v14 (seuil 0,3182)

## 1. Architecture déployée

| Composant | Rôle |
|---|---|
| API de scoring (KServe, namespace `scoring`) | sert le modèle ONNX, expose `/metrics` et journalise chaque prédiction en JSON |
| Prometheus (kube-prometheus-stack 91.9.0) | scrape l'API via le PodMonitor `scoring-api` (port 8000, label `revision`) |
| Grafana | dashboard `scoring-overview` versionné dans Git (ConfigMap `grafana_dashboard: "1"`) |
| Loki + Alloy | Alloy lit les logs des pods via l'API Kubernetes et les envoie à Loki (rétention 72 h) |
| CronJob Evidently `scoring-drift` (*/15 min) | compare les demandes lues dans Loki à `train.csv` versionné par DVC (PSI), pousse au Pushgateway, dépose le rapport HTML sur S3 |
| Alertmanager | route les alertes `team=ml-platform` vers un webhook (webhook.site), par sévérité |
| Webhook CT du Lab 6 (poste, port 8095) | lance le pipeline KFP `ct-pipeline` de ré-entraînement |
| Argo CD + outil GitOps | toute modification de la prod passe par un commit (canary, promotion, rollback) |

Flux :

~~~
Client -> Kourier -> API (révision Knative) --/metrics--> Prometheus --> Grafana
                        |                                     |
                        +-- journal JSON --> Alloy --> Loki    +--> Alertmanager --> webhook (Slack)
                                                       |      |
                        CronJob Evidently <------------+      |
                           +--> Pushgateway ------------------+
                           +--> rapport HTML sur S3
                           +--> (poste) webhook CT --> KFP ct-pipeline --> gate --> commit canary
~~~

## 2. Instrumentation et dashboard

Métriques exposées par l'API (registre propre au module, `disable_created_metrics()`) :

| Métrique | Type | Labels |
|---|---|---|
| `http_requests_total` | Counter | method, handler (modèle de chemin), code |
| `ml_inference_latency_seconds` | Histogram | — |
| `ml_predictions_total` | Counter | model, version, outcome |
| `ml_prediction_score` | Histogram | — (bornes 0,05 à 0,95) |
| `ml_predictions_by_group_total` | Counter | attribute, group, outcome (≤ 20 groupes par attribut, sinon `other`) |
| `ml_model_info` | Info | model, model_version, api_version, threshold |

Les labels sont tous bornés : aucun identifiant, montant ni âge exact. Le test local donne 400 décisions (20 × 20), une série par groupe sensible et `model_version="14"`. Les tests `tests/test_monitoring.py` passent (13 passed).

**Charge normale (≈ 20 req/s)**

- Taux de refus (classe `bad`) stable autour de **58 %** (révision 00007), score médian 39,7 %.
- Latence P95 : **4,8 ms** (SLO : 200 ms).
- Taux de refus par groupe : **68,1 % chez les moins de 25 ans contre 56,4 % chez les 25 ans et plus**, soit un écart d'environ 12 points à analyser au Lab 8 (Fairlearn).
- Drift : 0/20 variable en dérive. PSI maximal : `credit_amount` = 0,141 (sous le seuil de 0,25).

![Dashboard en charge normale](m7/captures/dashboard-normal.png)

**Pendant le drift** : le taux de refus monte à environ 67 %, le score médian passe à 48 %, la heatmap des scores se décale vers le haut, le refus des moins de 25 ans atteint 68,8 % et le PSI d'`age` (4,23) passe au rouge.

![Dashboard pendant le drift](m7/captures/dashboard-drift.png)

## 3. Alertes

| Alerte | Condition | Sévérité | Runbook |
|---|---|---|---|
| ScoringHighLatency | P95 de /predict > 200 ms pendant 5 min | warning | `runbooks.md#scoringhighlatency` |
| ScoringErrorBudgetBurn | budget du SLO 99,5 % brûlé 14,4× trop vite (1 h et 5 min) ou 6× (6 h et 30 min) | critical | `runbooks.md#scoringerrorbudgetburn` |
| ScoringDataDrift | au moins une variable avec PSI > 0,25 pendant 5 min (label `ct_trigger="true"`) | warning | `runbooks.md#scoringdatadrift` |
| ScoringPositiveRateShift | taux de refus sur 5 min à plus de 10 points de celui sur 6 h | warning | `runbooks.md#scoringpositiverateshift` |
| ScoringNoReplicaAvailable | aucun pod prêt en production pendant 2 min | critical | `runbooks.md#scoringnoreplicaavailable` |
| ScoringDriftJobStale | job de drift sans publication depuis 45 min | warning | `runbooks.md#scoringdriftjobstale` |

Huit recording rules (`scoring.rules`) précalculent les agrégats. Le routage (`AlertmanagerConfig scoring-slack`) envoie les alertes warning vers `slack-ml` et les critical vers `slack-ml-critical`. L'URL du webhook est stockée dans le Secret `slack-webhook`, pas dans Git. La chaîne a été testée à 17:11 par une alerte manuelle `ScoringTestSlack`, reçue sur webhook.site.

## 4. Démo drift → alerte → ré-entraînement

Scénario : une campagne attire des demandeurs plus jeunes qui empruntent plus (âge × 0,6, montant × 2,5).

| Heure | Événement |
|---|---|
| 16:28 | trafic normal (20 req/s), taux de refus ≈ 58 % |
| ≈ 17:12 | lancement du trafic dérivé (`--drift age=0.6 --drift credit_amount=2.5`), en parallèle du trafic normal (40 req/s au total) |
| 17:15 | le CronJob automatique détecte la dérive : `ScoringDataDrift` passe en Pending |
| ≈ 17:20 | arrêt du trafic normal : seul le trafic dérivé reste (taux de refus ≈ 67 %) |
| 17:20:47 | `ScoringDataDrift` en **Firing** (2 alertes : `age`, `credit_amount`, valeur 0,1), notification reçue sur webhook.site |
| 17:21 | analyse manuelle `manual-run-2` : PSI age = 1,646, credit_amount = 0,585, soit 2/20 variables en dérive |
| 17:32:18 | calcul relancé depuis le poste avec `CT_WEBHOOK_URL` : PSI age = 4,301, credit_amount = 1,379, puis **HTTP 202**, run KFP `23465d8e-bdd4-43cb-a80b-6e198a49749c` |
| ≈ 17:39 | run `ct-evidently-drift-20261221-173227` terminé avec succès. La promotion-gate n'a pas promu le challenger, donc aucun canary n'est poussé |

![ScoringDataDrift Firing](m7/captures/drift-alert.png)

![Notification webhook à 17:20:47](m7/captures/webhook.png)

![Run KFP de ré-entraînement](m7/captures/kfp-run.png)

Observations :

- La dérive n'affecte que les deux variables déformées : les 18 autres restent sous un PSI de 0,09. Le PSI ne réagit donc pas au bruit d'échantillonnage.
- `ScoringPositiveRateShift` ne s'est **pas** déclenchée. Avec ce modèle, le taux de refus n'a monté que de 9 points (58 % → 67 %), sous le seuil de 10 points, et la référence sur 6 h contenait déjà une partie du trafic dérivé. Une population nettement différente peut donc laisser le taux de décisions presque stable : surveiller directement les variables d'entrée (Evidently) est indispensable.
- La gate a refusé le challenger. C'est cohérent : le pipeline ré-entraîne sur les données versionnées du cours, pas sur la population dérivée, et le nouveau modèle n'était pas meilleur que le champion. Avec `CT_AUTO_PROMOTE=0`, la mise en production reste de toute façon soumise à l'analyse du canary.

## 5. Analyse du canary

Faute de nouveau modèle promu, le canary a porté sur une nouvelle image d'API (2.1.11, construite par la CI) face à la version stable 2.1.10, avec le même modèle v14 des deux côtés.

| Palier | Volume stable / canary | 5xx | P95 | PSI des scores | Taux de refus stable → canary | Décision |
|---|---|---|---|---|---|---|
| 10 % | 5 340 / 631 | 0 % / 0 % | 4,8 / 4,8 ms | 0,043 | 57,9 % → 57,3 % | CONTINUE → 50 % |
| 50 % | 3 758 / 2 312 | 0 % / 0 % | 4,8 / 4,8 ms | 0,011 | 59,5 % → 58,7 % | PROMOTE → 100 % |

Trace Git : `00f4df6 canary 10% 2.1.11` → `93443ac canary 50% 2.1.11` → `835517f promote 100% 2.1.11`.

**Canary défectueux** : l'image du Lab 5 (`localhost:5001/scoring-api:2.0.0`, sans `/metrics`) a été déployée à 10 %. L'analyse renvoie `[FAIL] observabilité canary non scrapé (up=0)`, les autres garde-fous en WAIT, puis **ROLLBACK** (code retour 1). Le commit `05a8e84 rollback 0% 2.0.0` renvoie tout le trafic vers la révision stable, puis `67f84df canary 100% 2.1.11` redéploie la bonne version. État final : 2.1.11 à 100 %, révision 00010. Détail complet dans `reports/m7/canary-analysis.md`.

Une version muette ne peut pas être jugée : l'absence de métriques est donc traitée comme un échec, pas comme une absence de problème. Les écarts de 0,5 à 1,4 point de taux de refus entre révisions, avec le même modèle, viennent de l'échantillonnage. Un canary de quelques minutes détecte une version qui plante ou refuse tout le monde, mais pas un écart de 2 points.

## 6. Problèmes rencontrés et améliorations à prévoir

Problèmes rencontrés :

- Le commit de l'API a été fait directement sur `main` (sans branche `lab/m7-monitoring`), puis poussé par l'outil GitOps : la première PR n'a pas pu être relue. La seconde PR (`lab/m7-observabilite`) suit la procédure normale.
- Un premier canary a été lancé avant la construction de la nouvelle image (2.1.8 → 2.1.8), ce qui a fait échouer en CI le test `test_gitops_modifie_sans_casser` (la prod était déjà à 10 %). Solution : relance de la CI par `workflow_dispatch` sur l'état corrigé de `main`.
- Grafana était redémarré par sa sonde de santé (exit 137) sur une machine chargée. Correction dans `infra/monitoring/values-monitoring.yaml` : requests CPU 50m → 200m, mémoire 128Mi → 256Mi, limite 384Mi → 768Mi.
- Plusieurs port-forwards se sont coupés (Grafana, KFP). Relancés en boucle (`while true; do kubectl port-forward …; done`).
- Pendant 8 minutes, trafic normal et trafic dérivé ont tourné ensemble, ce qui a dilué le premier calcul de PSI (age = 1,65 au lieu de 4,3).
- Staging et prod servaient la même image : pas de nouvelle révision possible pour le canary. Une image 2.1.11 a été reconstruite par la CI.

Améliorations :

- **Fenêtres de burn rate** : générer les règles multi-fenêtres avec Sloth ou Pyrra à partir d'une déclaration de SLO, et ajuster `ScoringPositiveRateShift` (comparaison à `offset 1d`, seuil relatif plutôt qu'absolu).
- **Ré-entraînement automatique** : faire tourner le service CT dans le cluster et le brancher directement sur Alertmanager (`webhookConfigs`, alerte `ct_trigger="true"`). Ré-entraîner sur des données qui incluent la nouvelle population, sinon la gate refusera toujours.
- **Labels réels retardés** : joindre les remboursements effectifs, connus des mois plus tard, pour mesurer la performance réelle et pas seulement la dérive.
- **Dashboards par équipe** : une vue SLO pour l'exploitation, une vue modèle et équité pour les data scientists et la conformité (écart de 12 points chez les moins de 25 ans).
- **Canary automatique** : Flagger ou Argo Rollouts pour exécuter l'analyse en continu, avec des paliers de plusieurs heures en production.

**Note sur `make check-m7`** : 14/15 vérifications réussies. La vérification « Dashboard scoring-overview chargé par Grafana » échoue pour une raison d'outillage : `check.sh` exécute `test -f /tmp/dashboards/scoring-overview.json` dans le conteneur `grafana`, mais l'image Grafana 13.2 est minimale et ne contient ni `sh` ni `test` (`exec: "test": executable file not found in $PATH`). Le fichier est pourtant bien présent (vu depuis le conteneur `grafana-sc-dashboard` : `/tmp/dashboards/scoring-overview.json`, 22 650 octets), et l'API Grafana (`/api/search?query=scoring-overview`) renvoie le dashboard. Pour `values-monitoring.yaml`, attendu dans `monitoring/` mais rangé dans `infra/monitoring/` par ce dépôt, un lien symbolique a été ajouté.

**Note sur `make check-m7`** : 14/15 vérifications réussies. La vérification « Dashboard scoring-overview chargé par Grafana » échoue pour une raison d'outillage : `check.sh` exécute `test -f /tmp/dashboards/scoring-overview.json` dans le conteneur `grafana`, mais l'image Grafana 13.2 est minimale et ne contient ni `sh` ni `test` (`exec: "test": executable file not found in $PATH`). Le fichier est pourtant bien présent (vu depuis le conteneur `grafana-sc-dashboard` : `/tmp/dashboards/scoring-overview.json`, 22 650 octets), et l'API Grafana (`/api/search?query=scoring-overview`) renvoie le dashboard. Pour `values-monitoring.yaml`, attendu dans `monitoring/` mais rangé dans `infra/monitoring/` par ce dépôt, un lien symbolique a été ajouté.
