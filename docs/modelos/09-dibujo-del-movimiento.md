# 9. Dibujo del movimiento en el navegador

Cómo mueve la app el bus entre dos respuestas de `/api/datos` (cada 15 s, `REFRESCO_MS`). La posición la da el
servidor ([05](05-posicion-en-el-mapa.md)); aquí solo se decide cómo se pasa de un punto al siguiente en la pantalla.
Código: `operadores/dbus/frontend/movimiento.js` (lo puro, probado en `tests/operadores/dbus/test_frontal.py`,
`TestPlanPorTiempo` y `TestBusesJs`) y `buses.js` (lo aplica a cada marcador).

Regla común a los dos modos: **el suavizado puede quitar tirones, pero no inventa avance ni esconde errores**. El bus
nunca pasa de lo que da el servidor en ese instante y nunca va hacia atrás: si lo nuevo queda detrás, espera. Si queda
más de 150 m atrás o más de 3 km adelante (u otro viaje), se recoloca sin animar. Tras una pausa del navegador (pestaña
en segundo plano, más de 2 s sin fotogramas) se coloca directamente en su sitio. Dentro de una burbuja de buses
(markercluster) no se anima: va de una vez al punto que toca, **como mucho una vez por respuesta** (cada `setLatLng` de
un marcador del grupo rehace las burbujas y lo recrea con el rumbo viejo). Con plan, es el punto del plan en el primer
fotograma tras la respuesta; al soltarse por el zoom, va de una vez al punto del plan de ese instante (hacia delante)
y lo sigue desde ahí.

## Con plan (`via.plan`, servidor con `--plan-dibujo`; #326, orden #334)

El servidor manda, por bus, los metros sobre el trazado de los próximos 30 s (`{"paso_s": 1, "metros": [31 valores]}`,
contrato en `operadores/dbus/README.md`). La regla del navegador es la que simula el evaluador en la ficha
[E-2026-12-17-P2](experimentos/E-2026-12-17-P2-marcha-visible.md); si cambia aquí, cambia allí antes del veredicto.

- El segundo `plan.edad_s` del plan (raíz de la respuesta: lo que la respuesta lleva guardada en el servidor, hasta
  1 s; 0 si no viene) es el instante en que llega la respuesta (`estado.recibido`). En la repetición los segundos del
  plan son de reloj simulado: se dividen por el `ritmo` (a ×10, el plan de 30 s dura 3 s).
- En cada fotograma el punto del plan para ese instante se obtiene por interpolación lineal; el bus va hacia él a
  13,9 m/s (50 km/h) como mucho, también multiplicado por el `ritmo`. Así avanza seguido a la velocidad del plan y se
  para solo donde el plan se para (paradas y semáforos, según el servidor).
- Cada respuesta sustituye al plan anterior desde la posición dibujada: no hay salto. Si el plan nuevo va por delante,
  el bus lo alcanza a 50 km/h como mucho; si va por detrás, espera a que lo alcance.
- Sin respuesta nueva, el bus se queda en el último punto del plan.
- Un repintado con la misma respuesta (cambiar de líneas, cargar un recorrido) no reinicia el plan.
- Un plan mal formado se ignora (se usa la persecución de abajo).
- Diferencias conocidas con la simulación del evaluador (`evaluacion_navegador.py`), pequeñas: el instante de
  referencia es la llegada de la respuesta (corregida con `edad_s`) y no la petición (la app va la latencia de red por
  detrás del plan); la app interpola entre
  los 31 puntos del plan y la simulación usa el dibujo continuo; la simulación no tiene burbuja ni `colocarYa`, y la
  app solo sigue el plan con la estimación activada.

## Sin plan (como hasta ahora)

El objetivo es la posición del servidor en el instante de la respuesta, fija hasta la siguiente. El bus lo persigue:
un 30 % de lo que falta por segundo, mínimo 3 m/s y como mucho 22 m/s (usuario, 9/12/2026: una corrección de 300 m se
reparte en ~14 s en vez de ~3 s). Llega en 8–10 s y espera el resto de los 15 s donde esté, a veces en mitad de la
calle: es lo que la orden #334 pide quitar, y por eso existe el plan.
