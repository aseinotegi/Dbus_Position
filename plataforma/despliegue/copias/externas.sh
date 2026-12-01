#!/bin/sh
# Se activa únicamente con el perfil copias-externas y un repositorio restic ya inicializado.
# No elimina snapshots ni inicializa destinos automáticamente.
set -u
export RESTIC_PASSWORD_FILE=${RESTIC_PASSWORD_FILE:-/run/secrets/restic_password}
ESTADO=/estado/externa.json

resultado() {
  printf '{"configurada": true, "ok": %s, "fin_utc": "%s"}\n' "$1" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" > "$ESTADO.tmp"
  mv "$ESTADO.tmp" "$ESTADO"
}

copiar() {
  resultado false
  if [ -z "${RESTIC_REPOSITORY:-}" ]; then
    echo 'Falta configurar RESTIC_REPOSITORY; no se ha realizado ninguna copia externa.'
    return 1
  fi
  if ! grep -q '"ok": true' /datos/copias/ultima.json ||
     [ -z "$(find /datos/copias -maxdepth 1 -name ultima.json -mmin -1560)" ]; then
    echo 'Se requiere una copia PostgreSQL verificada de menos de 26 horas.'
    return 1
  fi
  restic backup --tag transporte /datos /config || return 1
  restic check || return 1
  resultado true
}

mkdir -p /estado
if [ "${1:-}" = ahora ]; then
  copiar
  exit $?
fi
trap 'exit 0' TERM INT
while true; do
  copiar || echo 'Copia externa fallida; se conserva el estado de error y se reintentará.'
  sleep "${COPIAS_EXTERNAS_INTERVALO:-86400}" &
  wait $!
done
