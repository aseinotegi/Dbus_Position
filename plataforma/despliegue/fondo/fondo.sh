#!/bin/sh
# Fondo de mapa propio: OpenStreetMap de Gipuzkoa en formato PMTiles (esquema OpenMapTiles, el del estilo «color»).
# Cada día comprueba si tiene más de FONDO_DIAS días y, si es así, lo regenera con Planetiler desde el extracto de
# Geofabrik del País Vasco. Escribe a un temporal y lo sustituye de golpe: el mapa nunca lee un fichero a medias.
# Si falla, conserva el anterior y lo reintenta en una hora.
#
#   sh fondo.sh          bucle (servicio «fondo-mapa»)
#   sh fondo.sh ahora    una generación y sale
set -u
DESTINO=/data/gipuzkoa.pmtiles
TEMPORAL=/data/.gipuzkoa.tmp.pmtiles     # Planetiler deduce el formato por la extensión: debe acabar en .pmtiles
DIAS=${FONDO_DIAS:-6}
ZONA=${FONDO_ZONA:--2.65,42.9,-1.7,43.45}

log() { echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) $*"; }

generar() {
  log "Generando el fondo de mapa ($ZONA)"
  rm -f "$TEMPORAL"
  if java --enable-native-access=ALL-UNNAMED -cp @/app/jib-classpath-file com.onthegomap.planetiler.Main \
      --download --area=pais-vasco --bounds="$ZONA" --output="$TEMPORAL" --force \
      --tmpdir=/data/tmp --download_dir=/data/fuentes; then
    mv "$TEMPORAL" "$DESTINO"
    log "Fondo listo: $(du -h "$DESTINO" | cut -f1)"
  else
    rm -f "$TEMPORAL"
    log "ERROR: no se pudo generar el fondo; se conserva el anterior"
    return 1
  fi
}

toca() { [ ! -f "$DESTINO" ] || [ -n "$(find "$DESTINO" -mtime +"$DIAS")" ]; }

mkdir -p /data/tmp /data/fuentes
if [ "${1:-}" = ahora ]; then
  generar
  exit $?
fi
trap 'exit 0' TERM INT
while true; do
  espera=86400
  if toca; then generar || espera=3600; fi     # si falla, se reintenta en una hora
  sleep "$espera" &
  wait $!
done
