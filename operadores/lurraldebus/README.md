# Lurraldebus (7 empresas)

| | |
| --- | --- |
| Servicio Docker | `lurraldebus` (`docker compose logs -f lurraldebus`) |
| Esquema PostgreSQL | `lurraldebus` |
| Datos en disco | `${DATOS}/operadores/lurraldebus/` (originales comprimidos, GTFS, estado) |
| Carpetas de Moveuskadi | `lurraldebus/` |

## Qué publica

Goierrialdea, Ekialdebus, Guipuzkoana, TBH, Pesa, Tolosa/Tolosaldea y Euskotren bus: GTFS de cada una. Los feeds de tiempo real existen pero se publicaban vacíos (27/11/2026).

## Estructura

- `backend/fuentes.py`: qué fuentes le pertenecen (lo usa el registro de `operadores/__init__.py`).
- `despliegue/compose.yml`: su contenedor (hereda la base común de `plataforma/despliegue/recolector.yml`).

Aquí crecerán sus análisis, modelos e interfaz (`frontend/`) cuando haga falta.
