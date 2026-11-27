"""Fuentes de Renfe Cercanías y Media Distancia."""

SERVICIO = 'renfe'
NOMBRE = 'Renfe Cercanías y Media Distancia'
# Carpetas del índice de Moveuskadi que pertenecen a este operador
SELECCION = 'renfe_cercanias,renfe_media'

# Además del GTFS de Moveuskadi, recoge el tiempo real estatal de Renfe Cercanías (gtfsrt.renfe.com)
# filtrado por núcleo: --renfe-nucleos / RENFE_NUCLEOS (61 = San Sebastián).
RENFE_TIEMPO_REAL = True
