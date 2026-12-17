# E-2026-12-17-P1 · Pausas del bus dibujado en paradas y semáforos, nunca a media calle (#326)

Idea del director (16/12/2026), prioridad 1 desde el 17/12/2026. Ficha del evaluador, registrada **antes** de que
exista el candidato y antes de medirlo. Lo único medido al registrarla es la referencia (el mapa actual) sobre días
de `exp_investigacion`, que no son de la reserva: sección «Punto de partida».

## Hipótesis

Entre dos GPS el mapa avanza el bus a ritmo uniforme dentro de cada tramo y, cuando tiene que esperar (estimación
retenida tras 4 min sin GPS, GPS nuevo que deja la estimación por detrás de lo dibujado, tope de paradas), espera
**donde esté**: a veces en una rotonda o a media calle. Si el dibujo entre GPS concentra las pausas en las
**paradas** (tiempo de parada típico, por parada, hora y tipo de día, del histórico) y en los **semáforos** del
trazado (pausas cortas si sobra tiempo), y toda espera ocurre en la última parada o semáforo antes del punto, el
tiempo con el bus quieto **fuera** de una parada o un semáforo baja claramente sin empeorar el error de posición ni
los saltos al llegar el GPS.

## Candidato

El que entregue el investigador (`modelos-investigador`, #326): una función de dibujo que, con la misma información
que hoy (GPS, su hora y la de recepción, tiempos de tramo, horario, base dibujada antes del GPS), devuelve los metros
dibujados en cada instante. Sus parámetros (tiempos de parada por parada, hora y tipo de día; duración de las pausas
en semáforos; reparto del tiempo sobrante) se ajustan **solo** con `exp_investigacion` y se congelan antes del
veredicto. Si el candidato cambia también la llegada, debe dejar LL-ANTES idéntica (aquí solo cambia el dibujo).

Referencia: la estrategia del mapa en el commit del veredicto (`ESTRATEGIA_MAPA`, hoy `continuo_sin_retroceso` de
`evaluacion_posicion.py`, la misma regla que `servidor.py` `estimacion`).

## Métricas y umbrales (fijados el 17/12/2026, antes de ver el candidato)

Todas sobre los instantes de `evaluacion_posicion.py` (cada 10 s desde que se recibe un GPS hasta el siguiente, si
llega en ≤ 300 s, con «real» interpolado entre los GPS que lo rodean si están a ≤ 330 s), pareadas: los mismos
instantes para la referencia y el candidato.

**Zona de parada o semáforo.** La posición dibujada está a **≤ 30 m a lo largo del recorrido** de una parada del
viaje (su proyección sobre el trazado, `rec.paradas`) o de un semáforo de OpenStreetMap (`highway=traffic_signals`)
que quede a ≤ 20 m del trazado (proyectado igual). Por qué 30 m: el bus mide 12–18 m y para con el morro o la cola
junto al poste, a veces detrás de otro bus; la proyección del GPS y de la parada sobre el trazado tiene unos 10–20 m de
error; en un semáforo el bus para detrás de la línea, con uno o dos coches delante (~10–25 m). Con 15 m se clasificaría
como «fuera» un bus parado de verdad en la parada; con 50 m las zonas tapan buena parte del centro (ver la cobertura en
«Punto de partida») y la métrica dejaría de distinguir. Se publican también 15 y 50 m, sin umbral. El fichero de
semáforos es el extracto de Geofabrik usado al registrar la ficha (840 nodos en Gipuzkoa); el veredicto usa ese mismo
fichero para la referencia y el candidato.

**Quieto en el mapa**: en el paso de 10 s el bus dibujado avanza menos de 5 m (`PARADO_M`).

### Métrica principal: PARADO-FUERA

Porcentaje de **todos** los pasos de 10 s (cada instante con el anterior del mismo intervalo entre GPS) en que el bus
dibujado está quieto **fuera** de una zona de parada o semáforo; la zona es la de la posición dibujada al final del
paso. Se usa todo el tiempo y no solo el de «bus real en marcha» porque el real es una interpolación lineal entre dos GPS
separados ~2 min: no sabe dónde se para el bus de verdad, y no debe decidir dónde es realista una pausa.

| Umbral de aprobación (días reservados) | |
| --- | --- |
| Conjunto | candidato ≤ **50 %** de la referencia (la reduce al menos a la mitad) |
| Por día | baja en ≥ 2 de 3 días (periodo transitorio) o ≥ 5 de 7 (con 4 semanas) |
| Por línea con ≥ 3.000 pasos | ninguna sube más de +1 pp |

### Guardas (ninguna puede fallar)

La comparación es siempre con la referencia medida en los mismos días reservados; las cifras del 9/12 (`evaluar-posicion
--dias 7`) y las del 17/12 (abajo) solo orientan.

| Medida | 9/12 (7 días) | 17/12 (`exp_investigacion`) | Umbral en los días reservados |
| --- | --- | --- | --- |
| Error mediano de posición | 112 m | 103 m | candidato ≤ referencia + 1 m |
| Error p90 de posición | 347 m | 312 m | candidato ≤ referencia + 3 m |
| Por línea con ≥ 300 instantes | — | — | ninguna empeora más de +15 m de mediana (criterio del 9/12) |
| Saltos > 300 m al llegar el GPS (con lo que dibuja cada estrategia) | 6 % | 5,2 % | conjunto ≤ +0,5 pp; ningún día > +1 pp |
| Retrocesos > 10 m al llegar el GPS | 0 % | 0 % | ≤ +0,1 pp |
| Salto al llegar el GPS, p90 | — | 219 m | ≤ +10 % |
| Salto al llegar el GPS, p50 | — | 0 m | ≤ referencia + 10 m (la referencia es 0: un 10 % no sirve) |
| MAPA-DETRÁS (#264) | — | 14,7 % | umbrales del [README](README.md) (conjunto +0,2 pp, día +0,5 pp, línea +2 pp, 16–20 h +1 pp, prioritarias +1 pp) |
| LL-ANTES (#264) | — | — | idéntica (el candidato no toca la llegada) |

«No empeora» del issue se concreta así: la comparación es pareada (mismos instantes), y +1 m y +3 m (menos del 1 %)
solo absorben el redondeo; cualquier empeoramiento mayor es DESFAVORABLE aunque PARADO-FUERA baje mucho.

**Experiencia en el mapa** (criterio del 9/12): con la repetición exportada (lo que dibuja `app.js`, con la
persecución), parado y luego salto, saltos > 300 m, retrocesos > 10 m y «≤ 1 min» con el bus a más de 500 m no
empeoran más de 1 pp ni un 10 % relativo. Vídeo de repetición (actual y candidato lado a lado) revisado por
investigador, frontend y evaluador.

### Se publica, sin umbral

El desglose de «parado en el mapa» (paso con el real avanzando > 30 m y el dibujado < 5 m, la medida del 13 %) por
causa (`causa_parado`) y por zona, para los dos; el tiempo total quieto por zona; y la cobertura de las zonas (qué
parte del tiempo el bus dibujado está dentro de una), para ver que el candidato no gana solo por quedarse más rato en
zonas.

## Datos

- Ajuste y exploración del investigador: `exp_investigacion` (sin los días reservados).
- Veredicto: los días reservados vigentes (los de [experimentos/reservado/README.md](../../../experimentos/reservado/README.md);
  sus fechas no se publican hasta el veredicto), en `exp_completa`, con todo lo que aprende el candidato (tiempos de
  parada incluidos) entrenado sin ellos. Los tiempos de tramo de la referencia y del candidato, con la validación
  cruzada por día de `evaluacion_posicion.py`.
- «Día» = día natural de Madrid, de 00:00 a 24:00 (#263).

## Cómo se mide

Guion del evaluador `medir_pausas.py` (sha256 `da4d7103941d…`), con la lista de semáforos `semaforos.json`
(sha256 `9d9426c30941…`, 840 nodos `highway=traffic_signals` de Gipuzkoa, sacados del extracto de Geofabrik del
13/12/2026). Reproduce el bucle de `evaluacion_posicion.evaluar_viaje` solo para la estrategia del mapa, con el dibujo
intercambiable (`--candidato modulo.py:funcion`); con la referencia da **exactamente** las cifras de
`evaluar-posicion` sobre los mismos datos (comprobado el 17/12: error, p90, saltos y parado idénticos). Los guarda el
evaluador fuera del repositorio; antes del veredicto se integran en `evaluacion_posicion.py` con su prueba, y esa
versión tiene que dar las mismas cifras de referencia que aquí. Instrucciones para el investigador: nota del evaluador
en el issue #326 (comentario del 17/12/2026).

**Límite conocido**: como `evaluar-posicion`, solo evalúa los intervalos en que el GPS siguiente llega en ≤ 300 s, así
que la retención (a partir de 240 s sin GPS) apenas aparece. Los huecos de 5–10 min entre GPS son en torno al 1 % del
tiempo de servicio (consulta del 17/12 sobre `exp_investigacion`); se revisan en el vídeo de repetición, sin cifra.

## Punto de partida (referencia, `exp_investigacion`, sin días reservados)

Medido el 17/12/2026 sobre los viajes de la última semana en `exp_investigacion` (`--dias 7`). Por la regla de la
reserva no se publican el número de viajes ni el de días. Error mediano 103 m, p90 312 m, saltos > 300 m 5,2 %, «parado en el mapa» 13,1 %.

**PARADO-FUERA de la referencia: 5,33 %** del tiempo (7,11 % con 15 m; 4,03 % con 50 m). Umbral para el candidato,
en los días reservados: ≤ la mitad de lo que dé la referencia en esos días.

Cobertura de las zonas (parte del tiempo en que el bus dibujado está dentro): con 30 m, 21,7 % en parada, 28,7 % en
semáforo y 49,6 % fuera; con 15 m, 63,5 % fuera; con 50 m, 37,8 % fuera.

Tiempo con el bus dibujado quieto, sobre todos los pasos (30 m):

| Causa (`causa_parado`) | En parada | En semáforo | Fuera | Total |
| --- | --- | --- | --- | --- |
| Espera tras un GPS que deja la estimación por detrás (`sin_retroceso`) | 1,73 % | 3,69 % | 5,00 % | 10,42 % |
| Cabecera, a su hora de salida | 5,06 % | — | 0,00 % | 5,06 % |
| Fin del recorrido o de la curva prevista | 1,14 % | 0,07 % | 0,12 % | 1,33 % |
| Estimación lenta (tramo previsto casi quieto) | 0,19 % | 0,15 % | 0,21 % | 0,54 % |
| Tope de 5 paradas | 0,50 % | — | — | 0,50 % |
| Retención tras 4 min sin GPS | 0,00 % | 0,00 % | 0,00 % | 0,01 % |
| **Total** | **8,62 %** | **3,91 %** | **5,33 %** | **17,86 %** |

Desglose del **13,1 % de «parado en el mapa»** (pasos con el real avanzando > 30 m y el dibujado < 5 m; porcentaje
de esos pasos), con 30 m:

| Causa | En parada | En semáforo | Fuera | Total |
| --- | --- | --- | --- | --- |
| Espera tras un GPS que deja la estimación por detrás | 1,83 % | 3,56 % | 5,75 % | **11,14 %** |
| Fin del recorrido o de la curva prevista | 0,51 % | 0,07 % | 0,13 % | 0,72 % |
| Tope de 5 paradas | 0,69 % | — | — | 0,69 % |
| Estimación lenta | 0,10 % | 0,13 % | 0,21 % | 0,43 % |
| Cabecera | 0,12 % | — | 0,00 % | 0,12 % |
| Retención tras 4 min sin GPS | 0,00 % | 0,00 % | 0,00 % | 0,01 % |
| **Total** | **3,26 %** | **3,76 %** | **6,10 %** | **13,12 %** |

Lectura: el 85 % del «parado en el mapa» es la espera de la regla «nunca hacia atrás» y casi toda la parada fuera de
zona sale de ahí (5,00 de 5,33 puntos). La retención no aparece por el límite de arriba, y la cabecera casi no cuenta
en el 13 % porque el bus real tampoco se mueve, aunque es un 5 % del tiempo total quieto, en la parada.

## Registro

- Registrada por el evaluador el 17/12/2026 (commit que añade este fichero), antes de que exista el candidato.
  Medición de partida con el guion del evaluador descrito en «Cómo se mide»; ningún candidato medido.

## Resultado

Pendiente.

## Decisión

Pendiente.
