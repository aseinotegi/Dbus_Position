#!/bin/sh
# MOTIS de pruebas (#492): segunda opinión del planificador «Ir». Usuario `equipo`, fuera de producción.
#
#   sh motis.sh instalar    baja la v2.11.4 arm64 oficial y comprueba su sha256
#   sh motis.sh preparar    baja los GTFS y el OSM de hoy (mismas fuentes que «Ir»), los recorta y escribe config.yml
#   sh motis.sh importar    preprocesa los datos (tope de 2 GB, prioridad baja); dice memoria máxima y tiempo
#   sh motis.sh encender    arranca el servidor en 127.0.0.1:8093 (unidad transitoria, no permanente)
#   sh motis.sh apagar      lo para
#   sh motis.sh estado      dice si está encendido y su memoria
#
# Todo vive en $GARAIZ_MOTIS (por defecto ~/.local/share/garaiz-motis), nunca en el repositorio.
set -eu

VERSION=v2.11.4
SHA256=76f41df5bb4db14ccd163dad0a23dd85bebbb9f21a9736834e9b3d4201080f3b
URL="https://github.com/motis-project/motis/releases/download/$VERSION/motis-linux-arm64.tar.bz2"
RAIZ=${GARAIZ_MOTIS:-$HOME/.local/share/garaiz-motis}
BIN="$RAIZ/bin/$VERSION/motis"
PUERTO=8093
UNIDAD=garaiz-motis
TOPE=2G
CG=/sys/fs/cgroup/user.slice/user-$(id -u).slice/user@$(id -u).service/app.slice
REPO=$(cd "$(dirname "$0")/../../../.." && pwd)

# opciones comunes: memoria propia sin swap y prioridad baja (sin rutas: la carpeta va aparte y entre comillas)
TOPES="-p MemoryMax=$TOPE -p MemorySwapMax=0 -p CPUWeight=20 -p Nice=19"

case "${1:-}" in
  instalar)
    d="$RAIZ/descarga-$VERSION"; mkdir -p "$d" "$RAIZ/bin/$VERSION"
    if [ ! -f "$d/motis-linux-arm64.tar.bz2" ]; then
      # a un temporal: una descarga cortada o con otra suma no se queda con el nombre bueno
      rm -f "$d/motis-linux-arm64.tar.bz2.part"
      curl -sSfL -m 600 -o "$d/motis-linux-arm64.tar.bz2.part" "$URL"
      if ! (cd "$d" && echo "$SHA256  motis-linux-arm64.tar.bz2.part" | sha256sum -c -); then
        rm -f "$d/motis-linux-arm64.tar.bz2.part"; echo "sha256 distinto: descarga borrada" >&2; exit 1
      fi
      mv "$d/motis-linux-arm64.tar.bz2.part" "$d/motis-linux-arm64.tar.bz2"
    fi
    (cd "$d" && echo "$SHA256  motis-linux-arm64.tar.bz2" | sha256sum -c -)
    tar xjf "$d/motis-linux-arm64.tar.bz2" -C "$RAIZ/bin/$VERSION"
    "$BIN" --version ;;
  preparar)
    cd "$REPO" && systemd-run --user --scope -q -p MemoryMax=$TOPE -p MemorySwapMax=0 nice -n 19 \
      python3 -m plataforma.despliegue.experimentos.motis.datos --raiz "$RAIZ" ;;
  importar)
    [ -x "$BIN" ] || { echo "Falta $BIN: sh motis.sh instalar" >&2; exit 1; }
    systemctl --user is-active -q $UNIDAD && { echo "Apágalo antes: sh motis.sh apagar" >&2; exit 1; }
    inicio=$(date +%s)
    # shellcheck disable=SC2086
    systemd-run --user -q --wait --collect --unit=$UNIDAD-importar $TOPES "--working-directory=$RAIZ" \
      "$BIN" import -c "$RAIZ/config.yml" -d "$RAIZ/datos" &
    hijo=$!
    pico=0
    while kill -0 $hijo 2>/dev/null; do
      p=$(cat "$CG/$UNIDAD-importar.service/memory.peak" 2>/dev/null || echo 0)
      [ "$p" -gt "$pico" ] && pico=$p
      sleep 2
    done
    estado=0; wait $hijo || estado=$?
    echo "importación: $(( $(date +%s) - inicio )) s, memoria máxima $(( pico / 1048576 )) MiB, salida $estado"
    [ "$estado" -eq 0 ] || exit "$estado"
    [ -f "$RAIZ/datos/config.yml" ] || { echo "La importación no dejó datos" >&2; exit 1; } ;;
  encender)
    systemctl --user is-active -q $UNIDAD && { echo "Ya está encendido"; exit 0; }
    # shellcheck disable=SC2086
    systemd-run --user -q --collect --unit=$UNIDAD $TOPES "--working-directory=$RAIZ" "$BIN" server -d "$RAIZ/datos"
    for _ in $(seq 1 120); do
      curl -sf -m 2 "http://127.0.0.1:$PUERTO/api/v1/health" >/dev/null 2>&1 && {
        echo "MOTIS encendido en 127.0.0.1:$PUERTO, $(( $(cat "$CG/$UNIDAD.service/memory.current") / 1048576 )) MiB"; exit 0; }
      systemctl --user is-active -q $UNIDAD || { echo "MOTIS no arrancó" >&2; exit 1; }
      sleep 1
    done
    echo "MOTIS no responde en 120 s" >&2; exit 1 ;;
  apagar)
    systemctl --user stop $UNIDAD 2>/dev/null || true
    echo "MOTIS apagado" ;;
  estado)
    if systemctl --user is-active -q $UNIDAD; then
      echo "encendido en 127.0.0.1:$PUERTO, $(( $(cat "$CG/$UNIDAD.service/memory.current") / 1048576 )) MiB (pico $(( $(cat "$CG/$UNIDAD.service/memory.peak") / 1048576 )) MiB)"
    else
      echo apagado
    fi ;;
  *)
    sed -n '2,12p' "$0"; exit 2 ;;
esac
