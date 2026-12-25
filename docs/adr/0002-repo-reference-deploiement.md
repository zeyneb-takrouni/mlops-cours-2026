# ADR-0002 — Déployer l'API publique depuis le repo de Fatma, repo de référence du binôme

- **Statut :** accepté
- **Date :** 2026-12-25
- **Auteur(s) :** @zeyneb-takrouni, @Fatmagarali
- **Relu par :** @Fatmagarali (dans ce repo), @zeyneb-takrouni (dans le repo de Fatma)
- **Périmètre :** socle (déploiement cloud, Lab 6)
- **Liens :** guide du binôme (option B), README des deux repos

## Contexte

Le binôme travaille en **option B** (deux repos coordonnés, même `dataset.yaml`). Le guide impose
**un seul déploiement cloud**, depuis un repo choisi comme référence, accessible en HTTPS jusqu'à
la publication des notes. Le déploiement demande un compte cloud avec alerte de budget, des
identifiants rangés dans les secrets GitHub du repo qui déploie, et une image publiée par sa CI.

## Options envisagées

| Option | Avantages | Inconvénients |
|---|---|---|
| Repo de Zeyneb | socle complet (check-m7 15/15, check-m8 29/29), CI verte, image publiée | Zeyneb porte déjà l'extension ; un seul membre porterait tout |
| Repo de Fatma | répartition équilibrée du travail ; compte cloud et secrets au même endroit que le repo qui déploie | demande que la CI de Fatma publie une image du socle à jour avant le jalon j2 |
| Deux déploiements | chacun montre son repo | interdit par le guide ; double coût et double surveillance |

## Décision

Nous déployons **depuis le repo de Fatma**, qui est le **repo de référence** : Fatma réalise le
déploiement, sur son compte cloud, avec l'image construite par sa CI. L'URL publique, le
fournisseur et la procédure sont décrits dans le README de son repo ; le README de ce repo y renvoie.

## Conséquences

- **Positives :** travail réparti (extension pour Zeyneb, déploiement pour Fatma) ; identifiants
  cloud et déploiement automatisable dans un seul repo.
- **Négatives / dette acceptée :** les changements propres à ce repo (dont l'extension
  « inférence optimisée ») ne sont pas visibles sur l'API publique ; le socle de Fatma doit être
  complet avant le tag j2. Décision à rouvrir si le déploiement depuis son repo n'est pas en ligne
  au jalon j2 (repli : déployer l'image de ce repo).
- **Vérification :** l'URL publique répond en HTTPS sur `/health`, `/docs` et `/metadata` (version
  du champion) ; QR code testé sur le poster ; ce même ADR figure dans les deux repos.
