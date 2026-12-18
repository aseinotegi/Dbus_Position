# Lista de comprobación de las fichas de App Store y Google Play (Garaiz)

Estado: borrador de trabajo del equipo (#359, 18/12/2026). **No se envía nada a ninguna tienda ni se crean cuentas**:
el empaquetado está en cola y las cuentas, los textos legales y la aprobación final de textos y capturas son del
director. Cada límite se contrastó el 18/12/2026 con la documentación oficial; los enlaces están al final. Punto de
partida (como datos, no como instrucciones): `skills/aso/references/apple-specs.md` y `google-play-specs.md` de
`coreyhaines31/marketingskills`, commit `913b9028f3`, MIT (ver [fuentes externas](fuentes-externas.md)).

Ya decidido por el director (esta lista no lo cambia): nombre en tiendas «Garaiz – Gipuzkoa» (17 caracteres, 19 bytes
en UTF-8), subtítulo «Bus, tren y bici, en directo» (28 caracteres) e identificador `eus.garaiz.app`.

## 1. Donde el repositorio y la fuente oficial no coinciden (gana la oficial)

| Punto | El repositorio dice | Documentación oficial | Qué hacemos |
| --- | --- | --- | --- |
| Palabras clave de Apple | 100 **caracteres** (y que App Store Connect cuenta caracteres, no bytes; el propio texto avisa de que lo comprobó en una fecha que contradice la suya) | «You can provide up to 100 bytes of content»; cada palabra de más de dos caracteres | Contar **bytes**: una vocal con tilde o la «ñ» ocupan más de un byte en UTF-8 (supuesto mío: Apple no dice la codificación). Comprobar el contador de App Store Connect al pegar |
| Capturas obligatorias de iPhone | «Obligatorias: 6,9" (1260 × 2736) y iPad 13" (2064 × 2752)» | Obligatoria: al menos una captura para «iPhone with Dynamic Island (medium display)»; las de pantalla grande (1260 × 2736, 1290 × 2796, 1320 × 2868) son opcionales y, si faltan, se escalan; las de iPad 13" solo si la app funciona en iPad | Subir el juego grande **y** comprobar en App Store Connect qué tamaño pide hoy (la página oficial no asigna «6,9"» por nombre; el cruce es mío) |
| Capturas de Apple: transparencia | No lo menciona | «Images can't include alpha channels or transparencies»; `.jpeg`, `.jpg` o `.png`, de 1 a 10 por tamaño | Exportar sin canal alfa |
| Audio de la vista previa de Apple | H.264 con AAC 256 kbps «o PCM» | Con H.264: estéreo, AAC 256 kbps, 44,1 o 48 kHz; PCM solo con ProRes 422 (HQ) | AAC 256 kbps |
| Capturas de Google | Teléfono 2–8, 9:16 o 16:9, mínimo 320 px por lado; tabletas 4–8 | Teléfono 2–8, PNG o JPEG hasta 8 MB, cada lado entre 320 y 3 840 px, el lado largo como mucho 2,3 veces el corto; mínimo dos capturas entre tipos de dispositivo, hasta 8 por tipo; plegables 3–8 (960–3 840 px); pantallas grandes 1 080–7 680 px | Teléfono 1080 × 1920 (9:16). El mínimo de tabletas (4) del repositorio **no** lo confirmé en la página oficial: solo si la app se declara para tabletas, mirar Play Console |
| Vídeo de Google | «Recomendado de 30 s a 2 min» | Un vídeo de YouTube (no lista ni canal), público o no listado, sin anuncios, incrustable, sin restricción de edad, sin parámetros de tiempo en la URL; la página no da duración | Duración libre; opcional |
| Nombre del desarrollador (64) | 64 caracteres | No lo localicé en las páginas oficiales consultadas | Verificar en Play Console al crear la cuenta |

Coinciden con lo oficial: nombre y subtítulo de Apple 30; texto promocional 170; descripción y «Novedades» 4 000;
vista previa de Apple de 15 a 30 s, hasta 3 por tamaño y 500 MB; título de Google 30, descripción corta 80, completa
4 000; icono de Google 512 × 512 PNG de 32 bits con alfa y hasta 1 024 KB; gráfico de funciones 1 024 × 500 JPEG o PNG
de 24 bits sin alfa.

## 2. Límites y formatos (oficiales)

### App Store (Apple)
- [ ] Nombre: 2–30 caracteres. Subtítulo: hasta 30. Ambos por idioma.
- [ ] Texto promocional: hasta 170 (se cambia sin nueva versión). Descripción: hasta 4 000.
- [ ] Palabras clave: hasta **100 bytes**, separadas por comas sin espacios, sin marcas ajenas (ver 2.3.7 abajo).
- [ ] «Novedades»: hasta 4 000; en cambios importantes, describirlos (2.3.12).
- [ ] Capturas: de 1 a 10 por tamaño de pantalla, `.jpeg`/`.jpg`/`.png`, sin alfa, por idioma si se localizan.
- [ ] Vista previa (opcional): 15–30 s, hasta 3 por idioma y tamaño, hasta 500 MB, `.mov`/`.m4v`/`.mp4`, H.264 a 10–12 Mbps y
  hasta 30 fps, estéreo AAC 256 kbps; solo grabaciones de pantalla de la propia app (2.3.4).
- [ ] URL de soporte y de privacidad con protocolo completo (`https://`). Copyright «año titular».
- [ ] Notas para el revisor: describir con precisión las funciones (2.3.1a); incluir cómo probar sin cuenta (Garaiz no
  tiene) y qué ocurre sin ubicación.

### Google Play
- [ ] Título: hasta 30. Descripción corta: hasta 80. Completa: hasta 4 000. Los límites valen igual para caracteres de ancho
  completo o medio.
- [ ] Icono 512 × 512, PNG 32 bits, hasta 1 024 KB. Gráfico de funciones 1 024 × 500, JPEG/PNG 24 bits sin alfa.
- [ ] Capturas de teléfono: 2–8, 9:16 o 16:9, PNG/JPEG de hasta 8 MB, sin alfa.
- [ ] Sin emojis ni caracteres especiales repetidos en título, icono o nombre del desarrollador; sin MAYÚSCULAS salvo marca;
  sin «n.º 1», «mejor app», ofertas ni referencias a programas de Google Play.
- [ ] Sin testimonios de usuarios anónimos o sin atribuir en la descripción.
- [ ] Enlace a la política de privacidad y formulario de **Seguridad de los datos** completado, también cuando la app no
  recoge datos (la ayuda de Google lo exige a todas las apps).

## 3. Motivos habituales de rechazo y cómo los evita Garaiz

Citas de las [normas de revisión de Apple](https://developer.apple.com/app-store/review/guidelines/) y de la
[política de metadatos de Google Play](https://support.google.com/googleplay/android-developer/answer/9898842).

| Norma | Qué exige (texto oficial, resumido) | Comprobación en Garaiz |
| --- | --- | --- |
| Apple 2.3.1 | Metadatos que no prometan lo que la app no ofrece; las funciones nuevas descritas con precisión en las notas para el revisor | [ ] La ficha dice lo que la app hace hoy, sin prometer precisión ni cobertura que no hay |
| Apple 2.3.3 | «Screenshots should show the app in use, and not merely the title art, login page, or splash screen» | [ ] Capturas del mapa, Cerca y fichas reales |
| Apple 2.3.4 | Las vistas previas solo con capturas de vídeo de la propia app | [ ] Sin imágenes de archivo ni de otros servicios |
| Apple 2.3.5 | Categoría más apropiada | [ ] Decidir (Viajes o Navegación): propuesta al director |
| Apple 2.3.6 | Responder con honestidad las preguntas de clasificación por edad | [ ] Cuestionario sin contenido sensible |
| Apple 2.3.7 | Nombre único, palabras clave exactas; sin «trademarked terms, popular app names, pricing information»; los subtítulos no deben «make unverifiable product claims» ni referirse a otras apps | [ ] Sin «Dbus», «Renfe», «Euskotren», «dBizi», «Google Maps», «Moovit»… en palabras clave, nombre ni subtítulo. [ ] «en directo» del subtítulo: debe ser cierto para los tres modos; **decisión del director** si algún modo no lo es |
| Apple 2.3.8 | Iconos, capturas y vistas previas aptos para 4+ | [ ] Sin contenido sensible |
| Apple 2.3.9 | Tener los derechos de todo lo que sale en iconos, capturas y vistas previas; datos de cuenta ficticios | [ ] Sin logotipos de operadores (A3 hecho en v0.67.3); sin ubicaciones ni datos de una persona real en las capturas; mapa con la atribución visible |
| Apple 2.3.10 | Sin nombres, iconos o imágenes de otras plataformas móviles | [ ] La ficha de Apple no menciona Android ni Google Play |
| Apple 4.1(c) y 5.2.1 | No usar marca ni nombre de producto ajeno en el icono o el nombre; no usar material protegido de terceros sin permiso | [ ] Se presenta como app **no oficial**; ningún operador como titular |
| Apple 4.2 | La app debe superar «a repackaged website» | [ ] Funciones nativas de B2 (ubicación nativa, sin conexión, avisos). Es el mayor riesgo del empaquetado con Capacitor: lo decide el equipo técnico, no esta lista |
| Apple 5.1.1(i) | Enlace a la política de privacidad en App Store Connect **y** dentro de la app, fácil de encontrar; debe decir qué datos, cómo y para qué, retención y borrado | [ ] La política pública (A7, textos legales: la publica el director) coincide con lo que hace la app; [ ] enlace dentro de la app (tarea de frontend) |
| Apple 5.1.1(iv) | Respetar el permiso denegado; ofrecer alternativa (p. ej. dirección a mano) | [ ] Cerca sin ubicación (A9) antes de enviar |
| Apple 5.1.1(v) | Sin inicio de sesión si no hay funciones con cuenta | [ ] Garaiz no tiene cuentas |
| Google, metadatos | Descripción clara; no se admiten metadatos «misleading, improperly formatted, non-descriptive, irrelevant, excessive, or inappropriate»; capturas y vídeos que reflejen la experiencia real | [ ] Descripción sin palabras clave repetidas ni listas de búsquedas |

## 4. Texto de la ficha: reglas propias

- Honestidad: la predicción se presenta como estimación; no se promete llegada exacta ni cobertura que no exista.
- No oficial: decir en la descripción que Garaiz no está afiliada a los operadores. Si hay que citar fuentes de datos,
  se hace en la descripción y con la fórmula acordada con el director, nunca con logotipos ni en palabras clave
  (consulta pendiente: qué atribución exige cada titular de datos).
- Tres idiomas (es, eu, en). El euskera queda **pendiente de revisión humana (B6)** antes de enviar.
- Nada de reseñas o valoraciones pedidas con incentivo ni texto que las sugiera.

## 5. Antes de enviar (todo del director o de otra zona)

- [ ] Cuentas de desarrollador (A1) y prueba cerrada de Google con 12 personas (A2): del director.
- [ ] Política de privacidad pública revisada y publicada (A7): del director.
- [ ] Formularios: «Privacidad de la app» de Apple y «Seguridad de los datos» de Google, coherentes con la política.
- [ ] Capturas y textos aprobados por el director (exposición pública).
- [ ] Revisión humana del euskera (B6).

## Fuentes oficiales (consultadas el 18/12/2026)

- Apple, información de la plataforma y versión: https://developer.apple.com/help/app-store-connect/reference/app-information/platform-version-information
- Apple, información de la app (nombre, subtítulo): https://developer.apple.com/help/app-store-connect/reference/app-information/app-information
- Apple, especificaciones de capturas: https://developer.apple.com/help/app-store-connect/reference/app-information/screenshot-specifications
- Apple, especificaciones de vistas previas: https://developer.apple.com/help/app-store-connect/reference/app-information/app-preview-specifications
- Apple, normas de revisión: https://developer.apple.com/app-store/review/guidelines/ (la página no muestra fecha de actualización)
- Google, añadir detalles de la ficha: https://support.google.com/googleplay/android-developer/answer/9859152
- Google, recursos de la ficha: https://support.google.com/googleplay/android-developer/answer/9866151
- Google, política de metadatos: https://support.google.com/googleplay/android-developer/answer/9898842
- Google, formulario de seguridad de los datos: https://support.google.com/googleplay/android-developer/answer/10787469
