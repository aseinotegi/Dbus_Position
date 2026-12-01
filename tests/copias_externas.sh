#!/bin/sh
# Ensayo en contenedor desechable: repositorio restic local, nunca un destino real.
set -eu
mkdir -p /datos/copias /config /estado /run/secrets
printf 'clave-solo-para-prueba-desechable\n' > /run/secrets/restic_password
export RESTIC_PASSWORD_FILE=/run/secrets/restic_password
export RESTIC_REPOSITORY=/tmp/repositorio-prueba
printf 'dump-de-prueba\n' > /datos/copias/prueba.dump
printf 'configuracion-de-prueba\n' > /config/prueba.env
printf '{"ok": true}\n' > /datos/copias/ultima.json
restic init
sh /scripts/externas.sh ahora
sh /scripts/salud_externa.sh
restic restore latest --target /tmp/restauracion
cmp /datos/copias/prueba.dump /tmp/restauracion/datos/copias/prueba.dump
cmp /config/prueba.env /tmp/restauracion/config/prueba.env
export RESTIC_REPOSITORY=
if sh /scripts/externas.sh ahora; then
  echo 'ERROR: se aceptó una copia sin destino'
  exit 1
fi
if sh /scripts/salud_externa.sh; then
  echo 'ERROR: una copia fallida aparece sana'
  exit 1
fi
echo 'Copia, restauración y estado de fallo comprobados en repositorio local desechable.'
