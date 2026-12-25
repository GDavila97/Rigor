#!/usr/bin/env bash
# Crea los roles de Rigor y la extensión vector. Se puede repetir: actualiza las contraseñas.
set -euo pipefail

MIN_PASSWORD_LENGTH=12

for name in RIGOR_MIGRATIONS_PASSWORD RIGOR_APP_PASSWORD RIGOR_READONLY_PASSWORD; do
  value="${!name:-}"
  if ((${#value} < MIN_PASSWORD_LENGTH)); then
    echo "$name debe tener al menos $MIN_PASSWORD_LENGTH caracteres" >&2
    exit 1
  fi
done

export PGUSER="${POSTGRES_USER:-${PGUSER:?Define POSTGRES_USER o PGUSER}}"
export PGDATABASE="${POSTGRES_DB:-${PGDATABASE:?Define POSTGRES_DB o PGDATABASE}}"

psql --no-psqlrc --quiet --set ON_ERROR_STOP=1 <<'SQL'
SET client_min_messages = warning;
\set migrations_password `printf '%s' "$RIGOR_MIGRATIONS_PASSWORD"`
\set app_password `printf '%s' "$RIGOR_APP_PASSWORD"`
\set readonly_password `printf '%s' "$RIGOR_READONLY_PASSWORD"`

SELECT format('CREATE ROLE %I', name)
FROM unnest(ARRAY['rigor_migrations', 'rigor_app', 'rigor_readonly']) AS name
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = name) \gexec

ALTER ROLE rigor_migrations WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION
  NOBYPASSRLS PASSWORD :'migrations_password';
ALTER ROLE rigor_app WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION
  NOBYPASSRLS PASSWORD :'app_password';
ALTER ROLE rigor_readonly WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION
  NOBYPASSRLS PASSWORD :'readonly_password';

-- Solo un superusuario puede crear esta extensión, y rigor_migrations no lo es.
CREATE EXTENSION IF NOT EXISTS vector;

REVOKE ALL ON DATABASE :"DBNAME" FROM PUBLIC;
GRANT CONNECT, CREATE ON DATABASE :"DBNAME" TO rigor_migrations;
GRANT CONNECT ON DATABASE :"DBNAME" TO rigor_app, rigor_readonly;

REVOKE ALL ON SCHEMA public FROM PUBLIC;
ALTER SCHEMA public OWNER TO rigor_migrations;
SQL
