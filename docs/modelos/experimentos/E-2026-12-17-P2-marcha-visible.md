# E-2026-12-17-P2 · Cómo se ve moverse el bus: marcha a 30–50 km/h y pausas solo en paradas y semáforos (#334, #326)

Orden #334 de la dirección (17/12/2026). Ficha del evaluador, registrada **antes de que exista ningún candidato nuevo**.
El último candidato con código es la A de P1 (`cdb1930`). Es ficha nueva y no adenda de
[E-2026-12-17-P1](E-2026-12-17-P1-pausas-paradas.md) porque cambia el planteamiento, como pide el
[README](README.md): el umbral de la métrica principal pasa de «la mitad» a un número absoluto, y se añaden una medida
de velocidad y otra de lo que se ve en el navegador. Las definiciones de P1 (zona de 30 m, quieto < 5 m en 10 s,
semáforos, población de instantes) valen aquí salvo que se diga otra cosa. P1 sigue registrada y se cierra con su
propio resultado.

## Hipótesis (los cuatro puntos del director)

1. Mientras va en marcha, el bus dibujado se mueve siempre, sin tirones ni parones a media calle.
2. Va a ritmo constante, a 30–50 km/h medidos sobre el trazado.
3. Solo para en un semáforo o en una parada; nunca en una rotonda ni a mitad de tramo.
4. El tiempo que sobra por ir a velocidad de marcha se gasta esperando en paradas y semáforos, no yendo más despacio.

Todo ello **en el navegador**, no solo en el servidor, sin empeorar la posición.

## Candidato

El que registre el investigador después de esta ficha: un dibujo del servidor (la misma interfaz `fabrica(ctx) ->
dibujo` de `evaluar-posicion --pausas`) más el **plan** que el servidor manda al navegador. Sus parámetros se fijan
sin los días reservados. Referencia: el mapa actual (`continuo_sin_retroceso`) con el navegador actual
(`movimiento.js`).

## Medidas y umbrales (fijados el 17/12/2026, sin ningún candidato nuevo)

### A. Servidor (`evaluar-posicion --pausas`, pasos de 10 s; la medida de P1, `main` en `1c879b6`)

| Medida | Referencia (17/12, `exp_investigacion`) | Umbral en los días reservados |
| --- | --- | --- |
| **PARADO-FUERA** (30 m) | 5,33 % | conjunto **≤ 0,5 %**; cada día ≤ 1 %; cada línea con ≥ 3.000 pasos ≤ 1,5 % |

**Por qué 0,5 %.** Es una décima parte de lo de hoy: unos 18 s por hora de servicio con el bus quieto fuera de
zona. No se pide 0 % por tres motivos:

- algunas cabeceras y finales de recorrido quedan a más de 30 m de la parada en el GTFS (hoy suman unos 0,1 puntos);
- un atasco real deja al bus quieto de verdad;
- en una curva cerrada la proyección puede sacar de la zona a un bus que está parado en ella.

«Casi nada» sin número no se puede comprobar. Con el 1 % de la A de P1, la mitad de lo de hoy, seguiría viéndose un
bus parado a media calle cada pocos minutos.

### B. Navegador (medida nueva, segundo a segundo; ver «Cómo se mide el navegador»)

- **En marcha**: en ese segundo el bus del navegador avanza **≥ 0,5 m** (1,8 km/h). Por debajo está **en pausa**:
  si la pausa cae en una zona (parada o semáforo, 30 m) es correcta; fuera de zona es un parón. Las pausas no
  entran en la velocidad.
- **Ciudad**: el bus está en un tramo, entre dos paradas consecutivas del viaje, de **≤ 800 m**. Los tramos más
  largos (variantes, accesos a polígonos, GI-20, N-1) se publican aparte y sin umbral. En ellos 30–50 km/h puede no
  ser creíble y lo decide el director con el dato. Hoy, en 2.121 tramos del GTFS, el 85 % de la longitud está en
  tramos de ≤ 800 m.
- **La mayor parte**: al menos el **80 %** del tiempo en marcha en ciudad.

| Medida (navegador) | Umbral en los días reservados |
| --- | --- |
| **QUIETO-FUERA-NAV**: % de todos los segundos dibujados con el bus en pausa fuera de zona | conjunto **≤ 1 %**; cada día ≤ 2 % |
| **VEL-30-50**: de los segundos en marcha en ciudad, % con la velocidad dibujada en [30, 50] km/h | conjunto **≥ 80 %**; cada día ≥ 75 % |
| **VEL-ALTA**: de los segundos en marcha en ciudad, % por encima de 50 km/h (incluye los saltos del navegador) | ≤ 5 % |
| Saltos del navegador (se recoloca sin animar: más de 150 m atrás o más de 3 km adelante) | ≤ referencia + 0,5 pp de las peticiones |

QUIETO-FUERA-NAV permite el doble que PARADO-FUERA porque, segundo a segundo, cuentan también las pausas cortas al
cambiar de plan, que en pasos de 10 s no se ven.

Se publican sin umbral: la distribución de la velocidad en marcha (en ciudad y en tramos largos), el tiempo en pausa
dentro de zona, el error del navegador frente al real y las mismas medidas con el navegador actual (el «antes»).

### C. Guardas de siempre (sin cambios; las de P1)

Error mediano ≤ referencia + 1 m (hoy 103 m) y p90 ≤ + 3 m (312 m); ninguna línea con ≥ 300 instantes empeora más de
+15 m; saltos > 300 m ≤ +0,5 pp en conjunto y +1 pp por día (5,2 %); retrocesos > 10 m ≤ +0,1 pp; salto p90 ≤ +10 %,
p50 ≤ referencia + 10 m; MAPA-DETRÁS con los umbrales de #264; LL-ANTES idéntica; LENTO-FUERA ≤ +0,5 pp, +1 pp por
día y +2 pp por línea, y QUIETO-O-LENTO-FUERA ≤ referencia − la mitad de PARADO-FUERA de la referencia. Como dato,
retrocesos > 10 m entre GPS (observación del revisor en P1).

**Se quita la guarda de cobertura de P1 (≤ +20 pp)**, porque contradice el punto 4 del director. Si el bus va a
30–50 km/h y la media real es mucho menor, debe pasar más tiempo esperando en zonas; esa subida es justo lo pedido.
Lo que impedía esa guarda, un bus que se queda en zonas sin moverse, lo impiden ahora VEL-30-50, VEL-ALTA (no puede
recolocarse a saltos) y las guardas de error y MAPA-DETRÁS.

### D. Choque previsible con el error (se avisa antes de medir)

Con la velocidad de marcha y las pausas en zonas, el bus dibujado se separa de la posición «real» de la medida, que
es una interpolación lineal entre GPS a ritmo constante, aunque el bus de verdad sí pare.

- **Cuánto se separa**: si la media es v̄ y se dibuja a v, entre dos zonas separadas s metros el bus se adelanta a la
  recta hasta s·(1 − v̄/v) y luego espera.
- **Espaciado medido**: las zonas (paradas y semáforos juntados a 30 m, en el GTFS) están a 77 m de mediana y a 333 m
  en el p90.
- **Estimación** (no medida), con v = 30 km/h y v̄ del orden de 13 km/h: con la fórmula de arriba, el bus se adelanta
  hasta 77 × (1 − 13/30) ≈ 44 m entre zonas a la distancia mediana, y como crece y vuelve a cero, la separación media
  es de unos **22 m**. En el p90 (333 m), de unos **95 m**. Es muy probable que se rompan las dos guardas de error
  (+1 m en la mediana y +3 m en el p90). *Corregido el 17/12/2026, en la revisión del PR #335 y antes de cualquier
  medida de un candidato: la primera versión decía 10 y 50 m. Solo cambia la estimación; los umbrales no cambian.*

*(Nota: los límites de error de este experimento los cambió después el director; ver la adenda 1. Lo que sigue
era lo registrado antes de esa decisión.)* Las guardas no se aflojan: es lo que ordena el director («no empeora»). Si el candidato cumple A y B y falla **solo**
por el error o MAPA-DETRÁS, el veredicto es DESFAVORABLE con las cifras, y el maestro lo lleva a #334 para que
decida el director. Como en P1, una posición «real» mejor para medirlo sería una ficha nueva.

## Cómo se mide el navegador (código nuevo del evaluador, con su PR y revisor, antes del veredicto)

- **Ficheros**:
  - `operadores/dbus/backend/prediccion/evaluacion_navegador.py`, nuevo;
  - la opción `--navegador` en `evaluar-posicion --pausas` (`evaluacion_posicion.py`);
  - `tests/operadores/dbus/test_evaluacion_navegador.py`.

  Todo en la zona del evaluador; no toca `movimiento.js` ni el servidor.
- **Peticiones**: cada 15 s (`REFRESCO_MS`), con un desfase fijo por viaje (crc32 del viaje módulo 15, reproducible).
  Cada petición recibe lo que el servidor tendría en ese instante: el dibujo construido con el último GPS recibido.
- **Referencia, navegador actual**: el objetivo es la posición del servidor en el instante de la petición, fija hasta
  la siguiente. El bus lo persigue con las reglas de `movimiento.js` de `main` (`pasoM`: 30 % por segundo, mínimo
  3 m/s, máximo 22 m/s; nunca atrás; se recoloca si el objetivo queda más de 150 m atrás o más de 3 km adelante),
  simulado a pasos de 0,25 s.
- **Candidato, navegador con plan**: la petición trae el plan, que es el dibujo del candidato de ese instante a los
  30 s siguientes. Regla, que frontend-mapa debe implementar igual:
  - **Seguir el plan**: en cada instante el bus va al punto del plan para ese instante, a 50 km/h como mucho (13,9 m/s).
  - **Nunca atrás**: si el plan nuevo queda por detrás de lo dibujado, el bus espera.
  - **Recolocación**: la misma de `movimiento.js` (más de 150 m atrás o más de 3 km adelante).
  - **Sin petición nueva**: al acabar el plan, el bus se queda en su último punto.

  Si frontend-mapa implementa otra regla, antes del veredicto el evaluador ajusta la simulación al commit de
  frontend y lo nombra en el veredicto.
- **Muestra**: los viajes con crc32 del viaje módulo 4 = 0 (un cuarto, fijo y reproducible), por el coste en la
  Raspberry (#333). La medida del servidor (A y C) usa todos los viajes. Sale lo mismo para la referencia y el
  candidato, en los mismos días.
- La medida se valida con la referencia: el navegador actual simulado tiene que mostrar los parones que vio el
  maestro (el bus llega pronto al objetivo y espera entre peticiones). Esa cifra «antes» se publica en el PR del
  código, sobre `exp_investigacion`.

## Datos

Los de P1: el investigador ajusta y mide solo en `exp_investigacion`. El veredicto se da en `exp_completa`, sobre los
días reservados vigentes (cuyas fechas no se publican), cuando la regla de la reserva lo permita. Día = día natural
de Madrid.

## Registro

- Registrada por el evaluador el 17/12/2026 (commit que añade este fichero), después de la orden #334 y antes de
  cualquier candidato nuevo. No se ha medido nada nuevo para escribirla. Las únicas cifras nuevas son del GTFS: el
  espaciado de las zonas y la longitud de los tramos.
- **Guarda de llegada en investigación** (18/12/2026, sin días reservados, no es el veredicto): con #343, el error
  de la llegada queda igual, pero LL-ANTES sube +0,83 pp y no pasa. Cifras en
  [la guarda en investigación](E-2026-12-18-guarda-llegada-343-investigacion.md). La que decide es la de los días
  reservados, en el veredicto.

## Adenda 1 (17/12/2026): decisión del director y retraso del servidor, antes de medir con los días reservados

Registrada antes de cualquier medida con los días reservados y sin que el evaluador haya medido el candidato de P2.

**1. Límites de error: decisión del director** (#334, opción 1; comentario
https://github.com/aseinotegi/Dbus_Position/issues/334#issuecomment-7801009499).

El director acepta un coste de error a cambio de lo que se ve, porque la posición «real» de la medida (la recta entre
GPS) no para en paradas (§D). Para este experimento, las guardas de error de §C pasan a ser:

| Guarda | Antes (P1, §C) | Ahora (decisión del director) |
| --- | --- | --- |
| Error mediano de posición | ≤ referencia + 1 m | **≤ referencia + 5 m** |
| Error p90 de posición | ≤ referencia + 3 m | **≤ referencia + 15 m** |
| Cada línea con ≥ 300 instantes, error mediano | ≤ +15 m | **≤ +25 m** |

No cambia nada más:

- las guardas de servidor: saltos > 300 m, retrocesos, salto p50 y p90, MAPA-DETRÁS (#264), LL-ANTES, LENTO-FUERA y
  QUIETO-O-LENTO-FUERA;
- los umbrales de lo que se ve: PARADO-FUERA, QUIETO-FUERA-NAV, VEL-30-50, VEL-ALTA y las recolocaciones.

Si el candidato pasa de los límites nuevos, el veredicto es DESFAVORABLE con las cifras y el maestro vuelve a #334.
La opción 2 (error frente a una posición «real» que también para en paradas) y la revisión de las líneas B8 y 41
van en #339 y serían otra ficha.

**2. Cambio de método: el navegador ve cada GPS con el retraso del servidor** (condición del revisor en el PR #337).

El servidor no conoce un GPS en el instante en que se recibe: lo ve cuando consulta (`--intervalo`, 20 s por defecto)
y tras la fusión. La simulación del navegador (`evaluacion_navegador.py`, PR #336) suponía que lo veía en `recibido`.
Antes del veredicto se cambia así, igual para la referencia y para el candidato:

- **Retraso de consulta**: una petición del navegador solo ve un GPS desde `recibido + r`, con `r` uniforme entre 0 y
  20 s. Es fijo y reproducible por GPS (crc32 de la clave del viaje y la hora del GPS). Si producción llega a
  registrar el retraso real, se usará ese, avisándolo antes de medir.
- **Anclaje del dibujo**: la regla con la que backend ancla el arranque del dibujo para que el plan nunca quede por
  detrás de lo ya servido (PR #337). La simulación la reproducirá tal cual la fije el commit de backend que se
  fusione, y el veredicto nombrará ese commit y el del código de la medida. Si esa regla cambia también lo que da el
  servidor en pasos de 10 s, el cambio entra también en la medida del servidor (A y C), igual para la referencia y el
  candidato.
- La medida del servidor de P1 y P2 (A y C) mantiene en lo demás su supuesto (el GPS se conoce al recibirlo). Es el
  mismo para la referencia y para el candidato, y es el de todas las cifras registradas.

Ese código va en un PR propio del evaluador, con su prueba, antes de cualquier medida con los días reservados.

## Adenda 2 (17/12/2026): cómo se aplican el retraso y el anclaje, y posiciones de parada corregidas, antes de medir con los días reservados

Registrada antes de cualquier medida con los días reservados y sin que el evaluador haya medido el candidato de P2.
Recoge las notas del revisor al PR #340 y dos decisiones del maestro.

**1. Retraso de consulta: detalles fijados** (notas del revisor).

- Es el **simulado** de 0 a 20 s de la adenda 1, no el real, aunque producción llegue a registrarlo. Decisión del
  maestro, tomada antes de medir.
- `r` se calcula como `crc32('retraso|<clave del viaje>|<recibido en segundos UNIX enteros>') mod 20001`, en
  milésimas de segundo (de 0 a 20,000 s). La clave del viaje es la misma que usan `en_muestra` y `fase` en
  `evaluacion_navegador.py`: la clave de `pasos` en `evaluacion_posicion.ejecutar_pausas`. Se usa el instante de
  recepción y no la hora del GPS que decía la adenda 1.
- Orden: `visto_n = máx(visto_{n−1}, recibido_n + r_n)`. Un GPS posterior nunca se ve antes que el anterior (en el
  servidor, lo recibido entre dos consultas aparece a la vez) y nunca se vuelve a uno anterior.
- **El retraso se aplica a la referencia y al candidato, en el servidor (A y C) y en el navegador (B)**: hasta
  `visto_n` el servidor sigue dando el dibujo del GPS anterior. Así cambian también las cifras del servidor de la
  referencia (ver el punto 3).

**2. Anclaje del dibujo: la regla de backend** (PR #337, `f217ee5`; el veredicto nombrará el commit fusionado).

Solo se aplica **al candidato**: la referencia no tiene plan y su dibujo sigue siendo `continuo_sin_retroceso`, con
su propia regla de no retroceder. Para cada GPS nuevo del mismo viaje:

- el dibujo arranca en `visto`, con el contexto del candidato `recibido = visto` y
  `retener_s = 240 − (visto − recibido)`;
- `base = máx(dibujo anterior en visto, lo ya servido)`; en la medida, lo ya servido es el dibujo anterior en
  `visto`, porque nunca va hacia atrás;
- el plan empieza en `máx(estimación, base)`. Si eso deja al bus detrás, sigue a 9 m/s hasta la siguiente parada o
  semáforo y espera allí. Esto es parte del candidato (`marcha=True`), no de la medida.

El navegador simulado recibe el plan de la petición tal como sale de ahí. Las dos diferencias que anota frontend-mapa
en el PR #341 no cambian la medida:

- **El segundo 0 es la llegada de la respuesta, no la petición.** En el #341 (`a010aae`), la app hace coincidir el
  segundo `plan.edad_s` del plan (lo que la respuesta lleva guardada en el servidor) con el instante en que le llega
  la respuesta. Así descuenta la caché del servidor, pero no el tiempo de red, que no conoce. Todo el plan va, por
  tanto, retrasado ese tiempo de red, unas décimas de segundo. No cambia dónde espera el bus ni las medidas de B, y
  la simulación lo ignora.
- **La app dibuja de forma continua, no por 31 puntos.** Interpolar entre puntos de 1 s da lo mismo que evaluar el
  dibujo en segundos enteros.

**3. Posiciones de parada corregidas: cambio de método** (decisión del maestro).

Backend ha medido que `Recorrido` sitúa las paradas antes de su marca: 18 m de mediana, 37 m en el p90 y el 26 % a
más de 30 m. La zona de la medida se desplaza igual que el bus, así que la medida no lo veía, pero en pantalla el
bus espera antes de la parada. Backend lo corrige en un PR aparte. Desde entonces:

- la medida (zonas, ciudad, tramos), la referencia y el candidato usan las **posiciones corregidas** del commit de
  backend fusionado. Ese commit y el del código de la medida **quedan fijados antes de cualquier medida con los días
  reservados**, y el veredicto los nombra;
- **la referencia se vuelve a medir** en `exp_investigacion` con esas posiciones y con el retraso del punto 1, y se
  publica antes de cualquier medida con los días reservados. **Las cifras anteriores (P1 y la cabecera de P2: 103/312 m, 5,2 %, 5,33 %…) dejan de
  ser comparables**: todos los umbrales relativos («referencia + …») se aplican contra la referencia nueva, medida en
  los mismos días reservados.

**4. Guarda nueva de llegada: los minutos que ve el usuario no empeoran.**

Las posiciones de parada cambian también la llegada para todo el mundo, no solo el dibujo: la proyección de los GPS,
los tiempos de tramo y la detección del paso. LL-ANTES ya vigila llegar antes de lo dicho, pero no el error de los
minutos. Por eso se compara la llegada de producción (C) calculada con las posiciones antiguas frente a la calculada
con las corregidas, en los días reservados, con los modelos de tramos de cada versión entrenados sin esos días.

- **La misma verdad.** Las dos versiones se puntúan contra los **mismos pasos observados**: los que salen de
  proyectar los GPS sobre el recorrido con las **posiciones corregidas**, que son las de la marca real de la parada.
- **La misma población.** Son las previsiones de `evaluacion.evaluar` (las que se hacen en cada GPS recibido, a cada
  parada por delante con paso real entre 0 y 60 min después y con retraso de Dbus vigente). Solo cuentan los pares
  (GPS, parada) para los que **las dos versiones** dan previsión y hay paso observado con las posiciones corregidas.
- **Sin el retraso de 0–20 s.** La llegada de producción se calcula al recibir cada GPS y no depende del dibujo. El
  retraso con que el servidor del mapa ve el GPS sería el mismo en los dos lados, y no ayudaría a separar el efecto
  de las posiciones.
- **Por línea**: las «≥ 300 llegadas» se cuentan en esa población común, con los pasos de las posiciones corregidas.

| Medida (llegada C, posiciones corregidas frente a antiguas) | Umbral |
| --- | --- |
| Error absoluto mediano | ≤ +2 s |
| Error absoluto p90 | ≤ +5 s |
| Cada línea con ≥ 300 llegadas | mediana ≤ +10 s, p90 ≤ +30 s (criterio del 9/12) |
| LL-ANTES (#264) | umbrales del README (conjunto +0,2 pp, día +0,5 pp, línea +2 pp, 16–20 h +1 pp, prioritarias +1 pp) |

Esta guarda va en el mismo PR del código de la medida, con su prueba.

**5. Qué pasa con P2 según la guarda de llegada** (decisión del maestro, antes de medir).

En la misma tanda del veredicto, P2 (referencia y candidato, con el retraso y el anclaje) se mide **de las dos
maneras**: con las posiciones de parada corregidas y con las antiguas.

- **Si la guarda de llegada pasa**: cuenta la medida con las posiciones corregidas, que se despliegan.
- **Si falla**: las posiciones corregidas no se despliegan y el veredicto de P2 es el de la medida con las posiciones
  antiguas, con su propia referencia.

Se publican las dos medidas en cualquier caso.

## Adenda 3 (17/12/2026): fronteras de velocidad y recolocaciones del navegador, antes de medir con los días reservados

Registrada antes de cualquier medida con los días reservados y sin que el evaluador haya medido el candidato de P2.
Responde a dos observaciones del revisor (PR #347 y PR #348). No cambia ningún umbral.

**1. Cambio de código: fronteras de 30 y 50 km/h** (`evaluacion_navegador.anotar`, PR #348).

La velocidad de cada segundo es una resta de metros de recorrido de varios miles. Un segundo justo en 50 km/h salía
a 50,00000000x km/h la mitad de las veces por el redondeo de coma flotante, y contaba como VEL-ALTA. Lo mismo pasaba
en 30 km/h y en los tramos del histograma. Es justo el caso del candidato: el navegador con plan está limitado a
50 km/h y alcanza el plan a ese tope. Con el código anterior, un bus a 50 km/h constantes desde el metro 20 000 daba
más de la mitad de sus segundos en VEL-ALTA.

Desde este cambio, la velocidad se redondea a la millonésima de km/h antes de clasificarla. VEL-30-50 es
[30, 50] km/h, baja es < 30 y alta es > 50. El histograma sigue en tramos [a, a + 5), así que 50 km/h exactos caen en
«50–55» aunque cuenten como VEL-30-50. La referencia se vuelve a medir con este código antes de cualquier medida con
los días reservados ([E-2026-12-17-P2-referencia](E-2026-12-17-P2-referencia.md)).

**2. Recolocaciones del navegador: cómo se cuentan** (sin cambio de código).

Las recolocaciones del navegador son el bus puesto de golpe en el objetivo, sin animar, cuando este queda más de
150 m atrás o más de 3 km adelante. Se cuentan como hace el código de #345:

- **hacia delante**, como un segundo en marcha. Ese segundo cae en el tramo de velocidad de su salto (3 km en 1 s son
  más de 10 800 km/h) y en VEL-ALTA si es en ciudad;
- **hacia atrás**, como un segundo de pausa, que puede caer en QUIETO-FUERA-NAV.

No se corrige, porque su efecto está acotado por la guarda de recolocaciones (≤ referencia + 0,5 pp de las
peticiones). Cada recolocación afecta a un solo segundo y hay una petición cada 15 s, así que son como mucho unos
0,033 pp **de todos los segundos**. Eso es lo que pesa en QUIETO-FUERA-NAV (umbral ≤ 1 %). VEL-ALTA se calcula sobre
los segundos **en marcha en ciudad**, así que allí la cota es 0,033 pp dividido entre la fracción de segundos que lo
son; sigue siendo pequeña frente al umbral del 5 %. En la referencia publicada con #347 aparecen **tres tramos del
histograma por encima de 80 km/h, cada uno con un 0,0 %**.

En el navegador `actual`, `paso_m` limita el avance a 22 m/s (79,2 km/h), así que todo segundo de más de 80 km/h es
una recolocación. En el navegador `plan`, el tope es 50 km/h y, con el punto 1, un segundo en el tope cuenta como
VEL-30-50. Su VEL-ALTA sale de las recolocaciones hacia delante y de lo que pase de 50 km/h por cualquier otra causa
que la simulación no prevé.

**Qué publica el veredicto**, aparte y para la referencia y el candidato: las recolocaciones (porcentaje de
peticiones) y los segundos de más de 80 km/h.

## Resultado

Pendiente.

## Decisión

Pendiente.
