"""Fuentes de Dbus (Donostia)."""

SERVICIO = 'dbus'
NOMBRE = 'Dbus (Donostia)'
# Carpetas del índice de Moveuskadi que pertenecen a este operador
SELECCION = 'dbus'

# Líneas del piloto (mapa, captura y análisis)
LINEAS = ('8', '9', '29')

# Ficheros de Dbus en el almacenamiento de Moveuskadi (URL final, sin la redirección de opendata.euskadi.eus;
# si la directa da 404 o error de red, moveuskadi.descargar reintenta una vez por la pública: #314)
BASE = ('https://s3.itbatera.euskadi.eus/'
        '02-pro-e3525cfb1b3d99109c5220a2b24bcb30-inet/transport/moveuskadi/dbus/')
FUENTES = {
    'GTFS-RT': BASE + 'gtfsrt_dbus_vehicle_positions.pb',
    'SIRI': BASE + 'siri_dbus_vehicle_monitoring.xml',
}
URL_GTFS_ESTATICO = BASE + 'gtfs_dbus.zip'
URL_TRIP_UPDATES = BASE + 'gtfsrt_dbus_trip_updates.pb'


def cargar_gtfs(carpeta, **opciones):
    """GTFS estático de Dbus con la caché del mapa (gtfs_dbus.zip).

    Registra además el calendario de tipos de día deducido de su horario (festivos = servicio de domingo), que
    usan los modelos de tramos y las evaluaciones."""
    from plataforma.red_de_transporte import calendario
    from plataforma.red_de_transporte.gtfs_estatico import GtfsEstatico
    gtfs = GtfsEstatico.cargar(carpeta, url=URL_GTFS_ESTATICO, nombre='gtfs_dbus.zip', **opciones)
    if gtfs.disponible:
        calendario.establecer(calendario.Calendario.desde_gtfs(gtfs))
    return gtfs
