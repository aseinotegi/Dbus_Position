# Cuaderno de operacion

Despliegue, vigilancia, copias, seguridad, CI y la base de experimentos. Máximo 80 líneas; lo viejo se borra. Cada
línea con su PR o issue.

## Errores que no se repiten
- **Afirmaciones de seguridad comprobadas de verdad (#263)**: «los lectores no pueden escribir» se prueba en
  PostgreSQL real e incluye las vías que no piden privilegio (las funciones `lo_*` que PUBLIC puede ejecutar).
- **Pruebas en su propio fichero (#263)**: no se carga por ruta, en un fichero de pruebas ajeno, un módulo que aún no
  existe; un `ModuleNotFoundError` en un fichero propio es lo que acepta «Falla antes del arreglo».
- **Topes de la CI con margen (Q-humo)**: el humo tardaba 14,5 min con tope de 15 y se canceló en #287; un trabajo
  cancelado deja «Calidad obligatoria» en rojo y la noche sin despliegue. Tope ≥ 1,5× la duración típica, con prueba
  en `test_despliegue_nocturno.py`; al añadir pasos lentos, mirar los tiempos por paso (`gh api .../runs/N/jobs`).
  Subir el tope solo aplaza: en #436 llegó a 24 de 25 min y se repartió en matriz lengua × pasada (las tres de
  `--modo todos`); la prueba compara la matriz con lo que hace `todos` en `humo.py`, así que una pasada nueva allí
  pide su combinación aquí. `needs.<matriz>.result` solo es `success` si salen todas.
  La duración no se vigila con una cifra en la prueba (se quedó vieja en un día): el paso «Vigía del tope del humo»
  avisa con `::warning` al pasar del 60 % del tope; el revisor mira las anotaciones del PR.
- **Guiones instalados en `/usr/local/sbin` (#276)**: corren como un único fichero con `python3 -I` y no pueden
  importar `plataforma.*`. Si necesitan algo común (p. ej. `identidad.USER_AGENT`), cadena literal copiada y una
  prueba que la compara con la del paquete. Lo cambiado no llega a producción hasta que el director reinstala.
- **Nombre público (#276)**: «Garaiz» en textos y descripciones; `mugituz-despliegue`, `mugituz-experimentos`, sus
  unidades, sudoers y rutas son internos y no se renombran (obligaría a reinstalar con sudo).
- **No escribir como verificado lo que solo está configurado (#313)**: el revisor bloqueó #319 por dar por hecha una
  vuelta tras reiniciar que nadie había probado. Configuración comprobada ≠ recuperación comprobada: lo no probado
  lleva «sin comprobar» y quién y cómo lo comprobará. `restart: unless-stopped` viene heredado de `recolector.yml`:
  mirar `docker compose config` resuelto (lo exige `tests/compose.py`). `equipo` lee sin sudo `systemctl
  is-enabled`, `uptime -s` y `last -x reboot`; el diario del sistema y `docker inspect`, no.
- **Despliegue manual de día (#350)**: `revertir` solo deshace el último nocturno (tras uno manual contesta «Revertir
  a mano»); antes de un manual, `docker tag transporte-app:local transporte-reversion:manual-<commit>`. Tras volver a
  mano a la revisión del último nocturno, `revertir` sí actuaría y llevaría a la de la noche anterior.
- **Interruptores en Compose (#350, #358)**: `${VAR:-encendido}` en `dbus-mapa` y `"0"` fijo en `dbus-simulacion`
  (hereda con `extends`); se prueba en `tests/compose.py` (resuelto, solo CI) y en `test_despliegue_nocturno.py`
  pasando el valor por el lector del servidor (falla antes sin Docker). Todo cambio de Compose pide `aprobar` al
  director después de la última fusión del día, o la noche no despliega.

- **MOTIS de pruebas (#492)**: identificadores de conjunto de datos sin «_» (MOTIS no importa); el GTFS de Renfe
  rellena campos y cabeceras con espacios (hay que quitarlos al recortar o `routes` sale vacío). Medir memoria con
  `memory.peak` de la unidad transitoria (`systemd-run --user --wait`), no a ojo; apagar siempre al acabar. Andar
  se compara en minutos: los metros de MOTIS no cuentan el trozo hasta la calle y daban falsos «Ir anda más».

- **Datos personales en pruebas (#496)**: el revisor paró una prueba con el punto de origen habitual del director
  copiado de una lista de trabajo. En fixtures, solo paradas o lugares públicos; si se cuela, se rehace la rama sin él
  (push forzado de la propia rama) y se comprueba con `git log -G` sobre `origin/main..rama`.
- **Herramientas que se repiten (#496)**: nada de fechas fijas (calcular desde `--desde`), validar toda la entrada
  antes de la primera consulta y guardar lo hecho en un `finally`; un 404 de una API propia es una URL mal escrita.

- **Caché de Cloudflare y red (#519)**: las reglas solo dicen dónde (rutas exactas del host público); cuánto, el
  `Cache-Control` del servidor. Antes de proponer guardar algo, mirar qué hace el origen sin `Range` y con errores, y
  qué hace el frontal con la hora de la respuesta (`reloj_utc` + `Age`). Lo que ve `equipo` sin sudo: rutas,
  contadores de `/sys/class/net`, `addr_assign_type` y `nmcli -g`; las conexiones del túnel en conntrack, no.
- **Prueba de carga (#519)**: `python -m plataforma.vigilancia.carga`; en casa con `--ip-simulada` (los límites
  por IP siguen puestos) y desde fuera con el workflow «Prueba de carga». `workflow_dispatch` no existe hasta que
  el fichero está en main: antes, empujar la rama de disparo `operacion/carga-externa` (y borrarla al acabar).
  Sin Docker se mide igual: `/sys/fs/cgroup/system.slice/docker-*.scope/{cpu.stat,memory.current}` y
  `/proc/net/dev` se leen como `equipo`. El contenedor `mugituz-experimentos` corre dentro de `user-1002.slice`
  y compite con el generador por los 2 núcleos. No redondear los instantes con los que se cortan los tramos: un
  `round(t, 3)` dejaba fuera del escalón la primera petición.
- **Qué cede primero (#519)**: el mapa es un solo proceso Python con 48 peticiones a la vez como máximo (luego da
  503). Si el planificador se satura, las peticiones de «Ir» que esperan ocupan esos 48 huecos y el mapa entero
  devuelve 503. Desde fuera, todo sale de casa por la interfaz de red de la Raspberry: mirar su subida.
- **Navegadores en la prueba de carga (#519)**: «ver los buses» sale bimodal (1,4 u 8 s) también sin carga; medir
  aparte la llegada del directo (`datos_s`) y tomar una base sin carga antes de comparar. El generador y Chromium
  comparten el tope de `equipo` (2 núcleos, 4 GB) con quien trabaje a la vez: si `generador_slice_frenado` sube,
  los tiempos de esa tanda salen peores de lo real y se dice. Para esperar a un proceso, por PID, no con `pgrep -f`
  de un texto que también lleva el propio bucle de espera.
- **Secretos de los guiones instalados (#547)**: fuera de Git, en `/etc/mugituz-*/`; root:as 0640 si el guion corre
  como `as`, o root 0600 con `LoadCredential=` si solo lo necesita el servicio. Sin el fichero, el guion sigue (sin
  correo) y `estado` lo dice. Un fichero de pruebas nuevo en `tests/plataforma/`
  es de backend (zonas): las pruebas de mis guiones van en `test_despliegue_nocturno.py` o `test_vigilancia.py`.
- **«Falla antes» con un guion cargado por ruta (#547)**: un `AttributeError` de ese módulo no cuenta (no es de
  `plataforma`); en `setUp` no pasar al `Config` campos nuevos (sería `TypeError`), asignarlos después. Un guion nuevo
  se importa en `setUp` como `plataforma.despliegue.<carpeta>.<guion>` (paquete implícito): da `ModuleNotFoundError`.
  Los instaladores se prueban ejecutándolos con `install`, `systemctl`, `visudo`, `id`… falsos en el PATH.

## Pendiente
- Prueba de reinicio real con el director y vigía externo (#313, procedimiento en `docs/despliegue-raspberry.md`).
- Base de experimentos (Q38): comprobar en la Raspberry `--cgroup-parent user-1002.slice` y el tiempo de `preparar`
  tras `instalar.sh`; corregir las barras del f-string de `mugituz_experimentos.py:371-375` (`rf"""`).
