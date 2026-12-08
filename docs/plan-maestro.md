# Gipuzkoa en tiempo real · Plan maestro

Versión del 2/12/2026: una sola plataforma de transporte (v0.20.0). Página para presentar:
https://claude.ai/artifact/2UVFr154wFRGq5cx6taRTy

## Enfoque: una sola plataforma de transporte para Gipuzkoa (2/12/2026)

**Decisión del 2/12/2026.** No podemos pedir nada a Dbus ni a los demás operadores: trabajamos con los datos
abiertos que ya recogemos. Con ellos, la previsión de Dbus está cerca de su límite (ver docs/modelos/02, el
diagnóstico del error en cabecera) y que Dbus adopte nuestro feed deja de ser el camino. Lo que molesta de verdad al
usuario es que cada operador va por su lado, con su app.

El producto es **una sola plataforma de transporte de la zona, pensada primero para el móvil**:

1. **Un mapa con todo el transporte**: las paradas de todos los operadores, cada uno con su estilo (Dbus verde y azul,
   Lurraldebus verde y blanco, Euskotren azul, Renfe rojo, urbanos naranja), y los vehículos donde se puede.
2. **Una tarjeta por parada** para cualquier operador: línea, destino y cuánto falta. Nada más.
3. **Posición de los vehículos donde se pueda**: Dbus y Renfe con su GPS; Euskotren estimada entre estaciones con su
   retraso real (va en hora y es fiable); Lurraldebus y los urbanos, sin tiempo real publicado, con su horario.
4. **Las mejores horas de Dbus**: nuestra previsión acierta el doble que la oficial (1:13 frente a 2:41; 82 % frente a
   54 % a ≤ 2 min). Se mantiene y se afina con más datos, pero no es ya el foco de inversión.
5. **El planificador** vuelve como pieza de la plataforma (ya usa las horas previstas de todos).

**Dónde estamos (2/12/2026)**: mapa con las 2.547 paradas de los 5 grupos de operadores y tarjeta unificada (v0.20.0);
Dbus con posición y previsión propias; feed GTFS-RT válido y vigilado.

### Alcance actual (decisión del 2/12/2026)

Solo el **mapa**: todas las paradas, la posición de los trenes y de Dbus, y en cada parada **solo las previsiones**
(cuánto falta). El **planificador queda aparcado** (el código se conserva). Los autobuses se dibujan en su última
posición GPS sobre el recorrido, con refresco espaciado, en lugar de la estimación animada: más preciso y suficiente
ahora que todo está integrado.

### Ideas de producto por probar

Se prueban una a una, se miran en el móvil y se decide con lo que se vea. Ninguna es definitiva.

| Idea | Qué es | Cómo decidir |
| --- | --- | --- |
| **Preferencias al entrar** ✅ v0.24.0 | Una pregunta: «¿Qué sueles coger?» (uno o varios operadores); se cambia con un toque en la fila de arriba. Junto con el clustering, el mapa ya no satura | Probar con gente: ¿se entiende sin explicación? |
| **«¿A dónde quieres ir?»** | Quien no sabe si tren o bus dice la zona; se resaltan las paradas cercanas que le llevan allí y se dibuja el recorrido | Que con un destino se vean 1–3 paradas útiles, no todas |
| **Recorrido de cada línea** ✅ v0.27.0 (desde Líneas) | Al tocar una línea en la tarjeta de una parada, se dibuja su recorrido (Dbus, Lurraldebus, trenes) | Que se entienda a dónde va sin abrir otra app |
| **Iconos de marca** | Dbus verde y azul, Lurraldebus verde y blanco, planos (sin degradado), Euskotren azul, Renfe rojo | Que se distingan a simple vista en el móvil |
| **Posición espaciada** ✅ v0.22.0 | Autobuses en su último GPS real, sin animación; refresco cada 15 s | Que no «salten» ni engañen |
| **Clustering** ✅ v0.24.0 | Burbujas por operador que se abren al acercarse | Ver en el móvil a varios zooms |
| **Fondo sin comercios** ✅ v0.25.0–v0.26.0 | Estilo «color» sin la capa de negocios, con fondo propio generado cada semana desde OpenStreetMap | Que nada despiste y esté al día |
| **Pestañas Mapa · Líneas · Cerca** ✅ v0.27.0 | «Entrar» en un operador: sus líneas, recorrido, paradas, próximas salidas, tabla de horarios y favoritas | Que se encuentre una línea en 2–3 toques |
| **Diseño de app de movilidad** ✅ v0.27.0 | Azul de Gipuzkoa (#004a91), mapa a pantalla completa, hojas desde abajo, tarjetas blancas. Logo de la Diputación solo con permiso | Que parezca una app moderna y propia |

## Avance

| Versión | Fecha | Qué cierra del plan |
| --- | --- | --- |
| v0.57.0 | 7/12/2026 | Una sola línea en el mapa, sin el resto de iconos, y ✕ para quitarla |
| v0.59.0 | 7/12/2026 | Letrero en tres estados: nunca «ha pasado» sin un GPS que lo confirme; vigilado cada día |
| v0.60.0 | 7/12/2026 | Panel de métricas en `/analitica` (sin enlazar): nosotros frente a Dbus, por línea, parada, antelación y hora; margen, letrero y volumen |
| v0.60.1 | 8/12/2026 | «Sobre el proyecto» en Información y licencia de todos los derechos reservados |
| v0.61.0 | 8/12/2026 | Cada hora dice de dónde sale: «en directo», «+N min» u «horario»; Euskotren comprobado |
| v0.58.0 | 7/12/2026 | Información como cuarta pestaña; un solo buscador en Líneas (Google Maps oculto) |
| v0.56.0 | 7/12/2026 | Transportes ordenados de Donostia hacia la provincia y un solo buscador en Líneas |
| v0.55.0 | 7/12/2026 | EU/ES e Información («i») en la cabecera, junto al selector de transportes |
| v0.54.0 | 7/12/2026 | Interfaz en euskera y castellano, página de Información y privacidad (sin registro de ubicaciones) |
| v0.53.0 | 7/12/2026 | Mapa del móvil más limpio: créditos plegados, sin + y −, números de Cerca solo en Cerca |
| v0.52.0 | 7/12/2026 | Un solo selector de transportes: Líneas por secciones de lo activo (bici incluida) y «De dónde a dónde» común |
| v0.51.0 | 7/12/2026 | Red de tren de OpenStreetMap: una sola vía por operador y tramos de cada tren por la vía real |
| v0.50.0 | 7/12/2026 | Buses sin giros al moverse, interfaz sin textos de relleno y CSS/JS con huella |
| v0.49.0 | 7/12/2026 | Marca propia «gipuzkoa mugituz» y un solo verde en la app |
| v0.48.0 | 7/12/2026 | Estaciones de dBizi con eléctricas, mecánicas y anclajes libres de un vistazo |
| v0.47.0 | 7/12/2026 | Estaciones de dBizi con el reparto de bicis eléctricas (verde) y mecánicas (azul) |
| v0.46.0 | 7/12/2026 | Posición sin ritmo (135 m), buses en su sitio al volver a la pestaña y enlace de dBizi a PBSC |
| v0.45.0 | 7/12/2026 | Bici como transporte: bidegorris de Gipuzkoa y estaciones de dBizi en tiempo real |
| v0.44.0 | 7/12/2026 | El mapa no sale del fondo de Gipuzkoa (sin zonas en blanco) |
| v0.43.0 | 7/12/2026 | Bus en su posición estimada por defecto (622 → 135 m de error mediano) y arreglos de la 6.ª ronda del tester |
| v0.42.0 | 7/12/2026 | Mapa a pantalla completa: sin hoja de vehículos, barras translúcidas, transportes en la cabecera |
| v0.41.1 | 7/12/2026 | Cerca sin «Elegir otro punto en el mapa» |
| v0.41.0 | 7/12/2026 | Mapa despejado (operadores en un menú, tus líneas en Líneas) y mejoras de la 4.ª ronda del tester |
| v0.40.0 | 6/12/2026 | Mapa legible de lejos: paradas de autobús desde zoom 15, estaciones siempre y solo burbujas de vehículos |
| v0.39.1 | 6/12/2026 | Límite de memoria del fondo de mapa (medido) y comprobación de límites en el Compose |
| v0.39.0 | 6/12/2026 | Una sola vía por tramo en los trenes y hoja inferior con botón y arrastre propio; límites de memoria activos en la Raspberry |
| v0.38.1 | 6/12/2026 | Sin rectas en los tramos de tren sin trazado |
| v0.38.0 | 6/12/2026 | Recorrido de los trenes, «¿A dónde vas?» con Google Maps y Cerca sin botón de ubicación |
| v0.37.1 | 6/12/2026 | Estación de otro operador, colores y textos (3.ª ronda del tester) |
| v0.37.0 | 5/12/2026 | «¿De dónde a dónde?» por pueblo y con nombres aproximados; Cerca y Mis líneas pulidos (2.ª ronda del tester) |
| v0.36.0 | 5/12/2026 | Cerca con todos los operadores y estaciones (andenes) en una sola marca |
| v0.35.0 | 5/12/2026 | «¿De dónde a dónde?» para trenes e interurbanos, panel «Mis líneas» con «Ver todo» y fallos del tester |
| v0.34.0 | 4/12/2026 | Los dos sentidos se distinguen: dos tonos, flechas, destino bajo el autobús y marca doble |
| v0.33.1 | 4/12/2026 | El autobús que aún hace su viaje anterior aparece y su recorrido se encadena por la cabecera |
| v0.33.0 | 3/12/2026 | Recorrido por el trazado del viaje, los dos sentidos, modo completo, ocultar, ficha de Líneas sencilla y preferencias guardadas |
| v0.32.1 | 3/12/2026 | https en marcha (transporte.andersein.com) y recorrido del bus solo si llega en ≤ 15 min |
| v0.32.0 | 3/12/2026 | Tu bus hasta tu parada (al estilo Uber): vehículo por su viaje y su recorrido hasta la parada |
| v0.31.0 | 3/12/2026 | Túnel https propio preparado (Cloudflare) y límites de peticiones del mapa |
| v0.30.0 | 3/12/2026 | El mapa enseña tus líneas: solo sus vehículos, tu parada más cercana y lo que falta; ubicación desde el arranque |
| v0.29.0 | 3/12/2026 | Favoritas explicadas (destino y parada), «Avísame» 5 min antes y compartir favoritas con un enlace |
| v0.28.0 | 2/12/2026 | Favoritas en el mapa (con los minutos) y en Cerca (parada más cercana de cada sentido) |
| v0.27.0 | 2/12/2026 | **Pestañas Mapa · Líneas · Cerca**: líneas por operador, ficha con paradas y horario, favoritas; diseño en azul de Gipuzkoa |
| v0.26.0 | 2/12/2026 | Fondo de mapa propio, generado cada semana en la Raspberry |
| v0.25.0 | 2/12/2026 | Fondo de mapa vectorial sin comercios (OpenFreeMap, estilo color) |
| v0.24.0 | 2/12/2026 | Burbujas por operador y «¿qué sueles coger?» al entrar; fila de operadores |
| v0.23.0 | 2/12/2026 | **Trenes en el mapa**: Renfe con GPS y Euskotren estimado con su retraso real |
| v0.22.0 | 2/12/2026 | Mapa más sencillo: iconos de marca planos, tarjeta solo con previsiones, planificador aparcado, posición GPS real |
| v0.21.0 | 2/12/2026 | Cuarentena que distingue los ficheros inválidos de la fuente (revisión sin borrar) |
| v0.20.0 | 2/12/2026 | **Plataforma unificada: mapa con las paradas de todos los operadores** y tarjeta de parada para cualquiera; móvil primero |
| v0.19.0 | 1/12/2026 | Bus parado en cabecera con la salida habitual de su línea |
| v0.18.0 | 1/12/2026 | Espera real en cada cabecera aprendida por línea · todas las paradas en el mapa |
| v0.17.0 | 1/12/2026 | Cada viaje con sus paradas: recuperado el 14 % de viajes que se quedaban sin previsión |
| v0.16.0 | 1/12/2026 | Parada sencilla: icono de parada y solo lo que falta para cada línea · enlace/QR por parada |
| v0.15.0 | 1/12/2026 | Feed validado y vigilado: cobertura, reglas GTFS-RT y avisos al móvil |
| v0.14.0 | 1/12/2026 | **Viajes sin salir con el retraso del viaje anterior** (1:35 frente a 1:52 del horario) |
| v0.13.1 | 1/12/2026 | Industrialización: CI obligatoria, permisos por servicio, capturas protegidas |
| v0.13.0 | 1/12/2026 | **Feed GTFS-RT con nuestras previsiones** (con incertidumbre) · plan reorganizado |
| v0.12.0 | 1/12/2026 | Opciones del planificador como las elegiría una persona (comparado con Google) |
| v0.11.0 | 1/12/2026 | Callejero de Gipuzkoa · tramos por la calle · planificador en el móvil |
| v0.10.0 | 1/12/2026 | Red diaria automática · API del planificador · pestaña Planifica |
| v0.9.0 | 1/12/2026 | Festivos · horas previstas en el planificador |
| v0.7.0 | 1/12/2026 | Margen de confianza y análisis diario |
| v0.6.0 | 30/11/2026 | Mapa Dbus en vivo y simulación |
| v0.5.0 | 30/11/2026 | Evaluación: nuestra previsión 1:14 frente a 2:40 de Dbus |

Detalle en [CHANGELOG.md](../CHANGELOG.md), [diario.md](diario.md) y [oportunidades.md](oportunidades.md). Competencia: [competencia.md](competencia.md).

## Diagrama de Gantt

```mermaid
gantt
    title Gipuzkoa en tiempo real (dic. 2026 – dic. 2027)
    dateFormat YYYY-MM-DD
    axisFormat %b %y
    todayMarker stroke-width:3px,stroke:#c2410c

    section Modelos de los buses (núcleo)
    Llegada por GPS, margen, posición, evaluación :done, m0, 2026-11-27, 2026-12-01
    Retraso del viaje anterior del mismo bus     :done, m1, 2026-12-01, 2026-12-02
    Modelo combinado (2–3 semanas de datos)      :m2, 2026-12-14, 2027-01-08
    Tráfico en vivo con los buses de delante     :m3, 2027-01-11, 2027-02-19
    Aprendizaje automático (3 meses de datos)    :m4, 2027-03-01, 2027-04-16
    Detección de incidencias                     :m5, 2027-03-15, 2027-04-30

    section Publicación
    Feed GTFS-RT con nuestras previsiones        :done, f0, 2026-12-01, 2026-12-02
    Calidad del feed (cobertura, validador, vigilancia) :done, f1, 2026-12-01, 2026-12-02
    API de llegadas por parada                   :f2, 2026-12-09, 2026-12-23
    Piloto del feed con Dbus (terceros)          :crit, f3, 2027-02-01, 2027-04-30
    Nuestras horas en Google Maps vía Dbus (terceros) :crit, f4, 2027-04-01, 2027-06-30

    section Producto para el usuario
    Mapa en vivo, simulación y planificador      :done, u0, 2026-11-29, 2026-12-01
    «¿Cuándo llega mi bus?» (parada, móvil, pantalla) :u1, 2027-01-11, 2027-02-26
    Probabilidad de llegar al transbordo         :u2, 2027-03-01, 2027-03-26
    Beta cerrada con 100 personas                :u3, 2027-04-26, 2027-06-04
    Lanzamiento público en Gipuzkoa              :u4, 2027-06-21, 2027-07-09

    section Valor para los operadores
    Informe de resultados para Dbus              :o1, 2026-12-14, 2027-01-08
    Panel para operadores (puntualidad, tramos)  :o2, 2027-01-18, 2027-03-15
    Propuestas de ajuste del horario             :o3, 2027-03-15, 2027-04-30

    section Datos, plataforma y alianzas
    Recogida continua, copias y vigilancia       :active, d1, 2026-11-26, 2027-12-31
    Licencias de datos y privacidad              :d2, 2027-01-04, 2027-02-12
    Servidor en la nube y copias externas        :d3, 2027-02-01, 2027-03-15
    Diputación y Gobierno Vasco (terceros)       :crit, d4, 2027-01-18, 2027-03-31
    Extensión a Bizkaia y Araba                  :d5, 2027-09-01, 2027-11-30
    Medición de impacto y caso de éxito          :d6, 2027-07-12, 2027-12-17

    section Hitos
    Feed GTFS-RT publicado                       :milestone, done, h0, 2026-12-01, 0d
    3 semanas de datos                           :milestone, h1, 2026-12-21, 0d
    Presentación a Dbus                          :milestone, h2, 2027-01-15, 0d
    Dbus prueba nuestro feed                     :milestone, h3, 2027-03-31, 0d
    Beta con usuarios                            :milestone, h4, 2027-04-26, 0d
    Lanzamiento en Gipuzkoa                      :milestone, h5, 2027-07-01, 0d
    Caso de éxito                                :milestone, h6, 2027-12-17, 0d
```

En el diagrama, `crit` marca lo que depende de terceros (Dbus, Diputación, Gobierno Vasco).

## Camino crítico

Retraso del viaje anterior y modelo combinado → informe y presentación a Dbus (15/1) → piloto del feed con Dbus →
nuestras horas en sus canales (app, Moveuskadi, Google Maps). En paralelo, sin bloquearlo: «¿cuándo llega mi bus?»
y la beta, que permiten demostrar el valor aunque la adopción por Dbus tarde.

## Métricas de éxito

| Métrica | Hoy | Objetivo |
| --- | --- | --- |
| Error medio de la llegada prevista (buses) | 1:14 | < 1:00 |
| Llegadas acertadas a ≤ 2 min | 82 % | ≥ 90 % |
| Margen de confianza que se cumple | 79 % | 80 % ± 3 |
| Viajes de Dbus en ruta con previsión en el feed | 60 en la simulación | ≥ 95 % de los que están en ruta |
| Canales que usan nuestro feed | 0 | Dbus + Moveuskadi (+ Google Maps vía Dbus) |
| Disponibilidad del feed | — | ≥ 99,5 % |

## Riesgos principales

| Riesgo | Respuesta |
| --- | --- |
| Dbus no adopta el feed | Producto propio («¿cuándo llega mi bus?») y Moveuskadi/Gobierno Vasco como vía alternativa |
| Dbus lo percibe como competencia | El informe y el feed son primero para ellos: mejoran su servicio y su app |
| Lurraldebus y urbanos sin tiempo real | Trabajo con la Diputación desde enero; mientras, horario marcado como programado |
| Licencias de datos y privacidad | Revisión antes de publicar nada (enero–febrero) |
| La Raspberry como punto único de fallo | Servidor en la nube con la Raspberry de réplica (febrero–marzo) |
| Navidad y festivos | Calendario deducido del horario (hecho) y evaluación separada |

Las fechas son orientativas para un equipo pequeño y se revisan cada mes con las métricas diarias.
