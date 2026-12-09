#!/bin/sh
# Batería como en CI (Python 3.12 + PostgreSQL 17 desechable, base test_*), en Docker, sin tocar producción.
#   sh .claude/equipo/pruebas.sh                      toda la batería (python -m tests.verificar)
#   sh .claude/equipo/pruebas.sh tests.plataforma.test_bici tests.test_zonas
#                                                     solo esos módulos (p. ej. «falla antes del arreglo»)
# Monta el árbol de trabajo en solo lectura: una prueba que escriba en él falla aquí, como pide AGENTS.md.
set -eu
RAIZ=$(cd "$(dirname "$0")/../.." && pwd)
ID=equipo-pruebas-$$
RED=$ID
trap 'docker rm -f "$ID-pg" >/dev/null 2>&1 || true; docker network rm "$RED" >/dev/null 2>&1 || true' EXIT

docker network create "$RED" >/dev/null
docker run -d --name "$ID-pg" --network "$RED" -e POSTGRES_USER=transporte -e POSTGRES_PASSWORD=pruebas \
  -e POSTGRES_DB=test_transporte postgres:17-bookworm >/dev/null
until docker exec "$ID-pg" pg_isready -U transporte -d test_transporte >/dev/null 2>&1; do sleep 1; done

if [ $# -eq 0 ]; then ORDEN="python -m tests.verificar"; else ORDEN="python -m unittest -v $*"; fi
MSYS_NO_PATHCONV=1 docker run --rm --network "$RED" -v "$RAIZ:/src:ro" -e PYTHONDONTWRITEBYTECODE=1 -w /src \
  -e TEST_DATABASE_URL="postgresql://transporte:pruebas@$ID-pg:5432/test_transporte" \
  -v equipo-pip-cache:/root/.cache/pip python:3.12-bookworm \
  sh -c "git config --global --add safe.directory /src 2>/dev/null; pip install -q -r requirements-dev.txt && $ORDEN"
