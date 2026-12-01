#!/bin/sh
# Copia diaria de PostgreSQL con restauración de prueba. Corre en la imagen oficial de PostgreSQL
# (servicio «copias» de plataforma/despliegue/compose.yml) y guarda en ${DATOS}/copias:
#   transporte-AAAAMMDD-HHMM.dump   pg_dump formato custom (se restaura con pg_restore)
#   ultima.json                     resultado del último intento; lo leen el panel y el vigilante
#
# Cada copia se restaura en una base temporal y se cuentan sus filas: una copia solo vale si se puede restaurar.
# Como la recogida nunca borra, el total de filas no puede bajar respecto a la copia anterior.
# Solo tras una copia verificada se borran las antiguas (se conservan COPIAS_CONSERVAR).
#
#   sh copias.sh          bucle: copia al arrancar si no hay una de menos de 20 h, y cada día a COPIAS_HORA
#   sh copias.sh ahora    una copia ahora y sale (docker compose run --rm copias ahora)
set -u
if [ -n "${PGPASSWORD_FILE:-}" ]; then
  PGPASSWORD=$(cat "$PGPASSWORD_FILE") || exit 1
  export PGPASSWORD
fi

DESTINO=/copias
HORA=${COPIAS_HORA:-03:30}
CONSERVAR=${COPIAS_CONSERVAR:-7}
PRUEBA=transporte_verificacion
export PGOPTIONS="-c client_min_messages=warning"

log() { echo "$(date '+%F %T') $*"; }

# Filas exactas por esquema.tabla y total, como «json|total»
contar() {
  psql -d "$1" -XAtq -F '|' -c "
    SELECT coalesce(json_object_agg(t, n ORDER BY t) FILTER (WHERE n > 0), '{}'), coalesce(sum(n), 0) FROM (
      SELECT table_schema || '.' || table_name AS t,
             (xpath('/row/n/text()', query_to_xml(format('SELECT count(*) AS n FROM %I.%I',
                    table_schema, table_name), false, true, '')))[1]::text::bigint AS n
      FROM information_schema.tables
      WHERE table_type = 'BASE TABLE' AND table_name IN ('posiciones', 'previsiones', 'alertas', 'consultas')
        AND table_schema NOT IN ('pg_catalog', 'information_schema')) AS x"
}

resultado() {  # ok fichero bytes duracion total filas_json error
  printf '{"fin_utc": "%s", "ok": %s, "fichero": "%s", "bytes": %s, "duracion_s": %s, "total": %s, "filas": %s, "error": %s}\n' \
    "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$1" "$2" "$3" "$4" "$5" "$6" "$7" > "$DESTINO/ultima.json.tmp"
  mv "$DESTINO/ultima.json.tmp" "$DESTINO/ultima.json"
}

fallo() {
  log "ERROR: $1"
  rm -f "$PARCIAL"
  dropdb --if-exists "$PRUEBA" 2>/dev/null
  resultado false "" 0 $(( $(date +%s) - INICIO )) 0 '{}' "\"$1\""
  propietario
  return 1
}

propietario() { chown -R "${APP_UID:-1000}:${APP_GID:-1000}" "$DESTINO" 2>/dev/null || true; }

copiar() {
  INICIO=$(date +%s)
  NOMBRE="transporte-$(date +%Y%m%d-%H%M).dump"
  PARCIAL="$DESTINO/.$NOMBRE.parcial"
  log "Copia: $NOMBRE"
  # Los permisos se reconstruyen con preparar-bd; no restaurar ACL de un superusuario desde el rol de copia.
  pg_dump --no-acl -Fc -Z 6 -f "$PARCIAL" || { fallo "pg_dump falló"; return 1; }

  log "Restauración de prueba en $PRUEBA"
  dropdb --if-exists "$PRUEBA" && createdb "$PRUEBA" || { fallo "no se pudo crear la base de prueba"; return 1; }
  pg_restore -d "$PRUEBA" --no-owner --no-acl --exit-on-error -j 2 "$PARCIAL" || { fallo "la copia no se puede restaurar"; return 1; }
  CUENTA=$(contar "$PRUEBA") || { fallo "no se pudieron contar las filas restauradas"; return 1; }
  dropdb "$PRUEBA"
  FILAS=${CUENTA%|*}
  TOTAL=${CUENTA##*|}
  ANTERIOR=$(cat "$DESTINO/.total" 2>/dev/null || echo 0)
  [ "$TOTAL" -ge "$ANTERIOR" ] || { fallo "la copia tiene menos filas ($TOTAL) que la anterior ($ANTERIOR)"; return 1; }

  mv "$PARCIAL" "$DESTINO/$NOMBRE"
  echo "$TOTAL" > "$DESTINO/.total"
  BYTES=$(stat -c %s "$DESTINO/$NOMBRE")
  resultado true "$NOMBRE" "$BYTES" $(( $(date +%s) - INICIO )) "$TOTAL" "$FILAS" null
  # Conservar solo las más recientes
  ls -1 "$DESTINO"/transporte-*.dump 2>/dev/null | sort -r | tail -n +$((CONSERVAR + 1)) | while read -r viejo; do
    log "Borrando copia antigua: $(basename "$viejo")"
    rm -f "$viejo"
  done
  propietario
  log "Copia verificada: $NOMBRE, $BYTES bytes, $TOTAL filas restauradas, $(( $(date +%s) - INICIO )) s"
}

mkdir -p "$DESTINO"
rm -f "$DESTINO"/.*.parcial

if [ "${1:-}" = "ahora" ]; then
  copiar
  exit $?
fi

trap 'log "Parada"; exit 0' TERM INT
if [ -z "$(find "$DESTINO" -maxdepth 1 -name 'transporte-*.dump' -mmin -1200 | head -n 1)" ]; then
  copiar
fi
while true; do
  AHORA=$(date +%s)
  OBJETIVO=$(date -d "today $HORA" +%s)
  [ "$OBJETIVO" -gt "$AHORA" ] || OBJETIVO=$(date -d "tomorrow $HORA" +%s)
  log "Próxima copia: $(date -d "@$OBJETIVO" '+%F %H:%M')"
  sleep $((OBJETIVO - AHORA)) &
  wait $!
  copiar
done
