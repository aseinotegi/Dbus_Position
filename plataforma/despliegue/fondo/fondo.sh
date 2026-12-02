#!/bin/sh
# Fondo de mapa propio: OpenStreetMap de Gipuzkoa en formato PMTiles (esquema OpenMapTiles, el del estilo «color»).
# Cada día comprueba si tiene más de FONDO_DIAS días y, si es así, lo regenera con Planetiler desde el extracto de
# Geofabrik del País Vasco. Escribe a un temporal y lo sustituye de golpe: el mapa nunca lee un fichero a medias.
#
#   sh fondo.sh          bucle (servicio «fondo-mapa»)
#   sh fondo.sh ahora    una generación y sale
set -u
DESTINO=/data/gipuzkoa.pmtiles
DIAS=${FONDO_DIAS:-6}
ZONA=${FONDO_ZONA:--2.65,42.9,-1.7,43.45}

log() { echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) $*"; }

generar() {
  log "Generando el fondo de mapa ($ZONA)"
  rm -f /data/.gipuzkoa.pmtiles.tmp
  if java --enable-native-access=ALL-UNNAMED -cp @/app/jib-classpath-file com.onthegomap.planetiler.Main \
      --download --area=pais-vasco --bounds="$ZONA" --output=/data/.gipuzkoa.pmtiles.tmp --force \
      --tmpdir=/data/tmp --download_dir=/data/fuentes; then
    mv /data/.gipuzkoa.pmtiles.tmp "$DESTINO"
    log "Fondo listo: $(du -h "$DESTINO" | cut -f1)"
  else
    rm -f /data/.gipuzkoa.pmtiles.tmp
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
  if toca; then generar || true; fi
  sleep 86400 &
  wait $!
done
