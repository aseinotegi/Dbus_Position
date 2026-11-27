# Lasarte (Muittu Manttangorri)

| | |
| --- | --- |
| Servicio Docker | `lasarte` (`docker compose logs -f lasarte`) |
| Esquema PostgreSQL | `lasarte` |
| Datos en disco | `${DATOS}/operadores/lasarte/` (originales comprimidos, GTFS, estado) |
| Carpetas de Moveuskadi | `muittu_manttangorri_lasarte` |

## Qué publica

Solo GTFS (sin tiempo real).

## Estructura

- `backend/fuentes.py`: qué fuentes le pertenecen (lo usa el registro de `operadores/__init__.py`).
- `despliegue/compose.yml`: su contenedor (hereda la base común de `plataforma/despliegue/recolector.yml`).

Aquí crecerán sus análisis, modelos e interfaz (`frontend/`) cuando haga falta.
