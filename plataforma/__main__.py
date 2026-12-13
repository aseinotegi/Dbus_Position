"""Plataforma común: python -m plataforma <orden> [opciones]

Órdenes:
  recopilar    Recolector de un operador (SERVICIO=<operador>) o respaldo multimodal.
  cobertura    Verifica que todas las fuentes de Gipuzkoa están repartidas entre los operadores.
  preparar-bd  Crea/actualiza los esquemas PostgreSQL.
  migrar       Importa el histórico SQLite a PostgreSQL, con copia y verificación.
  vigilar      Revisa la recogida y avisa al móvil si algo falla (panel en /panel de la API).
  red-multimodal  Une los horarios de todos los operadores en una red con transbordos (planificador).
  planificar   Viaje de origen a destino con todos los operadores (RAPTOR).
  referencia   Batería de viajes de referencia del planificador frente a Google Maps.
  callejero    Calles, barrios y lugares de interés de Gipuzkoa desde OpenStreetMap.
  buzon        Cuarentena de capturas: listar y dar por revisadas (con nota, sin borrar).

Ayuda de cada orden: python -m plataforma <orden> --help
Órdenes de un operador: python -m operadores.<operador> (p. ej. python -m operadores.dbus)
"""

import importlib
import sys

ORDENES = {
    'recopilar': 'plataforma.ingesta.recolector',
    'cobertura': 'plataforma.ingesta.servicios',
    'preparar-bd': 'plataforma.persistencia.postgres',
    'migrar': 'plataforma.persistencia.migracion',
    'vigilar': 'plataforma.vigilancia.vigilante',
    'red-multimodal': 'plataforma.red_multimodal.orden',
    'planificar': 'plataforma.planificador.orden',
    'referencia': 'plataforma.planificador.referencia',
    'callejero': 'plataforma.red_multimodal.callejero',
    'buzon': 'plataforma.ingesta.buzon',
}


def main(ordenes=ORDENES, doc=__doc__, prefijo='python -m plataforma'):
    if len(sys.argv) < 2 or sys.argv[1] not in ordenes:
        print(doc)
        return 0 if len(sys.argv) < 2 or sys.argv[1] in ('-h', '--help') else 2
    orden = sys.argv.pop(1)
    sys.argv[0] = f'{prefijo} {orden}'
    return importlib.import_module(ordenes[orden]).main()


if __name__ == '__main__':
    raise SystemExit(main())
