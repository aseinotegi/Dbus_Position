#!/bin/sh
# Verificación local antes de subir a GitHub (Raspberry o cualquier Linux sin Docker).
# Ejecuta lo mismo que la CI salvo lo que necesita PostgreSQL o Docker: errores estáticos, la batería
# entera (las pruebas de PostgreSQL salen omitidas), el mínimo de pruebas, bandit alto y que los tests
# no modifican ficheros. Tarda unos segundos. La CI sigue siendo la referencia.
#
#   sh .claude/equipo/verificar-local.sh            verifica el árbol de trabajo actual
#   sh .claude/equipo/verificar-local.sh <commit>   verifica ese commit en una copia temporal
#
# El hook pre-push (.claude/equipo/hooks/pre-push) lo llama con cada commit que se sube.
set -eu

ENTORNO="${GIPUZKOA_VENV:-$HOME/.local/share/gipuzkoa-equipo/venv}"
RAIZ=$(git rev-parse --show-toplevel)
cd "$RAIZ"

# Entorno persistente fuera del repositorio; se reinstala si cambian los requisitos.
huella=$(cat requirements.txt requirements-dev.txt | sha256sum | cut -d' ' -f1)
if [ ! -x "$ENTORNO/bin/python" ] || [ "$(cat "$ENTORNO/.huella" 2>/dev/null)" != "$huella" ]; then
  echo "verificar-local: preparando el entorno en $ENTORNO"
  python3 -m venv "$ENTORNO"
  "$ENTORNO/bin/pip" install -q --upgrade pip
  "$ENTORNO/bin/pip" install -q -r requirements-dev.txt
  echo "$huella" > "$ENTORNO/.huella"
fi
PY="$ENTORNO/bin/python"

if [ $# -gt 0 ]; then
  temporal=$(mktemp -d)
  trap 'rm -rf "$temporal"' EXIT
  git archive "$1" | tar -x -C "$temporal"
  cd "$temporal"
  # Dentro de un hook git exporta GIT_DIR e índice del repositorio real: la copia temporal no debe tocarlos.
  unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES GIT_PREFIX
  git init -q && git add -A && git -c user.name=v -c user.email=v@local commit -qm base
fi

echo "verificar-local: errores estáticos"
"$PY" -m ruff check plataforma operadores tests --select E9,F63,F7,F82

antes=$(git status --porcelain --untracked-files=all)
echo "verificar-local: pruebas (las de PostgreSQL se omiten aquí y se ejecutan en la CI)"
salida=$(mktemp)
if ! "$PY" -m unittest discover -s tests -t . </dev/null >"$salida" 2>&1; then
  grep -E '^(FAIL|ERROR):|^Traceback|Error:' "$salida" | head -40
  tail -5 "$salida"
  rm -f "$salida"
  echo "verificar-local: FALLAN PRUEBAS; no subas esto" >&2
  exit 1
fi
ejecutadas=$(sed -n 's/^Ran \([0-9]*\) tests\{0,1\}.*/\1/p' "$salida")
tail -3 "$salida"
rm -f "$salida"
minimo=$(sed -n 's/^MINIMO_PRUEBAS = \([0-9]*\)/\1/p' tests/verificar.py)
case "$ejecutadas$minimo" in ''|*[!0-9]*) ;; *) [ -n "$ejecutadas" ] && [ -n "$minimo" ] && ok=1 ;; esac
if [ "${ok:-0}" != 1 ]; then
  echo "verificar-local: no se pudo leer el número de pruebas o MINIMO_PRUEBAS" >&2
  exit 1
fi
if [ "$ejecutadas" -lt "$minimo" ]; then
  echo "verificar-local: $ejecutadas pruebas, menos que MINIMO_PRUEBAS=$minimo" >&2
  exit 1
fi

echo "verificar-local: los tests no modifican ficheros versionados"
if [ "$(git status --porcelain --untracked-files=all)" != "$antes" ]; then
  git status --short --untracked-files=all >&2
  echo "verificar-local: los tests han creado o cambiado ficheros en el árbol" >&2
  exit 1
fi

echo "verificar-local: hallazgos de seguridad altos"
"$PY" -m bandit -q -r plataforma operadores --severity-level high --confidence-level medium

echo "verificar-local: OK ($ejecutadas pruebas). Falta lo que solo hace la CI: PostgreSQL, Docker, copias y pip-audit."
