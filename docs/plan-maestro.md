# Gipuzkoa en tiempo real · Plan maestro

Versión del 1/12/2026 (actualizada con la v0.9.0). Página para presentar: https://claude.ai/artifact/2UVFr154wFRGq5cx6taRTy

**Objetivo**: que cualquier persona en Gipuzkoa sepa cuándo llega de verdad su bus o su tren, si llega al transbordo y
cuánto puede fiarse de esa hora. Horas previstas con datos reales, no horarios programados. Lanzamiento en Gipuzkoa en
julio de 2027 y extensión a Euskadi a final de año.

**Dónde estamos (1/12/2026)**: error medio de la llegada 1:14 (Dbus 2:40), 82 % de llegadas a ≤ 2 min (Dbus 54 %),
margen «4–7 min» que se cumple el 79 %, 21 operadores en una sola red (2.546 paradas, 8.264 viajes al día) y
**planificador con horas previstas** funcionando en vivo (Dbus, Renfe y Euskotren).

## Avance

| Versión | Fecha | Qué cierra del plan |
| --- | --- | --- |
| v0.10.0 | 1/12/2026 | Red diaria automática · API del planificador · **pestaña Planifica en el mapa** |
| v0.9.0 | 1/12/2026 | Festivos · **horas previstas en el planificador** (previsto hasta el 29/1: adelantado ~8 semanas) |
| v0.8.0 | 1/12/2026 | Red de 21 operadores y RAPTOR · paradas unificadas y buscador · primera afinación de alternativas |
| v0.7.0 | 1/12/2026 | Margen de confianza y análisis diario |
| v0.6.0 | 30/11/2026 | Mapa Dbus en vivo y simulación |

Detalle en [CHANGELOG.md](../CHANGELOG.md), [diario.md](diario.md) y [oportunidades.md](oportunidades.md).

**Cambios al plan por el adelanto**: lo que se libera en diciembre se dedica a la API del planificador, al
planificador en el mapa y a medir los transbordos con días reales; la beta puede adelantarse si se mantiene el
ritmo.

## Diagrama de Gantt

```mermaid
gantt
    title Gipuzkoa en tiempo real (dic. 2026 – dic. 2027)
    dateFormat YYYY-MM-DD
    axisFormat %b %y
    todayMarker stroke-width:3px,stroke:#c2410c

    section Datos y plataforma
    Recogida continua, copias y vigilancia     :active, d1, 2026-11-26, 2027-12-31
    Paradas unificadas y búsqueda por nombre    :done, d2, 2026-12-01, 2026-12-02
    Festivos y periodos especiales              :done, d3, 2026-12-01, 2026-12-02
    Servidor en la nube y copias externas       :d4, 2027-02-01, 2027-03-15
    Extensión a Bizkaia y Araba                 :d5, 2027-09-01, 2027-11-30

    section Modelos de predicción
    Llegada GPS, margen, posición, evaluación   :done, m0, 2026-11-27, 2026-12-01
    Modelo combinado (2–3 semanas de datos)     :m1, 2026-12-14, 2027-01-08
    Previsión de trenes (Renfe, Euskotren)      :m2, 2026-12-14, 2027-01-22
    Pérdida gradual del retraso                 :m3, 2027-01-11, 2027-01-29
    Tráfico en vivo con los buses de delante    :m4, 2027-01-25, 2027-03-05
    Aprendizaje automático (3 meses de datos)   :m5, 2027-03-01, 2027-04-16
    Detección de incidencias                    :m6, 2027-03-15, 2027-04-30
    Lurraldebus en tiempo real (terceros)       :crit, m7, 2027-04-01, 2027-06-15

    section Planificador multimodal
    Red de 21 operadores y RAPTOR               :done, p0, 2026-11-30, 2026-12-01
    Afinar alternativas, transbordos, caminata  :active, p1, 2026-12-01, 2026-12-30
    Horas previstas en el planificador (v1)     :done, p2, 2026-12-01, 2026-12-02
    Red diaria automática y API planificador    :done, p2b, 2026-12-01, 2026-12-02
    Planificador en el mapa (v1)                :done, p2c, 2026-12-01, 2026-12-02
    Medir transbordos con días reales           :p2d, 2026-12-21, 2027-01-15
    Probabilidad de llegar al transbordo        :p3, 2027-02-01, 2027-02-26
    Caminos a pie por calles reales             :p4, 2027-03-01, 2027-03-26
    Replanificación si se pierde un transbordo  :p5, 2027-04-05, 2027-05-07

    section Producto
    Mapa Dbus en vivo y simulación              :done, a0, 2026-11-29, 2026-12-01
    API pública de tiempo real y planificador   :a1, 2027-01-11, 2027-02-12
    App web móvil multimodal                    :a2, 2027-02-01, 2027-04-09
    Accesibilidad, euskera y castellano         :a3, 2027-03-15, 2027-04-23
    Beta cerrada con 100 personas               :a4, 2027-04-26, 2027-06-04
    Mi viaje: avisos de retraso y transbordo    :a5, 2027-05-03, 2027-06-11
    Lanzamiento público en Gipuzkoa             :a6, 2027-06-21, 2027-07-09

    section Alianzas y difusión
    Informe de resultados para Dbus             :e1, 2026-12-14, 2027-01-08
    Licencias de datos y privacidad             :e2, 2027-01-04, 2027-02-12
    Diputación y Gobierno Vasco (terceros)      :crit, e3, 2027-01-18, 2027-03-31
    Acuerdo de datos con Dbus (terceros)        :crit, e4, 2027-02-01, 2027-05-28
    Medición de impacto y caso de éxito         :e5, 2027-07-12, 2027-12-17

    section Hitos
    Base lista                                  :milestone, done, h0, 2026-12-01, 0d
    3 semanas de datos                          :milestone, h1, 2026-12-21, 0d
    Presentación a Dbus                         :milestone, h2, 2027-01-15, 0d
    Planificador con horas previstas            :milestone, done, h3, 2026-12-01, 0d
    Beta con usuarios                           :milestone, h4, 2027-04-26, 0d
    Lanzamiento en Gipuzkoa                     :milestone, h5, 2027-07-01, 0d
    Caso de éxito                               :milestone, h6, 2027-12-17, 0d
```

En el diagrama, `crit` marca lo que depende de terceros (Diputación, Gobierno Vasco, Dbus).

## Camino crítico

Acumular datos (3 semanas) → modelo combinado y trenes → horas previstas en el planificador → app web móvil → beta con
100 personas → lanzamiento en Gipuzkoa.

En paralelo, sin bloquear el lanzamiento: tiempo real de Lurraldebus y datos de mayor frecuencia de Dbus. Si llegan,
mejoran mucho el resultado; si no, el producto funciona con lo que hay y muestra el horario donde no hay tiempo real.

## Métricas de éxito

| Métrica | Hoy | Objetivo en el lanzamiento |
| --- | --- | --- |
| Error medio de la llegada prevista | 1:14 | < 1:00 |
| Llegadas acertadas a ≤ 2 min | 82 % | ≥ 90 % |
| Margen de confianza que se cumple | 79 % | 80 % ± 3 |
| Transbordos propuestos que se pueden hacer | — | ≥ 90 % |
| Error de la posición del bus en el mapa | 144 m | < 100 m |
| Disponibilidad del servicio | — | ≥ 99,5 % |

## Riesgos principales

| Riesgo | Respuesta |
| --- | --- |
| Lurraldebus y urbanos sin tiempo real | Horario marcado como «programado»; trabajo con la Diputación desde enero |
| Licencias de datos y privacidad | Revisión antes de publicar nada (enero–febrero) |
| Dbus lo percibe como competencia | Planteamiento colaborativo: el informe y la mejora son primero para ellos |
| La Raspberry como punto único de fallo | Servidor en la nube con la Raspberry de réplica (febrero–marzo) |
| Navidad y festivos | Calendario de días especiales y evaluación separada |
| Cambios de formato en los datos | Vigilante con avisos y pruebas automáticas |

Las fechas son orientativas para un equipo pequeño y se revisan cada mes con las métricas diarias.
