# Arquitectura

La ingestión, la persistencia y la consulta son piezas independientes. El frontend definitivo y los
trabajos de análisis se añadirán sobre estos contratos, sin introducir dependencias desde los recolectores.

```mermaid
flowchart LR
  F[Moveuskadi y Renfe] --> R[13 recolectores independientes]
  R --> P[(PostgreSQL: esquema por servicio)]
  R --> B[Originales: carpeta por servicio]
  P --> A[Backend FastAPI]
  A -. futuro .-> W[Frontend: mapa y datos]
  P -. futuro .-> T[Procesos de análisis]
  T -. resultados derivados .-> P
```

## Responsabilidades

- `recopilacion_red/servicios.py`: reparto único de fuentes y validación de cobertura.
- `recopilacion_red/recolector.py`: descarga condicional, cadencias, archivo y persistencia.
- `persistencia/esquema.sql`: esquema versionado, aplicado por `preparar-bd` bajo bloqueo transaccional.
- `persistencia/postgres.py`: transacciones, deduplicación y pool acotado por recolector.
- `persistencia/migracion.py`: copia consistente de SQLite e importación comprobada.
- `backend/app.py`: consultas de solo lectura, validación de filtros, límites y OpenAPI.
- `mapa_web/`: prototipo anterior, opcional y en modo muestra en Compose.

Todos usan una imagen común. Cada recolector puede reiniciarse sin reiniciar API u otros recolectores.
La captura no depende de que el backend esté funcionando. El backend no descarga fuentes.
El servicio `preparar-bd` es un trabajo que debe terminar con código 0, no un servidor permanente.

## Datos y aislamiento

Una instancia PostgreSQL, una base `transporte` y un esquema por servicio: `dbus`, `lurraldebus`,
`renfe`, etc. Cada esquema tiene posiciones, previsiones, alertas, consultas, versiones GTFS y estado.
Las claves incluyen al operador; Lurraldebus conserva las identidades de las empresas y Renfe conserva
los identificadores separados del catálogo y del tiempo real.

Este aislamiento es lógico, dentro de una misma instancia: una caída de PostgreSQL afecta a toda la
persistencia. Los servicios comparten credenciales de aplicación en este despliegue local. La API abre
sus conexiones en modo transacción de solo lectura. La publicación externa necesitará definir
autenticación, TLS y roles de base de datos específicos.

| Ubicación | Contenido |
| --- | --- |
| Volumen Docker `postgres-datos` | Base PostgreSQL; sobrevive a recreaciones de contenedores |
| `datos/operadores/<servicio>/red/brutos/` | Ficheros originales por operador y día |
| `datos/operadores/<servicio>/red/gtfs/` | Versiones GTFS de ese recolector |
| `datos/operadores/<servicio>/red/estado.json` | Salud propia; no compartida |
| `datos/respaldo/red/` | Archivos del recolector multimodal opcional |
| `datos/administracion/migraciones/<fecha>/` | Copias SQLite consistentes e informe de importación |
| `datos/red/`, `datos/historico.sqlite` | Originales anteriores, preservados tras la migración |

`DATOS` cambia las carpetas del anfitrión, no la ubicación del volumen PostgreSQL.
Los metadatos GTFS contienen `almacen=legado` para archivos aún en `datos/red/` y `almacen=operador`
para los que están bajo `datos/operadores/<servicio>/red/`. `fichero` es relativo a esas raíces.
No se copian ni eliminan los originales antiguos; hay que incluirlos en las copias de seguridad.

## Migración del despliegue anterior

Primero preparar y probar la nueva imagen, dejando los contenedores antiguos recogiendo:

```bash
python despliegue/configurar.py
docker compose build backend
docker compose up -d postgres preparar-bd
```

En el momento del cambio, detener los dos procesos antiguos antes de la copia final. Con los nombres
del despliegue anterior:

```bash
docker stop dbus-mapa dbus-recolector
docker compose --profile herramientas run --rm migrar
docker compose up -d
```

Si `DATOS` apunta a otro disco, el servicio de migración lo usa automáticamente. Si la importación falla,
se conservan los originales, las copias y la imagen antigua para poder reanudar el despliegue anterior.
No arrancar los nuevos recolectores hasta que la importación indique `ok: true`.

La conexión SQLite se abre con `mode=ro`. El montaje permite crear el archivo auxiliar `-shm` que
SQLite necesita para coordinar lecturas de WAL; no se escribe en las tablas originales.

La herramienta:

1. Crea copias mediante SQLite backup, incluyendo cambios del WAL, y comprueba `integrity_check`.
2. Calcula SHA-256 de cada copia.
3. Reparte el histórico multimodal por operador. Lo desconocido se conserva en `legado`.
4. Importa todas las tablas del mapa antiguo en `legado_dbus`, incluidas predicciones y evaluaciones.
5. Verifica todas las claves de cada lote dentro de la transacción. Un fallo revierte la importación.
6. Guarda un informe con filas de origen, claves verificadas y filas insertadas/actualizadas.

Repetir la importación no duplica registros: mantener la misma identidad `--origen` para la misma base.
Las comprobaciones de claves no sustituyen una comparación byte a byte; las copias originales conservan
todos los valores exactos. Las versiones de alertas combinan primera/última observación.
Las previsiones del antiguo modelo no se recalculan en este paso.

La detención y el arranque tienen una breve ventana sin captura. Un feed en tiempo real no permite
recuperar retrospectivamente todas las observaciones que no se descargaron.

## Salud y fallos

Cada recolector publica estado local y en su esquema. Se comprueban latido menor de tres minutos,
almacenamiento accesible, catálogo cubierto y consultas correctas según la cadencia de cada feed.
Los GTFS estáticos no caducan a los diez minutos. Un HTTP correcto con cero vehículos no es un fallo,
pero tampoco demuestra que el operador publique posiciones.

Los hashes y ETag se confirman tras persistir. Si falla una escritura se puede reintentar la misma descarga.
Los originales ya descargados quedan archivados; no existe todavía una cola duradera de reproducción
automática de esos archivos. Una caída prolongada de PostgreSQL puede dejar huecos en los datos interpretados.

Un bloqueo de sesión PostgreSQL impide dos instancias del mismo recolector. Tras perder esa sesión,
el proceso termina y Docker lo reinicia para readquirir el bloqueo.
`restart: unless-stopped` reinicia procesos que salen; Docker no reinicia automáticamente por estar
`unhealthy`. El perfil `respaldo` es manual y almacena aparte.

## Contrato y crecimiento

La API tiene rutas `/api/v1`, fechas con zona horaria, paginación acotada y consultas parametrizadas.
Las consultas globales recorren solo esquemas ordinarios; el respaldo se consulta explícitamente.
El estado de la API distingue disponibilidad de la base de la salud de los proveedores.

Siguiente trabajo, cuando se defina el producto:

- Frontend independiente que consuma OpenAPI; el prototipo no se ha conectado a la nueva API.
- Procesos de análisis separados: leer observaciones y escribir resultados derivados con versión del algoritmo.
- Interpretación del GTFS estático para rutas/paradas/horarios; ahora se publican sus versiones archivadas.
- Interpretación SIRI ET/SX: por ahora se conserva el original, como antes.
- Para mayor volumen: paginación por cursor, particiones temporales, retención, roles por servicio y métricas.
- Si crece la carga analítica: procesos dedicados o réplica de lectura; la API no ejecutará entrenamientos.

La paginación actual por offset tiene un máximo de 100000. Es adecuada para las primeras consultas,
no para exportar todo el archivo histórico. Las importaciones tardías pueden alterar páginas incluso
reutilizando `hasta`; una exportación consistente requerirá una instantánea específica.

Referencias: [FastAPI en Docker](https://fastapi.tiangolo.com/deployment/docker/),
[esquemas PostgreSQL](https://www.postgresql.org/docs/17/ddl-schemas.html),
[pools Psycopg](https://www.psycopg.org/psycopg3/docs/advanced/pool.html).
