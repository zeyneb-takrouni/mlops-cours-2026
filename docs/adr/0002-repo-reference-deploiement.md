# ADR-0002 — Déployer l'API publique depuis le repo de Fatma, repo de référence du binôme

- **Statut :** accepté
- **Date :** 2026-12-25
- **Auteur(s) :** @zeyneb-takrouni, @Fatmagarali
- **Relu par :** @Fatmagarali (dans ce repo), @zeyneb-takrouni (dans le repo de Fatma)
- **Périmètre :** socle (déploiement cloud, Lab 6)
- **Liens :** guide du binôme (option B), API publique https://scoring-api-318166976210.europe-west1.run.app/docs, repo de référence https://github.com/Fatmagarali/mlops-cours-2026

## Contexte

Le binôme travaille en **option B** (deux repos coordonnés, même `dataset.yaml`). Le guide impose
**un seul déploiement cloud**, depuis un repo choisi comme référence, accessible en HTTPS jusqu'à
la publication des notes. Le déploiement demande un compte cloud avec alerte de budget et une image publiée par la CI
du repo qui déploie.

## Options envisagées

| Option | Avantages | Inconvénients |
|---|---|---|
| Repo de Zeyneb | socle complet (check-m7 15/15, check-m8 29/29), CI verte, image publiée | Zeyneb porte déjà l'extension ; un seul membre porterait tout |
| Repo de Fatma | socle également complet (check-m8 29/29) ; répartition équilibrée du travail ; compte cloud géré par la personne qui déploie | déploiement manuel, à refaire à chaque nouvelle version |
| Deux déploiements | chacun montre son repo | interdit par le guide ; double coût et double surveillance |

## Décision

Nous déployons **depuis le repo de Fatma**, qui est le **repo de référence** : Fatma réalise le
déploiement **manuellement** depuis son compte Google Cloud, avec l'image construite par sa CI ;
aucun identifiant cloud n'est rangé dans les secrets GitHub. API publique :
https://scoring-api-318166976210.europe-west1.run.app
(Google Cloud Run, région europe-west1, page d'essai `/docs`). Au 25/12/2026, `/metadata` renvoie
l'API 2.1.13, le champion v11 du registre de Fatma et le seuil 0,3182. La procédure de
déploiement est décrite dans le README de son repo ; le README de ce repo y renvoie.

## Conséquences

- **Positives :** travail réparti (extension pour Zeyneb, déploiement pour Fatma) ; aucun
  identifiant cloud dans GitHub, donc aucun risque de fuite par la CI.
- **Négatives / dette acceptée :** les changements propres à ce repo (dont l'extension
  « inférence optimisée ») ne sont pas visibles sur l'API publique ; le déploiement est manuel :
  chaque nouvelle version doit être redéployée à la main (automatisation par la CI possible). Décision à rouvrir si le déploiement depuis son repo n'est pas en ligne
  au jalon j2 (repli : déployer l'image de ce repo).
- **Vérification :** l'URL publique répond en HTTPS sur `/health`, `/docs` et `/metadata` (version
  du champion) ; QR code testé sur le poster ; ce même ADR figure dans les deux repos.
