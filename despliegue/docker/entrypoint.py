"""Arranque del contenedor: prepara /app/datos y deja de ser root antes de lanzar el servicio.

Si la carpeta de datos montada desde el anfitrión pertenece a otro usuario (por ejemplo, la crea Docker como
root en la Raspberry), se le cambia el propietario a APP_UID:APP_GID. Así no hay errores de permisos.
"""

import os
import sys

DATOS = '/app/datos'
UID = int(os.environ.get('APP_UID', '1000'))
GID = int(os.environ.get('APP_GID', '1000'))


def preparar():
    os.makedirs(DATOS, exist_ok=True)
    if os.getuid() != 0:
        return
    for raiz, dirs, ficheros in os.walk(DATOS):
        for nombre in [raiz] + [os.path.join(raiz, x) for x in dirs + ficheros]:
            try:
                st = os.lstat(nombre)
                if st.st_uid != UID or st.st_gid != GID:
                    os.lchown(nombre, UID, GID)
            except OSError:
                pass
    os.setgroups([])
    os.setgid(GID)
    os.setuid(UID)
    os.environ['HOME'] = DATOS


if __name__ == '__main__':
    preparar()
    argumentos = sys.argv[1:] or ['python', '-m', 'localizacion_buses', 'mapa', '--host=0.0.0.0', '--no-abrir']
    os.execvp(argumentos[0], argumentos)
