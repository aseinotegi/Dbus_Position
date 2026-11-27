# Arrasate

| | |
| --- | --- |
| Servicio Docker | `arrasate` (`docker compose logs -f arrasate`) |
| Esquema PostgreSQL | `arrasate` |
| Datos en disco | `${DATOS}/operadores/arrasate/` (originales comprimidos, GTFS, estado) |
| Carpetas de Moveuskadi | `arrasate` |

## Qué publica

GTFS; posiciones y alertas vacías (27/11/2026).

## Estructura

- `backend/fuentes.py`: qué fuentes le pertenecen (lo usa el registro de `operadores/__init__.py`).
- `despliegue/compose.yml`: su contenedor (hereda la base común de `plataforma/despliegue/recolector.yml`).

Aquí crecerán sus análisis, modelos e interfaz (`frontend/`) cuando haga falta.
