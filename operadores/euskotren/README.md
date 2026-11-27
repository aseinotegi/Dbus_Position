# Euskotren

| | |
| --- | --- |
| Servicio Docker | `euskotren` (`docker compose logs -f euskotren`) |
| Esquema PostgreSQL | `euskotren` |
| Datos en disco | `${DATOS}/operadores/euskotren/` (originales comprimidos, GTFS, estado) |
| Carpetas de Moveuskadi | `euskotren` |

## Qué publica

Previsiones parada a parada (≈3.000-4.500 por consulta), alertas, SIRI y GTFS. Las posiciones se publicaban vacías (27/11/2026).

## Estructura

- `backend/fuentes.py`: qué fuentes le pertenecen (lo usa el registro de `operadores/__init__.py`).
- `despliegue/compose.yml`: su contenedor (hereda la base común de `plataforma/despliegue/recolector.yml`).

Aquí crecerán sus análisis, modelos e interfaz (`frontend/`) cuando haga falta.
