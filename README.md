# Observatoire macroéconomique du Maroc : pipeline d'ingestion

Pipeline d'ingestion de quatre sources publiques (Bank Al-Maghrib, HCP indice des prix, HCP note de conjoncture, Banque mondiale)
vers un entrepôt DuckDB. Une seule base de code ; chaque source est décrite par une fiche `sources/<source>.toml`.

## Installation

```bash
python -m venv .venv
source .venv/bin/activate          # Windows : .venv\Scripts\activate
pip install -r requirements.txt
```

Créer un fichier `.env` à la racine (jamais versionné) :

```
BAM_API_KEY=<clé fournie>
```

## Utilisation

Terminal 1 : le serveur qui rejoue les sources.

```bash
python serveur/serveur.py
```

Terminal 2 : le pipeline. Toutes les commandes se lancent depuis le dossier `atelier1`.

```bash
python ingest.py --source bam --date 2026-11-03          # une source, une date
python ingest.py --from 2026-11-02 --to 2026-12-01       # un mois, selon le calendrier de chaque source
python ingest.py --from 2026-11-16 --to 2026-11-20 --dry-run   # affiche le plan sans rien lancer
python rapport.py                                        # tableau de bord
python requete.py "SELECT _source, count(*) FROM observations GROUP BY 1"
```

Le pipeline est rejouable : relancer une date ou une période donne le même résultat.

## Organisation

| Chemin | Rôle |
|---|---|
| `sources/*.toml` | fiche de chaque source : description, accès, extraction, lecture, contrôles, calendrier, rétention |
| `pipeline/connectors.py`, `client.py`, `retry.py` | extraire : accès à la source, délais, relances |
| `pipeline/state.py` | mémoire d'extraction (marqueur, fenêtres, empreintes de fichiers) |
| `pipeline/landing.py` | zone brute : dépôt atomique, manifeste, intégrité, archivage |
| `pipeline/readers.py` | lecture des formats (JSON, Excel, PDF) vers une table « longue » |
| `pipeline/controls.py` | contrôles à l'entrée et quarantaine |
| `pipeline/store.py` | entrepôt DuckDB, versions, registre des lots |
| `pipeline/scheduling.py` | calendrier de publication de chaque source |
| `pipeline/monitoring.py` | journal structuré, alertes, détection de silence |
| `pipeline/lock.py` | verrou par source |
| `pipeline/runner.py` | l'ossature : extraire, déposer, lire, contrôler, charger |
| `tests/` | tests automatiques |
| `var/` | tout ce que le pipeline produit (ignoré par Git) |

Contenu de `var/` : `raw/` (originaux inchangés), `archive/` (lots anciens compressés), `quarantine/` (lots refusés et motifs),
`state/`, `logs/` (`pipeline.jsonl`, `alerts.jsonl`), `locks/`, `warehouse.duckdb`.

## Les 12 principes et leur place dans le code

| # | Principe | Où |
|---|---|---|
| 1 | Séparer extraire et lire (zone brute inchangée) | `connectors.py`, `landing.py`, `readers.py` |
| 2 | Un pipeline unique piloté par la configuration | `sources/*.toml`, `config.py`, `runner.py` |
| 3 | N'extraire que le nouveau, au rythme de la source | `state.py`, `scheduling.py` |
| 4 | Accès respectueux et résilient | `client.py`, `retry.py` |
| 5 | Idempotence et rejouabilité | `landing.py` (lot déterministe, dépôt atomique), `store.py` (chargement transactionnel) |
| 6 | Traçabilité (métadonnées, versions, registre) | manifeste, colonnes `_batch_id`, `_file_sha256`…, `store.py` |
| 7 | Qualité des données et validation de schéma | `controls.py` : volume, format des séries, plages de valeurs |
| 8 | Observabilité active | `monitoring.py` : alertes et détection de silence (`max_silence_days`) |
| 9 | Contrôle de concurrence | `lock.py`, `ingest.py` |
| 10 | Sécurité et intégrité | `landing.verify_manifest`, secrets dans `.env`, entrepôt en lecture seule pour les rapports |
| 11 | Cycle de vie des données | `landing.purge_old_batches` (`retention_days`) |
| 12 | Tests et documentation | `tests/`, ce fichier |

## Ajouter une source

1. Créer `sources/<nom>.toml` en copiant une fiche existante : `[about]`, `[access]`, `[extract]`, `[read]`, `[controls]`, `[schedule]`, `[raw]`.
2. Si le format ou le mode d'accès est nouveau : ajouter un connecteur dans `connectors.py` ou un lecteur dans `readers.py`, et l'enregistrer.
3. Mesurer la plage des valeurs et le format des identifiants dans l'entrepôt, puis renseigner `series_pattern`, `min_value`, `max_value`.
4. Fixer `max_silence_days` (plus longue pause légitime entre deux publications, plus une marge) et `retention_days`.
5. Lancer `python -m pytest`.

## Exploitation : que faire quand…

| Constat | Cause probable | Action |
|---|---|---|
| Statut `quarantaine` | contrôle refusé (volume, format, plage) ou fichier altéré | lire `var/quarantine/<source>/<lot>/_reasons.json`, corriger la cause, rejouer la date |
| Statut `échec` | source indisponible ou erreur définitive (401, 404) | consulter `var/logs/pipeline.jsonl`; une erreur 401 demande de vérifier la clé dans `.env` |
| Statut `verrouillé` | un autre lancement de la même source est en cours | attendre ; si aucun processus ne tourne, supprimer `var/locks/<source>.lock` |
| Alerte « aucune donnée nouvelle depuis… » | la source ne publie plus, ou le seuil est trop serré | vérifier la source ; ajuster `max_silence_days` si besoin |
| Besoin d'un lot archivé | rétention dépassée | `tar -xzf var/archive/<source>/ingest_date=<date>.tar.gz -C var/raw/<source>/` |

## Tests

```bash
python -m pytest            # tests unitaires, sans serveur
python -m pytest -v         # détail
```

Les tests de bout en bout (`tests/test_integration.py`) ne s'exécutent que si le serveur des sources tourne ; sinon ils sont ignorés.
Chaque test écrit dans un dossier temporaire et ne touche jamais au vrai `var/`.

## Limites connues

- DuckDB n'accepte qu'un seul processus écrivain : l'extraction pourrait être parallèle entre sources, le chargement reste sérialisé.
- Un verrou laissé par un arrêt brutal doit être supprimé à la main.
- Les alertes sont écrites dans un fichier ; en production elles partiraient par courriel ou messagerie.
- La détection de silence ne fonctionne que si le pipeline tourne : un planificateur arrêté demande une supervision externe.
- Le manifeste détecte la corruption accidentelle, pas une altération volontaire des fichiers et du manifeste ensemble.
- Pas de chiffrement au repos ni de droits d'accès fins sur la zone brute (données publiques, sans données personnelles).
