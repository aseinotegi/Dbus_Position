/* Los pasos para dar el permiso de ubicación (#425): cada sitio los tiene en otro lugar. La app de Android o de iOS (Capacitor), sus
   ajustes; en el navegador, según cuál. Safari de iOS no tiene candado en la barra: su menú «aA». Chrome y Firefox de iOS piden el
   permiso como apps, en los ajustes de iOS. Chrome de Android, su menú «⋮». Los demás (el ordenador), el icono junto a la dirección. */

// 'ios-safari' | 'ios-app' (con `app`: Chrome, Firefox, Edge…) | 'android-chrome' | 'otro'. `toques`: navigator.maxTouchPoints (el iPad
// con iPadOS se presenta como un Mac: Macintosh con pantalla táctil)
export function navegadorWeb(ua = '', toques = 0) {
  const ios = /iPhone|iPad|iPod/.test(ua) || (/Macintosh/.test(ua) && toques > 1);
  if (ios) {
    const app = [['CriOS', 'Chrome'], ['FxiOS', 'Firefox'], ['EdgiOS', 'Edge'], ['OPiOS', 'Opera']].find(([marca]) => ua.includes(marca));
    return app ? { tipo: 'ios-app', app: app[1] } : { tipo: 'ios-safari' };       // las vistas web de otras apps, como Safari
  }
  if (/Android/.test(ua) && /Chrome\//.test(ua) && !/EdgA|OPR|SamsungBrowser|Firefox|; wv\)/.test(ua)) return { tipo: 'android-chrome' };
  return { tipo: 'otro' };
}

// El navegador de ahora (lo puro arriba; esto solo lee navigator)
export const navegadorActual = () => navegadorWeb(globalThis.navigator?.userAgent || '', globalThis.navigator?.maxTouchPoints || 0);

// `plataforma`: 'android' | 'ios' (la app) | 'web'; `nav`: lo que da navegadorWeb
export function pasosAjustes(plataforma, nav = { tipo: 'otro' }) {
  if (plataforma === 'android') return t('Ajustes › Aplicaciones › Garaiz › Permisos › Ubicación');
  if (plataforma === 'ios') return t('Ajustes › Privacidad y seguridad › Localización › Garaiz');
  if (nav.tipo === 'ios-safari') return t('aA › Ajustes del sitio web › Ubicación › Permitir. Si no funciona: Ajustes › Privacidad y seguridad › Localización › Sitios web de Safari');
  if (nav.tipo === 'ios-app') return t('Ajustes › Privacidad y seguridad › Localización › {app}', { app: nav.app });
  if (nav.tipo === 'android-chrome') return t('⋮ › Configuración › Configuración de sitios › Ubicación');
  return t('Icono a la izquierda de la dirección › Ubicación › Permitir');
}
