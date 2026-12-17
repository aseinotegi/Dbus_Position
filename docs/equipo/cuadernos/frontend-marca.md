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
- **Cabecera, vuelta del director (14/12, PR #273)**: escalar el logo entero dejaba «gipuzkoa» en ~5 px de letra.
  Ahora `garaiz.svg` (los 8 trazados del símbolo y «garaiz», idénticos, sin el del rótulo; viewBox recortado
  `15 1 371 116`) y «gipuzkoa» en texto HTML (13 px; 15 px desde 900 px) que pone `aplicarMarca` desde `MARCA.territorio`.
  `.marca` es `role="img"` con «Garaiz – Gipuzkoa» y las imágenes con `alt=""`: se anuncia una vez.
  Tamaño con `--u` (px por unidad del dibujo): «garaiz» ≥ lo que medía «gipuzkoa» antes (110,5 px móvil, 130 px a 900+).
  Cabecera con 12 px de margen hasta 400 px; 340–359 px a `--u` .38; menos de 340 px, solo el símbolo.
- **Maskable** al 89 % del radio seguro (antes 98 %: la «g» rozaba abajo a la izquierda). **Favicon de 16 px**:
  `app-16.svg`, la «g» sin aguja y con el punto agrandado a r 15 (4×4 px; con r 7,5 eran 2×2 y el director lo pidió
  mayor; 3×3 no queda centrado porque el centro cae a 6,27 px); sin `<link rel="icon">` SVG, que el navegador
  usaría a todos los tamaños.

## Trampas
- **La app no tiene modo oscuro**: cabecera e Información son blancas aunque el sistema esté oscuro. Cambiar el logo
  por `prefers-color-scheme` dejaría letras blancas sobre blanco. La versión `-oscuro` va donde el fondo es oscuro
  (imagen al compartir). Si un día hay modo oscuro, la prueba obliga a usar la versión oscura.
- **Dirección oficial** (#275): `https://gipuzkoa.garaiz.eus/`, en `DIRECCIONES` de marca.js (por territorio). index.html
  la repite en canonical, og:url y og:image (absolutas: WhatsApp y Telegram no resuelven relativas) y la prueba exige
  que coincidan. La dirección anterior sigue sirviendo la app sin redirigir ni avisar (eso es #274). El manifiesto,
  siempre con rutas relativas, para instalar en las dos.
- **Enlaces que se comparten** con `baseCompartir(location)`: la oficial, salvo en http (servidor de desarrollo, humo),
  donde tiene que abrirse en el mismo sitio. En la app de Capacitor (https://localhost, capacitor://) también la oficial.
- **Maskable**: la zona segura es un círculo de radio 40 % del lado. «Dentro» no basta: con 0,98 del radio el borde
  suavizado ya tocaba. Se mide el PNG (píxel más lejano distinto del verde) y se deja ≤ 92 % (`HOLGURA` del generador).
- **PNG**: se generan con `humo/generar_marca.py` (Chromium); los PNG del zip del director, solo como referencia.
- **La prueba «falla antes»** solo admite aserciones: un `read_text` de un fichero que aún no existe da error, no
  fallo. Comprobar su existencia con `assertTrue(... .is_file())` en `setUp`.
- **Cabecera estrecha**: en euskera «EU ▾ / Denak ▾» deja menos sitio; medir a 340, 360 y 390 px en es, eu y en antes
  de tocar `--u` o el margen. El humo (`comprobar_idioma_cabecera`) mira que el territorio se lea y no choque.
- **Un favicon SVG gana a los PNG** en Chrome y Firefox a cualquier tamaño: si hay versión por tamaños, solo PNG.

## Errores que no se repiten
- El lema de Información quedó a 3–4 px de la fila de idiomas (probador, #273): `.vista-info p { margin: 0 }` gana a
  `.info-lema`. Para dar margen a un `p` de Información, la regla con `.vista-info` delante (arreglado en #278).
- Escalar un logo con dos líneas de texto a la altura de la cabecera: la segunda queda ilegible. Medir la letra
  resultante en px antes de entregar (#273, vuelta del director).
