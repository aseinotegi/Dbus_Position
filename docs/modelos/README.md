# Modelos predictivos: la biblia del proyecto

El valor del proyecto no está en la interfaz ni en la recogida de datos, sino en **predecir bien cuándo llega el
autobús y dónde está ahora**, con los mismos datos públicos que ya tiene Dbus. Esta carpeta explica qué modelos
usamos, por qué, cómo se calculan, cómo se miden y cómo se mejoran. Está pensada para estudiarla en orden y para
apoyar cualquier presentación.

Las cifras son las medidas con el histórico real del 27/11 al 30/11/2026 (unas 600.000 llegadas comparadas). Se
actualizan solas cada día en `metricas_diarias.jsonl` (ver [06](06-evaluacion-e-iteracion.md)).

## El núcleo en una frase

> Con el GPS de cada bus medimos su retraso real en segundos, lo proyectamos sobre el horario para prever la
> llegada a cada parada, le ponemos un margen calibrado con lo que ha pasado otros días, y movemos el bus por su
> calle hasta donde estará ahora mismo. Todo se comprueba cada día contra lo que ocurrió de verdad.

## Resultado actual frente a Dbus

| | Dbus hoy | Nosotros |
| --- | --- | --- |
| Error medio de la hora de llegada | 2:40 | **1:14** |
| Llegadas acertadas a ≤ 2 min | 54 % | **82 %** |
| Error a 0–3 min de llegar | 2:23 | **0:39** |
| Margen de confianza | no tiene | «4–7 min»: acierta el **79 %** (objetivo 80 %) |
| Bus en el mapa | último GPS, ~1:46 de retraso (630 m de error) | posición estimada sobre la calle (**144 m**) |

## Índice

| | Documento | Qué responde |
| --- | --- | --- |
| 1 | [Datos de entrada](01-datos-de-entrada.md) | Qué ingredientes entran al modelo, cómo se limpian y qué es la «verdad» con la que nos medimos |
| 2 | [Previsión de llegada](02-prevision-de-llegada.md) | Los cuatro métodos, por qué gana el retraso medido por GPS y la regla de cabecera |
| 3 | [Margen de confianza](03-margen-de-confianza.md) | Cómo pasamos de «5 min» a «4–7 min» y cómo sabemos que acierta el 80 % |
| 4 | [Tiempos de tramo](04-tiempos-de-tramo.md) | El modelo que aprende cuánto se tarda entre paradas según el día y la hora |
| 5 | [Posición en el mapa](05-posicion-en-el-mapa.md) | Cómo dibujar el bus entre dos GPS sin saltos ni retrocesos |
| 6 | [Evaluación e iteración](06-evaluacion-e-iteracion.md) | Cómo medimos, qué trampas evitamos y el protocolo para mejorar un modelo |
| 7 | [Hoja de ruta de los modelos](07-hoja-de-ruta.md) | Qué viene: tráfico en vivo, modelos más potentes, otras redes y planificador |
| 10 | [Renfe: retraso a lo largo de la línea](10-renfe-retraso-por-la-linea.md) | Si el retraso de la C1 se recupera o se pierde por el camino, el error en las estaciones lejanas y la franja que acierta 8 de cada 10 (#537) |
| | [Glosario](08-glosario.md) | Términos y siglas |

## Mapa del sistema

```
 Dbus (Moveuskadi) ──► recolector ──► PostgreSQL (esquema dbus) ──┬─► mapa en vivo (:8002)
   GPS cada 2 min        cada ~20 s      posiciones, retrasos      │     llegada + margen + posición
   retraso (TripUpdates)                                           ├─► simulación (:8003)
   GTFS (horarios, trazados)                                       │     reproduce un día y puntúa
                                                                   └─► análisis diario (04:30)
                                                                         evaluación, calibración,
                                                                         métricas día a día
```

## Dónde está el código

| Pieza | Fichero |
| --- | --- |
| Pasos por parada (la «verdad») | `operadores/dbus/backend/historico/pasos_por_parada.py` |
| Lectura del histórico | `operadores/dbus/backend/historico/postgres.py` |
| Tiempos de tramo | `operadores/dbus/backend/prediccion/tiempos_de_tramo.py` |
| Evaluación de llegadas | `operadores/dbus/backend/prediccion/evaluacion.py` |
| Margen de confianza | `operadores/dbus/backend/prediccion/margen.py` |
| Evaluación de la posición | `operadores/dbus/backend/prediccion/evaluacion_posicion.py` |
| Análisis diario | `operadores/dbus/backend/prediccion/analisis_diario.py` |
| Llegada y posición en vivo | `operadores/dbus/backend/mapa/servidor.py` |
| Movimiento por la calle | `operadores/dbus/frontend/app.js` (sección «movimiento a lo largo del recorrido») |
