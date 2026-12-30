# Database

- `datasets/`: the CSV reference and synthetic history data loaded by the backend.

The database is MongoDB. Its models and connection code are Python modules that the backend imports, so they stay in
`../Backend/app/db/` and `../Backend/app/core/mongo.py`. Seed scripts are in `../Backend/seed/`.
