# Frontend: guía corta

La app es JavaScript sin compilar: módulos ES que el navegador carga tal cual desde `index.html`
(`<script type="module" src="app.js">`, tras `i18n.js` (con sus diccionarios `i18n-eu.js` e `i18n-en.js`, cargados antes), que publica `t()`, `tn()` e `idioma` como globales).

## Mapa de módulos

`app.js` solo crea el estado y el mapa, crea cada módulo y los enlaza entre sí. No tiene lógica propia.

| Módulo | Qué es | Importa |
| --- | --- | --- |
| `util.js`, `estado.js`, `informacion.js`, `hoja.js` | funciones puras; estado inicial; pestaña Información; hoja de abajo y pestañas de la app | nada (`informacion.js`: `marca.js`) |
| `marca.js` | nombre, territorio, lema y logos de Garaiz (#265, #268): otro territorio u otro nombre se cambian aquí; título de la pestaña y lema de Información en el idioma elegido | nada |
| `mapa.js`, `datos.js`, `movimiento.js`, `vias.js`, `horarios.js`, `trazados.js` | mapa de Leaflet; carga de /api/datos; movimiento por el recorrido; vías; horarios; recorridos de Dbus | `util.js` |
| `carga.js` | estados de carga y de error de Cerca y Líneas (#140): esqueleto, clase de fallo (sin conexión, servidor, 429 con Retry-After), nota con «Reintentar», reintentos con espera creciente y tope, y la carga de las paradas de todos los operadores | nada |
| `centrar.js` | centrar un punto en la parte del mapa que se ve (sin cabecera, barra ni hojas) y el pulso de tu punto (#205) | nada |
| `buses.js` | dibujo de los autobuses | `util.js`, `movimiento.js` |
| `trenes.js` | trenes de Renfe y Euskotren | `util.js`, `buses.js`, `vias.js` |
| `paradas.js` | transportes (`GRUPOS`), iconos y tarjetas de parada; un único grupo de marcas que junta en «pilas» las paradas a 24 px | `util.js`, `carga.js` |
| `pilas.js` | la lista de una pila (una tarjeta por parada: estrella y 2 salidas) | `util.js`, `paradas.js` |
| `salidas.js` | textos y avisos de salidas (puro) | `util.js`, `paradas.js` |
| `cerca.js`, `bienvenida.js`, `operadores.js` | pestaña Cerca (desde tu ubicación o desde un lugar elegido, que nunca va en `estado.yo`); primera pregunta (al arrancar, sin esperar a los datos: #282); menú de transportes y selector de líneas | `util.js`, `paradas.js`, `centrar.js` (`cerca.js`, también `carga.js`) |
| `tusparadas.js` | «Tus paradas»: estrella en las paradas y, en Favoritos, su próxima salida (guardado en el móvil; la ★ de Favoritos quita con «Deshacer») | `util.js`, `paradas.js`, `cerca.js`, `favoritas.js`, `favoritos.js` |
| `favoritos.js` | pestaña Favoritos: qué se enseña (vacío total o parcial) y el aviso de una sola vez | `util.js` |
| `bici.js` | bidegorris y estaciones de dBizi | `util.js`, `paradas.js`, `salidas.js` |
| `seguimiento.js` | «Seguimiento» de un viaje: vehículo, halo y recorrido con flechas hasta una parada (Tus paradas, Cerca) | `util.js`, `salidas.js` |
| `seguir.js` | «Seguir este bus»: tocar una fila de salida deja solo ese viaje en el mapa, con una píldora sobre la hoja recogida (Cerca, Favoritos) | `salidas.js`, `seguimiento.js` |
| `lineasmapa.js`, `favoritas.js` | Tus líneas en el mapa, favoritas, «Tus líneas» (en Favoritos) y «Viendo en el mapa» (en Líneas) | `util.js`, `salidas.js`, `seguimiento.js`, `favoritos.js` |
| `lineas.js` | pestaña Líneas y ficha | `util.js`, `paradas.js`, `salidas.js`, `horarios.js`, `carga.js` |
| `viaje.js` | lo puro de «¿A dónde vas?» (#203): momento pedido (Ahora, +30 min, +1 h, día y hora; una hora pasada salta a mañana), madrugada (24:21 → 00:21 «(+1 día)»), filas, detalle y nota honesta | `util.js`, `salidas.js`, `horarios.js` |
| `buscalugar.js` | buscador de lugares (/api/plan/lugares): sugerencias bajo el campo, recuento para el lector; el mismo campo que pide A9-2 (#177) | `util.js`, `paradas.js` |
| `planifica.js` | «¿A dónde vas?» arriba en Cerca: destino, «Desde» sin ubicación, «Cuándo», opciones y su dibujo; aparta la lista y las marcas de Cerca mientras hay un viaje. No lo importa `app.js`: usa lo que este publica en `window` | `buscalugar.js`, `cerca.js`, `horarios.js`, `viaje.js` |
| `app.js` | arranque y enlace | todos los anteriores salvo `planifica.js` |

Los módulos no se importan entre sí para hablarse: reciben lo que necesitan por parámetro (`crearX({ estado, L, mapa, fuera })`)
y lo que se crea después se pide con funciones (`fuera.cargarLineas()`), así no hay ciclos. Cada `crearX` devuelve sus funciones.

## Reglas

- **Tamaño**: un módulo no pasa de 400 líneas; `app.js` no pasa de 300 (hoy ~265). Si crece, se parte por tema.
  `test_modulos_sin_ciclos_de_imports_y_cortos` lo exige.
- **Lo puro, aparte y probado con Node**: lo que no necesita DOM ni Leaflet (formatos, orden, filtros, decisiones) va como
  función exportada arriba del módulo y tiene prueba en `tests/operadores/dbus/test_frontal.py` (guion de Node, sin navegador).
  Un arreglo lleva una prueba que falla antes de arreglar.
- **Imports relativos y con extensión** (`./util.js`), **sin importmap ni especificadores desnudos**: Safari/iOS < 16.4 deja la
  app en blanco. **Sin ciclos.**
- **Textos siempre por i18n**: todo texto visible o accesible pasa por `t('…')`/`tn(…)` y tiene clave en castellano en `i18n-eu.js` e `i18n-en.js`,
  euskera e inglés (el euskera queda pendiente de revisión humana). Interfaz minimalista: solo los textos imprescindibles.
- **Accesibilidad**: contraste, objetivos táctiles grandes, `aria-*` y texto grande.
- **Humo antes de cada push** (Chromium sin cabeza, API simulada): `python operadores/dbus/frontend/humo/humo.py --lengua es|eu|en [--con-ubicacion] [--modo todos|directo|simulacion]`
  (instrucciones de instalación en la cabecera del fichero). Si lo que cambias no se ejerce, amplía la fixture en `humo.py`.
- **Marcas de parada con paradas reales** (#190, en el humo `es` de la CI, a 390 y 1280 px y zooms 13 a 17 en Intxaurrondo, Atotxa y Loiola, con `humo/paradas-intxaurrondo.json`): cada marca tiene su icono centrado en el círculo (±1 px), entero dentro y sin que el disco de detrás de una pila lo tape; ningún círculo sin icono.
- **Medir solapes de paradas** (manual, sin red, no es de la CI): `python operadores/dbus/frontend/humo/medir_solapes.py` (uso y definiciones en su cabecera;
  `--frontend` apunta a otra copia, p. ej. el main de antes, para comparar). Usa `humo/paradas-donostia.json`.
- **No tocar contratos de la API** desde aquí: un dato nuevo se pide a backend.
- **Marca** (#268): los vectoriales originales del director, sin tocar, están en `marca/originales/` (con los de Bizkaia, aún sin usar); en `marca/`, los retocados (aguja y punto en un solo trazado) y los PNG que salen de ellos con `humo/generar_marca.py`.

## Añadir un módulo

1. Crea `nombre.js` con `export function crearNombre({ …dependencias, fuera })`; sin variables globales de nivel superior
   (el arnés de pruebas junta los módulos en un mismo ámbito: dos `const $` en el nivel superior chocan).
2. Impórtalo en `app.js`, créalo donde ya existan sus dependencias y pásale lo posterior como `() => …`.
3. Añade su nombre a las listas de `tests/operadores/dbus/test_frontal.py` (`MODULOS_R1`, imports relativos, arnés de `app.js`,
   ciclos) y pruebas de lo puro; sube `MINIMO_PRUEBAS` en `tests/verificar.py`.
4. Amplía la fixture del humo si el módulo pinta algo nuevo.

El versionado es automático: el servidor añade `?v=<huella>` a `index.html` y a cada import relativo; no se escribe a mano.
