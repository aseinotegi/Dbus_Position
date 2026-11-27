# Dbus Position · localización y predicción de buses en Donostia

Prototipo para **ver dónde está cada autobús de Dbus en un mapa**, con su sentido de marcha y la antigüedad de
la posición, para **predecir su llegada** a partir del histórico y para **medir la calidad de los datos abiertos**
(GTFS‑RT, SIRI y TripUpdates de Moveuskadi). Es la base de una propuesta para integrar el GPS en la app de Dbus.

Hecho solo con la biblioteca estándar de Python (3.8+). Se despliega con Docker en Linux, Windows, macOS o una
Raspberry Pi (amd64 / arm64).

## Arranque rápido

**Con Docker** (recomendado; es lo que se usa en la Raspberry):

```bash
docker compose up -d --build          # → http://localhost:8080  ·  vista móvil: /movil.html
```

Levanta dos servicios: `dbus` (mapa, histórico y predicción de Dbus) y `recolector` (base de datos multimodal
de Gipuzkoa y Renfe Cercanías en `datos/red/`). Configuración en `.env` (ver `.env.example`).

**Sin Docker:**

```bash
python -m localizacion_buses mapa     # → http://localhost:8080
```

| Orden (`python -m localizacion_buses …`) | Qué hace |
| --- | --- |
| `mapa` | Consulta Moveuskadi cada 20 s, **guarda el histórico de toda la flota**, predice y sirve el mapa |
| `historico` | Informe del histórico: tramos lentos y variables, puntualidad y **qué previsión acierta más** |
| `recopilar` | **Base de datos multimodal**: Gipuzkoa (22 operadores) y Renfe Cercanías: posiciones, previsiones y alertas |
| `capturar --minutos 120` | Sesión de auditoría en CSV |
| `analizar [carpeta]` | Informe de calidad de una sesión: cobertura, frescura, concordancia y veredicto |
| `inventario` | Qué campos publica ahora cada formato |

Opciones útiles de `mapa`: `--host 0.0.0.0 --https` (móvil con ubicación), `--lineas 8,9,29`,
`--reproducir muestras/muestra-sintetica --ritmo 10` (demo sin red), `--umbral 300`.

Demo de «Paradas cerca de ti» desde el PC: `http://localhost:8080/movil.html?yo=43.3215,-1.9785`.

## Qué incluye

- **Mapa web y móvil** con el estilo de la app. El filtro de líneas ocupa una sola fila (favoritas ★, «+ Líneas» con buscador).
- **Autobús orientado**: el número va dentro y el sentido se calcula sobre el recorrido, porque Dbus no publica el rumbo.
  Debajo aparece «hace x min» en pequeño.
- **Paradas cerca de ti**: próximos pasos (horario + retraso de Dbus) y **dónde está el bus que viene** (a N paradas y a cuántos metros).
- **Posición estimada** («fantasma» translúcido): dónde debería ir el bus según el histórico de tiempos por tramo.
  El bus real nunca se mueve con datos inventados.
- **Autoevaluación**: con cada GPS nuevo se mide el error de la estimación anterior y se guarda la
  previsión de llegada (modelo propio, Dbus y horario) para compararlas con el paso real.
- **Histórico SQLite** sin duplicados y un **modelo de tiempos por tramo** que se reentrena solo (cada hora al principio, después cada 6 h).

## Resultados medidos (27/11/2026)

| Pregunta | Resultado |
| --- | --- |
| ¿Llegan los ficheros? | 100 % de descargas correctas en GTFS‑RT y SIRI |
| ¿Cada cuánto hay posición nueva? | Cada **2 min**, por lotes (96 buses comparten ~20 horas GPS) |
| ¿Con qué antigüedad llega? | **1 min 43 s** de mediana al publicarse (~58 s hasta el fichero + ~39 s hasta publicarlo) |
| ¿GTFS‑RT y SIRI difieren? | Mismo dato (0 desacuerdos); se usan juntos como respaldo |
| ¿Cruzan con el GTFS estático? | 100 % de viajes y paradas → destino, sentido y recorrido fiables |
| ¿Qué campos faltan? | Rumbo, `direction_id`, estado de parada; velocidad y ocupación constantes (`0` / `empty`) |
| ¿Hay previsiones? | TripUpdates: un retraso por viaje, en minutos enteros (72 % a 0) |
| Primeras evaluaciones | Error de la posición estimada: **74 m** de mediana, frente a 671 m dejando el bus quieto (muestra pequeña) |

## Estructura (screaming architecture)

```
localizacion_buses/      el sistema, por funcionalidades
  fuentes_abiertas/      lectura de GTFS‑RT, SIRI y TripUpdates
  red_de_transporte/     GTFS estático: horarios, recorridos y paradas
  seguimiento_flota/     un bus = un marcador; nunca retrocede
  historico/             almacén SQLite, pasos por parada e informe
  prediccion/            tiempos por tramo, posición estimada y llegada
  recopilacion_red/      base de datos multimodal: Gipuzkoa + Renfe Cercanías
  calidad_de_datos/      captura, análisis e inventario
  mapa_web/              servidor, API y web
  comun/                 geometría, informes y configuración
tests/                   python -m unittest discover -s tests
muestras/                muestra SINTÉTICA para probar sin red
despliegue/              Docker (entrypoint, healthcheck) y lanzador de Windows
docs/                    arquitectura, hoja de ruta, despliegue en Raspberry y encargo original
datos/                   (no versionado) histórico, capturas, caché, modelo e informes
```

Más detalle en [docs/arquitectura.md](docs/arquitectura.md) · Plan y backlog en
[docs/hoja-de-ruta.md](docs/hoja-de-ruta.md) · Raspberry en [docs/despliegue-raspberry.md](docs/despliegue-raspberry.md).

## API

| Ruta | Contenido |
| --- | --- |
| `/api/datos` | Buses de las líneas del mapa: posición, rumbo, antigüedad, destino, retraso y posición estimada |
| `/api/cercanas?lat=&lon=&lineas=` | Paradas cercanas con próximos pasos y bus de referencia |
| `/api/parada?id=&lineas=` | Detalle de una parada |
| `/api/lineas` · `/api/rutas` | Recorridos y paradas (GeoJSON) · catálogo de líneas |
| `/api/historico` | Estado del histórico y del modelo, y error de la estimación |
| `/salud` | Healthcheck (lo usa Docker) |

## Tests

```bash
python -m unittest discover -s tests -v     # lectores, fusión, análisis, histórico y predicción
```

## Atribución y avisos

Datos: [Dbus / Open Data Euskadi, vía Moveuskadi](https://opendata.euskadi.eus/catalogo/-/moveuskadi-datos-de-la-red-de-transporte-publico-de-euskadi-operadores-horarios-paradas-calendario-tarifas-etc/)
([licencia del NAP](https://nap.transportes.gob.es/licencia-datos)). Mapa © colaboradores de
[OpenStreetMap](https://www.openstreetmap.org/copyright). **Prototipo no oficial**: no está afiliado a Dbus.
La maqueta reserva un hueco para el logo y no usa la marca del operador.
