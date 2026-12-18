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

- **a) Semáforos agrupados en 70 m, con un largo máximo de grupo de 150 m.** Un grupo encadena anclas (paradas y
  semáforos) mientras se cumplan las dos condiciones: el hueco con la anterior es de menos de 70 m y el ancla está a
  ≤ 150 m de la primera del grupo. La que pasaría de 150 m empieza el grupo siguiente. El bus para una sola vez en
  cada grupo: en la parada si el grupo tiene una y, si no, en el primer semáforo.
  - Ejemplo: 15 semáforos cada 50 m (700 m), en los metros 1000 a 1700. Salen cuatro grupos y cuatro esperas
    posibles, en 1000, 1200, 1400 y 1600.
  - Motivo del investigador: 150 m es más o menos un cruce doble, unos 17 s a 9 m/s, lo que un bus cruza de un tirón
    con semáforos coordinados. Sin tope, una racha de 700 m tendría una sola espera.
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
- **Un salto hacia delante que atraviesa el tramo** (una recolocación del navegador) cuenta como cruce entero con 0
  paradas. No se excluye: el navegador con plan va como mucho a 50 km/h y solo así puede cruzar sin pararse, y las
  recolocaciones están acotadas por su guarda (≤ M + 0,5 pp de las peticiones). Se publican aparte los cruces por
  recolocación.

| Medida | Umbral en los días reservados |
| --- | --- |
| **PARADAS-RACHA** | conjunto **≤ 8 por km**; cada día ≤ 10 por km |

Se publican también las paradas por cruce y la referencia.

**Cómo encaja el largo máximo de 150 m.** Ninguna métrica ni guarda cambia de sentido:

- **PARADAS-RACHA.** Partir los grupos sube las paradas en las rachas largas frente a un grupo sin tope, pero va en
  el sentido que la medida ya admite: una parada por grupo. Un grupo de 150 m seguido de un hueco de 50 m da como
  mucho una parada cada 200 m, unas 5 por km. El ejemplo de 700 m da 4 paradas en un tramo de 760 m, 5,3 por km;
  queda por debajo de 8.
  - Lo que más pesa en la cifra son las rachas cortas: dos semáforos a 50 m dan un tramo de 110 m, y una sola parada
    son 9 por km.
  - También pesan las rachas con huecos de 70 a 80 m: entran en la racha de la medida (< 80 m), pero el candidato no
    las agrupa (< 70 m).

  Las dos cosas ya estaban así antes del largo máximo, que no las cambia. El umbral de 8 por km es el registrado.
- **ESPERA-SEM-45.** Con más grupos hay más esperas posibles, pero cada una sigue con el tope de 45 s. La espera se
  mide por zona de 30 m de cada semáforo, así que dos grupos seguidos son dos esperas distintas, cada una con su
  tope. Partir un grupo no puede alargar ninguna.
- **Espera en parada.** Si un grupo largo se parte y la parada queda en el grupo siguiente, el bus puede esperar
  también en el primer semáforo del grupo anterior. Eso reparte tiempo fuera de la parada, no se lo añade. La guarda
  del p90 de la espera en parada no cambia de sentido.

**Por qué 8.** Un tramo de racha mide de media unos 175 m (18,8 por km son 3,3 por racha). Con 8 por km queda en
1,4 paradas por racha: una parada por grupo y algún grupo de más en las rachas largas. Exigir 0 no tendría sentido,
porque una racha puede tener una parada del viaje o un semáforo real en rojo.

### B. Esperas largas en semáforo: ESPERA-SEM-45 (navegador)

- **Semáforos que cuentan.** Los de la lista que están a más de 30 m de cualquier parada del viaje y fuera de la
  cabecera (hasta 40 m después de la primera parada) y del final (desde 30 m antes de la última).
- **Espera.** Empieza en el primer segundo en pausa (avance < 0,5 m) con el bus a ≤ 30 m de uno de esos semáforos.
  Acaba cuando el bus sale de esa zona de 30 m o cuando ha avanzado en total **más de 5 m** desde que empezó, lo
  primero que ocurra.
- **Duración.** La suma de los segundos en pausa dentro de ese intervalo. Así, un avance de pocos metros (por ejemplo,
  al rehacerse el plan con un GPS nuevo) no parte una espera en dos: la persona sigue viendo el bus parado.
- **Retención.** No cuentan los segundos en que el GPS vigente tiene más de 240 s desde su recepción: entonces el bus
  está retenido por falta de datos (`retener_s`), y eso no es una espera de semáforo que el candidato pueda gobernar.

| Medida | Umbral en los días reservados |
| --- | --- |
| **ESPERA-SEM-45**: esperas en semáforo de **más de 46 s** (45 s del tope más 1 s de muestreo) | **ninguna** en el conjunto |

**Esperas en parada.** Se definen igual, con las paradas del viaje (fuera de la cabecera y del final). b pasa a la
parada lo que sobra en los semáforos, y la parada no tiene tope.

| Guarda (candidato frente a M) | Umbral |
| --- | --- |
| p90 de la espera en parada | ≤ M + 20 s |

**Por qué hay guarda en las paradas y por qué es de 20 s.** Que el tiempo sobrante acabe en las paradas es lo que pide
el punto 4 de #334, así que una subida es esperable. Lo que no puede pasar es que el tope de 45 s solo traslade las
esperas largas a la parada siguiente. El diagnóstico da un p90 de 38 s en semáforo: si todo eso pasara a las paradas,
subiría su p90 en ese orden. Con 20 s cabe una parte, pero no todo.

Se publican, para la referencia y el candidato:

- el número de esperas de más de 45 s;
- la mediana, el p90 y el máximo de las esperas en semáforo y de las esperas en parada;
- cuántas empiezan con un GPS por detrás;
- **las esperas de más de 45 s que la regla de los 240 s deja fuera**, contadas con los segundos de retención;
- **las esperas en semáforos a 30 m o menos de una parada**, sin umbral: allí manda la parada.

### C. Cambio de viaje: SALTO-CAMBIO (servidor)

La medida actual va viaje por viaje y no ve este salto, así que **se encadenan los viajes por vehículo**:

- **Pares.** Para cada vehículo y día de servicio, los viajes se ordenan por su primera recepción. Un par son dos
  viajes seguidos (k, k + 1) con un **hueco** de más de 0 y como mucho **15 min** entre la última recepción de k y la
  primera de k + 1.
- **Punto anterior de cada lado.** Es lo que el servidor de ese lado (M o el candidato) dibujaba del viaje k justo
  antes de ver el primer GPS de k + 1: su dibujo en `visto` − 1 s, con el retraso de consulta. Va en el contexto de
  los dos lados: M no lo usa; el candidato, sí (c).
- **Pares con P.** Aquellos en que el servidor aún dibujaba el viaje k, es decir, en que desde la hora del último GPS
  de k han pasado ≤ `MAX_ESTIMACION_S` = 600 s. Esta regla no depende del dibujo, así que los pares son los mismos en
  los dos lados.
- **Población de la medida.** Los pares con P cuyo **P de M** (el dibujo de la referencia, no el del candidato) está a
  ≤ 150 m del trazado de k + 1, medido en el plano. Es la misma población para M y para el candidato.
- **Salto de cada lado.** La distancia en el plano entre su punto anterior y el primer punto que dibuja su servidor
  para k + 1 en su `visto`.

| Medida | Umbral en los días reservados |
| --- | --- |
| **SALTO-CAMBIO**: % de la población con salto **> 300 m** | conjunto **≤ 1 %**; cada día ≤ 2 % |
| **SALTO-CAMBIO-TODOS** (guarda): % de **todos los pares con P**, sin el filtro de 150 m, con salto > 300 m | ≤ M en conjunto (no empeora); cada día ≤ M + 1 pp |

Se publican también:

- la mediana y el p90 del salto en la población y en todos los pares con P;
- la parte de los pares con P que entra en la población;
- los pares sin P.

**El caso visto entra en la población.** En Larratxo, el bus llevaba 215 s esperando en la cabecera, que es el final
del viaje k y el comienzo de k + 1. Así:

- el hueco es menor de 15 min;
- desde su último GPS no han pasado 600 s;
- P está en la cabecera, sobre el comienzo del trazado de k + 1, a menos de 150 m.

**Por qué 1 % y no el 2 % propuesto.** Con c, el candidato empieza en su punto anterior si está a ≤ 150 m del trazado
nuevo. Un salto de más de 300 m en esta población solo puede salir de un caso que el candidato no prevé. El issue pide
«ningún salto»; el 1 % deja margen para un trazado raro sin aceptar un fallo sistemático. La cifra se acerca a la
que el candidato garantiza por construcción, y por eso va con la guarda sobre todos los pares: fuera de los 150 m, el
candidato no puede saltar más que M.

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
  incluyendo PARADAS-RACHA, ESPERA-SEM-45 y SALTO-CAMBIO: [referencia M](E-2026-12-17-P3-referencia.md) (PR #369).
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
- **Revisión del PR #362** (bloqueado en `8964f7c`), aplicada en este mismo PR antes de fusionarlo. Cambia:
  - la definición de la espera (B), con la guarda de las esperas en parada;
  - la población de SALTO-CAMBIO, que ya no depende del candidato, con la guarda sobre todos los pares (C);
  - el caso de las recolocaciones en las rachas (A).

  En ese momento, el investigador tenía código del candidato **sin commit** y no había medido el candidato (lo
  comprobó el revisor). Ningún umbral se ha fijado viendo cifras del candidato.
- **Largo máximo de grupo de 150 m** (a): lo fijó el investigador en su código, todavía sin commit, y se añade a esta
  ficha antes de fusionarla. El valor se fijó **sin cifras del candidato**, por el razonamiento del cruce doble
  (17 s a 9 m/s). Los umbrales no cambian.
- **Adenda 1** (17/12/2026, 19:24, sobre `main` en `28e6103`): registrada **después de ver cifras del candidato**
  a+b+c (PR #365, un día de `exp_investigacion`) y **antes de medir ninguna variante**. Registra V1, V2 y V3, la regla
  de elección y el control de la comparación múltiple. No cambia ningún umbral ni ninguna guarda; solo añade una
  métrica que se publica sin umbral (la espera total por km). Corregida tras la revisión de #367, también antes de
  medir ninguna variante. Estas son las correcciones:
  - la lista de semáforos de la medida;
  - qué rige mientras el director no conteste sobre el error;
  - las reglas exactas de los cambios 1, 3 y 4;
  - el nombre de la ventana.
- **Aclaraciones del método** (17/12/2026, tras la revisión de #369, antes de medir ninguna variante): explican cómo
  calcula el código lo que ya estaba escrito. No cambian umbrales ni poblaciones.
- **Elección en investigación** (18/12/2026): V1, V2 y V3 medidas con la regla de la adenda 1. Ninguna cumple todas
  las condiciones, así que no hay veredicto. Cifras en
  [la elección en investigación](E-2026-12-17-P3-variantes-investigacion.md).
- **Adenda 2** (18/12/2026, 01:20, sobre `main` en `7f4d031` y la rama de #374): registrada **después de ver las
  cifras de V1–V3 y el diagnóstico del investigador**, y antes de que exista código de W o de medirla. Registra una
  sola variante, W, con sus reglas exactas, y un único intento. No cambia ningún umbral.
  Corregida en el mismo PR (cambio 6: mín(e, p + 200 m) en vez de máx(p, e − 200 m), la fórmula que quería el
  investigador), también antes de que hubiera código o medida de W.
  Precisada en la vuelta 3, también antes de que hubiera código o medida de W:
  - en el cambio 3′, ningún suelto, absorbido o ancla, une a una pareja de anclas (con un ejemplo);
  - la medida comprueba con huellas que B y el candidato usan la misma lista de semáforos.
- **Único intento de W** (18/12/2026, investigación): W no cumple. Falla A, B (esperas de más de 46 s), el error
  mediano y el p90 y MAPA-DETRÁS por línea. No hay veredicto ni más variantes con estos límites. Cifras en
  [el intento de W](E-2026-12-17-P3-W-investigacion.md).

## Aclaraciones del método (17/12/2026, tras la revisión de #369, antes de medir ninguna variante)

**Son aclaraciones de cómo calcula el código lo que ya estaba escrito. No cambian ningún umbral, ninguna guarda ni
ninguna población.**

- **Pausa cerca de un semáforo y de una parada a la vez.** Una pausa que empieza a 30 m o menos de varias anclas
  cuenta como espera de la más cercana, medida en metros sobre el trazado. Si es una parada, va a la espera en
  parada. Si es un semáforo, va a la suya: «semáforo», o «semáforo junto a parada» si ese semáforo está a 30 m o
  menos de una parada. Cada pausa cuenta una sola vez.
- **El número de esperas de ESPERA-SEM-45 se publica en porcentaje** de las esperas en semáforo, no en recuentos,
  para no dar el volumen de datos. La condición «ninguna de más de 46 s» se publica como sí o no.
- **Sin ninguna espera en semáforo medida, «ninguna» no se da por cumplida.** Sale como desconocida (`None`), en el
  conjunto y en cada día.
- **El SALTO-CAMBIO oficial del candidato es el de `--comparar-cambios`**, sobre la población de M (los cambios en
  los que M queda a 150 m o menos del trazado nuevo), con M y el candidato medidos en los mismos días. El
  SALTO-CAMBIO que da la medida del candidato por sí sola usa su propia población y solo se publica como apoyo.

## Adenda 1 (17/12/2026): variantes V1, V2 y V3, regla de elección y comparación múltiple, antes de medir ninguna variante

**Registrada después de ver cifras del candidato** y antes de medir ninguna de las variantes. Las cifras son las del
PR #365: un día de `exp_investigacion`, con el arnés del investigador. La tanda de 7 días se cortó por la carga de la
máquina (salió con código 124) y **las cifras que hay son de un solo día**. Con ellas, el candidato registrado (a+b+c)
falla cuatro condiciones:

- el error (+12 m en la mediana y +38 m en el p90);
- el p90 de la espera en parada (+27 s);
- PARADO-FUERA (+0,23 pp);
- quedan 22 esperas de más de 46 s.

**No cambia ningún umbral ni ninguna guarda** (ver el punto 4).

**1. Las variantes** (propuesta del investigador, con las constantes fijadas antes de medirlas). Se acumulan sobre
a+b+c:

- **Cambio 1. Arranque sin espera adelantada.** El arranque encadenado (c) solo se aplica si la estimación del viaje
  nuevo en `visto` va **por delante** del punto de arranque. «Por delante» se mide en metros a lo largo del trazado
  del viaje nuevo (k + 1): los metros de la estimación son estrictamente mayores que los del punto de arranque
  proyectado sobre ese trazado. Entonces el bus sale de ese punto y la alcanza a 12,5 m/s. Si va por detrás o igual
  (el bus espera en cabecera su hora de salida), el dibujo empieza en la estimación, como en M.
- **Cambio 2. Retención en parada.** El tope de la retención (`cap`) es la última **parada**, no un semáforo, entre el
  GPS y el punto de los 240 s. Si no hay ninguna parada en medio, el último semáforo, como en a+b+c.
- **Cambio 3. La parada solo absorbe semáforos a ≤ 30 m de ella.** Los 30 m se miden **en metros a lo largo del
  trazado del viaje**, como la zona de la medida (B). Cada semáforo se mira por separado:
  - el que está a 30 m o menos de una parada deja de ser ancla;
  - los demás siguen siendo anclas, aunque estuvieran en el mismo grupo que uno absorbido.

  Después se rehacen los grupos solo con los semáforos que quedan, con las reglas registradas: huecos de menos de
  70 m y grupos de hasta 150 m. Un semáforo absorbido no une a dos que queden a sus lados: el hueco entre ellos se
  mide directamente.

  *Motivo.* La intención de la propuesta es tener más anclas y segmentos más cortos, para que el adelanto entre
  paradas baje. La parada solo se queda con lo que la medida ya cuenta como suyo (los semáforos junto a parada de
  B). Absorber el grupo entero devolvería el caso de a+b+c, y no absorber ninguno dejaría dos anclas en la zona
  de la parada.
- **Cambio 4. Lo que pasa del tope, primero a la marcha.** Al salir de un semáforo por el tope de 45 s, queda un
  sobrante de S segundos y la siguiente ancla está a d metros, medidos a lo largo del trazado del viaje.
  - El bus va hasta esa ancla a v = máx(8,5, d / (d/9 + S)) m/s, en vez de a 9 m/s.
  - A la espera siguiente se suma lo que no cabe en la marcha: máx(0, S − (d/8,5 − d/9)) segundos.
  - Con S = 0 va a 9 m/s, como en a+b+c.
  - Vale igual en la guía con un GPS por detrás.

  *Motivo.* La propuesta dice que solo se suma a la espera lo que sobre después de ir más despacio. Con 8,5 m/s
  fijos, si el sobrante es menor que lo que se pierde a esa velocidad, el bus llegaría tarde a la siguiente ancla.
  La fórmula no pierde nunca más tiempo del que sobra, y el suelo de 8,5 m/s (30,6 km/h) lo mantiene dentro de
  VEL-30-50.

| Variante | Cambios sobre a+b+c |
| --- | --- |
| **V1** | 1 + 2 |
| **V2** | V1 + 3 |
| **V3** | V2 + 4 |

Cada variante va detrás del mismo ajuste apagado por defecto y se identifica por su commit, que el veredicto nombra.

**2. Regla de elección, fijada antes de medir.**

- Las tres se miden en `exp_investigacion`, frente a M. La ventana es **la misma que la de la referencia de P2
  (#347)**: mismos 7 días, la misma última fecha, la que se use para la referencia M de P3. No se elige otra.
- Se mide con **el código de medida del evaluador** (`evaluar-posicion --pausas`, con las medidas de P3 en el
  navegador simulado y los viajes encadenados por vehículo), una vez fusionado.
- **Semáforos, como en la ficha:**
  - cada variante se ejecuta con su `semaforos.json`, el de su commit;
  - la medida (A, B y las zonas) sigue usando los 840 de P1 (sha256 `9d9426c30941…`), igual que P2.

  Ninguna parte de esta adenda cambia la población de A ni la de B.
- El arnés del investigador vale para orientarse, no para elegir.
- **Va al veredicto la primera, en el orden V1, V2, V3, que cumpla en investigación todas las condiciones de la
  ficha**: A, B (con la guarda de la espera en parada), C, D y E.
- Si ninguna las cumple, no hay veredicto: vuelve al maestro con las cifras de las tres.
- No se pueden añadir variantes (V4…) a esta tanda. Otra variante sería otra adenda, registrada antes de medirla.

**3. Comparación múltiple.** Probar tres variantes sobre los mismos 7 días sube la probabilidad de que una pase por
azar en esos días. Se controla así:

- **La elección no es el veredicto.** Los 7 días de investigación solo sirven para elegir **una** variante. El
  veredicto se da después, en los días reservados, que ninguna variante ha visto. Allí hay **un solo intento**: la
  variante elegida frente a M.
- **Ni segunda oportunidad ni elección con los días reservados.**
  - Si la elegida sale DESFAVORABLE, no se mide otra variante con esos mismos días reservados.
  - Un intento nuevo necesita una adenda y otros días reservados, los de la rotación siguiente, que ningún intento
    anterior de P3 haya usado.
  - Nunca se miden varias variantes en los días reservados para quedarse con la mejor.
- **Las cifras de investigación no cuentan.** El veredicto sale solo de los días reservados. Que una variante cumpla
  en investigación es condición para ir al veredicto, no una prueba a su favor.

**4. Umbrales: no cambian.**

- **Espera en parada (p90 ≤ M + 20 s) y PARADO-FUERA (≤ M + 0,2 pp): se mantienen.** El investigador las ve
  discutibles, pero el candidato ya ha fallado justo ahí, y cualquier cambio ahora estaría elegido viendo el resultado.
  Los argumentos de entonces siguen valiendo:
  - el tope de 45 s no puede limitarse a llevar las esperas largas a la parada;
  - M deja PARADO-FUERA casi en 0 (0,01 %) y es lo que ve hoy la gente: subir 0,2 pp ya es multiplicarlo por 20.
- **El error contra M**, con los límites de la adenda 1 de P2 (mediana ≤ +5 m, p90 ≤ +15 m, cada línea ≤ +25 m),
  se mantiene.
  - El investigador avisa de que esos límites se pensaron frente al mapa anterior al plan. Medidos contra M, se
    suman a lo que M ya gastó.
  - La pregunta va al director, tal cual: «¿Los límites de error (+5 m mediana, +15 m p90, +25 m por línea) se miden
    frente a M o son un presupuesto total frente al mapa anterior al plan? ¿O quiere más margen frente a M?».
  - **Mientras el director no conteste, rigen los límites actuales frente a M**, tanto para elegir la variante como
    para el veredicto.
  - Si el director cambia los límites después de que se hayan visto cifras de alguna variante, hará falta una adenda
    nueva que lo diga. Se repite la elección con los límites nuevos, sobre la misma ventana y antes de cualquier
    medida en los días reservados.
- **Métrica nueva que solo se publica: la espera total por km.** Es la suma de las esperas en parada y en semáforo
  (definición de B, incluidos los semáforos junto a una parada), dividida entre los km que recorre el bus del
  navegador en los mismos segmentos, para M y para cada variante. Sirve para ver adónde va el tiempo (el punto 4 de
  #334), **sin umbral y sin sustituir a ninguna guarda**.

## Adenda 2 (18/12/2026): una sola variante, W, y un único intento, antes de medirla

**Registrada después de ver las cifras de V1–V3** ([elección en investigación](E-2026-12-17-P3-variantes-investigacion.md))
**y el diagnóstico del investigador**, y antes de que exista código de W o de medirla. El diagnóstico es de un día de
`exp_investigacion`, con su arnés, y repartió por causas el error, los saltos y las esperas de V1–V3. Es la opción 1
de #358 (seguir con P3), decisión del equipo mientras el director no diga otra cosa.

**W se ha diseñado viendo cifras de investigación.** Precisamente por eso, lo que decide es el veredicto en días
reservados, que W no ha visto, con un único intento (punto 3).

**1. W = a+b+c + cambio 1 + cambio 3′ + cambio 5 + cambio 6**, sin los cambios 2 y 4 de la adenda 1.

- **Fuera el cambio 2** (retención en parada). Según el diagnóstico, explica la subida de los saltos de más de 300 m
  y parte de MAPA-DETRÁS. Ninguna de las esperas de más de 46 s que quedaban era de retención.
- **Fuera el cambio 4** (marcha con el sobrante). No tiene efecto medible.
- **Sigue el cambio 1** (arranque solo si la estimación va por delante), con su regla de la adenda 1: «por delante»
  es, en metros a lo largo del trazado del viaje nuevo, estrictamente mayor que el punto de arranque proyectado.

Los cambios nuevos tienen estas reglas exactas. Todas las distancias se miden en metros a lo largo del trazado del
viaje.

- **Cambio 3′. Absorción en cadena.** Sustituye a la absorción de a+b+c solo para los semáforos sueltos.
  - Un semáforo está **encadenado** si hay otro semáforo de la lista a menos de 70 m de él (estrictamente). Si no
    lo hay, está **suelto**.
  - Los encadenados se agrupan con las paradas exactamente como en a+b+c (huecos de menos de 70 m, grupos de hasta
    150 m): un grupo con parada no deja ningún semáforo como ancla.
  - Un semáforo suelto a 30 m o menos de una parada deja de ser ancla.
  - Un semáforo suelto a más de 30 m de toda parada **sigue siendo ancla**, aunque esté a menos de 70 m de una
    parada. No entra en el grupo de esa parada, ni une la parada con otras anclas.
  - Así quedan dos casos claros: un suelto a menos de 70 m de una parada pero a más de 30 m, que es el que cambia
    frente a a+b+c, y un suelto a más de 70 m de toda parada, que ya era ancla en a+b+c.
  - **Ningún suelto une a una pareja de anclas, ni el absorbido ni el que sigue siendo ancla.** La secuencia que se
    agrupa son solo las paradas y los semáforos encadenados, como en a+b+c, y el hueco entre dos anclas se mide
    directamente, sin pasar por el suelto. Un suelto absorbido desaparece como ancla: no crea paradas ni las funde.
    - *Ejemplo:* parada en 0 m, suelto en 20 m y parada en 80 m. El suelto se absorbe (está a 20 m de la primera
      parada) y no une: el hueco entre las paradas es de 80 m, que no es menos de 70 m. Salen **dos grupos**, y el
      bus puede parar en las dos paradas.

  *Motivo de los bordes.* «Encadenado» usa el mismo umbral que la agrupación (menos de 70 m), para que una racha sea
  lo mismo en las dos reglas. Los 30 m son la zona de la medida (B) y del cambio 3: lo que la medida cuenta como
  «semáforo junto a parada» se queda en la parada. Se miden sobre el trazado porque las anclas, la agrupación y la
  medida ya están en esos metros. A una cadena no se le cambia nada, porque es lo que hacía cumplir A (V1, 6,84 por
  km); lo que hizo subir A en V2 fue partir las cadenas con parada.

- **Cambio 5. Continuidad de la espera en semáforo.** El reloj del tope de 45 s cuenta desde el inicio de la espera,
  y la espera sigue la misma regla que B:
  - **Empieza** en el primer segundo en que el bus dibujado está parado (avance < 0,5 m en ese segundo) a 30 m o
    menos del semáforo ancla del plan. Si hay varios, cuenta el más cercano.
  - **Sigue** mientras el bus no salga de esos 30 m ni avance en total más de 5 m desde que empezó, también a
    través de los GPS nuevos. Si la espera empezó con un dibujo anterior, el dibujo nuevo hereda ese inicio
    (`espera_desde`) con las mismas condiciones.
  - **El inicio se redondea hacia abajo al segundo entero.** Así, el bus sale como muy tarde a inicio + 45 s, y la
    medida B, que cuenta en segundos enteros, no puede pasar de 46 s, que es su umbral (45 s más el segundo de
    muestreo).
  - La implementación lleva una prueba con esa garantía: una espera continua en la que llega un GPS nuevo que adelanta
    el plan entre 0,4 y 3,5 m dentro de la zona da 46 s o menos en `MedidaNavegador.esperas`. Ese era el caso que el
    investigador vio salir con 47 s por redondeo.
  - En las paradas no cambia nada: no tienen tope.

  *Motivo.* Las esperas de más de 46 s que quedaban se reiniciaban al llegar un GPS que movía el plan unos metros.
  El reloj del candidato y la medida tienen que contar lo mismo; si no, el candidato da a la persona una espera más
  larga que el tope que dice tener.

- **Cambio 6. Arranque acotado.** Al encadenar un viaje (con el cambio 1, solo si la estimación va por delante):
  - sea `e` la estimación del viaje nuevo en `visto` (la posición que dibujaría M, sin arranque) y `p` el punto de
    arranque, los dos en metros del trazado nuevo;
  - el dibujo empieza en **mín(e, p + 200 m)** y persigue el resto de la estimación a 12,5 m/s, como en a+b+c. Los
    200 m cuentan como incluidos.

  *Motivo.* El issue pide que no haya ningún salto de más de 300 m. Con esta regla, el salto visible queda acotado
  por construcción a 200 m o menos sobre el trazado, desde el punto de arranque. En el plano, el salto puede ser
  como mucho esos 200 m más lo que el punto del viaje anterior diste del trazado nuevo, que el arranque ya limita a
  150 m y que en la cabecera suele ser casi nada. El coste es que la persecución no se acorta tanto: con la estimación
  a 460 m del punto de arranque (la mediana del diagnóstico), quedan unos 260 m por perseguir, unos 15 s por detrás
  frente a los 40 s de a+b+c. La mejora esperada en error y MAPA-DETRÁS será menor de la que estimó el diagnóstico.

  *Corrección antes de medir.* La primera redacción de esta adenda (`3647e29`) decía máx(p, e − 200 m), como lo
  escribió el investigador. Esa regla acotaba la persecución pero no el salto. El investigador confirmó que su
  fórmula estaba mal escrita y que quería esta. Se corrigió en el mismo PR, antes de fusionarlo, sin código de W en
  ninguna rama y sin ninguna medida de W.

**2. Interfaz y medida.**

- W va detrás de un ajuste apagado, como las demás variantes, en `perfil_movimiento.VARIANTES_P3['W']`. Se mide con
  el código de medida del evaluador: `--candidato plan:W` (PR #373) y las medidas de P3.
- La interfaz es la de #365: `espera_desde` = `quieto_desde(visto)` del dibujo anterior y `arranque` = (punto,
  `visto`). Si el cambio 5 o el 6 la cambian, el evaluador adapta la medida en un PR, con su prueba, antes de medir.
- Se usan los mismos semáforos que en la adenda 1: la medida, con los 840 de P1; el candidato y M, con el
  `semaforos.json` de `DBUS_DATOS`, la misma lista para los dos.
- **Las dos listas tienen que ser la misma, y se comprueba.** Si un semáforo estuviera en la lista de B pero no fuera
  ancla del candidato, allí no habría tope y la garantía de 46 s del cambio 5 no se cumpliría.
  - La salida de la medida lleva la huella de las dos listas: el sha256 de cada fichero y el sha256 de su lista de
    puntos normalizada (pares lat/lon redondeados a 7 decimales y ordenados). Los ficheros tienen formatos
    distintos, así que lo que tiene que coincidir es la huella de los puntos.
  - W solo se mide si coinciden.
  - Lo programa el evaluador en un PR, con su prueba, antes de medir W.

**3. Un único intento.**

- W se mide **una vez** en `exp_investigacion`, en la misma ventana que la referencia de P2 (#347), la referencia M
  de P3 y V1–V3, y frente a M.
- **Si cumple todas las condiciones** de la ficha (A, B con la guarda de la espera en parada, C, D y E), va al
  veredicto en días reservados, con **un único intento**, con las mismas reglas de la adenda 1, punto 3.
- **Si no cumple**, no se miden más variantes de P3 con estos límites.
- Las cifras de investigación de W no cuentan para el veredicto.
- **Comparación múltiple.** Ya se han mirado cuatro variantes en esta ventana (V1, V2, V3 y W) y un diagnóstico de
  muchos lados. La única defensa es el veredicto en días reservados que ninguna ha visto, y por eso se usa una sola
  vez.

**4. Umbrales: no cambian.**

Son los mismos de la ficha y de la adenda 1, también los de error frente a M mientras el director no conteste a la
pregunta de #367. La espera total por km se sigue publicando sin umbral.

**5. Contexto, sin peso en la regla.** El investigador concluye que, si W falla solo por el error p90 o por el p90 de
la espera en parada, con estos límites no hay una regla razonable que cumpla A, B y E a la vez. El tiempo de cada
tramo está fijado y solo se puede repartir entre esperas, marcha y separación de la recta. Entonces la decisión pasa
al director: la opción 2 de #358 (límites cambiados y anotados) o la 3 (P3 apagado). Esta adenda no decide eso ni lo
anticipa: la regla es la del punto 3.

## Resultado

Pendiente.

## Decisión

Pendiente.
