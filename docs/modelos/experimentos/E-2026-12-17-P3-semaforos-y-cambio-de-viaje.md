# E-2026-12-17-P3 · Plan de movimiento: menos tirones en semáforos seguidos, espera máxima en semáforo y sin salto al cambiar de viaje (#358)

Decisión del director del 17/12/2026: «adelante con la #358, en paralelo». Es una ficha del evaluador, registrada
**antes de que el investigador mida el candidato**. Mejora el candidato M de P2
([E-2026-12-17-P2](E-2026-12-17-P2-marcha-visible.md)), que ya está encendido en producción (#350). Las tres
molestias las vio el probador en producción el 17/12 con la línea 13 (comentario en #350, recogido en #358):

1. en la bajada de Herrera, el bus para 5 veces en 80 s y unos 250 m, siempre junto a un semáforo;
2. en Gros, esperas de 67 a 90 s en un semáforo;
3. en la cabecera de Larratxo, un salto de 469 m al empezar el viaje siguiente.

Valen las definiciones de P2 y de sus adendas 1 a 3, salvo que aquí se diga otra cosa:

- zona de 30 m;
- navegador simulado segundo a segundo, en marcha si avanza ≥ 0,5 m;
- ciudad: tramos de ≤ 800 m;
- retraso de consulta de 0 a 20 s;
- anclaje del servidor;
- fronteras de velocidad redondeadas.

## Hipótesis

Frente a M, con el mismo retraso y el mismo anclaje:

1. el bus para muchas menos veces al cruzar una racha de semáforos seguidos;
2. nunca espera en un semáforo más de 45 s;
3. al cambiar de viaje no salta;
4. sin empeorar lo que P2 consiguió ni el error.

## Candidato (del investigador; constantes fijadas antes de medir)

Todo va detrás de un ajuste apagado por defecto, sobre el dibujo en marcha de M (`Predictor.dibujo(...,
marcha=True)` y el plan del servidor).

- **a) Semáforos agrupados en 70 m.** Las anclas que encadenan huecos de menos de 70 m forman un grupo. El bus para
  una sola vez en cada grupo: en la parada si el grupo tiene una y, si no, en el primer semáforo.
- **b) Tope de 45 s en un semáforo.** Vale en el perfil y en la espera por un GPS que llega por detrás. Lo que sobra
  pasa al siguiente semáforo y, al final, a la parada, que no tiene tope. Con un GPS por detrás, el bus no pasa de la
  siguiente parada.
- **c) Arranque encadenado al cambiar de viaje.** Si el punto dibujado está a 150 m o menos del trazado nuevo, el
  dibujo empieza allí y alcanza la estimación a 12,5 m/s, sin esperas.

**Referencia: M tal como está en producción**, medido con el código de `main` del veredicto: `dibujo_plan` con su
anclaje y el navegador `plan`.

**Interfaz.** El candidato es el mismo `Predictor.dibujo(..., marcha=True)` con el ajuste encendido. Para c, la
medida le da en el contexto el punto dibujado del viaje anterior del mismo vehículo (ver «Cambio de viaje»). Antes
del veredicto, el evaluador adapta `dibujo_plan` a la interfaz que fije el investigador y nombra el commit.

**Semáforos.**

- El candidato usa su `semaforos.json`, el del commit del veredicto.
- La medida usa los 840 de P1 (sha256 `9d9426c30941…`), igual que P2. Antes del veredicto se comparan las dos listas
  en número y en huella.

**Diagnóstico previo.** Lo midió el investigador en un día de `exp_investigacion`, con el bucle `medir_viaje_pausas`,
el anclaje y el retraso. No es un resultado del candidato ni cuenta para el veredicto:

- en las rachas de semáforos, 18,8 paradas por km (3,3 por racha);
- 5964 esperas de más de 45 s en semáforo (p90 de 38 s), el 62 % por un GPS que llega por detrás;
- en los cambios de viaje con menos de 15 min de hueco, el 40 % salta más de 300 m (p90 de 706 m).

A la hora de este registro no hay en el repositorio ningún commit del candidato de P3.

## Medidas y umbrales (fijados el 17/12/2026, antes de medir el candidato)

### A. Rachas de semáforos: PARADAS-RACHA (navegador)

- **Racha.** Se toman los semáforos del viaje según `semaforos_en_recorrido` (lista de P1, a ≤ 20 m del trazado),
  ordenados en metros y juntando los que distan menos de 1 m. Una racha es una sucesión máxima de **dos o más**
  semáforos en la que cada uno está a **menos de 80 m** del anterior. Su tramo va de 30 m antes del primero a 30 m
  después del último.
- **Cruce entero.** En el navegador simulado, el bus dibujado pasa de estar antes del comienzo del tramo a estar
  después de su final dentro del mismo segmento seguido. Solo cuentan los cruces enteros.
- **Parada.** Una racha máxima de segundos seguidos en pausa (avance < 0,5 m) cuya posición cae dentro del tramo. Se
  cuenta una vez, dure lo que dure, también si es en una parada del viaje que esté dentro del tramo.
- **PARADAS-RACHA** = paradas en los cruces enteros ÷ km de esos cruces, sumando la longitud del tramo en cada cruce.

| Medida | Umbral en los días reservados |
| --- | --- |
| **PARADAS-RACHA** | conjunto **≤ 8 por km**; cada día ≤ 10 por km |

Se publican también las paradas por cruce y la referencia.

**Por qué 8.** Un tramo de racha mide de media unos 175 m (18,8 por km son 3,3 por racha). Con 8 por km queda en
1,4 paradas por racha: una parada por grupo y algún grupo de más en las rachas largas. Exigir 0 no tendría sentido,
porque una racha puede tener una parada del viaje o un semáforo real en rojo.

### B. Esperas largas en semáforo: ESPERA-SEM-45 (navegador)

- **Espera en semáforo.** Una racha máxima de segundos en pausa cuya posición está:
  - a ≤ 30 m de un semáforo de la lista;
  - a más de 30 m de cualquier parada del viaje;
  - fuera de la cabecera (hasta 40 m después de la primera parada) y del final (desde 30 m antes de la última).
- **Duración.** Solo los segundos en que el GPS vigente tiene ≤ 240 s desde su recepción. Más allá, el bus está
  retenido por falta de datos (`retener_s`), y eso no es una espera de semáforo que el candidato pueda gobernar.

| Medida | Umbral en los días reservados |
| --- | --- |
| **ESPERA-SEM-45**: esperas en semáforo de **más de 46 s** (45 s del tope más 1 s de muestreo) | **ninguna** en el conjunto |

Se publican, para la referencia y el candidato:

- el número de esperas de más de 45 s;
- la mediana, el p90 y el máximo de las esperas en semáforo;
- cuántas empiezan con un GPS por detrás.

### C. Cambio de viaje: SALTO-CAMBIO (servidor)

La medida actual va viaje por viaje y no ve este salto, así que **se encadenan los viajes por vehículo**:

- **Pares.** Para cada vehículo y día de servicio, los viajes se ordenan por su primera recepción. Un par son dos
  viajes seguidos (k, k + 1) con un **hueco** de más de 0 y como mucho **15 min** entre la última recepción de k y la
  primera de k + 1.
- **Punto anterior P.** Es lo que el servidor dibujaba del viaje k justo antes de ver el primer GPS de k + 1: su
  dibujo en `visto` − 1 s, con el retraso de consulta.
  - Solo hay P si el servidor aún lo dibujaba, es decir, si desde la hora del último GPS de k han pasado
    ≤ `MAX_ESTIMACION_S` = 600 s.
  - P va en el contexto de los dos lados: M no lo usa; el candidato, sí (c).
- **Población.** Los pares con P y con **P a ≤ 150 m del trazado de k + 1**, medido en el plano.
- **Salto.** La distancia en el plano entre P y el primer punto que dibuja el servidor para k + 1 en su `visto`.

| Medida | Umbral en los días reservados |
| --- | --- |
| **SALTO-CAMBIO**: % de la población con salto **> 300 m** | conjunto **≤ 1 %**; cada día ≤ 2 % |

Se publican también la mediana y el p90 del salto, el tamaño relativo de la población frente a todos los pares, y los
pares sin P o con P a más de 150 m.

**Por qué 1 % y no el 2 % propuesto.** Con c, dentro de esta población el primer punto es la proyección de P, que
está a ≤ 150 m. Un salto de más de 300 m solo puede salir de un caso que el candidato no prevé. El issue pide
«ningún salto»; el 1 % deja margen para un trazado raro sin aceptar un fallo sistemático.

**Qué no cubre.** El navegador simulado va viaje por viaje y no simula el cambio. El salto que ve el usuario lo cubre
el vídeo del probador.

### D. Sin empeorar P2 (candidato frente a M, en los días reservados)

| Medida | Umbral |
| --- | --- |
| PARADO-FUERA (servidor, 30 m) | ≤ M + 0,2 pp en conjunto; cada día ≤ M + 0,5 pp |
| QUIETO-FUERA-NAV | ≤ M + 0,2 pp en conjunto; cada día ≤ M + 0,5 pp |
| VEL-30-50 | ≥ M − 2 pp en conjunto; cada día ≥ M − 3 pp |
| VEL-ALTA | ≤ M + 0,5 pp |
| Recolocaciones del navegador | ≤ M + 0,5 pp de las peticiones |
| LENTO-FUERA | ≤ M + 0,5 pp |

### E. Guardas (candidato frente a M)

- **Error de posición** (servidor), los límites de la adenda 1 de P2:
  - mediana ≤ M + 5 m;
  - p90 ≤ M + 15 m;
  - cada línea con ≥ 300 instantes, mediana ≤ M + 25 m.
- **MAPA-DETRÁS**, con los umbrales de #264.
- **Saltos > 300 m dentro del viaje**: ≤ M + 0,5 pp en conjunto y + 1 pp por día.
- **Retrocesos > 10 m**: ≤ M + 0,1 pp.
- **Salto p50 y p90**, con los límites de P1.
- **LL-ANTES idéntica**: el candidato solo cambia el dibujo, no la llegada.

### F. Vídeo

El criterio del issue exige un vídeo del probador en la bajada de Herrera, con M y el candidato. Lo revisan el
investigador, frontend y el evaluador, como pide el criterio del 9/12.

**FAVORABLE** exige A, B, C, D, E y F. Si falla cualquiera, el veredicto es DESFAVORABLE, con la tabla de cifras.

## Cómo se mide (código del evaluador, con su PR, revisor y prueba que falle antes, antes de cualquier medida reservada)

- **Ficheros** (zona del evaluador): `evaluacion_posicion.py`, `evaluacion_navegador.py` y sus pruebas. No toca el
  servidor ni el candidato.
- **Muestras:**
  - A y B, en el navegador simulado, sobre la muestra fija de P2 (crc32 de la clave del viaje módulo 4 = 0);
  - C, D (las medidas del servidor) y E, sobre todos los viajes.
- **Encadenado por vehículo** para C, y el punto anterior en el contexto del candidato. Lo demás del bucle no cambia.
- **Referencia publicada antes de medir con los días reservados.** La de M en `exp_investigacion`, con este código,
  incluyendo PARADAS-RACHA, ESPERA-SEM-45 y SALTO-CAMBIO.
- **Posiciones de parada:** las que tenga `main` en el commit del veredicto, las mismas para M y el candidato. Si #343
  sigue sin fusionar, las antiguas.
- **Máquina:** `nice`, una medida cada vez y esperando si la carga pasa de 4 (#333).

## Datos

- El investigador ajusta y mide solo en `exp_investigacion`.
- El veredicto se da en `exp_completa`, sobre los días reservados vigentes (cuyas fechas no se publican), con cifras
  por día, cuando lo permita la regla de la reserva.
- Los días reservados no se usan para ajustar nada.
- Día = día natural de Madrid.

## Registro

- Registrada por el evaluador el 17/12/2026 a las 15:56 (commit que añade este fichero), sobre `main` en `add229d`.
  Es después de la decisión del director y antes de que el investigador mida el candidato.
- No se ha medido nada para escribirla. Las cifras de «Diagnóstico previo» son del investigador, en
  `exp_investigacion`.

## Resultado

Pendiente.

## Decisión

Pendiente.
