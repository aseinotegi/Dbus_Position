"""Entrada de CI: una batería vacía, omitida o sin PostgreSQL nunca es verde."""

import os
import sys
import unittest
from pathlib import Path

# Subirlo al añadir pruebas: borrar pruebas no debe dejar la CI en verde.
MINIMO_PRUEBAS = 1552


def comprobar_base(dsn):
    from psycopg.conninfo import conninfo_to_dict
    if not dsn or not conninfo_to_dict(dsn).get('dbname', '').startswith('test_'):
        raise RuntimeError('TEST_DATABASE_URL debe identificar una base desechable cuyo nombre empiece por test_')


def main():
    comprobar_base(os.environ.get('TEST_DATABASE_URL'))
    raiz = Path(__file__).resolve().parents[1]
    suite = unittest.defaultTestLoader.discover(str(raiz / 'tests'), top_level_dir=str(raiz))
    resultado = unittest.TextTestRunner(verbosity=2).run(suite)
    if resultado.testsRun < MINIMO_PRUEBAS or resultado.skipped:
        print('CI incompleta: faltan pruebas o hay omisiones', file=sys.stderr)
        return 1
    return 0 if resultado.wasSuccessful() else 1


if __name__ == '__main__':
    raise SystemExit(main())
