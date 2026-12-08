# Competencia

Qué hacen las otras apps de transporte del País Vasco, qué podemos aprender y dónde les ganamos. Se revisa cuando
aparece una app nueva o una de estas cambia. Análisis hecho desde fuera (web pública, tiendas, lo que pide el
navegador), **sin copiar código, textos ni datos**: todas son «todos los derechos reservados» y aquí solo se toman
ideas. Las oportunidades que salen de aquí están en [oportunidades.md](oportunidades.md) (bloque «Competencia»).

Última revisión: 8/12/2026 (v0.60.1).

## Resumen

| | **Euskadi Go** | **Rutalo** | **Bide+** | **gipuzkoa mugituz** (nosotros) |
| --- | --- | --- | --- | --- |
| Quién | Wekele Ltd (estudio, Reino Unido) | Quoders Mobile (David Guerrero) | Yeray Garrido (independiente) | Ander Sein Otegui |
| Desde / tracción | 2013 · 657.000+ descargas (con Bilbao Go) · 4,8 Play / 4,3 App Store | 2026 · «10+» descargas en Play | 2026 · web, Ko-fi | 2026 · web |
| Formato | App nativa (iOS/Android) | App nativa (iOS/Android) | Web instalable (PWA), PHP + JS | Web instalable, Python + JS |
| Modelo | Gratis con banner | Gratis, sin anuncios | Gratis, donaciones | Gratis, sin anuncios |
| Alcance | Euskadi (16 servicios, 427 líneas) | Bilbao, Donostia, Vitoria, Madrid, Barcelona | Euskal Herria, 16 redes (con Navarra e Iparralde) | Gipuzkoa a fondo |
| Idiomas | es, eu, en, ca, gl, fr; texto grande | es, eu, en | es, eu | es, eu, en (v0.63.0); texto grande (v0.63.0) |
| **Dbus en directo** | La previsión de Dbus | La previsión de Dbus | La previsión de Dbus («sin limitaciones conocidas»); a ratos «sin directo» | **Previsión propia**: error medio 1:18 frente a 3:08 de Dbus |
| Posición del bus en el mapa | No (mapa de red y planos) | Vehículos que vienen | Sí (algoritmo propio en Bizkaibus) | Sí, calculada entre GPS |
| Urbanos de Gipuzkoa | No aparecen en su web | Irun, Errenteria, Hernani, Zarautz, Eibar, Arrasate, Oñati | Lurraldebus | Todos los de Moveuskadi |
| Bici (dBizi) y bidegorris | No | No en Donostia (BiciMAD, Bicing) | No | **Sí** |
| Etiqueta del origen de la hora | «En directo» / «Con retraso» / «Programado» | — | — | «en directo» / «+N min» / «horario» (v0.61.0) |
| Avisos de incidencias | Sí | Sí, por operador | Sí, con push | Sí desde v0.62.0 (Dbus y Renfe; sin push) |
| Aviso «llega tu bus» | — | Sí | Sí (Web Push) | **No** |
| Sin conexión | No (necesita internet) | Sí: horarios, paradas y rutas en el móvil | Sí: datos por red en el service worker | **No** |
| Planificador | Con transbordos, cualquier día | Puerta a puerta, en el móvil | En el móvil (WebAssembly) | En el servidor |
| Medición publicada | No | No | Sí: informe con DOI en Zenodo | Panel privado (`/analitica`) |

## Euskadi Go

https://euskadigo.com · el veterano y el que tiene los usuarios.

- **Fuerte**: 13 años, cobertura amplia (funiculares, Kbus, Renfe de larga distancia), seis idiomas, modo oscuro y
  **texto grande**, planos oficiales de cada red, **accesos y ascensores** de las estaciones de metro, horarios de
  cualquier día, avisos de obras e incidencias.
- **Idea a copiar**: cada salida dice de dónde sale su hora: **«En directo» / «Con retraso +3 min» / «Programado»**
  («nunca verás un horario disfrazado de tiempo real»). Encaja con nuestro letrero honesto.
- **Débil**: muestra la previsión del operador tal cual; sin posición de los buses; sin bici; sin urbanos de
  Gipuzkoa en su web; necesita conexión; banner de publicidad.

## Rutalo

https://quodersmobile.com/rutalo · la app nueva y pulida, multiciudad.

- **Fuerte**: privacidad como argumento (**la ubicación nunca sale del móvil**: cercanas y rutas se calculan en el
  teléfono); horarios, búsqueda y rutas **sin conexión**; aviso unos minutos antes de que llegue el bus; avisos de
  servicio filtrables por operador; Casa y Trabajo; inglés; **páginas por ciudad para buscadores** («Transporte
  público en Donostia», con líneas y estaciones) y **página de prensa**.
- **Débil**: reparte el esfuerzo entre cinco ciudades; en Gipuzkoa, la previsión de Dbus tal cual y sin bici.

## Bide+

https://www.bideplus.eus · el proyecto técnico: algoritmo propio en Bizkaibus, como el nuestro en Dbus.

- **Fuerte**: avisos push de llegada, de incidencias y de nuevas versiones; datos por red guardados para usarse sin
  conexión; planificador en WebAssembly en el móvil; **página de estado pública** por red (qué publica cada operador,
  qué hace Bide+ con ello y sus límites, vehículos en directo ahora); **medición publicada** con DOI (Zenodo).
- **Su medición** (Bizkaibus, octubre de 2026, a ≤ 2 min del paso real): 96 % a 0–3 min, 90 % a 3–6, 82 % a 6–10,
  67 % a 10–20. **La nuestra** (Dbus, 14 días al 7/12/2026): 97 %, 92 %, 85 %, 73 %. Redes distintas: comparación
  orientativa.
- **Débil**: en Dbus usa la previsión del operador; afirma que el directo de Euskotren solo repite el horario
  (comprobado el 8/12/2026 con nuestro histórico: **sí es directo**; el 75–78 % de sus horas lleva retraso y se actualizan todo el día).

## Nuestro sitio

Ninguno compite en **Dbus** ni en el **detalle de Gipuzkoa**. Posicionamiento: **la app que mejor acierta en
Gipuzkoa**: previsión propia medida cada noche, los buses en el mapa, el letrero que nunca da un bus por pasado sin
confirmarlo, urbanos, bici y bidegorris, sin anuncios ni cuentas.

Lo que **los tres** tenían y nosotros no: avisos de incidencias (ya los tenemos desde la v0.62.0, sin push). Lo que tienen dos de tres: aviso de llegada, uso sin
conexión, inglés (ya lo tenemos desde la v0.63.0). Lo barato que solo hace uno: etiqueta de origen de la hora (Euskadi Go), texto grande (Euskadi Go; nosotros desde la v0.63.0),
páginas por municipio y prensa (Rutalo), página de estado y medición publicada (Bide+).
