# Errenteria urbanoa

| | |
| --- | --- |
| Servicio Docker | `errenteria` (`docker compose logs -f errenteria`) |
| Esquema PostgreSQL | `errenteria` |
| Datos en disco | `${DATOS}/operadores/errenteria/` (originales comprimidos, GTFS, estado) |
| Carpetas de Moveuskadi | `errenteria` |

## Qué publica

GTFS; posiciones y alertas vacías (27/11/2026).

## Estructura

- `backend/fuentes.py`: qué fuentes le pertenecen (lo usa el registro de `operadores/__init__.py`).
- `despliegue/compose.yml`: su contenedor (hereda la base común de `plataforma/despliegue/recolector.yml`).

Aquí crecerán sus análisis, modelos e interfaz (`frontend/`) cuando haga falta.
