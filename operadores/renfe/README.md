# Renfe Cercanías y Media Distancia

| | |
| --- | --- |
| Servicio Docker | `renfe` (`docker compose logs -f renfe`) |
| Esquema PostgreSQL | `renfe` |
| Datos en disco | `${DATOS}/operadores/renfe/` (originales comprimidos, GTFS, estado) |
| Carpetas de Moveuskadi | `renfe_cercanias,renfe_media` |

## Qué publica

GTFS de Cercanías y Media Distancia (Moveuskadi) y tiempo real estatal de Cercanías (posiciones cada ~20 s, retrasos y alertas) filtrado por núcleo (61 = San Sebastián).

## Estructura

- `backend/fuentes.py`: qué fuentes le pertenecen (lo usa el registro de `operadores/__init__.py`).
- `despliegue/compose.yml`: su contenedor (hereda la base común de `plataforma/despliegue/recolector.yml`).

Aquí crecerán sus análisis, modelos e interfaz (`frontend/`) cuando haga falta.
