# Check notes

- scripts/verify_ac.py runs the four AC end to end on SQLite + in-process
  cache, printing one PASS line each and RESULT: PASS ac=4.
- scripts/export_openapi.py writes docs/openapi.json from the live app.
- evidence/ holds the captured stdout of the bare pytest run, the
  PostgreSQL 16 + Redis run, the Alembic upgrade and both scripts.
