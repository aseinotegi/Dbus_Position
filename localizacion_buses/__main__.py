"""Punto de entrada: python -m localizacion_buses <orden> [opciones]

Órdenes:
  mapa        Servidor del mapa: consulta Moveuskadi, guarda el histórico, predice y sirve la web.
  capturar    Captura en CSV de una sesión (por defecto 120 min) para auditar las fuentes.
  analizar    Informe de calidad de una sesión capturada.
  inventario  Qué campos publica ahora cada formato (toda la flota).
  historico   Informe del histórico: tramos, puntualidad y acierto de las previsiones.
  recopilar   Recopilación continua de la red (Gipuzkoa + Renfe Cercanías): posiciones, previsiones y alertas.
  cobertura   Verifica el reparto de todas las fuentes entre los servicios.
  preparar-bd Crea/actualiza los esquemas PostgreSQL.
  migrar      Importa el histórico SQLite a PostgreSQL, con copia y verificación.

Ayuda de cada orden: python -m localizacion_buses <orden> --help
"""

import importlib
import sys

ORDENES = {
    'mapa': 'localizacion_buses.mapa_web.servidor',
    'capturar': 'localizacion_buses.calidad_de_datos.captura',
    'analizar': 'localizacion_buses.calidad_de_datos.analisis',
    'inventario': 'localizacion_buses.calidad_de_datos.inventario',
    'historico': 'localizacion_buses.historico.informe',
    'recopilar': 'localizacion_buses.recopilacion_red.recolector',
    'cobertura': 'localizacion_buses.recopilacion_red.servicios',
    'preparar-bd': 'localizacion_buses.persistencia.postgres',
    'migrar': 'localizacion_buses.persistencia.migracion',
}


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in ORDENES:
        print(__doc__)
        return 0 if len(sys.argv) < 2 or sys.argv[1] in ('-h', '--help') else 2
    orden = sys.argv.pop(1)
    sys.argv[0] = f'python -m localizacion_buses {orden}'
    return importlib.import_module(ORDENES[orden]).main()


if __name__ == '__main__':
    raise SystemExit(main())
