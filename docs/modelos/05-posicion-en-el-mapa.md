# 5. Posición del bus en el mapa

Cada GPS de Dbus llega **1:46 después** de tomarse y el siguiente llega **2 min** más tarde. Si dibujamos el bus en
el último GPS, siempre está atrasado entre 1:46 y casi 4 min: unos **630 m** de media. La pregunta es cómo
dibujarlo entre dos GPS sin que haga cosas raras (saltos, retrocesos, cortar curvas).

## Lo que medimos (`evaluar-posicion`)

Se reproduce el pasado cada 10 s: dónde dibujaría el bus cada estrategia con lo recibido hasta entonces, y dónde
estaba de verdad (interpolado entre el GPS anterior y el posterior, que en el pasado sí conocemos). 1.092.145
instantes de 7.635 viajes.

| Estrategia | Error mediano | ≤ 100 m | Retrocesos al llegar el GPS |
| --- | --- | --- | --- |
| Quieto en el último GPS | 630 m | 8 % | 0 % (salta 450 m de golpe) |
| Avanzar desde la recepción (primera versión) | 410 m | 10 % | 33 % |
| Un paso intermedio a los 60 s | 472 m | 12 % | 16 % |
| Por paradas | 386 m | 16 % | 3 % |
| Avanzar desde la hora del GPS | 142 m | 39 % | 16 % |
| **Avanzar desde la hora del GPS, sin retroceder** | **144 m** | **39 %** | **0 %** |

## La clave: recuperar el retraso de publicación

Al recibir un GPS, ese dato ya tiene ~1:46. La estrategia ganadora no lo dibuja tal cual: calcula **cuánto habrá
avanzado el bus desde que se tomó**, con los tiempos de tramo ([04](04-tiempos-de-tramo.md)) (desde la v0.46.0, sin el ritmo del bus: empeoraba la posición).
Las estrategias que parten del momento de recepción (incluida la del paso intermedio) siguen arrastrando ese
retraso y por eso apenas mejoran.

## Reglas (`servidor.py`, `estimacion`)

1. **Punto de partida**: la posición del GPS sobre el recorrido y su hora.
2. **Avance**: tiempos de tramo, desde la hora del GPS hasta ahora (el ritmo del bus solo se usa en las llegadas).
3. **Cabecera**: si está en la primera parada, no avanza hasta su hora de salida.
4. **Tope**: no pasa de la **5.ª parada** por delante del último GPS (hasta la v0.64.0, la 2.ª; ver abajo).
5. **Retención**: si pasan **4 min** desde que se recibió el GPS sin otro nuevo, deja de avanzar (algo pasa).
6. **Caducidad**: con un GPS de más de **10 min**, no se estima.
7. **Nunca hacia atrás**: si el GPS nuevo deja la estimación por detrás de lo ya dibujado, el bus **espera** donde
   está hasta que la estimación lo alcanza.

## Por defecto, estimado (desde el 7/12/2026)

Del 2/12 al 7/12 el mapa dibujaba el bus **en su último GPS** (la estimación era una opción escondida): 622 m de
error mediano, frente a 135 m estimado (evaluación diaria del 23/11 al 7/12, 3,9 millones de instantes). Desde la
v0.43.0 la estimación vuelve a ser lo normal; quien la desactiva en «Acerca de los datos» la mantiene desactivada.

## Cómo se mueve en pantalla (`app.js`)

Medir bien no basta: también tiene que verse bien.

- **Por la calle, no en línea recta.** El navegador recibe el trazado de cada línea (puntos y metros acumulados) y
  mueve el bus a lo largo de él. En las curvas sigue la calle.
- **Gira con la calle.** La orientación se calcula entre 15 m antes y 15 m después del bus (suaviza trazados con
  muchos vértices) y nunca da vueltas de 360°.
- **Persigue, no salta.** El bus se acerca a su posición objetivo un ~28 % de lo que le falta cada segundo
  (constante de 3 s), con un mínimo de 3 m/s y, desde la v0.65.0, **como mucho 22 m/s (~80 km/h)**: una corrección
  de 300 m se reparte en ~14 s en vez de verse como un acelerón de 3 s.
- **Salto directo** solo si cambia de viaje o la diferencia es mayor de 3 km.
- **El último GPS** se muestra como un punto pequeño sobre el recorrido, unido al bus por una línea de puntos.

## Qué esperar

Error mediano de ~110 m en el primer minuto tras recibir el GPS, ~175 m entre 1 y 2 min y ~255 m a partir de ahí.
El bus del mapa es una **referencia aproximada**; lo que se promete es la hora de llegada.

## Tope de 2 a 5 paradas (9/12/2026, v0.65.0)

**Problema (usuario)**: los buses se quedaban quietos 1–2 min y, al llegar el GPS, avanzaban de golpe. **Causa**: el
GPS se publica ~1:45 después de tomarse y el siguiente llega 2 min más tarde, así que el último GPS llega a tener
~3:45 (en el mapa, edad mediana 183 s); en ese tiempo el bus ya ha pasado más de dos paradas y la estimación chocaba
con el tope y se quedaba allí: en producción, el 54 % de los buses estaba
en el tope y el 53 % no se había movido en 10 s.

Medido con `evaluar-posicion --dias 7` (18.638 viajes, 2,76 millones de instantes). «Parado en el mapa»: el bus
dibujado se mueve menos de 5 m en 10 s mientras el real avanza más de 30 m.

| Tope | Error mediano | p90 | Saltos > 300 m al llegar el GPS | Parado en el mapa |
| --- | --- | --- | --- | --- |
| 2 paradas (hasta la v0.64.0) | 139 m | 498 m | 36 % | 52 % |
| 3 paradas | 116 m | 376 m | 17 % | 26 % |
| 4 paradas | 113 m | 351 m | 9 % | 16 % |
| **5 paradas** | **112 m** | **347 m** | **6 %** | **13 %** |
| 6 paradas | 112 m | 347 m | 5 % | 12 % |

Se elige 5: a partir de ahí apenas mejora y el tope sigue protegiendo de una estimación desbocada. Queda un 13 % de
tiempo parado en el mapa que no se ha desglosado (candidatos: retención tras 4 min sin GPS y espera tras un GPS que
queda por detrás de lo dibujado). La prueba es `tests/operadores/dbus/test_posicion_mapa.py`.

## Mejoras previstas

- Ajustar la constante de persecución y el tope de paradas con los datos diarios.
- Usar los buses de delante como sensor de tráfico ([07](07-hoja-de-ruta.md)).

## Experimentos del 7/12/2026 (el ritmo, retirado de la posición en la v0.46.0)

Con 22.134 viajes (29/11–7/12), el **ritmo del propio bus** que aplica el mapa empeora la posición: 153 m de mediana
frente a 135 m sin él (p90 509 frente a 486 m); suavizado, 140 m. El retraso de un tramo apenas predice el del
siguiente (correlación 0,21). El **bus de delante** en el mismo tramo, tampoco (0,11–0,15, sin mejora medible). Los
**semáforos** (391 en Donostia según OpenStreetMap; sus ciclos no son públicos) no explican la dispersión de los
tramos (0,04). Conclusión: el modelo por tramo, tipo de día y hora ya recoge lo predecible; lo que queda es ruido.

**«El letrero manda» (v0.58.1, retirado en la v0.58.2)**: forzar el bus pasada toda parada cuya hora prevista
(horario + retraso del último GPS) + 60 s ya pasó empeoraba la posición (135 → 149 m de mediana; ≤ 100 m, 41 → 37 %).
La hora prevista se adelanta cuando el bus va perdiendo tiempo; el avance por tramos acierta más.

**¿Cuándo ha pasado un bus? (7/12/2026, `evaluar-pasos`)**: con certeza, solo cuando llega un GPS más allá de la
parada (2–4 min después del paso real). Sobre 312.986 pasos, dar el bus por pasado con su hora prevista + 60 s se
adelantaba el 7,9 % de las veces; con la de Dbus, el 32,9 %; con el GPS, nunca. Desde la v0.59.0 el letrero dice
«Pasando» hasta esa confirmación, y el análisis diario lo vigila.

**Fuera de alcance**: un GPS más frecuente o con menos retraso. Depende de la infraestructura de Dbus y no va a
cambiar (7/12/2026): las mejoras tienen que salir del modelo, con un GPS cada 120 s publicado 107 s después.
