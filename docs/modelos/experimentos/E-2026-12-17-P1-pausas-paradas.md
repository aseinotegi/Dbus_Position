# E-2026-12-17-P1 · Pausas del bus dibujado en paradas y semáforos, nunca a media calle (#326)

Idea del director (16/12/2026), prioridad 1 desde el 17/12/2026. Ficha del evaluador. **No es anterior a la primera
línea del candidato**: el orden real está en «Registro». Ningún resultado del candidato se ha medido ni visto aquí.
Lo único que ha medido el evaluador es la referencia (el mapa actual) sobre días de `exp_investigacion`, que no son de
la reserva (sección «Punto de partida»).

## Hipótesis

Entre dos GPS el mapa avanza el bus a ritmo uniforme dentro de cada tramo y, cuando tiene que esperar (estimación
retenida tras 4 min sin GPS, GPS nuevo que deja la estimación por detrás de lo dibujado, tope de paradas), espera
**donde esté**: a veces en una rotonda o a media calle. Si el dibujo entre GPS concentra las pausas en las
**paradas** (tiempo de parada típico, por parada, hora y tipo de día, del histórico) y en los **semáforos** del
trazado (pausas cortas si sobra tiempo), y toda espera ocurre en la última parada o semáforo antes del punto, el
tiempo con el bus quieto **fuera** de una parada o un semáforo baja claramente sin empeorar el error de posición ni
los saltos al llegar el GPS.

## Candidato

El del investigador en `modelos-investigador/pausas-paradas` **desde `c34548d` en adelante** (sin el avance lento de
`fe628fb`, revertido ahí), con las constantes de su ficha (abajo), que no se ajustan con los días reservados. Es una función de dibujo que, con la misma información
que hoy (GPS, su hora y la de recepción, tiempos de tramo, horario, base dibujada antes del GPS), devuelve los metros
dibujados en cada instante. Sus parámetros (tiempos de parada por parada, hora y tipo de día; duración de las pausas
en semáforos; reparto del tiempo sobrante) se ajustan **solo** con `exp_investigacion` y se congelan antes del
veredicto. Si el candidato cambia también la llegada, debe dejar LL-ANTES idéntica (aquí solo cambia el dibujo).

Referencia: la estrategia del mapa en el commit del veredicto (`ESTRATEGIA_MAPA`, hoy `continuo_sin_retroceso` de
`evaluacion_posicion.py`, la misma regla que `servidor.py` `estimacion`).

## Métricas y umbrales (fijados el 17/12/2026 sin ver ningún resultado del candidato)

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

### Guarda contra el arrastre (añadida en la revisión del PR #328, sin ver ningún resultado del candidato)

El director quiere que las esperas caigan en paradas y semáforos, **no que el bus se arrastre por una rotonda**.
PARADO-FUERA solo cuenta el bus quieto (< 5 m en 10 s), así que un dibujo que fuera de zona avanzara despacio en vez
de pararse la bajaría sin hacer lo que se busca. Por eso:

- **LENTO-FUERA**: porcentaje de todos los pasos de 10 s en que el bus dibujado avanza **entre 5 y 30 m**
  (0,5–3 m/s, por debajo de `MOVIENDOSE_M`) fuera de una zona de parada o semáforo (30 m).
- **QUIETO-O-LENTO-FUERA** = PARADO-FUERA + LENTO-FUERA.

| Umbral (días reservados) | |
| --- | --- |
| LENTO-FUERA, conjunto | candidato ≤ referencia + 0,5 pp |
| LENTO-FUERA, cada día | ≤ referencia + 1 pp |
| LENTO-FUERA, cada línea con ≥ 3.000 pasos | ≤ referencia + 2 pp |
| QUIETO-O-LENTO-FUERA, conjunto | candidato ≤ referencia − la mitad de PARADO-FUERA de la referencia (lo que se quita de quieto no puede volver como arrastre) |
| Cobertura de las zonas (tiempo con el bus dibujado dentro de una, 30 m) | ≤ referencia + 20 pp |

La cobertura sube por fuerza si el bus se para en paradas y semáforos. Hoy, a ritmo uniforme, ya está el 50 % del
tiempo dentro de una zona. Un bus real se para en casi todas las paradas, y eso puede subir legítimamente la parte
de paradas, que hoy es el 22 %, en unos 15 puntos. Más de +20 pp querría decir que el bus pasa en zonas mucho más
tiempo del que le dejan los tiempos de tramo: se trata como fallo.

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

**Sesgo de la referencia de error, y por qué no se afloja la guarda.** La posición «real» es la interpolación lineal
entre dos GPS separados ~2 min, sin paradas. Por eso una pausa dibujada, aunque sea realista, se aleja de ella: el
investigador lo señala y su ensayo sintético lo confirma (+0,6 pp de MAPA-DETRÁS con un bus que sí para). No se
afloja la guarda, por tres motivos:

- El sesgo es del orden de lo que el bus se mueve en una espera de parada, unos 15–20 s, y el reparto mantiene la
  llegada a cada parada a la misma hora. El error mediano en paradas y entre GPS debería moverse poco.
- «No empeora» es el criterio del director en #326.
- Una tolerancia más ancha sin medir el sesgo con datos reales dejaría pasar dibujos peores.

Si el candidato falla **solo** por el error o por MAPA-DETRÁS, se abre una ficha nueva con una posición «real» mejor
(por ejemplo, con los pasos por parada del GPS), registrada antes de mirar los días reservados. No se reinterpreta
esta.

**Experiencia en el mapa** (criterio del 9/12): con la repetición exportada (lo que dibuja `app.js`, con la
persecución), parado y luego salto, saltos > 300 m, retrocesos > 10 m y «≤ 1 min» con el bus a más de 500 m no
empeoran más de 1 pp ni un 10 % relativo. Vídeo de repetición (actual y candidato lado a lado) revisado por
investigador, frontend y evaluador.

### Se publica, sin umbral

El desglose de «parado en el mapa» (paso con el real avanzando > 30 m y el dibujado < 5 m, la medida del 13 %) por
causa (`causa_parado`) y por zona, para los dos; el tiempo quieto y el lento por zona; y PARADO-FUERA y LENTO-FUERA
con 15 y 50 m.

## Datos

- Ajuste y exploración del investigador: `exp_investigacion` (sin los días reservados).
- Veredicto: los días reservados vigentes (los de [experimentos/reservado/README.md](../../../experimentos/reservado/README.md);
  sus fechas no se publican hasta el veredicto), en `exp_completa`, con todo lo que aprende el candidato (tiempos de
  parada incluidos) entrenado sin ellos. Los tiempos de tramo de la referencia y del candidato, con la validación
  cruzada por día de `evaluacion_posicion.py`.
- «Día» = día natural de Madrid, de 00:00 a 24:00 (#263).

## Cómo se mide

Guion del evaluador `medir_pausas.py` (sha256 `61edb18bed3c…`), con la lista de semáforos `semaforos.json`
(sha256 `9d9426c30941…`, 840 nodos `highway=traffic_signals` de Gipuzkoa, sacados del extracto de Geofabrik del
13/12/2026). Reproduce el bucle de `evaluacion_posicion.evaluar_viaje` solo para la estrategia del mapa, con el dibujo
intercambiable (`--candidato modulo.py:funcion`); con la referencia da **exactamente** las cifras de
`evaluar-posicion` sobre los mismos datos (comprobado el 17/12: error, p90, saltos y parado idénticos).

Versiones del guion, todas con la misma referencia sobre la misma copia de `exp_investigacion`:

| sha256 | Cambio | Cifras de la referencia |
| --- | --- | --- |
| `3a77559a04cd…` | Primera, la que reprodujo `evaluar-posicion` (error, p90, saltos y parado) | Las de abajo |
| `da4d7103941d…` | Quita del contexto del candidato la hora del GPS siguiente (para que no pueda usar el futuro); no cambia la medida | No se volvió a medir; es la que dio el investigador a su exploración |
| `61edb18bed3c…` (vigente) | Cuenta LENTO-FUERA y el tiempo lento por zona; quita de la salida el número de viajes e instantes | Medida el 17/12: idénticas a la primera en todas las cifras comunes |

Los guarda el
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

**LENTO-FUERA de la referencia: 8,48 %** (11,70 % con 15 m; 6,02 % con 50 m); QUIETO-O-LENTO-FUERA, 13,81 %. Tiempo
lento por zona, con 30 m: 3,22 % en parada, 7,04 % en semáforo y 8,48 % fuera. Las líneas con más LENTO-FUERA llegan
al 17 %: el ritmo uniforme en tramos lentos ya se arrastra hoy.

Cobertura de las zonas (parte del tiempo en que el bus dibujado está dentro): con 30 m, 21,7 % en parada, 28,7 % en
semáforo y 49,6 % fuera; con 15 m, 63,5 % fuera; con 50 m, 37,8 % fuera.

Tiempo con el bus dibujado quieto, en porcentaje de **todos** los pasos de 10 s (30 m):

| Causa (`causa_parado`) | En parada | En semáforo | Fuera | Total |
| --- | --- | --- | --- | --- |
| Espera tras un GPS que deja la estimación por detrás (`sin_retroceso`) | 1,73 % | 3,69 % | 5,00 % | 10,42 % |
| Cabecera, a su hora de salida | 5,06 % | — | 0,00 % | 5,06 % |
| Fin del recorrido o de la curva prevista | 1,14 % | 0,07 % | 0,12 % | 1,33 % |
| Estimación lenta (tramo previsto casi quieto) | 0,19 % | 0,15 % | 0,21 % | 0,54 % |
| Tope de 5 paradas | 0,50 % | — | — | 0,50 % |
| Retención tras 4 min sin GPS | 0,00 % | 0,00 % | 0,00 % | 0,01 % |
| **Total** | **8,62 %** | **3,91 %** | **5,33 %** | **17,86 %** |

Desglose del **13,1 % de «parado en el mapa»**, en porcentaje de los **pasos con el bus real avanzando más de 30 m**
(no de todos los pasos; por eso «Fuera» da aquí 6,10 % y arriba 5,33 %); un paso cuenta si en él el dibujado avanza
menos de 5 m. Con 30 m:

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

Orden real, 17/12/2026 (hora de Madrid, de los commits y del reflog):

1. 06:57: el investigador abre `modelos-investigador/pausas-paradas`; 07:00, el evaluador abre su rama.
2. 07:09:06: primer commit del candidato (`14a941b`, perfil, esperas y semáforos de OSM).
3. 07:11:38: esta ficha, con la métrica y los umbrales (`49813ee`). **Los umbrales se fijaron con una primera
   versión del candidato ya escrita en la rama del investigador**, aunque el evaluador no la había leído ni medido.
4. 07:11:56: `fe628fb`, avance lento lejos de toda parada (el arrastre que motiva la guarda de arriba).
5. 07:13 y 07:15: ficha del investigador (`76ecc44`, `dd789b8`; copiada abajo).
6. **Medida exploratoria que no cuenta**: según declara el investigador (el evaluador no puede comprobarlo), ejecutó
   tres veces `medir_pausas.py` (`da4d7103941d…`, sin cambios, `--dias 7`) solo sobre `exp_investigacion`, nunca
   sobre `exp_completa` ni sobre los días reservados, con el código de `fe628fb`. Solo vio las cifras de la
   variante A. Ese candidato ya no existe, y sus cifras no se publican ni pesan en el veredicto.
7. 07:27:42: `c34548d` revierte `fe628fb`. El candidato que se evalúa es el de `c34548d` o posterior.
8. Revisión del PR #328 (BLOQUEADO): se añaden la guarda contra el arrastre, el sesgo de la referencia de error, las
   versiones del guion y el denominador de la segunda tabla. Ninguno de estos cambios es posterior a un resultado del
   candidato que haya visto el evaluador.

9. Integración del guion en `evaluacion_posicion.py` (rama `modelos-evaluador/medida-pausas`): `evaluar-posicion
   --pausas semaforos.json`, con la misma copia de `exp_investigacion` y la misma ventana, da **las mismas cifras**
   que el guion `61edb18bed3c…`, línea a línea. El veredicto se mide con esa versión. Ningún candidato medido.

**Declaración del evaluador**: no ha visto ninguna medida del candidato, ni de `fe628fb` ni de ninguna otra versión,
ni ha leído su código. De la rama del investigador solo ha leído la ficha (abajo) y la lista de commits.

## Ficha del investigador (literal, commit `dd789b8`, rama `modelos-investigador/experimentos`)

**Sustituido**: el punto 2 de B, en la parte «si está más lejos y la estimación llega a ella antes de retenerse,
avanza despacio y llega a la vez que la estimación», es el avance lento de `fe628fb`, revertido en `c34548d`. Queda
**tachado** y no forma parte del candidato. En ese caso el bus espera donde está, como hoy. Mandan las condiciones del
evaluador de esta ficha (2 de 3 días, no «el 80 %»; más la guarda contra el arrastre).

El único cambio sobre el texto literal es el tachado (`~~…~~`).

> # Ficha previa del experimento «pausas en paradas y semáforos» (#326)
>
> Escrita el 17/12/2026 **antes de medir nada sobre el histórico** (solo con datos sintéticos, ver abajo): el commit que
> la añade es la fecha de registro. No se reescribe después de ver resultados; un cambio irá en una ficha nueva.
>
> ## Hipótesis
>
> Entre dos GPS el mapa avanza el bus a ritmo uniforme dentro de cada tramo y, cuando tiene que esperar (el GPS nuevo
> lo deja por detrás de lo dibujado, o 4 min sin GPS), se queda quieto donde esté, a veces en una rotonda. Repartiendo
> el mismo tiempo de tramo de otra manera y llevando las esperas a paradas y semáforos, el tiempo con el bus dibujado
> quieto **fuera** de una parada o un semáforo baja claramente, sin empeorar la posición ni los saltos.
>
> Código: `operadores/dbus/backend/prediccion/perfil_movimiento.py` (rama `modelos-investigador/pausas-paradas`,
> fusionada aquí) y el adaptador `experimentos/pausas_326/candidato.py` para `medir_pausas.py` del evaluador.
>
> ## Candidatos (los dos se fijan ahora; constantes del módulo, sin ajustar con datos)
>
> - **A** (`candidato.py:fabrica`): perfil dentro del tramo (15 s de espera en cada parada intermedia al salir de
>   ella; si sobra tiempo frente a 25 km/h, pausas de hasta 20 s en los semáforos del trazado; el resto, en marcha;
>   la llegada a cada parada, a la misma hora que hoy) **más** las reglas de espera de B.
> - **B** (`candidato.py:fabrica_b`): dentro del tramo, ritmo uniforme como hoy; solo cambian las reglas de espera:
>   1. Retención (240 s sin GPS nuevo): el bus se queda en la última parada o semáforo antes del punto donde lo
>      dejaría la estimación, nunca detrás del GPS (si no hay ninguno, donde lo deje, como hoy).
>   2. GPS nuevo por detrás de lo dibujado (nunca hacia atrás): si el bus está a ≤ 25 m después de una parada o
>      semáforo, espera ahí; si la siguiente está a ≤ 100 m, sigue hasta ella (a 25 km/h) y espera allí; ~~si está más
>      lejos y la estimación llega a ella antes de retenerse, avanza despacio y llega a la vez que la estimación; si
>      no,~~ espera donde está, como hoy.
> - Semáforos: `highway=traffic_signals` de OpenStreetMap a ≤ 20 m del trazado (los que da la medida), uno por cruce
>   (nodos a menos de 30 m se juntan) y sin los que están a menos de 25 m de una parada.
> - Tiempos de tramo: los del Predictor del pliegue (sin el día evaluado), sin el ritmo del bus, igual que hoy.
>
> ## Métrica principal y umbral
>
> - **PARADO-FUERA** de `medir_pausas.py` con radio 30 m: porcentaje de pasos de 10 s con el bus dibujado quieto
>   (< 5 m) a más de 30 m de toda parada y semáforo. Umbral: **baja a la mitad o menos** de la referencia (el mapa
>   actual), en el conjunto y en al menos el 80 % de los días.
> - Guardas: las de la ficha del evaluador E-2026-12-17-P1 (rama `modelos-evaluador/pausas-326`), que mandan:
>   error mediano ≤ ref + 1 m, p90 ≤ ref + 3 m, por línea ≤ +15 m de mediana, saltos > 300 m ≤ +0,5 pp, retrocesos
>   > 10 m ≤ +0,1 pp, salto p90 ≤ +10 %, salto p50 ≤ ref + 10 m, MAPA-DETRÁS con los umbrales de #264 y, por línea con
>   ≥ 3.000 pasos, PARADO-FUERA no sube más de +1 pp. (Añadido el 17/12 antes de medir, al leer la nota del evaluador;
>   sustituye a unas guardas más laxas de la primera versión de esta ficha.)
> - Qué se ajusta y con qué días: **nada**. Todas las constantes están fijadas arriba sin mirar datos reales; los
>   tiempos de tramo son los del pliegue que da la medida (sin el día evaluado). La espera es la constante de 15 s, no
>   la medida por parada.
> - Elección, fijada ahora: si A cumple el umbral y todas las guardas, A (es lo que pide el director: pausas en las
>   paradas). Si A falla alguna guarda y B las cumple, B. Si ninguno, descarte medido.
>
> ## Datos
>
> `exp_investigacion` (sin los días reservados), los 7 días anteriores a hoy (`--dias 7`, como la referencia de la
> nota del evaluador), con su arnés `medir_pausas.py` (misma población que `evaluar-posicion`) y validación cruzada por
> día. Nada de `exp_completa`.
>
> ## Sesgo conocido de la medida (no se cambia; se declara)
>
> La posición «real» es la interpolación lineal entre dos GPS (separados ~120 s): no tiene paradas. Cualquier pausa
> dibujada se aleja de esa referencia aunque sea realista, así que el error de A sale penalizado frente a B. En el
> ensayo sintético (abajo) el bus real sí para y aun así A suma ~+0,6 pp de MAPA-DETRÁS.
>
> ## Ensayo en seco, solo sintético (no es un resultado)
>
> 300 viajes sintéticos (paradas cada 250 m, esperas de 8–35 s en el 85 % de las paradas, 15 semáforos, GPS cada
> 120 s publicado 95–120 s tarde) con el bucle de `medir_pausas.py`: PARADO-FUERA 3,3 % → A 0,0 % y B 0,0 %; error
> mediano 81,3 → 80,5 (A) y 81,7 m (B); MAPA-DETRÁS 15,3 → 16,0 (A) y 14,9 % (B); saltos > 300 m 0,62 → 0,71 (A) y
> 0,62 % (B). Sirve para comprobar que el código corre y que A puede chocar con MAPA-DETRÁS; no dice nada de Dbus.
>
> ## Fuera de esta ficha
>
> - La espera por parada medida con el GPS (`pasos_por_parada.Esperas`) se medirá en otra ficha: primero hay que
>   comprobar en los datos que la hora del GPS no depende de la posición (si Dbus emite al llegar a la parada, la
>   estimación se infla).
> - El navegador persigue un objetivo que cambia cada 15 s (`movimiento.js`, constante de 3 s): el bus llega en
>   ~8–10 s y se queda quieto el resto, en mitad de la calle. La medida a 10 s del servidor no lo ve. Propuesta aparte:
>   el servidor manda un plan de los próximos 30 s (`Dibujo.plan`) y el navegador lo sigue por tiempo.

## Resultado

Pendiente.

## Decisión

Pendiente.
