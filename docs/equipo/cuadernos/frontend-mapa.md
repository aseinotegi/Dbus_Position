# Cuaderno de frontend-mapa

Zona: marcas y pilas de paradas, markercluster, burbujas de vehículos, trenes y vías, encuadre y zoom, ⌖.
Ficheros principales: `paradas.js`, `pilas.js`, `mapa.js` (rejillas), `buses.js`, `movimiento.js` (regla en
`docs/modelos/09-dibujo-del-movimiento.md`), `trenes.js`,
`vias.js`, `centrar.js`, `chincheta.js`, `capa.js` y, en lo que toca al mapa, `planifica.js` y `app.js` (zoom mínimo y límites).
Máximo 80 líneas: lo viejo se borra y lo repetido se junta. Leer también `comun.md`.

## Cambios recientes y por qué
- **El bus sigue por tiempo el plan del servidor** (#326, orden #334): con `via.plan` (servidor con `--plan-dibujo`)
  va al punto del plan de cada instante a 50 km/h como mucho, desde que llega la respuesta (`estado.recibido`; en la
  repetición, segundos /ritmo). Sin plan, la persecución de antes. La regla es la que simula el evaluador (ficha P2):
  cambiarla aquí obliga a cambiarla allí. Lógica pura en `actualizarAnim`/`avanzar`, probada con una «película» a
  60 fps en `TestPlanPorTiempo`; un repintado con el mismo `t0` no reinicia el plan.
- **Una cara por operador en las pilas** (#198): `carasPila` pinta primero una de cada operador y rellena hasta 3. El humo
  `comprobar_pilas_reales` recorre el árbol de markercluster (z15–z19) con las paradas reales.
- **Encuadre del viaje** (#209): zoom mínimo `ZOOM_MIN_VIAJE` (8) y sin límites durante el viaje; se reencuadra con cada
  cambio de tamaño de la hoja durante 2 s y cualquier gesto cancela lo pendiente.
- **Chincheta y ⌖ sin permiso** (#349): `chincheta.js` elige un punto solo con un toque de la persona, el arrastre de la chincheta o
  sus flechas; nunca `getCenter()` (prueba estática). Los gestos se leen en captura sobre el contenedor: un click en los panes no llega a
  Leaflet ni a las marcas (sin fichas, pilas ni popups); el nombre sale de `paradas.candidatosToque` (el mismo toque de 22 px).
  ⌖ (`crearBotonUbicacion`, centrar.js) lee `estado` cada 500 ms: píldora «Activar ubicación», nota con los pasos y ⌖ tachado.
- **Capa con Atrás** (#366): `capa.js` (`crearCapaAtras(clave, alAtras)`) lleva el historial de seguir un bus y de la chincheta con la
  regla del director (marca con id, «libre» al cerrar, nunca `back()`, un oyente en captura). Encima de otra capa abierta siempre apila:
  cerrar la chincheta con su botón deja un Atrás sin efecto y el siguiente cierra el seguimiento. Humo: `comprobar_capas_atras`.

## Trampas
- **`recordVideo` de Playwright graba en píxeles CSS** e ignora `deviceScaleFactor`: con DSF 2 el vídeo sale en un
  cuarto del fotograma. Para un vídeo nítido, viewport al doble con `zoom: 2` en el documento y lienzos medidos con
  `clientWidth` (`getBoundingClientRect` ya trae el zoom) (#326).
- **markercluster 1.5.3 animado y saltos de zoom** (#225, Q35): con `setView(..., { animate: false })` a otra zona,
  `_animationZoomIn` solo abre las burbujas del zoom anterior. No mete las marcas que ya iban sueltas fuera del encuadre
  de antes, y el `moveend` se ignora porque `_inZoomAnimation` sigue activo. En el móvil (`L.Browser.mobile`) no hay
  margen fuera de la pantalla que lo tape: en el ordenador no se ve. Las paradas ya van sin animar. Las burbujas de
  vehículos (`crearCluster`) siguen animadas: Q35 está abierto hasta tener un humo con buses parados.
- **Zoom mínimo animado** (#209): `setMinZoom` por debajo del zoom actual acerca con animación y, al terminar, deshace
  la vista que se haya puesto después. Orden al cerrar un viaje: primero el zoom mínimo (y las rejillas), luego la
  vista y por último los límites.
- **`maxBounds` corto** (#209): con la hoja encima, un viaje junto al borde de Gipuzkoa (Oñati a 390 px) no se podía
  subir a la parte visible. Mientras dura el viaje no hay límite.
- **Rejillas de markercluster y zoom mínimo** (#209): las rejillas se crean para los zooms desde el mínimo del momento
  en que el grupo entra al mapa. Si el mínimo cambia, hay que rehacerlas (`rehacerRejillas`, `mapa.js`): fuera del
  mapa y de una vez, sin `chunkedLoading`. Por trozos se perdían paradas (2180 → 385). Sin rehacerlas, alejar por
  debajo de z11 (viajes largos) rompía el grupo con un TypeError.
- **`getMinZoom` en `chunkProgress`** (#209): el aviso de fin de `chunkProgress` llega antes del último paso del trozo.
  Sacar el grupo del mapa ahí lanza un TypeError y pierde marcas. Hay que sacarlo después, con `setTimeout`, y nunca
  mientras `pendientes > 0`.
- **Humo con el mapa quieto** (#212): medir mientras anima da toques a 26 px; `esperar_mapa_quieto` y un solo `tap`.
- **Trenes sobre la vía** (#219): `trenEnVia` proyecta sobre lo dibujado del operador a ≤ 250 m. El GTFS y la vía OSM difieren
  hasta 200 m (Añorga) y 325 m (Hendaia); diagnóstico con `/api/plan/vias` y `/api/plan/linea` medidos con vias.js en Node.
- **Dos capas en una entrada** (#366): reutilizar la entrada «libre» aunque sea la de otra capa abierta juntaba seguimiento y chincheta,
  y el Atrás que cancela la chincheta cerraba también el seguimiento. Solo se reutiliza si ninguna otra capa abierta la ocupa.
- **Un toque no es un click cualquiera** (#349): tras arrastrar con el ratón llega un click (Leaflet lo filtra con `dragging.moved()`),
  y el toque que para la inercia no se mueve. La chincheta exige apoyar sin arrastre en curso, < 8 px y `moved()` falso; el pin
  arrastrado se suelta donde está el dedo más el desfase con que se cogió (un `setView` a mitad deja a Leaflet desorientado).
- **Pegar a la vía solo sobre lo dibujado** (#219): los enganches del grafo (hasta 120 m) no se dibujan; proyectar
  sobre ellos dejaba el tren en el aire. `pegarAVia` solo usa pares consecutivos de una misma línea.
- Tope de 400 líneas por módulo (test_frontal; `paradas.js` va justo): los comentarios largos se resumen.
- **«Operador» de una pila es `grupo`**, no `grupo + tipo`: Euskotren tren y bus contarían doble (#198).
- **Ficha abierta durante un zoom animado** (Q34, abierto): `_onZoomTransitionEnd` devuelve el mapa al destino del
  zoom y se pierde el recentrado de `abrirTarjeta`.

## Errores que no se repiten
- Mover en cada fotograma sin mirar quién consume `colocar()`: con plan, la burbuja recolocaba el bus 60 veces por
  segundo y markercluster rehacía las burbujas y recreaba los buses con el rumbo viejo (revisor, #341). En la burbuja,
  como mucho una colocación por respuesta; la prueba cuenta las colocaciones entre respuestas.
- Mover el icono de un vehículo y olvidar lo que se dibuja a su alrededor: al seguir un tren, el halo, «→ destino» y
  `/api/plan/tramo` salían de la posición de los datos, a 80–200 m del icono (revisor, #237). Todo lo que acompaña a
  un vehículo sale de su posición dibujada; buscar con `grep` quién usa `veh.lat`/`t.lat` antes de entregar.
- Culpar a Cerca de lo que pasa «tras Cerca» sin reproducir sin ese paso: #215 era el salto de zoom (#225).
- `history.back()` para cerrar un modo (#355, dos vueltas; seguir.js igual hasta #366): en Chromium se aplica tarde, después del
  `pushState` siguiente, y sacaba de la app. Toda capa nueva con Atrás usa `capa.js`; el arnés de Node modela el historial de Chromium y
  la prueba de verdad es el humo entrando desde otra página (`comprobar_historial_chincheta`, `comprobar_capas_atras`).
- Probar el mapa solo a 1280 px (markercluster cambia en el móvil: humo a 390 px con `humo/paradas-donostia.json`, #225).
- Probar una función del humo con un guion propio que la importa: estaba tras `if __name__` y la CI cayó (#355). Antes del push,
  `humo.py` de verdad o, como mínimo, comprobar que el bloque nuevo va antes del `if __name__`.
- Pilas solo con casos inventados: #198 solo salía con las paradas reales, en todo el árbol (`_topClusterLevel`). Y sus capas
  bajo las vías (pane 450) cortaban los glifos: el humo compara los z-index (#197).
- Reencuadrar después de un gesto de la persona: lo que mueve la app no cuenta como gesto, y cualquier otro movimiento
  cancela los reencuadres pendientes (#209).
