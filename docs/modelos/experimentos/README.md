# Registro de experimentos (dueño: modelos-evaluador)

Una ficha por experimento, también los fallidos. La ficha se registra **antes** de ver el resultado, con la
hipótesis, la métrica y el umbral, y no se reescribe después: el resultado y la decisión se **añaden** al final
(secciones «Resultado» y «Decisión»), con su fecha y su commit. Un cambio de planteamiento es una ficha nueva.

- Fecha de registro: la del commit que añade la ficha aquí. Si el investigador la escribió antes en su rama, se cita
  ese commit y su texto se copia **literalmente** en un bloque citado; las condiciones del evaluador van aparte.
- Datos: el investigador ajusta y explora en `exp_investigacion`, sin los días reservados. El evaluador da el
  veredicto sobre los días reservados en `exp_completa`, con todo lo aprendido congelado. Las fechas reservadas no se
  publican hasta el veredicto ([experimentos/reservado/README.md](../../../experimentos/reservado/README.md)).
- «Día» es siempre el día natural de Madrid, de 00:00 a 24:00 (como `sql_quitar_reservados`, #263).
- **Cada veredicto se da antes de que el panel vuelva a mostrar el día reservado.** El panel no desglosa por fecha
  los días desde el lunes de la semana anterior a su pasada (regla de `evaluacion_reservados.py`, que no usa la
  lista de reservados para no revelarla), pero su ventana es de 14 días: un día vuelve a verse en el desglose por
  fecha desde el segundo lunes posterior a él. Si un veredicto no puede darse antes, el investigador no usa
  ninguna instantánea del panel a partir de ese lunes hasta el veredicto (para #260 ya rige no usar ninguna
  posterior a la del 14/12/2026).
- Veredicto: criterio para pasar a producción del 9/12/2026 (llegada, por línea, posición, experiencia y vídeo de
  repetición) más las medidas de abajo, FAVORABLE o DESFAVORABLE con la tabla de cifras.

## Cifra pública

[precision-publica.md](precision-publica.md) da la precisión vigente de la llegada de producción para la página
«cómo de bien acertamos» (#316), con sus datos en [precision-publica.json](precision-publica.json). No es un
experimento: se vuelve a medir con cada cambio de la llegada en producción, sin días reservados.

## Medidas de lo que duele (orden #264 de la dirección, fijadas el 14/12/2026 antes de ver resultados)

Ninguna mejora de modelo se aprueba si empeora cualquiera de estas dos medidas, aunque baje el error medio.

**LL-ANTES: el bus llega antes de lo dicho.**

- Población: las previsiones de llegada que genera `evaluacion.evaluar` (en cada GPS recibido, a cada parada por
  delante con paso real entre 0 y 60 min después de recibirlo, solo con retraso de Dbus vigente) cuyo **tiempo
  restante según C** (`hora prevista por C − instante de recepción del GPS`) está en [120 s, 600 s]. Es la misma
  población para la referencia y para el candidato (comparación pareada).
- Medida, para un modelo M: porcentaje de la población en que el paso real ocurre **más de 60 s antes de la hora
  prevista por M** (`real < prevista_M − 60 s`). Para la referencia, M = C; para el candidato, su propia previsión.
- Franja: la de la **hora prevista de paso por C**, en hora de Madrid; «16–20 h» es [16:00, 20:00).

**MAPA-DETRÁS: el bus se dibuja por detrás de donde está.**

- Población: los instantes de `evaluacion_posicion.py` para la estrategia `ESTRATEGIA_MAPA` (la del mapa en el
  commit del veredicto; hoy `continuo_sin_retroceso`): cada 10 s desde que se recibe un GPS hasta que se recibe el
  siguiente (si llega en ≤ 300 s), con «real» = la posición interpolada entre los dos GPS que rodean el instante
  (separados ≤ 330 s), como en ese módulo.
- Medida: porcentaje de instantes en que la posición dibujada queda **más de 150 m por detrás** de la real a lo largo
  del recorrido (`dibujada < real − 150 m`). Franja: la hora de Madrid del instante.

**Umbrales de «no empeora»** (candidato menos referencia, en puntos porcentuales, pp, sobre los días reservados):

| Ámbito | LL-ANTES | MAPA-DETRÁS |
| --- | --- | --- |
| Conjunto de los días reservados | ≤ +0,2 pp | ≤ +0,2 pp |
| Cada día reservado | ≤ +0,5 pp | ≤ +0,5 pp |
| Cada línea con ≥ 300 previsiones (o instantes) en la población | ≤ +2 pp | ≤ +2 pp |
| Franja [16:00, 20:00) | ≤ +1 pp | ≤ +1 pp |
| Cada línea prioritaria de #264 (33, 13, 31, 24, 36 y 46), por separado, con ≥ 300 previsiones (o instantes) | ≤ +1 pp | ≤ +1 pp |

Una línea, prioritaria o no, con menos de 300 en la población se publica sin umbral. Se publican también por
franja y por parada (paradas con ≥ 100), sin umbral propio: sirven para explicar el veredicto. Un candidato que
solo cambia la llegada debe dejar MAPA-DETRÁS idéntico.

## Orden de las hipótesis de #260 (dirección, #264)

H2 → H1 → H3. Como H2 va primero, se prueba **sobre C**: ver su ficha.

| Ficha | Experimento | Registrada | Estado |
| --- | --- | --- | --- |
| [E-2026-12-14-H2](E-2026-12-14-H2-sesgo-por-parada.md) | Cola de llegada: sesgo por parada, sobre C (#260, orden #264) | 14/12/2026 | Registrada, sin datos (#91); la primera |
| [E-2026-12-14-H1](E-2026-12-14-H1-mezcla-gps-tramos.md) | Cola de llegada: mezcla de C y D por celda (#260) | 14/12/2026 | Registrada, sin datos (#91) |
| [E-2026-12-14-H3](E-2026-12-14-H3-factor-tramos.md) | Cola de llegada: sesgo de los tramos por antelación (#260) | 14/12/2026 | Registrada, sin datos (#91) |

## Posición en el mapa

| Ficha | Experimento | Registrada | Estado |
| --- | --- | --- | --- |
| [E-2026-12-17-P1](E-2026-12-17-P1-pausas-paradas.md) | Pausas del bus dibujado en paradas y semáforos (#326) | 17/12/2026 | Registrada con la referencia medida; el candidato ya tenía una primera versión (ver «Registro»); sin resultado |
| [E-2026-12-17-P2](E-2026-12-17-P2-marcha-visible.md) | Cómo se ve moverse el bus: marcha a 30–50 km/h, pausas solo en paradas y semáforos, servidor y navegador (#334, #326) | 17/12/2026 | Registrada antes de cualquier candidato nuevo; adenda 1 (límites de error del director, retraso del servidor) y adenda 2 (retraso y anclaje concretos, posiciones de parada corregidas, guarda de llegada), antes de medir con los días reservados; [referencia remedida](E-2026-12-17-P2-referencia.md) publicada antes de medir con los días reservados; adenda 3 (fronteras de velocidad del navegador y recolocaciones); [guarda de llegada de #343 en investigación](E-2026-12-18-guarda-llegada-343-investigacion.md): no pasa por LL-ANTES |
| [E-2026-12-17-P3](E-2026-12-17-P3-semaforos-y-cambio-de-viaje.md) | Plan de movimiento: semáforos agrupados, espera máxima en semáforo y sin salto al cambiar de viaje, frente a M (#358) | 17/12/2026 | Registrada antes de que el investigador mida el candidato; adenda 1 (variantes V1–V3, regla de elección y comparación múltiple), después de ver cifras del candidato y antes de medir ninguna variante; [referencia M](E-2026-12-17-P3-referencia.md) publicada antes de medir ninguna variante; aclaraciones del método, sin cambiar umbrales; [elección en investigación](E-2026-12-17-P3-variantes-investigacion.md): ninguna de V1–V3 cumple, sin veredicto; adenda 2 (una sola variante, W, y un único intento), antes de medirla; [único intento de W](E-2026-12-17-P3-W-investigacion.md): no cumple, sin veredicto |
