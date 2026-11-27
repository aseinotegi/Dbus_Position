# Xorrola (Oiartzun)

| | |
| --- | --- |
| Servicio Docker | `oiartzun` (`docker compose logs -f oiartzun`) |
| Esquema PostgreSQL | `oiartzun` |
| Datos en disco | `${DATOS}/operadores/oiartzun/` (originales comprimidos, GTFS, estado) |
| Carpetas de Moveuskadi | `oiartzun` |

## Qué publica

GTFS; posiciones y alertas vacías (27/11/2026).

## Estructura

- `backend/fuentes.py`: qué fuentes le pertenecen (lo usa el registro de `operadores/__init__.py`).
- `despliegue/compose.yml`: su contenedor (hereda la base común de `plataforma/despliegue/recolector.yml`).

Aquí crecerán sus análisis, modelos e interfaz (`frontend/`) cuando haga falta.
