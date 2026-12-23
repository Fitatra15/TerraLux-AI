# Migrations — TerraLux-AI (Mission 0.4)

## Architecture actuelle
- `alembic 1.20.1` installé dans `venv` et déclaré dans `requirements.txt`.
- Configuration complète : [alembic.ini](file:///d:/Terralux-IA/alembic.ini) et [migrations/env.py](file:///d:/Terralux-IA/migrations/env.py) (compatibles SQLite en mode batch et PostgreSQL/PostGIS).
- **Baseline active** : `migrations/versions/0001_initial_baseline.py` — couvre les 27 tables ORM et ajoute les index clés (`ix_parcels_user_id`, `ix_observations_parcel_id`, `ix_soil_profiles_parcel_id`, `ix_chat_messages_session_id`). **Garde `parcels.user_id` nullable** pour préserver les 275 parcelles historiques intactes.
- **Migration différée** : `migrations/pending/0002_parcel_user_id_not_null.py` — volontairement placée hors de `versions/` afin qu'un `alembic upgrade head` n'impose **pas** `NOT NULL` tant que les 275 parcelles historiques et les 7 lignes orphelines FK n'ont pas été traitées/archivées après validation explicite.

## Commandes courantes (toujours tester sur copie temporaire d'abord)
```bash
# Baseline sur une base vierge (PostgreSQL ou copie SQLite)
alembic -x db_url=sqlite:///./temp_copy.db upgrade head

# Marquer une base existante déjà à l'état baseline sans recréer les tables
alembic -x db_url=sqlite:///./temp_copy.db stamp 0001_initial_baseline

# Retour arrière sur environnement de test uniquement
alembic -x db_url=sqlite:///./temp_copy.db downgrade base
```

## Activation ultérieure de `0002_parcel_user_id_not_null`
1. Sauvegarder la base (SHA-256 vérifié).
2. Exécuter le script d'archivage / quarantaine `scripts/migrate_sqlite_to_postgres.py` (zéro suppression, zéro attribution arbitraire).
3. Vérifier `SELECT COUNT(*) FROM parcels WHERE user_id IS NULL;` retourne `0`.
4. Déplacer `migrations/pending/0002_parcel_user_id_not_null.py` vers `migrations/versions/` et exécuter `alembic upgrade head`.
