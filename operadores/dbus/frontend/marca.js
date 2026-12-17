/* Marca (#265, #268): nombre, territorio, lema y logos, en un solo sitio. Otro territorio u otro nombre se cambian aquí.
   index.html y manifest.webmanifest repiten lo que se lee antes del JS (título, metaetiquetas, iconos, vista previa al
   compartir) y tests/operadores/dbus/test_frontal.py comprueba que dicen lo mismo que este módulo.
   - El lema es la clave de i18n.js: su traducción está en los diccionarios de euskera e inglés.
   - Versión clara del logo en fondo claro (cabecera e Información, blancas siempre: la app no tiene modo oscuro);
     la oscura en fondo oscuro (la imagen al compartir, sobre el verde #003F40).
   - Cabecera (#268, director 14/12): el símbolo y «garaiz» del dibujo (garaiz.svg, los mismos trazados sin el rótulo
     «gipuzkoa») y el territorio como texto, legible en el móvil. Se anuncia una vez: «Garaiz – Gipuzkoa».
   - Favicon de 16 px: la «g» con el punto, sin la aguja y con el punto agrandado a 4×4 px (app-16.svg); de 32 px en
     adelante, app.svg con la aguja.
   - Dirección oficial de cada territorio (#275): la que la app da de sí misma (enlace e imagen al compartir, dirección
     canónica, enlaces de Tus líneas). La anterior sigue sirviendo la app igual, sin redirigir (#274).
   - Los originales del director, sin tocar, están en marca/originales/; los de aquí llevan el retoque (a) de #268. */
export const MARCA = Object.freeze({
  nombre: 'Garaiz',
  territorio: 'Gipuzkoa',
  lema: 'Bus, tren y bici de Gipuzkoa, en tiempo real',
  logo: 'marca/garaiz-gipuzkoa.svg',
  logoCabecera: 'marca/garaiz.svg',
  logoOscuro: 'marca/garaiz-gipuzkoa-oscuro.svg',
  simbolo: 'marca/simbolo.svg',
  icono: 'marca/app.svg',
  icono16: 'marca/app-16.svg',
  compartir: 'marca/compartir.png',
});

/* Dirección oficial por territorio (#275). index.html repite la de este territorio en og:url, og:image y canonical */
export const DIRECCIONES = Object.freeze({
  Gipuzkoa: 'https://gipuzkoa.garaiz.eus/',
});
export const direccionOficial = DIRECCIONES[MARCA.territorio];

/* Base de los enlaces que se comparten: la dirección oficial, salvo en un servidor de desarrollo (http), donde el enlace
   tiene que abrirse en el mismo sitio. En la app instalada (https://localhost, capacitor://) también la oficial */
export const baseCompartir = (loc) => (loc.protocol === 'http:' ? loc.origin + loc.pathname : direccionOficial);

export const nombreLogo = `${MARCA.nombre} – ${MARCA.territorio}`;

export const tituloPagina = (traducir) => `${MARCA.nombre} · ${traducir(MARCA.lema)}`;

/* Título de la pestaña y lema de Información en el idioma elegido (index.html los trae en castellano); territorio y nombre
   accesible del logo de la cabecera */
export function aplicarMarca(doc, traducir) {
  doc.title = tituloPagina(traducir);
  const logo = doc.querySelector('.cabecera .marca'), territorio = doc.querySelector('.marca-territorio');
  if (logo) logo.setAttribute('aria-label', nombreLogo);
  if (territorio) territorio.textContent = MARCA.territorio;
  const lema = doc.querySelector('#info-lema');
  if (lema) lema.textContent = traducir(MARCA.lema);
}
