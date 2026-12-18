# Cuaderno de frontend-mapa

Zona: marcas y pilas de paradas, markercluster, burbujas de vehículos, trenes y vías, encuadre y zoom, ⌖.
Ficheros principales: `paradas.js`, `pilas.js`, `mapa.js` (rejillas), `buses.js`, `movimiento.js` (regla en
`docs/modelos/09-dibujo-del-movimiento.md`), `trenes.js`,
`vias.js`, `centrar.js`, `chincheta.js`, `capa.js` y, en lo que toca al mapa, `planifica.js` y `app.js` (zoom mínimo y límites).
Máximo 80 líneas: lo viejo se borra y lo repetido se junta. Leer también `comun.md`.

## Cambios recientes y por qué
- **El bus sigue por tiempo el plan del servidor** (#326, orden #334): con `via.plan`, el punto del plan de cada instante a
  50 km/h como mucho desde `estado.recibido`; sin plan, la persecución. Es la regla que simula el evaluador (ficha P2): cambiarla
  aquí obliga a cambiarla allí. Probada con una «película» a 60 fps en `TestPlanPorTiempo`.
- **Chincheta como en Uber** (#386, sustituye al «toca y cae» de #349): un `div` fijo en el centro de lo visible (`centroVisible`,
  contando su barra), estilos en línea desde `chincheta.js`; nombre por fotograma en `move`, la región viva solo en `moveend`. Un click
  en los panes lleva ese punto (o la parada de `candidatosToque`) a la punta con `panBy`. Mientras dura, `setView`, `panBy`, `fitBounds`… se
  envuelven en la instancia: solo pasan con el dedo puesto, 1 s después (inercia, rueda, teclas) o tras ⌖ hasta que la persona coge
  el mapa; al cerrar se restauran. `panInsideBounds` (el `maxBounds`) pasa siempre.
  ⌖ (`crearBotonUbicacion`, centrar.js) lee `estado` cada 500 ms: píldora «Activar ubicación», nota con los pasos y ⌖ tachado.
- **Capa con Atrás** (#366): `capa.js` (`crearCapaAtras(clave, alAtras)`) lleva el historial de seguir un bus y de la chincheta con la
  regla del director (marca con id, «libre» al cerrar, nunca `back()`, un oyente en captura). Encima de otra capa abierta siempre apila:
  cerrar la chincheta con su botón deja un Atrás sin efecto y el siguiente cierra el seguimiento. Humo: `comprobar_capas_atras`.
- **Fila de la ficha de parada = un bus en el mapa** (#391 C2): `li.salida[data-ficha]` (`htmlFilaFicha`, paradas.js) y `seguir.js`
  en modo `origen:'parada'`: reutiliza `estado.seguido` (lineasmapa y seguimiento lo dibujan), sin píldora ni hoja, una sola capa
  `'ficha'` (reabierta dentro de su Atrás: cambiar de fila no crece el historial). Encuadre propio con `rectVisible`/`encuadrarEnVisible`
  (único sitio que mide lo visible, centrar.js). Estado en `seg.tramoInfo` (seguimiento.js); texto con `estadoFicha`. paradas.js avisa
  de ficha cerrada o cambiada con el evento `garaiz:ficha` (no puede importar seguir.js: ciclo con salidas.js). En Cerca (C1), la píldora
  «4 min · a K paradas» (`paradasQueFaltan`, solo en directo) y el mismo `encuadrarSeguido`: lineasmapa ya no encuadra un seguimiento.

## Trampas
- **`recordVideo` graba en píxeles CSS** (#326): vídeo nítido con viewport al doble, `zoom: 2` y lienzos medidos con `clientWidth`.
- **markercluster 1.5.3 animado y saltos de zoom** (#225, Q35): con `setView(..., { animate: false })` a otra zona,
  `_animationZoomIn` no mete las marcas sueltas fuera del encuadre de antes y el `moveend` se ignora (`_inZoomAnimation`). Solo se
  ve en el móvil. Las paradas van sin animar; las burbujas de vehículos siguen animadas (Q35 abierto hasta un humo con buses parados).
- **Zoom mínimo animado** (#209): `setMinZoom` acerca animando; al cerrar un viaje, zoom mínimo, luego la vista y por último los límites.
- **`maxBounds` corto** (#209): con la hoja encima, un viaje junto al borde no subía a lo visible; durante el viaje, sin límite.
- **Rejillas de markercluster** (#209): se rehacen (`rehacerRejillas`) si cambia el zoom mínimo; sacar el grupo con `setTimeout`.
- **Trenes sobre la vía** (#219): `trenEnVia` a ≤ 250 m de lo dibujado; GTFS y vía OSM difieren hasta 325 m (Hendaia).
- **Dos capas en una entrada** (#366): reutilizar la entrada «libre» aunque sea la de otra capa abierta juntaba seguimiento y chincheta,
  y el Atrás que cancela la chincheta cerraba también el seguimiento. Solo se reutiliza si ninguna otra capa abierta la ocupa.
- **Un toque no es un click cualquiera** (#349): tras arrastrar llega un click (`dragging.moved()`); apoyar quieto, < 8 px.
- **`maxBounds` = caja de `enGipuzkoa`** (#386): con el límite la punta casi nunca sale de Gipuzkoa. Para probar «Fuera de
  Gipuzkoa», `setMaxBounds(null)` (como en un viaje). Y Playwright no pulsa lo que tiene `aria-disabled="true"` (espera 30 s):
  para ver que no hace nada, `click()` desde `evaluate`.
- Tope de 400 líneas por módulo (`paradas.js` va justo). Arneses viejos de seguir.js sin `getContainer`: encuadrar solo con `tramoInfo`.
- **El mapa cambia de ancho con los paneles** (Q42): `invalidateSize` avisa con `resize`; ahí `ventana.update()` (autoPan) o se sale.
- **El ICU de Chromium no trae euskera** (#317): `toLocaleDateString` daba «Mon» en eu y mes/día en en. Día con claves i18n y dd/mm a mano.
- **La banda del modo va bajo la cabecera, no flotando en el mapa** (#317): el mapa sigue por debajo (`--alto-modo`, datos.js) y no cambia
  de tamaño; cuenta en `TAPAN_MAPA` y en el `fitBounds` inicial (trazados.js). Las horas de la grabación, en hora de Madrid.
- **Navegador de uno en uno**: antes de lanzarlo, `pgrep -fc "[c]hrome-headless-shell --disable-field"` debe dar 0 (con carga alta, #394).

## Errores que no se repiten
- Mover en cada fotograma sin mirar quién consume `colocar()`: con plan, la burbuja recolocaba el bus 60 veces por
  segundo y markercluster rehacía las burbujas y recreaba los buses con el rumbo viejo (revisor, #341). En la burbuja,
  como mucho una colocación por respuesta; la prueba cuenta las colocaciones entre respuestas.
- Mover el icono de un vehículo y olvidar lo que se dibuja a su alrededor: al seguir un tren, el halo, «→ destino» y
  `/api/plan/tramo` salían de la posición de los datos, a 80–200 m del icono (revisor, #237). Todo lo que acompaña a
  un vehículo sale de su posición dibujada; buscar con `grep` quién usa `veh.lat`/`t.lat` antes de entregar.
- Medir en el humo «el centro visible» dando por hecho que las bandas anchas van abajo: en el ordenador la barra de pestañas va
  arriba y la prueba arrastraba sobre la cabecera (#386). Arriba o abajo según el borde más cercano, como `centrar.js`.
- `history.back()` para cerrar un modo (#355, dos vueltas; seguir.js igual hasta #366): en Chromium se aplica tarde, después del
  `pushState` siguiente, y sacaba de la app. Toda capa nueva con Atrás usa `capa.js`; el arnés de Node modela el historial de Chromium y
  la prueba de verdad es el humo entrando desde otra página (`comprobar_historial_chincheta`, `comprobar_capas_atras`).
- Probar una función del humo importándola en un guion propio: estaba tras `if __name__` y la CI cayó (#355). Antes del push, `humo.py` de verdad.
- Reencuadrar tras un gesto de la persona (#209): lo que mueve la app no es gesto; cualquier otro movimiento cancela lo pendiente.
- Encuadrar «en lo visible» olvidando lo que no es banda (revisor y pase visual, #398): en el ordenador la ventana de la parada va encima
  de ella y tapaba al bus que llega desde arriba (se aparta al lado, `apartarVentana`); la píldora «Activar ubicación» tapaba la parada
  (`bajoPildora`); y con 4 filas y el tope del 45 % la línea de estado quedaba bajo el pliegue (`sticky`). Pase visual a 360, 900 y 1280.
- **Medir antes de escribir el texto que hace crecer** (revisor, #398 vuelta 2): la línea de estado (~44 px) se escribía después de encuadrar
  y de apartar la ventana; la hoja tapaba la parada a 390 px y la ventana, anclada por abajo, se metía bajo la cabecera. Primero
  `marcarFicha`, luego `update()` y medir; y la ventana de Leaflet lleva 20 px de `margin-bottom` (leaflet.css). La DOM falsa debe crecer.
- **Un texto que nombra el vehículo, sin mirar el modo** (probador, #398): «ningún bus» en las estaciones de Euskotren y Renfe. El modo
  sale del `tipo` de la parada (`tren` → «tren» y «estación») en **cada** llamada a `estadoFicha` (Cerca lo olvidó, #391 C1); probar con tren. Tampoco decir «ninguno» si
  el operador da minutos en directo sin posición («Sin posición en directo»): la fila y el estado no pueden contradecirse.
- **Recolocar lo que la persona mueve en cada dato nuevo** (revisor, #398 vuelta 4): `filaEntera` en cada `marcarFicha` devolvía la lista a la
  fila elegida mientras la persona bajaba. Se coloca al elegir o si cambia el estado, y nunca tras un desplazamiento suyo (`colocar`).
- **Probar lo flotante solo en la pestaña Mapa** (revisor, #419): la franja nueva se leía en Mapa y la tapaban «Seleccionar en el mapa» (Cerca),
  «Activar ubicación» a 900 px y los paneles. Lo que va encima del mapa se mide en las cinco pestañas a 360, 900 y 1280, con `elementFromPoint`
  (`comprobar_franja_grabacion`), no con una lista de botones.
- **Un arreglo de la ficha que no llega a Cerca** (revisor, #407): «Sin posición en directo» colgaba de `data-directo`, solo de la ficha. Un
  solo `seguimientoDeLi` para las dos filas; cada arreglo de la ficha se comprueba también en la píldora de Cerca, y al revés.
