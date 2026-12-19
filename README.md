# Avantages sportifs

Preuve de concept d'un pipeline de données pour Sport Data Solution. Les fichiers RH et sport sont lus, les trajets domicile-bureau sont contrôlés, une période de séances est constituée, la prime et les journées bien-être sont calculées, puis le résultat est exporté pour Power BI.

Les paramètres métier (taux de prime, plafonds de distance, période) sont dans `parametres.json`. Ils s'appliquent au lancement suivant.

## Installation

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m src.pipeline
```

La première exécution interroge les API de géocodage et d'itinéraire. Les suivantes réutilisent les distances déjà calculées.

```bash
python -m src.monitor
pytest
```

Les sources Excel se trouvent dans `data/raw/`. Elles ne sont pas versionnées.

Options :

```bash
python -m src.pipeline --rebuild-distances
python -m src.pipeline --rebuild-activities
```

## Pipeline

Point d'entrée : `python -m src.pipeline`.

1. Extraction des fichiers RH et sport, jointure sur l'identifiant salarié.
2. Calcul des distances domicile-bureau (Base Adresse Nationale et OpenStreetMap). Une distance est réutilisée si le domicile, le bureau et le mode de déplacement sont inchangés. L'anomalie est réévaluée à chaque run avec les plafonds courants.
3. Constitution des séances pour les salariés qui déclarent un sport, dans la période figée.
4. Contrôle des sources. Un échec (salaire négatif, fichier manquant, identifiant en double) arrête le pipeline avant le calcul des montants. Le run est fermé en `FAILED`.
5. Calcul des montants en mémoire, puis contrôle des formules. En cas d'échec, la table `eligibilite` n'est pas remplacée.
6. Publication du dernier calcul dans `eligibilite`, et d'une copie dans `eligibilite_historique` (identifiée par le `run_id`).
7. Envoi Slack des séances jamais notifiées, puis enregistrement dans `slack_notifications`.
8. Export CSV vers `data/output/`.

## Période de calcul

La période est figée par `date_reference` (`2026-12-13`) et `mois_historique` (`12`) : du 13 décembre 2025 au 13 décembre 2026.

Un relancement ultérieur compte les mêmes séances. Seule une modification des paramètres, par exemple `taux_prime` de 5 % à 7 %, change les montants. L'horodatage du run (`run_id`, `calcule_le`) reste celui de l'exécution réelle.

## Journalisation

Chaque exécution reçoit un `run_id`. Une ligne est créée dans `runs` au statut `RUNNING`, puis fermée en `SUCCESS` ou `FAILED`.

| Source | Contenu |
|---|---|
| Terminal | Une ligne par étape |
| `runs` / `data/output/runs.csv` | Début, fin, statut, durée, message d'erreur |
| `run_steps` / `data/output/run_steps.csv` | Détail de chaque étape |
| `python -m src.monitor` | Décision en cours, période, cinq derniers runs |
| Kestra (Gantt, Logs) | Exécution du flux, si le lancement vient de l'orchestrateur |

En cas d'échec, les exports métier restent ceux du dernier succès. `runs.csv` et `run_steps.csv` sont tout de même mis à jour.

## Slack

Variable d'environnement : `SLACK_WEBHOOK_URL`.

- Run réussi : seules les séances absentes de `slack_notifications` sont postées, puis enregistrées. Un relancement ne les renvoie pas.
- Run `FAILED` : un seul message, `Pipeline en échec`, avec le `run_id` et le motif.
- Sans webhook : le texte est écrit dans `data/slack_outbox/messages.jsonl`.

## Rejeu d'une période

La fenêtre calendaire ne change pas. Pour comparer deux décisions sur les mêmes séances :

1. Relever le coût avec `python -m src.monitor`.
2. Modifier `taux_prime` dans `parametres.json` (par exemple `0.05` puis `0.07`).
3. Relancer `python -m src.pipeline`.

`eligibilite` contient le dernier calcul. `eligibilite_historique` conserve les deux, avec le `run_id` et le taux. Ne pas utiliser `--rebuild-activities` pour cette comparaison.

## Orchestration (Kestra)

Le flux `kestra/avantages.yaml` (`sport.avantages_sportifs`) lance le pipeline le 1er de chaque mois à 07:00, heure de Paris. Les reconstructions de distances et de séances restent désactivées sur le déclencheur planifié.

```bash
docker compose up -d
```

Interface : `http://localhost:8080`. Importer le flux. Sur Play, renseigner `dossier` avec le chemin absolu du projet sur cette machine. Pour le déclencheur mensuel, ouvrir le flux dans Kestra et renseigner le même chemin sur le trigger `chaque_mois` : ce chemin reste dans Kestra, pas dans le dépôt. Un code de sortie `1` marque l'échec dans Kestra. Le conteneur monte ce dossier : l'entrepôt reste le fichier local `data/warehouse.db`.

Arrêt : `docker compose down`.

## Règles métier

- Prime : 5 % du salaire annuel brut si le trajet est sportif et que la distance confirme la déclaration.
- Marche / running : 15 km maximum. Vélo / trottinette : 25 km maximum.
- Adresse mal reconnue (score inférieur à 0,5) : anomalie, prime non versée, motif conservé pour relecture.
- Voiture et transports en commun : pas de prime. Une distance est tout de même calculée pour le reporting.
- Cinq journées bien-être à partir de 15 séances dans la période figée.
- Coût d'une journée : salaire brut annuel / 218 jours ouvrés (`jours_ouvrables_an`).

## Données exposées

| Table | CSV | Rôle |
|---|---|---|
| `employes` | `employes.csv` | Salariés issus des Excel |
| `trajets` | `trajets.csv` | Distance, score, anomalie |
| `activites` | `activites.csv` | Séances de la période |
| `eligibilite` | `eligibilite.csv` | Dernier calcul publié |
| `eligibilite_historique` | `eligibilite_historique.csv` | Historique des calculs, par `run_id` |
| `slack_notifications` | — | Séances déjà notifiées |
| `runs` | `runs.csv` | Exécutions |
| `run_steps` | `run_steps.csv` | Étapes |

Power BI se branche sur `data/output/indicateurs_salaries.csv` pour le détail salarié, sur `eligibilite_historique.csv` pour comparer deux taux, et sur `runs.csv` / `run_steps.csv` pour le suivi.

## Tests

`pytest` couvre les règles métier, le cache des distances, les retries HTTP, la période figée, Slack, un fichier source manquant, un identifiant en double et le rejeu d'une période. Les tests n'appellent pas les API cartographiques.

## Limites

- Le fichier sport ne contient qu'un sport déclaré. L'historique de séances est simulé (`seed_activites`).
- L'itinéraire « transports » réutilise le profil voiture.
- Les erreurs HTTP 429 et 500 sont réessayées. Un 404 ne l'est pas. Les URL, le délai et le nombre d'essais sont dans `parametres.json`.
- SQLite est un fichier local, adapté au POC, pas à un accès concurrent.
- Kestra orchestre l'exécution. Les données RH restent dans `data/warehouse.db`.

## Passage à l'échelle et sécurité

Le POC traite 161 salariés. Le principal goulot, en volume, est l'API d'itinéraire, pas SQLite. Le cache des distances évite un nouvel appel tant que le trajet n'a pas changé. Un déploiement ciblé séparerait le batch mensuel de la couche de restitution (Power BI sur un entrepôt, et non sur un fichier local).

Les fichiers `data/raw/` contiennent salaires et adresses : ils ne doivent pas être publiés. La base n'a pas de mot de passe ; elle est destinée à un usage local. Les CSV de sortie et l'outbox Slack sont exclus de Git. Aucun secret n'est stocké dans le dépôt : le webhook Slack, s'il est utilisé, provient de l'environnement.
