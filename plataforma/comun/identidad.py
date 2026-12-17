"""Cómo se presenta el backend hacia fuera (#276): nombre, dirección pública y User-Agent de las peticiones a terceros.

Un único User-Agent para todas las fuentes (Moveuskadi, avisos, bicis, Geofabrik…): si un operador ve algo raro en
sus registros, sabe de quién es y dónde mirar. Sin versión: la de la app vive en el CHANGELOG y no se lee en caliente.
"""

NOMBRE = 'Garaiz'
WEB = 'https://gipuzkoa.garaiz.eus'
USER_AGENT = f'{NOMBRE} (+{WEB})'
CONTACTO = {'name': NOMBRE, 'url': WEB}
