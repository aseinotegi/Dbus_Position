#!/bin/sh
# Batería de pruebas como en CI (Python 3.12 + PostgreSQL 17 desechable, base test_*), en Docker, sin tocar producción.
#   sh .claude/equipo/pruebas.sh                      toda la batería (python -m tests.verificar)
#   sh .claude/equipo/pruebas.sh tests.plataforma.test_bici tests.test_zonas
#                                                     solo esos módulos (p. ej. «falla antes del arreglo»)
# Monta el árbol de trabajo en solo lectura: una prueba que escriba en él falla aquí, como pide AGENTS.md.
# Funciona desde el repositorio y desde un worktree (monta también el .git común, en solo lectura).
# No sustituye a la CI: no ejecuta ruff, cobertura, `git diff --exit-code`, Compose ni la prueba de copias.
set -eu
RAIZ=$(cd "$(dirname "$0")/../.." && pwd)
ID=equipo-pruebas-$$
RED=$ID
limpiar() { docker rm -f "$ID-pg" >/dev/null 2>&1 || true; docker network rm "$RED" >/dev/null 2>&1 || true; }
trap limpiar EXIT
trap 'exit 130' INT TERM HUP

# En un worktree, .git es un fichero que apunta a una ruta del anfitrión: se monta el .git común y se indica dónde
GIT_DIR_ANF=$(cd "$(git -C "$RAIZ" rev-parse --absolute-git-dir)" && pwd)
COMUN_ANF=$(cd "$(git -C "$RAIZ" rev-parse --path-format=absolute --git-common-dir)" && pwd)
EXTRA=""
if [ "$GIT_DIR_ANF" != "$COMUN_ANF" ]; then
  EXTRA="-v $COMUN_ANF:/repo-git:ro -e GIT_DIR=/repo-git/worktrees/$(basename "$GIT_DIR_ANF") -e GIT_WORK_TREE=/src"
fi

docker network create "$RED" >/dev/null
docker run -d --name "$ID-pg" --network "$RED" -e POSTGRES_USER=transporte -e POSTGRES_PASSWORD=pruebas \
  -e POSTGRES_DB=test_transporte postgres:17-bookworm >/dev/null
# Por TCP: durante la inicialización el socket local ya responde aunque el servidor vaya a reiniciarse
ESPERA=0
until docker exec "$ID-pg" pg_isready -h 127.0.0.1 -U transporte -d test_transporte >/dev/null 2>&1; do
  ESPERA=$((ESPERA + 1))
  if [ "$ESPERA" -gt 90 ]; then echo "PostgreSQL no arrancó en 90 s" >&2; exit 1; fi
  sleep 1
done

# Node fijado para las pruebas que ejecutan app.js (Q24.2): el binario de la imagen oficial, por digest, a un volumen
NODE_IMG=node:26.15.0-bookworm-slim@sha256:4a5807762790d6e489c993634938788d597859e636be4c5219f4f3690119ba2f
MSYS_NO_PATHCONV=1 docker run --rm -v equipo-node-26.15.0:/n "$NODE_IMG" cp /usr/local/bin/node /n/node

if [ $# -eq 0 ]; then ORDEN="python -m tests.verificar"; else ORDEN="python -m unittest -v $*"; fi
# shellcheck disable=SC2086  # EXTRA son opciones de docker separadas a propósito
MSYS_NO_PATHCONV=1 docker run --rm --network "$RED" -v "$RAIZ:/src:ro" $EXTRA -e PYTHONDONTWRITEBYTECODE=1 -w /src \
  -e TEST_DATABASE_URL="postgresql://transporte:pruebas@$ID-pg:5432/test_transporte" \
  -v equipo-pip-cache:/root/.cache/pip -v equipo-node-26.15.0:/opt/node:ro python:3.12-bookworm \
  sh -c "export PATH=/opt/node:\$PATH; node --version; git config --global --add safe.directory '*'; pip install -q -r requirements-dev.txt && $ORDEN"
