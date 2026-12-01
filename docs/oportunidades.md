# Deficiencias y oportunidades

Revisión continua de lo que falta, falla o podría marcar la diferencia. Se actualiza en cada bloque de trabajo.
**Impacto**: cuánto acerca al objetivo (horas previstas fiables para todo Gipuzkoa). **Esfuerzo**: orientativo.
Última revisión: 1/12/2026 (v0.12.0).

## Prioridad ahora

| # | Qué | Por qué importa | Impacto | Esfuerzo |
| --- | --- | --- | --- | --- |
| 4 | **Viajes de Dbus que aún no han salido**: arrastrar el retraso del viaje anterior del mismo bus | Mucha gente coge el bus en cabecera o a los pocos minutos; hoy ahí solo hay horario | Alto | Medio |
| 5 | **Medir el planificador**: con días reales, ¿cuántos transbordos propuestos se podían hacer de verdad? | Es una métrica del plan (≥ 90 %) y el mejor argumento de venta | Alto | Medio |
| 19 | **Portales**: llevar «Easo 20» al portal exacto (direcciones de OSM o el callejero oficial de Euskadi, si sus datos abiertos lo permiten) | Hoy lleva al centro de la calle | Medio | Medio |
| 21 | **Comparar sistemáticamente con Google Maps**: 30–50 trayectos reales, misma hora, y anotar diferencias | Detectar fallos como el del orden de opciones antes que los usuarios | Alto | Bajo |
| 22 | **Precio del billete** (tarifas de los GTFS: `fare_attributes`/`fare_rules`, y Mugi) | Google lo muestra; es información que el usuario espera | Medio | Medio |
| 20 | **Probar Planifica con usuarios reales** en el móvil (teclado abierto, mi ubicación por HTTPS) | Es lo que decidirá si se entiende | Alto | Bajo |

## Siguiente

| # | Qué | Por qué importa | Impacto | Esfuerzo |
| --- | --- | --- | --- | --- |
| 6 | **Acceso estable sin túnel SSH** (por ejemplo Tailscale o Cloudflare Tunnel) | El túnel se cae a menudo; para la demo y la beta hace falta una dirección fija. Requiere tu decisión (servicio externo) | Alto | Bajo |
| 7 | **Trenes de Renfe en el mapa** (posición cada 20 s) y estaciones de Euskotren con su previsión | Mapa multimodal visible; Renfe es el mejor dato en tiempo real que tenemos | Medio | Bajo |
| 8 | **Evaluar el tiempo real de Renfe y Euskotren** como hicimos con Dbus | Si su previsión falla (como la de Dbus), la mejoramos con nuestro modelo | Medio | Medio |
| 9 | **Probabilidad de llegar al transbordo** con los márgenes de cada tramo | «Llegas al tren con un 90 %»: diferencial frente a cualquier planificador | Alto | Medio |
| 10 | **Recuperar el 12 % de viajes de Dbus** cuyo horario no encaja con su trazado | Hoy usan tiempos de tramo en vez del retraso por GPS | Medio | Medio |
| 11 | **Copias fuera de la Raspberry** (al PC o a la nube) | Un fallo del SSD perdería todo el histórico | Medio | Bajo |

## Más adelante

| # | Qué | Impacto | Esfuerzo |
| --- | --- | --- | --- |
| 12 | Caminos a pie por calles reales (OpenStreetMap) en vez de línea recta × 1,3 | Medio | Medio |
| 13 | Lurraldebus: buscar si existe otra fuente legal de tiempo real; mientras, mostrar la fiabilidad histórica de su horario | Alto | Alto |
| 14 | Filtrar las alertas de Renfe a Gipuzkoa (llegan las de toda España) | Bajo | Bajo |
| 15 | Posición estimada de los trenes de Euskotren a partir de sus previsiones por estación (no publica GPS) | Medio | Medio |
| 16 | Vigilar que Dbus publique el horario del 6/1 (hoy sale sin servicio) | Bajo | Bajo |

## Hecho (de esta lista)

- 1/12: paradas unificadas y buscador · alternativas del planificador · festivos · horas previstas en el planificador.
- 1/12 (v0.10.0): red multimodal automática cada día · API del planificador · planificador en el mapa.
- 1/12 (v0.11.0): callejero (calles, barrios, lugares de interés) · tramos por la calle · Planifica en el móvil.
