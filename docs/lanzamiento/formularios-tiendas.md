# Formularios de las tiendas: edad, privacidad de Apple y seguridad de los datos de Google (borrador)

Estado: **propuesta del equipo (#359, 19/12/2026)**. Son declaraciones de las que responde el titular: las rellena y
envía el director en cada tienda; aquí solo hay respuestas propuestas con su fuente. Cada afirmación sobre la app se
comprobó en el código (rama `maestro/tanda-1`, `c2cc963`); cada norma cita su página oficial, consultada el 19/12/2026.
Completa la [lista de comprobación](guia-fichas-tiendas.md) y el [borrador de fichas](fichas-borrador.md).

## 1. Qué hace la app con los datos (comprobado en el código)

| Hecho | Dónde se comprueba |
| --- | --- |
| Sin cuentas, sin inicio de sesión, sin anuncios, sin compras y sin analítica de personas usuarias: no hay ningún script de medición, y `analitica.html` es el panel de métricas del modelo de predicción, no de personas | `index.html` (todas las direcciones externas son mapa, fuentes y enlaces); `servidor.py`, `analitica()` |
| Las preferencias (transportes, líneas favoritas, idioma, texto grande, vista del mapa, estimación) se guardan solo en el dispositivo | `localStorage`: claves `plataforma.*` y `mapa-buses.estimacion` |
| La ubicación se pide con `navigator.geolocation`, solo en contexto seguro y a petición; se puede usar la app sin ella (escribir un lugar o elegirlo en el mapa) | `origen.js` líneas 117, 211–239 |
| Si hay ubicación, **sale del dispositivo en las consultas** de Cerca y de «¿A dónde vas?» (dentro de la dirección de la petición) | `lineas.js:132, 182`, `favoritas.js:134`, `planifica.js:26–28` |
| El servidor no registra las peticiones del API ni del planificador (llevan lat y lon) ni las del servidor del mapa | `plataforma/despliegue/compose.yml:59 y 202` (`--no-access-log`); `servidor.py:1552` (`log_message` vacío) |
| Las únicas respuestas con caché son capas públicas (bidegorris, vías, fondo del mapa), no consultas con ubicación | `planificador/api.py:373, 382`; `servidor.py:1557–1571` |
| Al abrir, el navegador pide a terceros: scripts de `unpkg.com` (Leaflet, MapLibre), piezas del mapa a OpenFreeMap y OpenStreetMap; todo pasa por Cloudflare. Cada uno ve datos técnicos de la conexión (la IP) | `index.html:30–34, 407–413`; sección «Privacidad» de Información |
| «Cómo llegar» abre Google Maps con el destino y la ubicación; el botón de bici abre la tienda de la app de dBizi | `index.html` (Privacidad); `bici.js:10–12` |
| Compartir favoritas envía por la hoja del sistema un enlace con las líneas, sin ubicación | `favoritas.js:329–336` |
| **No hay** avisos push, ni uso sin conexión, ni Capacitor todavía (B1–B3 pendientes) | sin código; al empaquetar habrá que revisar este apartado |

## 2. Clasificación por edades

**Apple** ([valores y definiciones](https://developer.apple.com/help/app-store-connect/reference/app-information/age-ratings-values-and-definitions),
19/12/2026: contenido sensible por categorías y capacidades; la página no reproduce las etiquetas exactas del
formulario ni cómo se pasa de frecuencia a edad, así que se comprueban al rellenarlo).

| Pregunta o categoría | Respuesta propuesta |
| --- | --- |
| Lenguaje soez o humor grosero; terror; alcohol, tabaco o drogas; citas y relaciones | Ninguno |
| Información médica o de tratamiento; salud y bienestar | Ninguno |
| Temas sexuales o desnudez (todos los niveles) | Ninguno |
| Violencia (de dibujos, realista, armas) | Ninguna |
| Apuestas, apuestas simuladas, concursos, cajas de botín | Ninguna |
| Control parental; verificación de edad | No |
| Acceso web sin restricciones («Users can navigate to any webpage within the app or freely browse the web») | No: los enlaces a Google Maps y a la tienda de dBizi abren fuera de la app. **Comprobar al empaquetar**: si se abren dentro de la app, la respuesta puede cambiar y Apple lo sube a 16+ |
| Contenido generado por usuarios; redes sociales; mensajes | No |
| Compartir ubicación («Sharing of real-world location with another person or group») | No: lo único que se comparte es un enlace de favoritas |
| Publicidad | No |

Resultado esperado: **4+**. La edad la calcula Apple; si sale otra, hay una respuesta que no coincide con esta tabla.

**Google Play.** Cuestionario de clasificación de Play Console ([ayuda](https://support.google.com/googleplay/android-developer/answer/9859655),
19/12/2026): la página no lista las preguntas, solo exige respuestas «accurate» y completas, y avisa de que falsearlas
puede acabar en retirada. Mismas respuestas que arriba (sin violencia, sexo, lenguaje, sustancias ni apuestas; sin
interacción entre personas; sin compras). Elegir la categoría de utilidad o «otras» (comprobar el nombre en la consola).
**Público objetivo** ([ayuda](https://support.google.com/googleplay/android-developer/answer/9867159)): propuesta, 13 años o más; no
marcar menores de 13, que activaría la política de Familias. **Anuncios**: no. **Acceso a la app**: sin restricciones,
no hay inicio de sesión. Decide el director.

## 3. Privacidad de la app de Apple

Fuente: [App Privacy Details](https://developer.apple.com/app-store/app-privacy-details/) (19/12/2026). Apple define
«recoger» como transmitir datos fuera del dispositivo «in a way that allows you and/or your third-party partners to
access it for a period longer than what is necessary to service the transmitted request in real time», y dice que lo
enviado y **descartado enseguida** no hay que declararlo. Pide declarar también lo que recojan los socios cuyo código se
integra, y el tráfico web «unless you are enabling the user to navigate the open web». Ubicación precisa es la de «three
or more decimal places», y la de la app lo es (4 y 5 decimales).

**Seguimiento (tracking):** No. No hay identificadores, datos de terceros ni publicidad.

**Propuesta de respuesta: «Data Not Collected»**, porque la ubicación se atiende en el momento y el servidor no la
registra (apartado 1). Esta respuesta **depende de tres cosas que el equipo no ha podido verificar**:

1. Que Cloudflare, por donde pasa todo el tráfico, no conserve las direcciones de las peticiones con `lat` y `lon`. La
   configuración de Cloudflare no es accesible para el equipo (la del dominio es del director).
2. Que ningún servidor intermedio guarde esas direcciones.
3. Que el tráfico a los servicios de mapa (la IP llega a OpenFreeMap y OpenStreetMap, y hoy también a unpkg) no cuente como
   «web traffic» de un socio. Apple no incluye «dirección IP» entre sus tipos de datos; esa lectura es mía y la confirma el
   director antes de firmar. **Reduce el problema** empaquetar Leaflet y MapLibre dentro de la app en lugar de cargarlos de
   unpkg (tarea de `frontend`; además mejora la norma 4.2 y evita fallos sin red).

Si el director no puede dar por buenas las tres, la alternativa honesta es declarar **Ubicación precisa** como no
vinculada a la persona, no usada para seguimiento y con finalidad «Funcionalidad de la app», y decidir qué se dice de
la IP. No se maquilla en ninguna dirección: la elección es del director.

Otros campos de App Store Connect:
- **Derechos de contenido de terceros**: la app muestra datos y mapas de terceros; se declaran con sus licencias (CC BY 4.0
  de Open Data Euskadi y Renfe Data; ODbL de OpenStreetMap). **dBizi no declara licencia (A8)**: sin resolver, esta casilla
  no se puede firmar sin reservas.
- **Cifrado para exportación**: la app solo usa HTTPS; la respuesta exacta de la pregunta de cifrado la fija el equipo técnico
  al empaquetar (no verificado aquí).
- **Texto del permiso de ubicación** (lo muestra el sistema, hay que redactarlo): «Garaiz usa tu ubicación, solo mientras la
  app está abierta, para mostrarte las paradas y las salidas más próximas. No se guarda.» / eu: «Garaizek zure kokapena
  erabiltzen du, aplikazioa irekita dagoen bitartean bakarrik, zuregandik hurbilen dauden geltokiak eta irteerak
  erakusteko. Ez da gordetzen.» (pendiente de revisión humana) / en: «Garaiz uses your location, only while the app is
  open, to show you the nearest stops and departures. It is not stored.»

## 4. Seguridad de los datos de Google Play

Fuente: [formulario de seguridad de los datos](https://support.google.com/googleplay/android-developer/answer/10787469)
(19/12/2026). Lo debe rellenar toda app, también la que no recoge datos, con enlace a la política. Google define
«recoger» como enviar datos fuera del dispositivo, **incluidos los de un webview que la app controla**, y **no** exime de
declarar lo tratado «de forma efímera»: «must be included in your form response but isn't shown on your store
listing». Es decir, a diferencia de Apple, aquí **sí se declara la ubicación**, aunque no se guarde.

| Pregunta | Respuesta propuesta |
| --- | --- |
| ¿Recoge o comparte datos? | Recoge (de forma efímera); no comparte |
| Ubicación aproximada y precisa | Se declaran las dos (la app admite una ubicación aproximada: orden #294). Tratamiento efímero. Opcional: se puede usar la app sin darla. Finalidad: funcionalidad de la app |
| Dirección IP y datos técnicos de la conexión | La lista de Google no los nombra y la lectura es dudosa: **decide el director** (apartado 3, punto 3) |
| Información personal, financiera, de salud, mensajes, fotos, contactos, calendario, actividad en la app, historial web, identificadores | No |
| ¿Se comparten datos con terceros? | No. Cloudflare trata el tráfico por cuenta del titular (proveedor de servicios, que Google no cuenta como compartir). El enlace «Cómo llegar» es una acción iniciada por la persona (excepción prevista). Los servicios de mapa reciben la IP desde el dispositivo: ver punto anterior |
| ¿Cifrado en tránsito? | Sí, **solo** si todo el tráfico va por HTTPS. En Q17 de calidad (S01, A4) sigue pendiente redirigir HTTP a HTTPS y activar HSTS. La app empaquetada debe usar solo `https` |
| ¿Se puede pedir el borrado? | No se guarda nada de la persona; la pregunta se contesta cuando el formulario la muestre, con la explicación de que no hay cuentas ni datos conservados |
| Permisos de Android | Ubicación (aproximada y precisa) solo en primer plano; ninguno en segundo plano; sin cuentas, contactos ni notificaciones push hasta que exista B3 |

**Cuando llegue B3 (avisos «llega tu bus») o cualquier SDK nativo**, hay que rehacer los dos formularios: un identificador de
dispositivo para avisos cambia las respuestas de arriba.

## 5. Incoherencias encontradas (para el maestro; no se maquillan)

1. **«Se envía redondeada a unos 10 m»** (sección «Privacidad» de `index.html`, en es, eu y en; y `docs/calidad/README.md` Q17,
   S05). El código manda la ubicación al planificador con **5 decimales, unos 1 m** (`planifica.js:25–26`: «5 decimales (~1 m)
   bastan para andar»; desde el 12/12, commit `e3bf8ca`). Cerca la manda con 4 decimales (unos 11 m) y el buscador de lugares con
   3 (unos 110 m). El texto público no es cierto para «¿A dónde vas?». Hay que corregir el texto (que lo publique el
   director) o redondear en `frontend` y poner una prueba; hasta entonces no debe publicarse esa frase en la política.
2. **La política pública no existe.** Las tiendas exigen una URL; hoy solo hay la sección de Información de la app. La zona
   `operadores/dbus/frontend/legal/` no está creada. Publicarla necesita al director.
3. **Cloudflare, no verificado.** «La ubicación no se guarda en el servidor» es cierto para nuestros servicios; lo que
   conserve Cloudflare en sus registros no lo controla ni lo ha visto el equipo.
4. **unpkg** sirve el código que ejecuta la app (Leaflet y MapLibre). Los scripts llevan `integrity` (comprobado en `index.html`), así que
   no se pueden alterar sin que falle la carga; queda que unpkg y las piezas del mapa reciben la IP de cada persona. Se resuelve
   al empaquetar las bibliotecas dentro de la app.
5. **HTTP sin redirigir a HTTPS (S01/A4)** bloquea la respuesta de cifrado en tránsito de Google.
