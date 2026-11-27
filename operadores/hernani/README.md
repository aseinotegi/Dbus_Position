# Hernaniko hiribusa

| | |
| --- | --- |
| Servicio Docker | `hernani` (`docker compose logs -f hernani`) |
| Esquema PostgreSQL | `hernani` |
| Datos en disco | `${DATOS}/operadores/hernani/` (originales comprimidos, GTFS, estado) |
| Carpetas de Moveuskadi | `hernaniko_hiribusa` |

## Qué publica

GTFS; posiciones y alertas vacías (27/11/2026).

## Estructura

- `backend/fuentes.py`: qué fuentes le pertenecen (lo usa el registro de `operadores/__init__.py`).
- `despliegue/compose.yml`: su contenedor (hereda la base común de `plataforma/despliegue/recolector.yml`).

Aquí crecerán sus análisis, modelos e interfaz (`frontend/`) cuando haga falta.
