"""Operadores de transporte: una carpeta por empresa, cada una con su backend, frontend y despliegue.

Cada operador declara en ``backend/fuentes.py`` qué carpetas del índice de Moveuskadi le pertenecen. Este
registro es el único sitio donde la plataforma descubre qué operadores existen.
"""

from importlib import import_module

NOMBRES = ('dbus', 'lurraldebus', 'renfe', 'euskotren', 'hernani', 'irunbus', 'lasarte', 'oiartzun', 'eibar', 'zarautz', 'arrasate', 'errenteria', 'onati')


def fuentes(nombre):
    return import_module(f'operadores.{nombre}.backend.fuentes')


# servicio -> carpetas del índice de Moveuskadi (separadas por comas; «/» final = todas las subcarpetas)
SERVICIOS = {n: fuentes(n).SELECCION for n in NOMBRES}
# servicios que además recogen el tiempo real estatal de Renfe Cercanías
RENFE_TIEMPO_REAL = tuple(n for n in NOMBRES if getattr(fuentes(n), 'RENFE_TIEMPO_REAL', False))
