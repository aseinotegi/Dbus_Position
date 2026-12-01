# Gipuzkoa en tiempo real · Plan maestro

Versión del 1/12/2026, reorganizada con el nuevo enfoque (v0.13.0). Página para presentar:
https://claude.ai/artifact/2UVFr154wFRGq5cx6taRTy

## Enfoque: ser el motor de predicción, no otra app

**Decisión del 1/12/2026.** Competir con Google Maps como planificador es una batalla perdida: calles, caminos a
pie, comercios, precios, tráfico y, sobre todo, ya está en el móvil de todo el mundo. En el mejor caso empatamos con
su primera opción.

Donde ganamos es **la hora real de los buses**. Nuestra previsión tiene un error medio de **1:14 frente a 2:40** de la
previsión oficial de Dbus, que acierta incluso peor que el horario. Si Google muestra «tiempo real» de Dbus, muestra
la previsión de Dbus: no competimos contra Google, sino contra el dato que Google recibe. En los trenes (Renfe,
Euskotren) el dato oficial ya es bueno y la carretera no les afecta: ahí aportamos poco.

Por eso el producto es:

1. **Un feed de tiempo real estándar (GTFS-RT) con nuestras previsiones.** Si Dbus lo adopta, su app, Moveuskadi y
   el propio Google Maps mostrarían nuestras horas. Hacemos que Google acierte en Gipuzkoa.
2. **El mejor modelo de llegada de buses**: retraso del viaje anterior del mismo bus, tráfico en vivo con los buses
   de delante, modelos por franja y día, y su margen de confianza.
3. **Información para los operadores**: puntualidad, tramos lentos, agrupamientos, salidas adelantadas y propuestas
   de ajuste del horario. Google no da nada de eso.
4. **Para el usuario, una sola cosa que Google no hace bien**: «¿cuándo llega mi bus?» con margen, en el mapa, en la
   parada o en una pantalla; y, como extra, «¿llego al transbordo?» con probabilidad.

El **planificador queda congelado** (funciona, sirve para demos y como base de la probabilidad de transbordo), sin
invertir más en caminos a pie, precios, portales ni comparaciones con Google.

**Dónde estamos (1/12/2026)**: previsión de Dbus con 1:14 de error medio y 82 % de llegadas a ≤ 2 min (Dbus 54 %),
margen «4–7 min» que se cumple el 79 %, **feed GTFS-RT publicado** y validado con la librería oficial de Google.

## Avance

| Versión | Fecha | Qué cierra del plan |
| --- | --- | --- |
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

Detalle en [CHANGELOG.md](../CHANGELOG.md), [diario.md](diario.md) y [oportunidades.md](oportunidades.md).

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
