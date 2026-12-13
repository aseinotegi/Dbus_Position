# Cuaderno de frontend-mapa

Zona: marcas y pilas de paradas, markercluster, burbujas de vehículos, trenes y vías, encuadre y zoom, ⌖.
Ficheros principales: `paradas.js`, `pilas.js`, `mapa.js` (rejillas), `buses.js`, `movimiento.js`, `trenes.js`,
`vias.js`, `centrar.js` y, en lo que toca al mapa, `planifica.js` y `app.js` (zoom mínimo y límites).
Máximo 80 líneas: lo viejo se borra y lo repetido se junta. Leer también `comun.md`.

## Cambios recientes y por qué
- **Todas las paradas al volver al mapa** (#225, v0.77.2): el grupo de paradas va con `animate: false`. Animado, acercar
  saltando a otra zona dejaba sin pintar casi la mitad de las paradas en el móvil (Urbieta 9/16).
- **El viaje, solo en el mapa** (#218, v0.77.1): con `#mapa.planificando` se ocultan los panes `overlay`, `tramos`,
  `bidegorris` y `lineaSel`. Los tramos de Renfe y Euskotren hasta su próxima estación se veían encima del viaje.
- **Encuadre del viaje** (#209, v0.77.0): el zoom mínimo baja hasta `ZOOM_MIN_VIAJE` (8) y se quitan los límites de
  Gipuzkoa mientras dura el viaje. El encuadre se repite con cada cambio real de tamaño de la hoja durante 2 s.
  Cualquier gesto cancela los reencuadres pendientes.
- **Pilas con la cara de cada operador** (#197, v0.75.2): caras de 24 px separadas ±10 px (en triángulo si son 3 o
  más). Van en `markerPane` (600), por encima de las vías (590) y por debajo de los buses.
- **Un solo grupo de paradas** (#173, v0.71.0): sustituye a los seis clústeres por operador. Radio de 24 px, sin zoom
  ni abanico al tocar; las estaciones entran en el grupo desde z15. El toque va a la marca más cercana al dedo
  (`paradaDelToque`, ≤ 22 px).
- **Trenes sobre su vía** (#219 en curso; parte del servidor en #222): se quitan los saltos atrás de diez trazados GTFS
  de Euskotren y la capa de vías llega a Hendaia, Ermua y Traña.

## Trampas
- **markercluster 1.5.3 animado y saltos de zoom** (#225, Q35): con `setView(..., { animate: false })` a otra zona,
  `_animationZoomIn` solo abre las burbujas del zoom anterior. No mete las marcas que ya iban sueltas fuera del encuadre
  de antes, y el `moveend` se ignora porque `_inZoomAnimation` sigue activo. En el móvil (`L.Browser.mobile`) no hay
  margen fuera de la pantalla que lo tape: en el ordenador no se ve. Las paradas ya van sin animar. Las burbujas de
  vehículos (`crearCluster`) siguen animadas: Q35 está abierto hasta tener un humo con buses parados.
- **Encuadre con temporizador fijo** (#209): con carga falla 3 de cada 10 veces. Esperar a un evento (ResizeObserver,
  `zoomend`, fin de la transición) o a un estado comprobable, nunca a un `setTimeout` de N ms.
- **Zoom mínimo animado** (#209): `setMinZoom` por debajo del zoom actual acerca con animación y, al terminar, deshace
  la vista que se haya puesto después. Orden al cerrar un viaje: primero el zoom mínimo (y las rejillas), luego la
  vista y por último los límites.
- **`maxBounds` corto** (#209): con la hoja encima, un viaje junto al borde de Gipuzkoa (Oñati a 390 px) no se podía
  subir a la parte visible. Mientras dura el viaje no hay límite.
- **Rejillas de markercluster y zoom mínimo** (#209): las rejillas se crean para los zooms desde el mínimo del momento
  en que el grupo entra al mapa. Si el mínimo cambia, hay que rehacerlas (`rehacerRejillas`, `mapa.js`): fuera del
  mapa y de una vez, sin `chunkedLoading`. Por trozos se perdían paradas (2180 → 385).
- **`getMinZoom` en `chunkProgress`** (#209): el aviso de fin de `chunkProgress` llega antes del último paso del trozo.
  Sacar el grupo del mapa ahí lanza un TypeError y pierde marcas. Hay que sacarlo después, con `setTimeout`, y nunca
  mientras `pendientes > 0`.
- **markercluster por debajo de zoom 11** (#209): al alejar más allá del mínimo de siempre (viajes largos) las
  rejillas no existían y el grupo se rompía. Lo resuelven las rejillas rehechas al cambiar el mínimo.
- **Humo con el mapa quieto** (#212): medir una marca mientras el mapa aún anima (zoom, deslizamiento de markercluster)
  da toques a 26 px. Llamar a `esperar_mapa_quieto` antes de medir y tocar con un solo `tap` de Playwright.
- **Trazado GTFS frente a vía OSM** (#219, #222): el tren estimado y su `hacia_siguiente` van sobre el trazado GTFS
  del operador. La vía que se dibuja es otra geometría (OSM, discontinua en túneles), y pueden separarse 100–200 m
  (Herrera–Altza–Pasai Antxo). Algunos trazados GTFS llevan vía vieja pegada y saltan 2 km hacia atrás. Nunca
  inventar: si no hay vía cerca, el tren va en su posición y sin tramo.
- **Ficha abierta durante un zoom animado** (Q34): `_onZoomTransitionEnd` devuelve el mapa al destino del zoom y se
  pierde el recentrado de `abrirTarjeta`.
- `paradas.js` tiene un tope de 400 líneas (test_frontal): los comentarios largos se resumen.

## Errores que no se repiten
- Dar por hecho que lo que pasa «tras Cerca» es culpa de Cerca: hay que reproducir sin el paso sospechoso. #215 era el
  salto de zoom y pasaba igual sin Cerca (#225).
- Probar el mapa solo a 1280 px: markercluster se comporta distinto en el móvil. El humo del mapa va siempre a 390 px
  con las paradas reales (`humo/paradas-donostia.json`) (#225).
- Las capas de la pila en el pane `paradas` (450), por debajo de las vías: la vía cortaba los glifos. El humo compara
  ahora los z-index de las capas (#197).
- Los tramos de tren encima de un viaje porque la atenuación no cubría su pane: al ocultar capas, revisar todos los
  panes propios (`PANES` en `mapa.js`) (#218).
- Reencuadrar después de un gesto de la persona: lo que mueve la app no cuenta como gesto, y cualquier otro movimiento
  cancela los reencuadres pendientes (#209).
