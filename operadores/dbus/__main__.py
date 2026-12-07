"""Dbus: python -m operadores.dbus <orden> [opciones]

Órdenes:
  mapa        Mapa con predicción: consulta Dbus, guarda su histórico SQLite, predice y sirve el frontend.
  capturar    Captura en CSV de una sesión (por defecto 120 min) para auditar las fuentes.
  analizar    Informe de calidad de una sesión capturada.
  inventario  Qué campos publica ahora cada formato (toda la flota).
  historico   Informe del histórico SQLite: tramos, puntualidad y acierto de las previsiones.
  evaluar     Mide las previsiones de llegada contra lo ocurrido (histórico PostgreSQL).
  evaluar-posicion  Compara cómo dibujar el bus entre dos GPS (quieto, continuo, por paradas…).
  evaluar-pasos  Cuándo dice cada criterio que un bus «ha pasado» y cuántas veces se adelanta.
  evaluar-viaje-anterior  Mide el retraso heredado del viaje anterior del mismo coche.
  analisis-diario   Cada día: evaluaciones, margen de confianza y evolución de las métricas.
"""

from plataforma.__main__ import main

ORDENES = {
    'mapa': 'operadores.dbus.backend.mapa.servidor',
    'capturar': 'operadores.dbus.backend.calidad_de_datos.captura',
    'analizar': 'operadores.dbus.backend.calidad_de_datos.analisis',
    'inventario': 'operadores.dbus.backend.calidad_de_datos.inventario',
    'historico': 'operadores.dbus.backend.historico.informe',
    'evaluar': 'operadores.dbus.backend.prediccion.evaluacion',
    'evaluar-posicion': 'operadores.dbus.backend.prediccion.evaluacion_posicion',
    'evaluar-pasos': 'operadores.dbus.backend.prediccion.evaluacion_pasos',
    'evaluar-viaje-anterior': 'operadores.dbus.backend.prediccion.viaje_anterior',
    'analisis-diario': 'operadores.dbus.backend.prediccion.analisis_diario',
}

if __name__ == '__main__':
    raise SystemExit(main(ORDENES, __doc__, 'python -m operadores.dbus'))
