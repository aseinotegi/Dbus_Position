# Cuaderno de operacion

Despliegue, vigilancia, copias, seguridad, CI y la base de experimentos. Máximo 80 líneas; lo viejo se borra. Cada
línea con su PR o issue.

## Errores que no se repiten
- **Afirmaciones de seguridad comprobadas de verdad (#263)**: «los lectores no pueden escribir» se prueba en
  PostgreSQL real e incluye las vías que no piden privilegio (las funciones `lo_*` que PUBLIC puede ejecutar).
- **Pruebas en su propio fichero (#263)**: no se carga por ruta, en un fichero de pruebas ajeno, un módulo que aún no
  existe; un `ModuleNotFoundError` en un fichero propio es lo que acepta «Falla antes del arreglo».
- **Guiones instalados en `/usr/local/sbin` (#276)**: corren como un único fichero con `python3 -I` y no pueden
  importar `plataforma.*`. Si necesitan algo común (p. ej. `identidad.USER_AGENT`), cadena literal copiada y una
  prueba que la compara con la del paquete. Lo cambiado no llega a producción hasta que el director reinstala.
- **Nombre público (#276)**: «Garaiz» en textos y descripciones; `mugituz-despliegue`, `mugituz-experimentos`, sus
  unidades, sudoers y rutas son internos y no se renombran (obligaría a reinstalar con sudo).

## Pendiente
- Base de experimentos (Q38): comprobar en la Raspberry `--cgroup-parent user-1002.slice` y el tiempo de `preparar`
  tras `instalar.sh`; corregir las barras del f-string de `mugituz_experimentos.py:371-375` (`rf"""`).
