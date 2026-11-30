# Dbus (Donostia)

| | |
| --- | --- |
| Servicio Docker | `dbus` (`docker compose logs -f dbus`) |
| Esquema PostgreSQL | `dbus` |
| Datos en disco | `${DATOS}/operadores/dbus/` (originales comprimidos, GTFS, estado) |
| Carpetas de Moveuskadi | `dbus` |

## Qué publica

Posiciones GTFS-RT y SIRI cada ~2 min (≈100 buses), retraso de la próxima parada (TripUpdates), alertas, SIRI EstimatedTimetable/SituationExchange y GTFS.

Detalles comprobados con el histórico:

- El retraso de TripUpdates llega como **retraso de salida** (`salida_retraso`), en minutos enteros.
- Los `trip_id` se repiten cada día del mismo tipo: un viaje real es (trip_id, fecha de servicio).
- En cabecera (bus esperando para salir) Dbus publica retrasos de varios minutos que no se cumplen.

## Estructura

- `backend/fuentes.py`: qué fuentes le pertenecen (lo usa el registro de `operadores/__init__.py`).
- `despliegue/compose.yml`: su contenedor (hereda la base común de `plataforma/despliegue/recolector.yml`).
- `backend/`: seguimiento de flota, histórico, predicción, auditoría de datos y servidor del mapa.
- `frontend/`: mapa web y móvil con el estilo de la app.
- `muestras/`: muestra **sintética** para probar sin red.

Órdenes: `python -m operadores.dbus <mapa|capturar|analizar|inventario|historico|evaluar>`.

## Evaluación de previsiones (`evaluar`)

Reproduce el pasado con el histórico de PostgreSQL: en cada posición GPS recibida se prevé la llegada a las
próximas paradas con la información de ese momento y se compara con la hora real de paso (interpolada entre GPS).
Compara: solo horario, Dbus (horario + su retraso), horario + retraso medido por GPS y modelo de tramos
(entrenado con los demás días). Resultados por antelación, cabecera/en ruta, franja, tipo de día, fecha y línea.

```bash
docker compose run --rm --no-deps dbus python -m operadores.dbus evaluar --dias 7
docker compose run --rm --no-deps dbus python -m operadores.dbus evaluar --lineas 8,9,29 --guardar-modelo
```

El informe queda en `${DATOS}/operadores/dbus/informes/evaluacion-<fecha>/` (`evaluacion.md`, `resumen.csv`,
`evaluacion.json`). `--guardar-modelo` guarda además `modelo_tramos.json` con todos los días, el que usa el mapa.

Primera evaluación (27–30/11, 592.005 previsiones, todas las líneas): error medio de Dbus 2:40 y 54 % a ≤ 2 min;
solo horario 2:10; **horario + retraso medido por GPS 1:14 y 82 % a ≤ 2 min**; modelo de tramos con 3 días 1:20.
