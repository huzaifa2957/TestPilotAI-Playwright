-- Creates the TestPilot AI databases if they do not exist (idempotent).
-- Works with `psql -f` (Option A, local PostgreSQL) and with the postgres Docker image
-- /docker-entrypoint-initdb.d/ (Option B). Uses psql's \gexec because CREATE DATABASE
-- cannot run inside a DO block / transaction.
SELECT 'CREATE DATABASE testpilot'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'testpilot')\gexec

SELECT 'CREATE DATABASE testpilot_test'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'testpilot_test')\gexec
