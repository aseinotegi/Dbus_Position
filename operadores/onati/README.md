# Oñati

| | |
| --- | --- |
| Servicio Docker | `onati` (`docker compose logs -f onati`) |
| Esquema PostgreSQL | `onati` |
| Datos en disco | `${DATOS}/operadores/onati/` (originales comprimidos, GTFS, estado) |
| Carpetas de Moveuskadi | `onati` |

## Qué publica

GTFS; posiciones y alertas vacías (27/11/2026).

## Estructura

- `backend/fuentes.py`: qué fuentes le pertenecen (lo usa el registro de `operadores/__init__.py`).
- `despliegue/compose.yml`: su contenedor (hereda la base común de `plataforma/despliegue/recolector.yml`).

Aquí crecerán sus análisis, modelos e interfaz (`frontend/`) cuando haga falta.
