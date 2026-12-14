# Garaiz · bus, tren y bici de Gipuzkoa, en tiempo real

**[gipuzkoa.garaiz.eus](https://gipuzkoa.garaiz.eus)** · Mapa, llegadas, «¿A dónde vas?» y horarios de todo el transporte
público de Gipuzkoa, con predicción propia de la posición y la llegada de los autobuses. Hasta el 14/12/2026 el
proyecto se llamaba «gipuzkoa mugituz».

Recopilación de datos abiertos de Dbus, Lurraldebus, Renfe, Euskotren y autobuses urbanos.
Cada servicio captura sus fuentes y conserva los originales; PostgreSQL guarda los datos interpretados.
Un backend FastAPI de lectura los expone al futuro frontend y a los futuros procesos de análisis.

## Estructura (screaming architecture por operador)

Cada empresa de transporte es una pieza independiente que crece por su cuenta; lo común está una sola vez.

```
operadores/                    una carpeta por empresa
  dbus/                        backend/ (fuentes, seguimiento, histórico, predicción, auditoría, mapa)
                               frontend/ (mapa web y móvil) · muestras/ · despliegue/compose.yml · README.md
  renfe/  euskotren/  lurraldebus/
  hernani/  irunbus/  lasarte/  oiartzun/  eibar/  zarautz/  arrasate/  errenteria/  onati/
                               backend/fuentes.py · despliegue/compose.yml · README.md
  __init__.py                  registro: qué operadores existen y qué fuentes son de cada uno
plataforma/                    lo común a todos
  ingesta/                     recolector genérico, lectores GTFS-RT/SIRI, catálogo de Moveuskadi, salud
  persistencia/                PostgreSQL (un esquema por operador), migraciones
  api/                         API FastAPI multimodal
  vigilancia/                  panel de estado (/panel), alertas y avisos al móvil
  red_multimodal/              todos los operadores en una red con transbordos (base del planificador)
  planificador/                viajes origen → destino con transbordos (RAPTOR)
  red_de_transporte/           GTFS estático genérico (horarios, recorridos, paradas)
  comun/                       configuración, geometría, informes
  despliegue/                  compose de la plataforma, base de los recolectores, copias, scripts de Docker
tests/                         plataforma/ y operadores/<operador>/
docs/                          modelos/ (la biblia de los modelos), arquitectura, despliegue, diagnóstico, hoja de ruta
docker-compose.yml             solo incluye plataforma/ y cada operadores/<operador>/despliegue/compose.yml
```

Órdenes: `python -m plataforma <recopilar|cobertura|preparar-bd|migrar|vigilar|red-multimodal|planificar>` y
`python -m operadores.dbus <mapa|capturar|analizar|inventario|historico>`.

## Arranque

Python 3.12 en Docker, PostgreSQL 17, imágenes compatibles con amd64 y arm64.

```bash
python plataforma/despliegue/configurar.py
docker compose up -d --build
```

API y documentación interactiva: **http://localhost:8000/docs**. Contrato: `/openapi.json`.
Panel de la recogida (estado por operador, datos por hora, copias, disco y alertas): **http://localhost:8000/panel**.
El backend escucha en localhost por defecto; se configura con `API_HOST` y `API_PUERTO`.
PostgreSQL solo es accesible desde la red interna de Docker.

**Si ya había datos o contenedores del despliegue anterior**, sigue primero la
[migración](docs/arquitectura.md#migración-del-despliegue-anterior). Cambiar el Compose no importa el histórico
ni detiene por sí solo un recolector que ahora pertenece a un perfil opcional.

## Servicios

| Servicio | Datos |
| --- | --- |
| `dbus` | Fuentes de Dbus |
| `lurraldebus` | Empresas y servicios bajo la carpeta Lurraldebus; se conserva cada identificador |
| `renfe` | Horarios de Cercanías y Media Distancia; tiempo real de Cercanías, núcleo 61 por defecto |
| `euskotren` | Fuentes ferroviarias; Euskotren Bus pertenece al grupo Lurraldebus del catálogo |
| `hernani`, `irunbus`, `lasarte`, `oiartzun`, `eibar`, `zarautz`, `arrasate`, `errenteria`, `onati` | Un recolector por operador urbano |
| `postgres` | Un esquema por servicio y volumen persistente `postgres-datos` |
| `backend` | API de consultas, sin descargas de fuentes |
| `preparar-bd` | Migración del esquema; termina correctamente antes de arrancar los consumidores |
| `copias` | Copia diaria de la base (`pg_dump`) a las 03:30, restaurada y contada en una base temporal; conserva 7 |
| `vigilante` | Revisa la recogida cada 5 min y avisa al móvil (ntfy) si algo falla; resumen diario a las 09:00 |

El catálogo comprobado al separar el sistema contiene **93 fuentes** repartidas entre **13 recolectores**.
Cada operador declara sus fuentes en `operadores/<operador>/backend/fuentes.py`; `plataforma/ingesta/servicios.py` valida el reparto al actualizar el índice.

```bash
docker compose exec dbus python -m plataforma cobertura --indice datos/red/data-index.json
docker compose exec renfe python -m plataforma recopilar --estado
docker compose logs -f lurraldebus
docker compose restart renfe
```

Cada contenedor tiene su propio `datos/operadores/<servicio>/red/estado.json` y control de salud.
Se comprueba el latido, la persistencia, la cobertura y la última consulta correcta según la cadencia
de cada fuente. Un fichero válido sin vehículos es una respuesta correcta; no significa que haya GPS disponible.

## API v1

| Ruta | Contenido |
| --- | --- |
| `/salud` | Disponibilidad de PostgreSQL y sus esquemas |
| `/api/v1/servicios` | Estado y salud de cada recolector |
| `/api/v1/operadores` | Identificadores de operador y servicio |
| `/api/v1/posiciones` | Histórico GPS multimodal |
| `/api/v1/previsiones` | Cambios en las previsiones publicadas |
| `/api/v1/alertas` | Versiones históricas de alertas |
| `/api/v1/gtfs_versiones` | Metadatos de las versiones de horarios archivadas |
| `/api/v1/consultas` | Descargas con cambios o errores |
| `/api/v1/servicios/renfe/posiciones` | La misma consulta restringida a un servicio |
| `/api/v1/legado/dbus/predicciones` | Histórico del antiguo mapa, una vez importado |

Filtros: `servicio`, `operador`, `desde`, `hasta`, `limite` (1–1000), `offset` (0–100000).
Las fechas requieren zona horaria; por ejemplo `2026-11-27T00:00:00Z`.
Por defecto se devuelve el último día, salvo GTFS, que muestra todas las versiones.
La respuesta incluye `datos`, `siguiente_offset`, `desde` y `hasta`; reutiliza el mismo `hasta` al paginar.
El histórico original de Dbus conserva sus columnas y admite `limite`/`offset`.

Las consultas multimodales normales excluyen respaldo y operadores desconocidos importados.
Para estos últimos usa `servicio=respaldo` o `servicio=legado`.
Las alertas son **históricas**, no necesariamente vigentes. El filtro de núcleo Renfe se aplica a posiciones
y previsiones; sus alertas y los originales descargados mantienen el alcance del feed estatal.

## Herramientas opcionales

```bash
# Captura multimodal independiente, solo cuando se solicita
docker compose --profile respaldo up -d recolector
docker compose stop recolector

# Mapa antiguo en modo muestra sintética (no captura datos reales)
docker compose --profile pruebas up -d mapa-test
```

El respaldo tiene esquema y carpeta propios. No hay conmutación automática ni mezcla automática de su
histórico con el normal. La muestra del mapa está en http://localhost:8080; `PUERTO` puede cambiarlo.
El frontend definitivo y los trabajos de análisis quedan pendientes de definir. El prototipo conserva
sus utilidades de predicción y auditoría como código reutilizable, fuera del camino de ingestión.

## Desarrollo y verificación

Antes de desarrollar o desplegar, leer [calidad e industrialización](docs/calidad/README.md): revisión
inicial, requisitos de aceptación y riesgos pendientes. Las reglas de trabajo están en [AGENTS.md](AGENTS.md).

```bash
python -m venv .venv
# Activar .venv según el sistema operativo
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -t . -v
```

Las pruebas PostgreSQL se activan con `TEST_DATABASE_URL`, apuntando a una base **desechable** cuyo nombre
empiece por `test_`. CI usa `python -m tests.verificar` y falla si falta la base o se omite alguna prueba.
Cubren deduplicación persistente, rollback, exclusión de recolectores duplicados, importación repetida,
copia SQLite con WAL y contrato HTTP. Sin esa variable se omiten las pruebas de integración.

Arquitectura, migración y extensión: [docs/arquitectura.md](docs/arquitectura.md).
Operación y copias: [docs/despliegue-raspberry.md](docs/despliegue-raspberry.md).
Qué datos tenemos, su calidad, modelos posibles y plan: [docs/diagnostico-datos.md](docs/diagnostico-datos.md).
**Modelos predictivos** (qué usamos, cómo se calculan, cómo se miden y cómo se mejoran): [docs/modelos/](docs/modelos/README.md).
**Plan maestro** (Gantt, hitos y métricas hasta el lanzamiento): [docs/plan-maestro.md](docs/plan-maestro.md).
**Competencia** (Euskadi Go, Rutalo, Bide+: qué hacen, qué aprendemos y dónde les ganamos): [docs/competencia.md](docs/competencia.md).
**Seguimiento**: versiones en [CHANGELOG.md](CHANGELOG.md), día a día en [docs/diario.md](docs/diario.md) y pendientes priorizados en [docs/oportunidades.md](docs/oportunidades.md).
El mapa, el histórico, la predicción y la auditoría de Dbus viven en `operadores/dbus/`.

## Fuentes

Datos públicos de [Moveuskadi / Open Data Euskadi](https://opendata.euskadi.eus/catalogo/-/moveuskadi-datos-de-la-red-de-transporte-publico-de-euskadi-operadores-horarios-paradas-calendario-tarifas-etc/)
y Renfe Cercanías. Prototipo no oficial, sin afiliación a los operadores.
La muestra de mapa utiliza Leaflet y OpenStreetMap.

## Licencia

Copyright (c) 2026 Ander Sein Otegui. **Todos los derechos reservados**: no es software libre. Sin permiso
escrito del titular no se puede usar, copiar, modificar ni distribuir. Ver [LICENSE](LICENSE). Los datos y las
bibliotecas de terceros conservan sus propias licencias.
