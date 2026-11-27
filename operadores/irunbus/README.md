# Irunbus

| | |
| --- | --- |
| Servicio Docker | `irunbus` (`docker compose logs -f irunbus`) |
| Esquema PostgreSQL | `irunbus` |
| Datos en disco | `${DATOS}/operadores/irunbus/` (originales comprimidos, GTFS, estado) |
| Carpetas de Moveuskadi | `irunbus` |

## Qué publica

Solo GTFS (sin tiempo real).

## Estructura

- `backend/fuentes.py`: qué fuentes le pertenecen (lo usa el registro de `operadores/__init__.py`).
- `despliegue/compose.yml`: su contenedor (hereda la base común de `plataforma/despliegue/recolector.yml`).

Aquí crecerán sus análisis, modelos e interfaz (`frontend/`) cuando haga falta.
