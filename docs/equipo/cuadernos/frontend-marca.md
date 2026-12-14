# Cuaderno de frontend-marca

Zona: nombre, lema, logo e iconos de la app (Garaiz). Ficheros: `marca.js`, `marca/` (retocados y PNG generados),
`marca/originales/` (del director, no se tocan), `humo/generar_marca.py`, la cabecera de `index.html` (título,
metaetiquetas, iconos) y `manifest.webmanifest`. Máximo 80 líneas. Leer también `comun.md`.

## Cambios recientes y por qué
- **Garaiz visible** (#268, parte de #265, orden #272): «Gipuzkoa mugituz» se parecía a una iniciativa de la
  Diputación. Nombre, lema A («Bus, tren y bici de Gipuzkoa, en tiempo real»), logo, favicon, iconos de instalar,
  maskable e imagen al compartir. Lo de dentro (dominio, identificador, servicios, claves de localStorage) no cambia.
- **Un solo sitio para la marca**: `marca.js` (nombre, territorio, lema, rutas). index.html y el manifiesto repiten lo
  que se lee antes del JS; `TestMarcaGaraiz` exige que digan lo mismo. El título y el lema de Información se ponen en
  el idioma elegido con `aplicarMarca` (index.html los trae en castellano).
- **Retoque (a)**: la aguja y el punto iban en un trazado con `evenodd` (el solape quedaba hueco) y un tercer trazado
  repetía el círculo para taparlo: al ampliar se veía la costura. Ahora es un solo contorno (unión exacta: los lados
  de la aguja cortan el círculo en 62,6754 39,9934 y 67,4754 46,3934). Lo demás, idéntico a los originales (lo
  comprueba la prueba trazado a trazado).

## Trampas
- **La app no tiene modo oscuro**: cabecera e Información son blancas aunque el sistema esté oscuro. Cambiar el logo
  por `prefers-color-scheme` dejaría letras blancas sobre blanco. La versión `-oscuro` va donde el fondo es oscuro
  (imagen al compartir). Si un día hay modo oscuro, la prueba obliga a usar la versión oscura.
- **og:image con dirección absoluta** (WhatsApp y Telegram no resuelven relativas): hoy `transporte.andersein.com`.
  Al cambiar de dominio (#265) hay que cambiarla; está en index.html, no en marca.js.
- **Maskable**: la zona segura es un círculo de radio 40 % del lado. El símbolo llega a 64,7/120 del centro, así que
  va a escala 0,727. El generador lo mide; no poner la escala a ojo.
- **PNG**: se generan con `humo/generar_marca.py` (Chromium); los PNG del zip del director, solo como referencia.
- **La prueba «falla antes»** solo admite aserciones: un `read_text` de un fichero que aún no existe da error, no
  fallo. Comprobar su existencia con `assertTrue(... .is_file())` en `setUp`.
- **A 16 px** la aguja se queda en una mancha azul; la «g» se lee. A 32 y 60 px se ve el reloj. Lo decide el director.

## Errores que no se repiten
- (ninguno todavía)
