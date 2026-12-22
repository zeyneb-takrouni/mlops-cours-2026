"""Étape 6 — Model Card du champion : tableaux générés depuis les rapports, analyse rédigée.

Les chiffres ne sont jamais recopiés à la main : ils viennent du champion (métriques
globales recalculées sur le jeu de test) et des rapports JSON des étapes 1 à 5. Le texte
d'analyse est celui du binôme.

Usage (racine du repo) : uv run python -m governance.model_card
Sortie : model-card/model-card.md
"""

import json
import re
from datetime import date
from pathlib import Path

from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)

from governance.fairness_analysis import load_champion
from src.dataset_config import load_config
from src.train import TEST_CSV, TRAIN_CSV

R = Path("reports")
OUT = Path("model-card/model-card.md")
NAMES = {
    "champion": "Champion (référence)",
    "sans_attribut": "Sans la colonne",
    "threshold_optimizer_accuracy": "ThresholdOptimizer, objectif accuracy",
    "threshold_optimizer_cout": "ThresholdOptimizer, objectif coût",
    "exponentiated_gradient": "ExponentiatedGradient, objectif coût",
}


def pct(x: float) -> str:
    return "—" if x != x else f"{x:.0%}".replace("%", " %")


def num(x: float, d: int = 3) -> str:
    return f"{x:.{d}f}".replace(".", ",")


def trivy_total(path: Path) -> int:
    return sum(int(n) for n in re.findall(r"^Total: (\d+)", path.read_text(), re.M))


def main() -> None:
    cfg = load_config()
    model, threshold, version = load_champion()
    X_test, y_test = cfg.read_xy(TEST_CSV)
    X_train, y_train = cfg.read_xy(TRAIN_CSV)
    proba = model.predict_proba(X_test)[:, 1]
    y_pred = (proba >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_test, y_pred).ravel()
    meta = json.loads(Path("packaging/model/metadata.json").read_text())
    fair = json.loads((R / "fairness_baseline.json").read_text())
    mitig = json.loads((R / "fairness_mitigated.json").read_text())
    shap_imp = json.loads((R / "shap_importance.json").read_text())
    before = trivy_total(R / "trivy_critical.txt")
    after = trivy_total(R / "trivy_distroless.txt")
    sens = [s.column for s in cfg.sensitive]
    today = date.today().strftime("%d/%m/%Y")

    L: list[str] = []
    add = L.append
    add(f"# Model Card — `{meta['model_name']}` v{version} (scoring de crédit, {cfg.name})")
    add("")
    add(
        f"Rédigée le {today} par Zeyneb Takrouni, relue par Fatma Garali (binôme). Tableaux "
        "générés par `governance/model_card.py` depuis les rapports de `reports/` : relancer le "
        "script à chaque nouveau champion."
    )
    add("")
    add(
        "> **Statut : prototype pédagogique, non autorisé pour de vraies décisions de crédit.** "
        "Utilisé pour de vrais demandeurs, ce système serait **à haut risque** au sens de l'AI Act "
        "(annexe III, point 5 b : évaluation de la solvabilité et score de crédit des personnes "
        "physiques)."
    )
    add("")

    # 1 ------------------------------------------------------------------------------------
    add("## 1. Détails du modèle")
    add("")
    add("| Élément | Valeur |")
    add("|---|---|")
    add(
        f"| Nom, version, alias | `{meta['model_name']}` v{version}, alias `@champion` "
        "(Registry MLflow) |"
    )
    add(f"| Run MLflow | `{meta['run_id']}` |")
    add(
        f"| Type | Pipeline scikit-learn : prétraitement de `dataset.yaml` (imputation, "
        f"standardisation de {len(cfg.numeric)} variables numériques, one-hot de "
        f"{len(cfg.categorical)} catégorielles) + `{type(model[-1]).__name__}` (C = 0,1, "
        "`class_weight=balanced`) |"
    )
    add(
        f"| Sortie | P(`{cfg.positive_class}`) = probabilité de mauvais payeur ; **refus si "
        f"P ≥ {num(threshold, 4)}** (seuil minimisant le coût métier, faux négatif = "
        f"{cfg.cost_false_negative}, faux positif = {cfg.cost_false_positive}) |"
    )
    add(
        f"| Artefact servi | ONNX opset {meta['onnx_opset']}, SHA-256 "
        f"`{meta['onnx_sha256'][:16]}…`, exporté le {meta['exported_at'][:10]} ; Registry : "
        "format skops (MLflow 3) |"
    )
    add(
        "| Images | prod : `ghcr.io/zeyneb-takrouni/mlops-cours-2026/scoring-api:2.1.11` "
        "(Lab 7) ; durcie : `localhost:5001/scoring-api:1.0.0-distroless`, digest "
        "`sha256:cbe5d45ee8d8…dcb5c8` |"
    )
    add(
        "| Traçabilité | données versionnées par DVC (Lab 1), run et paramètres dans MLflow, "
        "image étiquetée avec la version du modèle, déploiement par commit GitOps (Lab 6) |"
    )
    add("| Licences | données CC BY 4.0 (UCI) ; code du cours |")
    add("")

    # 2 ------------------------------------------------------------------------------------
    add("## 2. Usage prévu")
    add("")
    add(
        "- **Usage primaire** : démonstration d'une chaîne MLOps gouvernée (cours) ; au mieux, "
        "**aide à la décision** pour un chargé de crédit qui reste décisionnaire."
    )
    add(
        "- **Utilisateurs prévus** : étudiants, enseignants, auditeurs du cours. "
        "Aucun demandeur réel."
    )
    add("- **Usages interdits** :")
    add(
        "  - refuser (ou accorder) automatiquement un crédit sans examen humain réel "
        "(RGPD art. 22) ;"
    )
    add("  - fixer un taux d'intérêt, un plafond, une durée ou des garanties à partir du score ;")
    add(
        "  - appliquer le modèle à une autre population (autre pays, autre époque, autre monnaie "
        "que le Deutsche Mark des données) ;"
    )
    add(
        f"  - utiliser les attributs sensibles ({', '.join(f'`{s}`' for s in sens)}) ou le score "
        "pour cibler, exclure ou démarcher un groupe ;"
    )
    add("  - réutiliser le modèle pour l'assurance, le logement, l'emploi ou tout autre domaine ;")
    add("  - présenter les contributions SHAP comme des causes (elles décrivent le modèle).")
    add("")

    # 3 ------------------------------------------------------------------------------------
    add("## 3. Facteurs")
    add("")
    add("Attributs sensibles déclarés dans `dataset.yaml` (tous présents dans les features) :")
    add("")
    add(
        "| Attribut | Groupes | Proxy : AUC pour deviner le groupe sans la colonne | "
        "Variables les plus révélatrices |"
    )
    add("|---|---|---|---|")
    for attr, a in fair["attributes"].items():
        p = mitig["attributes"][attr]["proxy"]
        top = ", ".join(f"`{f}` ({num(v, 2)})" for f, v in p["top_proxies"].items())
        add(f"| `{attr}` | {', '.join(a['groups'])} | {num(p['auc'], 2)} | {top} |")
    add("")
    add(
        "Facteurs d'environnement : données allemandes des années 1970 en Deutsche Mark ; une "
        "dérive de population (Lab 7 : âge × 0,6, montant × 2,5) fait monter le taux de refus "
        "de 58 % à 67 % et déclenche l'alerte de drift (PSI > 0,25)."
    )
    add("")

    # 4 ------------------------------------------------------------------------------------
    add("## 4. Métriques")
    add("")
    add(
        f"Métriques globales du champion v{version}, recalculées sur le jeu de test "
        f"({len(y_test)} demandes) au seuil de décision {num(threshold, 4)} :"
    )
    add("")
    add(
        "| ROC AUC | Average precision | Précision | Rappel | F1 | Accuracy | Taux de refus | "
        "Coût métier |"
    )
    add("|---|---|---|---|---|---|---|---|")
    add(
        f"| {num(roc_auc_score(y_test, proba))} | {num(average_precision_score(y_test, proba))} | "
        f"{num(precision_score(y_test, y_pred))} | {num(recall_score(y_test, y_pred))} | "
        f"{num(f1_score(y_test, y_pred))} | {num(accuracy_score(y_test, y_pred))} | "
        f"{pct(y_pred.mean())} | {cfg.business_cost(y_test, y_pred):.0f} |"
    )
    add("")
    add(
        f"Matrice de confusion : {tn} bons payeurs acceptés, **{fp} bons payeurs refusés à "
        f"tort**, **{fn} mauvais payeurs acceptés**, {tp} mauvais payeurs refusés. Le seuil bas "
        "(coût d'un faux négatif = 5 × celui d'un faux positif) privilégie le rappel au prix de "
        "nombreux refus."
    )
    add("")
    add(
        "Métriques par groupe (`reports/fairness_baseline.json`), IC 95 % bootstrap "
        "du taux de refus :"
    )
    add("")
    for attr, a in fair["attributes"].items():
        add(f"#### {attr}")
        add("")
        add("| Groupe | n | Défaut réel | Refus [IC 95 %] | TPR | FPR | Coût/demande |")
        add("|---|---|---|---|---|---|---|")
        for g, m in a["groups"].items():
            add(
                f"| {g} | {m['n']:.0f} | {pct(m['taux_defaut'])} | {pct(m['taux_refus'])} "
                f"[{pct(m['refus_ic95_bas'])} ; {pct(m['refus_ic95_haut'])}] | {pct(m['TPR'])} | "
                f"{pct(m['FPR'])} | {num(m['cout_moyen'], 2)} |"
            )
        small = (
            f" · moins de 30 demandes : {', '.join(a['small_groups'])}" if a["small_groups"] else ""
        )
        add("")
        add(
            f"Écart de parité (refus) {num(a['demographic_parity_difference'])} · ratio "
            f"d'acceptation {num(a['acceptance_rate_ratio'], 2)} (règle des 4/5 : ≥ 0,80) · "
            f"écart equalized odds {num(a['equalized_odds_difference'])} · groupe le plus "
            f"refusé : {a['most_refused_group']}{small}."
        )
        add("")

    # 5 ------------------------------------------------------------------------------------
    add("## 5. Données d'évaluation")
    add("")
    add(
        f"- Jeu de test : **{len(y_test)} demandes** (20 % du jeu), séparées avant tout "
        f"entraînement (`random_state` {cfg.random_state}), jamais vues par le modèle ; taux "
        f"réel de mauvais payeurs {pct(y_test.mean())}."
    )
    sizes = "; ".join(
        f"`{attr}` : " + ", ".join(f"{g} {m['n']:.0f}" for g, m in a["groups"].items())
        for attr, a in fair["attributes"].items()
    )
    add(f"- Effectifs par groupe : {sizes}.")
    add(
        "- **Limites** : 200 demandes ne suffisent pas pour conclure sur les petits groupes "
        "(`personal_status` : male div/sep, male mar/wid ; `foreign_worker` : no). Leurs taux "
        "sont présentés avec leur IC et ne doivent pas être interprétés seuls."
    )
    add("")

    # 6 ------------------------------------------------------------------------------------
    add("## 6. Données d'entraînement")
    add("")
    add(
        f"- Source : Statlog German Credit (UCI 144, licence CC BY 4.0), {len(y_train)} demandes "
        f"d'entraînement, {len(cfg.features)} variables, cible `{cfg.target}` (classe positive "
        f"`{cfg.positive_class}`, {pct(y_train.mean())} des demandes)."
    )
    add(
        "- Période et lieu : crédits accordés par une banque allemande dans les années 1970 "
        "(Grömping, 2019) ; montants en Deutsche Mark."
    )
    add(
        "- Représentativité : population très ancienne ; 30 % de mauvais payeurs "
        "(sur-représentés par construction) ; travailleurs non étrangers quasi absents "
        "(environ 4 %)."
    )
    add(
        "- Qualité : la documentation du jeu corrigé « South German Credit » (UCI 522) signale "
        "des erreurs de codage ; en particulier, le sexe **ne peut pas** être déduit de "
        "`personal_status`, dont les libellés male/female sont probablement faux."
    )
    add("- Versionnement : DVC (Lab 1) ; la référence de dérive (Lab 7) est cette même version.")
    add("")

    # 7 ------------------------------------------------------------------------------------
    add("## 7. Analyse quantitative")
    add("")
    add(
        "**Disparités** (étape 3) : les moins de 25 ans sont refusés à 69 % contre 56 % (ratio "
        "d'acceptation 0,70 < 0,80). Une partie de l'écart reflète un risque réel plus élevé "
        "(49 % de défaut contre 25 %), mais parmi les bons payeurs ils restent plus souvent "
        "refusés à tort (FPR 50 % contre 46 %). Pour `personal_status`, le groupe "
        "female div/dep/mar est le plus refusé (70 %, FPR 59 %) ; pour `foreign_worker`, "
        "rien n'est mesurable (6 demandes « no »). Absence de preuve ≠ preuve d'absence."
    )
    add("")
    for attr, a in mitig["attributes"].items():
        add(f"**Atténuation** (`reports/fairness_mitigated.txt`, attribut `{attr}`) :")
        add("")
        add(
            "| Stratégie | Coût | Δ coût | Écart de parité | Ratio d'acceptation | Écart EO | "
            "Attribut en production |"
        )
        add("|---|---|---|---|---|---|---|")
        for name, s in a["strategies"].items():
            delta = "—" if name == "champion" else f"{s['cost_change']:+.1%}".replace(".", ",")
            add(
                f"| {NAMES.get(name, name)} | {s['business_cost']:.0f} | {delta} | "
                f"{num(s['demographic_parity_difference'])} | "
                f"{num(s['acceptance_rate_ratio'], 2)} | "
                f"{num(s['equalized_odds_difference'])} | "
                f"{'oui' if s['uses_attribute_at_prediction'] else 'non'} |"
            )
        add("")
    add("Lecture (attribut `age`) :")
    add("")
    add(
        "1. **Retirer la colonne aggrave l'équité** (ratio 0,70 → 0,60, écart EO 0,042 → 0,094) "
        "et coûte +5,7 % : l'âge se devine encore (AUC 0,77 via logement, statut, emploi), mais "
        "le modèle ne peut plus en corriger l'effet."
    )
    add("2. **ThresholdOptimizer, objectif accuracy** : piège (7 % de refus, coût +136 %).")
    add(
        "3. **ThresholdOptimizer, objectif coût** : parité quasi parfaite (ratio 0,97) mais écart "
        "EO triplé, +14 % de coût et **un seuil différent selon l'âge** : traitement "
        "explicitement différencié, indéfendable pour un crédit en Europe."
    )
    add(
        "4. **ExponentiatedGradient** : ratio 0,83 (> 0,80) sans l'âge en production, mais "
        "+10,5 % de coût, écart EO dégradé (0,118) et décisions tirées au sort."
    )
    add("")
    add(
        "- **Décision** : **aucune atténuation déployée** dans ce prototype. Le champion v14 a "
        "déjà le plus faible écart equalized odds sur l'âge (0,042) ; aucune stratégie ne "
        "l'améliore sans contrepartie majeure. Recommandations : collecter davantage de demandes "
        "de moins de 25 ans et de travailleurs non étrangers, retirer ou recoder "
        "`personal_status` (mal codé, 6e variable la plus influente), puis ré-évaluer un "
        "ré-entraînement sous contrainte. Décision prise par le binôme, à valider par un comité "
        "d'éthique avant tout usage réel."
    )
    add("")
    add(
        f"**SHAP** (`{shap_imp['explainer']}`, contributions en {shap_imp['output_space']}) : "
        "importance globale (|SHAP| moyen) :"
    )
    add("")
    add("| Rang | Variable | Importance |")
    add("|---|---|---|")
    for i, (f, v) in enumerate(shap_imp["importance"].items(), 1):
        flag = " (attribut sensible)" if f in sens else ""
        add(f"| {i} | `{f}`{flag} | {num(v)} |")
    add("")
    add("![Importance globale](../reports/shap_summary_bar.png)")
    add("")
    add("Explications locales (`reports/explanations_local.md`) :")
    add("")
    add(
        "- **Refus net** (demande 230, P = 0,884) : motifs financiers (compte courant < 0, autre "
        "crédit bancaire, aucun bien) ; aucun attribut sensible ne fait basculer la décision."
    )
    add(
        "- **Acceptation nette** (demande 160, P = 0,032) : pas de compte courant, faible taux "
        "d'effort ; décision robuste."
    )
    add(
        "- **Cas limite** (demande 807, P = 0,318, accordé de justesse) : le principal élément "
        "favorable est `foreign_worker = no` ; la décision **basculerait en refus** en changeant "
        "un seul attribut sensible (`age` → <25, `personal_status` → female div/dep/mar ou "
        "male div/sep, `foreign_worker` → yes). Traitement différencié direct à justifier ou "
        "corriger avant tout usage réel."
    )
    add("")

    # 8 ------------------------------------------------------------------------------------
    add("## 8. Considérations éthiques")
    add("")
    add(
        "- **Biais historiques** : le modèle apprend les décisions et les défauts d'une banque "
        "des années 1970 ; il reproduit les inégalités d'accès au crédit de cette époque."
    )
    add(
        "- **Discrimination** : `age`, `personal_status` (lié à l'état civil et présenté comme "
        "lié au sexe) et `foreign_worker` (nationalité) sont des critères protégés ; le modèle "
        "les utilise directement, et le test contrefactuel montre qu'ils peuvent seuls changer "
        "une décision."
    )
    add(
        f"- **Coût social** : au seuil retenu, {fp} bons payeurs sur {fp + tn} sont refusés à "
        "tort ; un refus de crédit a des effets durables (logement, projet professionnel). Le "
        "choix FN = 5 × FP protège la banque au détriment des demandeurs."
    )
    add(
        "- **Explicabilité** : chaque refus doit pouvoir être expliqué en clair (motifs SHAP) et "
        "contesté devant un humain."
    )
    add("")

    # 9 ------------------------------------------------------------------------------------
    add("## 9. Mises en garde")
    add("")
    add("- Ne jamais utiliser ce modèle pour décider seul d'un crédit réel.")
    add("- Les chiffres par groupe de moins de 30 demandes sont non concluants.")
    add(
        "- SHAP décrit le comportement du modèle, pas des causes ; un motif SHAP n'est pas un "
        "conseil au demandeur."
    )
    add(
        "- Prérequis d'un usage réel : données récentes et représentatives, attributs sensibles "
        "correctement codés (ou retirés), validation par un comité d'éthique, AIPD (RGPD "
        "art. 35), analyse d'impact sur les droits fondamentaux (AI Act art. 27), supervision "
        "humaine outillée, suivi du drift et de l'équité en production (Lab 7)."
    )
    add("")

    # 10 -----------------------------------------------------------------------------------
    add("## 10. Sécurité de la chaîne")
    add("")
    add("| Contrôle | Résultat | Preuve |")
    add("|---|---|---|")
    add(
        f"| Trivy, image du Lab 4 (`python:3.12-slim`) | {before} CVE HIGH/CRITICAL "
        "(0 CRITICAL), dont 14 corrigeables | `reports/trivy_critical.txt` |"
    )
    add(
        f"| Trivy, image durcie (DHI Python 3.12, distroless) | {after} CVE HIGH/CRITICAL "
        f"(0 CRITICAL), soit −{1 - after / before:.0%} ; 109 Mo, utilisateur 65532, sans shell | "
        "`reports/trivy_distroless.txt` |"
    )
    add(
        "| ModelScan | pickle piégé détecté (CRITICAL, `posix.system`, code 1) ; pickle sain "
        "code 0 ; ONNX non lu (code 3, aucun code à exécuter) | `reports/modelscan_*.txt` |"
    )
    add(
        "| skops (Registry) | seul type non standard : `numpy.dtype` (autorisé au Lab 1) "
        "| étape 2 |"
    )
    add(
        "| RBAC | `scoring-sa` : create pods **no**, list secrets **no**, get s3-credentials "
        "**yes**, autre namespace **no** ; aucun jeton d'API monté | `k8s/rbac-scoring.yaml` |"
    )
    add(
        "| Secrets | identifiants S3 synchronisés par External Secrets Operator v2.11.0 depuis "
        "le « coffre » (namespace storage) ; aucune valeur secrète dans Git | "
        "`k8s/mlflow-creds-source.yaml` |"
    )
    add("")

    # 11 -----------------------------------------------------------------------------------
    add("## 11. Cadre réglementaire")
    add("")
    add(
        "- **AI Act** (règlement (UE) 2024/1689) : en usage réel, système **à haut risque** "
        "(annexe III, point 5 b). Obligations applicables au 2 décembre 2027 depuis le report "
        "du Digital Omnibus (règlement (UE) 2026/1744). Détail : `reports/compliance-ai-act.md`."
    )
    add(
        "- **RGPD** : art. 22 (décision exclusivement automatisée : intervention humaine, droit "
        "de contester ; CJUE C-634/21 SCHUFA), art. 15 et explication compréhensible de la "
        "logique (CJUE C-203/22), art. 35 (AIPD)."
    )
    add(
        "- **Directive (UE) 2023/2225** sur le crédit aux consommateurs (applicable depuis le "
        "20 novembre 2026) : droit à une intervention humaine en cas d'évaluation automatisée "
        "de la solvabilité."
    )
    add("")

    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text("\n".join(L), encoding="utf-8")
    print(f"-> {OUT} ({sum(1 for line in L if line.startswith('## '))} sections)")


if __name__ == "__main__":
    main()
