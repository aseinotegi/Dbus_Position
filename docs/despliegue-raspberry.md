# Operación con Docker y Raspberry Pi

Usar un sistema de 64 bits, Docker Compose y almacenamiento persistente.
La arquitectura ahora incluye PostgreSQL, API y 13 recolectores; las antiguas estimaciones de memoria
del mapa aislado ya no representan este despliegue. Medir el consumo real con `docker stats`.
Las imágenes están preparadas para amd64/arm64. El 27/11/2026 se verificó el despliegue en una Raspberry
ARM64 con Debian 12 y Docker Compose 5.0.2: PostgreSQL, backend y los 13 recolectores saludables,
93 fuentes cubiertas, rutas HTTP accesibles y nuevas posiciones persistidas tras el arranque.
También se verificó la restauración de 57.491 registros y la presencia de sus 21 versiones GTFS.
El respaldo multimodal y el mapa sintético se probaron y quedaron desactivados normalmente.

En esa máquina el kernel no tenía habilitado el controlador de memoria de cgroups: Docker ignoraba
`mem_limit` y mostraba `0B / 0B` en sus estadísticas de memoria. Esto no impedía la captura, pero los
límites no estaban siendo aplicados. Corregirlo requiere revisar la configuración de arranque del
sistema y planificar un reinicio; no se hizo durante el despliegue para no interrumpir otras aplicaciones.

## Descargar el código sin desplegar

En una Raspberry que todavía no tenga el repositorio:

```bash
git clone https://github.com/aseinotegi/Dbus_Position.git
cd Dbus_Position
```

Si ya existe, desde su carpeta: `git pull --ff-only origin main`.
Estos pasos solo actualizan el código; los contenedores se arrancan en el paso siguiente.
La configuración `.env` y los datos no viajan en Git: se conservan o preparan en la propia Raspberry.

## Arranque nuevo

```bash
python3 plataforma/despliegue/configurar.py
docker compose up -d --build
docker compose ps
```

Si se actualiza una instalación anterior, seguir primero la
[migración](arquitectura.md#migración-del-despliegue-anterior).
En Linux se pueden ajustar `APP_UID` y `APP_GID` al usuario del disco.
La imagen PostgreSQL gestiona su propio usuario y volumen.

`API_HOST=127.0.0.1` limita la API al equipo. Para una red local, definir expresamente
la dirección de escucha requerida. `CORS_ORIGINS` permitirá los orígenes del futuro frontend.
PostgreSQL no publica su puerto al anfitrión.

## Seguimiento

```bash
docker compose ps
docker compose logs -f renfe
docker compose exec renfe python -m plataforma recopilar --estado
docker compose exec dbus python -m plataforma cobertura --indice datos/red/data-index.json
curl http://localhost:8000/salud
curl http://localhost:8000/api/v1/servicios
```

`preparar-bd` debe aparecer terminado con código 0. Los servidores y recolectores deben estar saludables.
La comprobación de cobertura usa el índice descargado por el contenedor. Para revisar el índice actual
de internet, omitir `--indice`.

## Planificador

Servicio `planificador` (puerto `PLANIFICADOR_PUERTO`, 8004): construye solo la red multimodal de hoy y de mañana en
`${DATOS}/planificador/red_multimodal/` (y la rehace si algún operador publica un horario nuevo), refresca las horas
previstas cada 30 s y ofrece `/api/v1/lugares` y `/api/v1/planificar` (documentación en `/docs`). El mapa de Dbus lo
usa a través de `/api/plan/…` en su pestaña «Planifica»; un enlace como `http://localhost:8002/?desde=Gros&hasta=Tolosa`
abre el viaje calculado.

```bash
curl "http://localhost:8004/api/v1/estado"                     # redes cargadas y último refresco del tiempo real
curl "http://localhost:8004/api/v1/planificar?desde=Gros&hasta=Tolosa"
```

## Panel y avisos

- **Panel**: `http://localhost:8000/panel` (o el puerto `API_PUERTO`). Estado de cada recolector, último dato,
  posiciones y previsiones por hora en las últimas 48 h, errores, tamaño, copias, disco y alertas activas.
  Desde fuera de casa, por WireGuard y un túnel SSH: `ssh -N -L 8001:localhost:8001 as@10.8.0.1`.
- **Vigilante** (servicio `vigilante`): cada 5 minutos revisa lo mismo que el panel. Considera que un operador
  se ha quedado sin datos cuando lleva 20 minutos sin recibir nada y los días anteriores a esa misma hora sí
  llegaban (de noche no avisa). Avisa si el problema dura dos revisiones seguidas, lo recuerda cada 6 horas y
  avisa al resolverse. También avisa si la última copia falló o tiene más de 26 h y si el disco pasa del 85 %.
  Y si el análisis diario de Dbus lleva más de 26 h sin escribir su fila en `metricas_diarias.jsonl` (o el
  fichero falta o no se lee): el 9 y el 10/12/2026 el kernel lo mató por memoria sin que nada avisara (#106).
  Lo lee de `${DATOS}/operadores/dbus-analisis`, montado en solo lectura; `ANALISIS_DIARIOS` lo configura.
- **Avisos al móvil** con [ntfy](https://ntfy.sh): instalar la app, suscribirse a un tema con un nombre largo e
  imposible de adivinar y ponerlo en `.env` como `AVISOS_NTFY=https://ntfy.sh/<tema>`. Después
  `docker compose up -d vigilante` y `docker compose exec vigilante python -m plataforma vigilar --probar-aviso`.
  Sin `AVISOS_NTFY` las alertas solo quedan en el panel y en `docker compose logs vigilante`.
  Cada día a `AVISOS_RESUMEN_HORA` llega un resumen; si un día no llega, el vigilante no está funcionando.

```bash
docker compose exec vigilante python -m plataforma vigilar --una-vez   # revisión completa en JSON
docker compose logs --tail 50 vigilante
```

## Copias y restauración

La base está en el volumen Docker `postgres-datos`, independiente de `DATOS`.
No ejecutar `docker compose down -v` para una actualización: borraría ese volumen.

El servicio `copias` hace cada día a `COPIAS_HORA` (03:30) un `pg_dump` en `${DATOS}/copias/` y lo
**restaura en una base temporal** para contar sus filas: una copia solo cuenta como buena si se puede
restaurar y no tiene menos filas que la anterior (la recogida nunca borra). El resultado queda en
`copias/ultima.json`, que leen el panel y el vigilante. Se conservan las `COPIAS_CONSERVAR` (7) más recientes,
y las antiguas solo se borran después de una copia verificada. Al arrancar, si no hay ninguna copia de menos de 20 h, hace una.

```bash
docker compose run --rm copias ahora   # copia inmediata, verificada
cat datos/copias/ultima.json
```

Estas copias están en el mismo disco que la base: protegen de un borrado o de una base dañada, no de que
falle el disco. Para eso, copiar de vez en cuando `datos/copias/` a otro equipo (por ejemplo con `rsync` o `scp`).

Restaurar una copia en una base nueva, sin tocar la operativa:

```bash
docker compose exec postgres createdb -U transporte transporte_restauracion
docker compose exec -T postgres pg_restore -U transporte -d transporte_restauracion --no-owner < datos/copias/transporte-AAAAMMDD-HHMM.dump
```

Una copia manual fuera del calendario, sin el servicio:

```bash
docker compose exec postgres pg_dump -U transporte -d transporte -Fc -f /tmp/transporte.dump
docker compose cp postgres:/tmp/transporte.dump ./transporte.dump
```

Guardar también `datos/operadores/`, `datos/respaldo/`, los originales antiguos `datos/red/`,
`datos/historico.sqlite`, las copias de `datos/administracion/` y la configuración local.
Para automatizar copias, usar nombres con fecha y probar la restauración en una base vacía.
Una restauración de prueba, sin tocar la base operativa:

```bash
docker compose cp ./transporte.dump postgres:/tmp/restaurar.dump
docker compose exec postgres createdb -U transporte transporte_restauracion
docker compose exec postgres pg_restore -U transporte -d transporte_restauracion --no-owner /tmp/restaurar.dump
```

## Respaldo y mapa de pruebas

```bash
docker compose --profile respaldo up -d recolector
docker compose stop recolector
docker compose --profile pruebas up -d mapa-test
```

El respaldo guarda aparte; no se fusiona automáticamente con los recolectores normales.
`mapa-test` reproduce una muestra sintética, no escribe en el histórico real ni consulta fuentes de transporte.

## Actualizaciones

```bash
docker compose build backend
docker compose up -d
```

Se reutiliza la misma imagen en todos los servicios. Las migraciones del esquema se aplican antes de
arrancar sus consumidores. Cambiar una contraseña en `.env` no cambia la de una base ya inicializada:
la rotación se debe hacer en PostgreSQL y en los clientes coordinadamente.
