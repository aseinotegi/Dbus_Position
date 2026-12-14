/* Marca (#265, #268): nombre, territorio, lema y logos, en un solo sitio. Otro territorio u otro nombre se cambian aquí.
   index.html y manifest.webmanifest repiten lo que se lee antes del JS (título, metaetiquetas, iconos, vista previa al
   compartir) y tests/operadores/dbus/test_frontal.py comprueba que dicen lo mismo que este módulo.
   - El lema es la clave de i18n.js: su traducción está en los diccionarios de euskera e inglés.
   - Versión clara del logo en fondo claro (cabecera e Información, blancas siempre: la app no tiene modo oscuro);
     la oscura en fondo oscuro (la imagen al compartir, sobre el verde #003F40).
   - Los originales del director, sin tocar, están en marca/originales/; los de aquí llevan el retoque (a) de #268. */
export const MARCA = Object.freeze({
  nombre: 'Garaiz',
  territorio: 'Gipuzkoa',
  lema: 'Bus, tren y bici de Gipuzkoa, en tiempo real',
  logo: 'marca/garaiz-gipuzkoa.svg',
  logoOscuro: 'marca/garaiz-gipuzkoa-oscuro.svg',
  simbolo: 'marca/simbolo.svg',
  icono: 'marca/app.svg',
  compartir: 'marca/compartir.png',
});

export const tituloPagina = (traducir) => `${MARCA.nombre} · ${traducir(MARCA.lema)}`;

/* Título de la pestaña y lema de Información en el idioma elegido (index.html los trae en castellano) */
export function aplicarMarca(doc, traducir) {
  doc.title = tituloPagina(traducir);
  const lema = doc.querySelector('#info-lema');
  if (lema) lema.textContent = traducir(MARCA.lema);
}
