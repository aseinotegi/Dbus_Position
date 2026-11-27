# Dbus (Donostia)

| | |
| --- | --- |
| Servicio Docker | `dbus` (`docker compose logs -f dbus`) |
| Esquema PostgreSQL | `dbus` |
| Datos en disco | `${DATOS}/operadores/dbus/` (originales comprimidos, GTFS, estado) |
| Carpetas de Moveuskadi | `dbus` |

## Qué publica

Posiciones GTFS-RT y SIRI cada ~2 min (≈100 buses), retraso de la próxima parada (TripUpdates), alertas, SIRI EstimatedTimetable/SituationExchange y GTFS.

## Estructura

- `backend/fuentes.py`: qué fuentes le pertenecen (lo usa el registro de `operadores/__init__.py`).
- `despliegue/compose.yml`: su contenedor (hereda la base común de `plataforma/despliegue/recolector.yml`).
- `backend/`: seguimiento de flota, histórico, predicción, auditoría de datos y servidor del mapa.
- `frontend/`: mapa web y móvil con el estilo de la app.
- `muestras/`: muestra **sintética** para probar sin red.

Órdenes: `python -m operadores.dbus <mapa|capturar|analizar|inventario|historico>`.
