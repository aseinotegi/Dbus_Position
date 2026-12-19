# Errores que no repetimos (todo el equipo)

Lista corta y vigente (máximo 80 líneas). Lo de una zona va en el cuaderno de su especialista. Cada línea con su PR.

## Proceso
- Resolver un conflicto de fusión mirando el resultado: quedaron marcas `<<<<<<<` en `docs/calidad/README.md` (#204).
  Antes de cada fusión, `grep -c '<<<<<<<\|>>>>>>>'` en los ficheros tocados.
- En un conflicto de `test_frontal.py` donde las dos ramas solo añaden clases, no unir a ciegas: fichero de main más
  el bloque añadido por la rama (#218, #223).
- `MINIMO_PRUEBAS` al fusionar: la suma real (main + pruebas nuevas de la rama), nunca el valor de una sola rama.
- Un servicio de terceros nuevo al que llame producción lo decide el director (se retiró maps.mail.ru de #222).
- Las órdenes de la dirección (issues `direccion`) se miran al empezar y cuando el director nombra a la dirección:
  una orden estuvo una hora sin acuse (#221).
- Para parar un guion de cola en marcha hay que cortar su proceso: editarlo no sirve, porque `sh` ya lo leyó
  (#445 se preparó con la entrada vieja, 19/12).
- `pkill -f <patrón>` puede encontrar el shell que lo ejecuta y cortarlo: matar por PID propio (19/12, dos veces).
- Tras juntar main en una rama aprobada, el revisor confirma ese head antes de fusionar (#445, #447).
- `gh` siempre desde dentro del repositorio, y mirar el cuerpo antes de un PATCH: se subió uno vacío (#464).
- Dos instancias que comparten cuaderno (frontend-cerca-1 y -2) chocan al juntar main: juntar, no pisar (#453).

## Pruebas
- No buscar casos con la API de producción: un probador provocó errores 429 el 13/12. Planificador local con la red de la batería, o consultas sueltas por el proxy de solo lectura.
- Un reintento o encuadre «con temporizador fijo» falla con carga: esperar a un evento o a un estado comprobable (#209).
- Medir todas las opciones de una respuesta, no solo la primera: las «gemelas» de #224 solo salían así.
- Varias tandas de navegador a la vez en la Raspberry dan fallos falsos por carga y frenan producción: de una en una.
- Pruebas de humo que dependen de la hora (madrugada, medianoche UTC) fallan de vez en cuando (#214): fijar la hora.
- Antes de arrancar un navegador, la cuenta de `chrome-headless` debe dar 0; si no, esperar. Contar sin parar no
  basta (#465). Nunca `pkill` global de chromium: corta la tanda de otro agente.
- Al cambiar o quitar una clave de texto, buscarla en `humo.py` y en `tests/`: dos humos esperaban la vieja (#467).
- Una rama `*/prueba-*` lleva el fichero de pruebas del PR al día con main, o falla por otra causa.
- Para saber si hay otro navegador: `pgrep -f "[c]hrome-headless"`; sin corchetes pgrep se encuentra a sí mismo (#239).
- «0 fallos» vale si sale de `humo.py` (la CI), no de un guion propio del scratchpad: #239 llegó con la CI en rojo.
- Ficheros de prueba nuevos: comprobar el dueño antes (`zonas.py dueno`); `tests/operadores/**` es de otra zona.

## Despliegue
- El guion nocturno despliega una vez al día: si el director quiere algo antes, comandos manuales con etiqueta de
  reversión (ver diario de la 0.76.0).
