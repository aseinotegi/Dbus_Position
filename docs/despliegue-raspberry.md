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
python3 despliegue/configurar.py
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
docker compose exec renfe python -m localizacion_buses recopilar --estado
docker compose exec dbus python -m localizacion_buses cobertura --indice datos/red/data-index.json
curl http://localhost:8000/salud
curl http://localhost:8000/api/v1/servicios
```

`preparar-bd` debe aparecer terminado con código 0. Los servidores y recolectores deben estar saludables.
La comprobación de cobertura usa el índice descargado por el contenedor. Para revisar el índice actual
de internet, omitir `--indice`.

## Copias y restauración

La base está en el volumen Docker `postgres-datos`, independiente de `DATOS`.
No ejecutar `docker compose down -v` para una actualización: borraría ese volumen.

Crear un dump con PostgreSQL y copiarlo fuera del contenedor evita redirecciones binarias de PowerShell:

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
