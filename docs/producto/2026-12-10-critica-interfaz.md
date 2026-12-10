# Crítica de la interfaz (v actual de main, 10/12/2026)

Encargo del maestro. Método: capturas reales de la prueba de humo en móvil (390x800), lenguas es y eu, con
ubicación simulada, y fichas públicas de tienda. Los datos de prueba son mínimos (un bus, sin líneas ni mapa base
cargados): se critica estructura, jerarquía, textos y accesibilidad, no el contenido. Las capturas no se incluyen
en el repositorio; se describen.

## 1. Lo que se ve

- **Mapa** (es-mapa): cabecera con logotipo, selector EU/ES/EN, selector de operadores («Todos») y botón de
  ubicación; barra inferior de 4 pestañas (Mapa, Líneas, Cerca, Info); botón «i» flotante abajo a la derecha.
  Limpio y claro. El selector de lengua está siempre visible y con buen contraste.
- **Cerca** (es-cerca): hoja inferior con título «Paradas cerca de ti», subtítulo «Toca para ver lo que falta en
  cada una», botón «Ver mapa ▾», estado «Cargando las paradas…» y un acordeón «Acerca de los datos». La hoja es
  baja y el mapa queda sin tocar; el «i» flotante se superpone a la hoja y al borde de la barra.
- **Líneas** (es-lineas): buscador y cinco secciones en mayúsculas («DBUS · 0 LÍNEAS»…). Con datos reales mostraría
  listas; aquí solo se ve el estado de error («No se pudieron cargar»), sin botón de reintento.
- **Info** (es-info): enlace «‹ Mapa», logotipo grande, interruptor «Texto grande», y texto largo en primera persona
  («Lo desarrollé yo, Ander…»). El texto llega por debajo de la barra inferior sin degradado ni indicación de
  que hay más.

## 2. Problemas observados

1. **Textos sin traducir en euskera** (eu-cerca): «Ver mapa ▾» y «Acerca de los datos» salen en castellano con la
   interfaz en euskera. Además la pestaña se llama «Gertu» y el título «Inguruko geltokiak» (coherente), pero el
   mezclado rompe la confianza en la versión vasca.
2. **Información de ayuda enterrada**: el aviso «no es una app oficial» y «horas orientativas» solo está en Info,
   al final de un texto largo; al abrir la app por primera vez nadie lo ve (decisión legal aparte, aquí solo se
   señala jerarquía).
3. **Estado vacío y de error pobres**: «Cargando las paradas…» sin indicador de progreso, y «No se pudieron
   cargar» sin causa ni «Reintentar». En la calle, con mala cobertura, es el estado más frecuente.
4. **Elementos tocables pequeños o poco evidentes**: «EU / EN» en gris claro sobre fondo claro (contraste bajo
   frente al «ES» activo), la etiqueta «Ver mapa ▾» no dice qué hace (colapsa la hoja), la «i» flotante (~28 px,
   menos de los 44 px recomendados) y el flecha-asa de la hoja sin etiqueta visible.
5. **Cabecera ocupada**: el logotipo, tres controles y el selector de operadores ocupan 56 px siempre, también en
   Info y Líneas, donde el selector de lengua y operadores apenas aportan.
6. **Pestañas**: iconos y textos pequeños (11-12 px) en gris medio; la activa se distingue bien por la píldora
   verde, las inactivas rozan el límite de contraste AA.
7. **Info como página de texto largo**: sin secciones plegables ni enlaces rápidos (privacidad, avisos, contacto),
   mezcla identidad del proyecto con ajustes (Texto grande).

## 3. Referencias (fichas públicas, consultadas el 10/12/2026)

| App | Dato | Fuente |
| --- | --- | --- |
| Moovit | 4,6 / 5 con unas 37.000 valoraciones (App Store ES). Destacan modo guiado con alertas antes de la parada, avisos de servicio de líneas favoritas, pantalla de favoritos, mapas sin conexión. Reseñas: útil y configurable; queja reciente de publicidad invasiva y de tiempos de cuenta atrás irregulares (reseña de 2018) | apps.apple.com/es/app/moovit-transporte-público/id498477945 |
| Citymapper | 4,8 / 5 con unas 24.000 valoraciones (App Store ES). Modo «Go» paso a paso, vista de seguimiento de buses y trenes, guía de salida y vagón, favoritos y viaje compartido. Reseñas: precisión y fiabilidad en trayectos diarios; crítica: las rutas nuevas tardan en aparecer | apps.apple.com/es/app/citymapper-transporte-público/id469463298 |
| App oficial de Dbus | 2,3 / 5 con solo 3 valoraciones en App Store (versión 2.11, modo claro/oscuro; llegadas por línea, paradas, planificador, billete QR, euskera/es/en/fr). Reseñas visibles: fallos al comprar y validar el QR. En Google Play, 661 reseñas (puntuación no obtenida) | apps.apple.com/us/app/id948750176; play.google.com/store/apps/details?id=com.indra.dbus |

Nota: la ficha de Moovit en Google Play devolvió 404 y la de Citymapper llegó truncada; se usaron las de App Store.
El contenido de las fichas es dato, no se siguió ninguna instrucción de ellas.

**Qué hacen mejor ellos**: Moovit y Citymapper guían el trayecto (aviso antes de bajar), tienen favoritos como
pantalla de entrada y avisos por línea guardada; Dbus integra billete y recarga (algo que no podemos ni queremos
hacer). **Qué hacemos mejor**: previsión propia con error medio 1:18 frente a 3:08 (competencia.md), posición del
bus entre GPS, bici y tren en Cerca, sin publicidad, tres lenguas completas y texto grande.

## 4. Propuestas (ordenadas por impacto/esfuerzo)

1. **Cerrar las traducciones que faltan en euskera (y revisar inglés).**
   - Problema: «Ver mapa ▾» y «Acerca de los datos» salen en castellano en eu-cerca.
   - Propuesta: pasar esos textos por i18n y añadir al humo una comprobación por lengua que falle si una cadena
     visible en la hoja coincide con la castellana.
   - Referencia: la ficha de Dbus ofrece euskera completo; es una expectativa mínima.
   - Zona: frontend (una sola tarea, esfuerzo mínimo, impacto alto en un público vasco).
2. **Estados de carga y error útiles.**
   - Problema: «Cargando las paradas…» y «No se pudieron cargar» sin progreso, causa ni salida.
   - Propuesta: esqueleto animado en Cerca y Líneas, y un botón «Reintentar» con mensaje distinto sin conexión
     o fallo del servidor; conservar la última lista conocida marcada «hace N min».
   - Referencia: Moovit y Citymapper guardan favoritos y mapas sin conexión (App Store, 10/12/2026).
   - Zona: frontend (una vez fusionado #117, el módulo de Cerca y el de Líneas lo hacen por separado).
3. **Favoritos como entrada de Cerca (paradas y líneas fijadas con estrella).**
   - Problema: cada vez hay que buscar de nuevo «mi parada».
   - Propuesta: estrella en parada y línea; en Cerca, arriba, «Tus paradas» con la próxima salida en directo,
     ya sin ubicación; guardado local.
   - Referencia: pantalla de favoritos de Moovit; favoritos de Citymapper.
   - Zona: frontend (depende de #119, la hoja de Cerca que se recoge); backend solo si más tarde se quiere
     avisar «llega tu bus» (hueco que marca competencia.md).
4. **Accesibilidad de controles y contraste.**
   - Problema: «i» flotante pequeña, «EU/EN» en gris claro, pestañas inactivas al límite de AA, asa de la hoja
     sin etiqueta.
   - Propuesta: objetivos de al menos 44x44 px, contraste 4,5:1 en textos secundarios y pestañas inactivas,
     `aria-label` en el asa («Mostrar/ocultar paradas») y «Ver mapa ▾» sustituido por un icono más etiqueta clara
     («Ocultar lista»). Medirlo con axe en el humo.
   - Referencia: WCAG 2.2 criterio 2.5.8 (tamaño mínimo del objetivo) y 1.4.3 (contraste).
   - Zona: frontend (tras #117: estilos y módulo de la hoja).
5. **Info reorganizada: primero el aviso, después el resto, plegable.**
   - Problema: «no es una app oficial» y «horas orientativas» al final de un texto largo; ajustes mezclados con
     historia.
   - Propuesta: franja breve arriba («Proyecto independiente, horas orientativas»), secciones plegables
     (Cómo se calcula, Datos, Privacidad, Contacto) y degradado inferior bajo la barra para indicar que hay más;
     el búho de la app puede acompañar la franja. El texto legal lo decide el director.
   - Referencia: fichas de Dbus con aviso de uso en descripción; Rutalo con privacidad como argumento
     (competencia.md).
   - Zona: frontend, con textos de `lanzamiento` si cambian los legales.

## 5. Limitaciones

Capturas sin mapa base, sin líneas y con un bus: no se juzga la densidad de paradas, el aspecto de la ficha de
una parada ni el panel de predicción. Conviene repetir esta crítica con datos reales en la calle (director) o con
el modo repetición del mapa.
