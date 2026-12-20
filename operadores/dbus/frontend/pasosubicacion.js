/* Los pasos para dar el permiso de ubicación (#425): cada sitio los tiene en otro lugar. La app de Android o de iOS (Capacitor), sus
   ajustes; en el navegador, según cuál. Safari de iOS no tiene candado en la barra: su menú «aA» (en iOS 26, dentro de «⋯», como en #417). Chrome y Firefox de iOS piden el
   permiso como apps, en los ajustes de iOS. Chrome de Android, su menú «⋮». Los demás (el ordenador), el icono junto a la dirección. */

// 'ios-safari' | 'ios-app' (con `app`: Chrome, Firefox, Edge…) | 'mac-safari' | 'android-chrome' | 'otro'. `toques`: navigator.maxTouchPoints (el iPad
// con iPadOS se presenta como un Mac: Macintosh con pantalla táctil)
export function navegadorWeb(ua = '', toques = 0) {
  const ios = /iPhone|iPad|iPod/.test(ua) || (/Macintosh/.test(ua) && toques > 1);
  if (ios) {
    const app = [['CriOS', 'Chrome'], ['FxiOS', 'Firefox'], ['EdgiOS', 'Edge'], ['OPiOS', 'Opera']].find(([marca]) => ua.includes(marca));
    return app ? { tipo: 'ios-app', app: app[1] } : { tipo: 'ios-safari' };       // las vistas web de otras apps, como Safari
  }
  // Safari de Mac no tiene icono junto a la dirección: su menú Safari › Ajustes (revisor de #442)
  if (/Macintosh/.test(ua) && /Version\/[\d.]+ Safari\//.test(ua) && !/Chrome|CriOS|Firefox|FxiOS|Edg|OPR/.test(ua)) return { tipo: 'mac-safari' };
  if (/Android/.test(ua) && /Chrome\//.test(ua) && !/EdgA|OPR|SamsungBrowser|Firefox|; wv\)/.test(ua)) return { tipo: 'android-chrome' };
  return { tipo: 'otro' };
}

// El navegador de ahora (lo puro arriba; esto solo lee navigator)
export const navegadorActual = () => navegadorWeb(globalThis.navigator?.userAgent || '', globalThis.navigator?.maxTouchPoints || 0);

// `plataforma`: 'android' | 'ios' (la app) | 'web'; `nav`: lo que da navegadorWeb
export function pasosAjustes(plataforma, nav = { tipo: 'otro' }) {
  if (plataforma === 'android') return t('Ajustes › Aplicaciones › Garaiz › Permisos › Ubicación');
  if (plataforma === 'ios') return t('Ajustes › Privacidad y seguridad › Localización › Garaiz');
  if (nav.tipo === 'ios-safari') return t('aA › Ajustes del sitio web › Ubicación › Permitir (si no ves aA, abre antes el menú ⋯). Si no funciona, Ajustes › Privacidad y seguridad › Localización › Sitios web de Safari');
  if (nav.tipo === 'ios-app') return t('Ajustes › Privacidad y seguridad › Localización › {app}', { app: nav.app });
  if (nav.tipo === 'mac-safari') return t('Safari › Ajustes › Sitios web › Ubicación › Permitir');
  if (nav.tipo === 'android-chrome') return t('⋮ › Configuración › Configuración de sitios › Ubicación › Bloqueados › este sitio › Permitir');
  return t('Icono a la izquierda de la dirección › Ubicación › Permitir');
}

// Los pasos de aquí: la app de Android o de iOS (Capacitor) o el navegador en que se abre. Los usan la nota de ⌖ (centrar.js) y el aviso de
// la hoja de Cerca (#446: un solo aviso, el de la hoja, con estos mismos pasos)
const plataformaActual = () => { const c = globalThis.Capacitor; return c?.isNativePlatform?.() ? c.getPlatform?.() : 'web'; };
export const pasosDeAqui = () => pasosAjustes(plataformaActual(), navegadorActual());
