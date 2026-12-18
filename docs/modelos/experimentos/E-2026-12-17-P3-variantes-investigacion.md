# P3: elección de la variante en investigación (18/12/2026)

**Cifras de investigación. No son el veredicto.** Aplican la regla de elección de la adenda 1 de
[la ficha P3](E-2026-12-17-P3-semaforos-y-cambio-de-viaje.md): «va al veredicto la primera, en el orden V1, V2, V3,
que cumpla en investigación todas las condiciones de la ficha: A, B (con la guarda de la espera en parada), C, D y E».
No se ha tocado ningún día reservado.

## Resultado: **ninguna**

Ninguna de las tres variantes cumple todas las condiciones, así que **no hay veredicto**. Como dice la adenda 1,
vuelve al maestro con las cifras de las tres, y no se pueden añadir variantes a esta tanda. Otra variante necesitaría
otra adenda, registrada antes de medirla.

| Variante | Cumple todo | Lo que falla |
| --- | --- | --- |
| **V1** (cambios 1 + 2) | no | B (esperas de más de 46 s y espera en parada) y E (error, MAPA-DETRÁS, saltos > 300 m y salto p90) |
| **V2** (V1 + 3) | no | A (PARADAS-RACHA), B (esperas de más de 46 s) y E (error p90 y por línea, MAPA-DETRÁS, saltos > 300 m y salto p90) |
| **V3** (V2 + 4) | no | lo mismo que V2 |

## Cómo se ha medido

- **Datos.** `exp_investigacion`, en la misma ventana que la referencia de P2 (#347) y la
  [referencia M de P3](E-2026-12-17-P3-referencia.md): los mismos 7 días y la misma última fecha. Ningún día
  reservado.
- **Código de la medida.** Main `7f4d031`, que ya trae #369 y #370, más el adaptador de las variantes del PR #373
  (`bca8394`; el commit siguiente, `9179393`, solo cambia pruebas). El adaptador pasa a cada variante sus
  `AjustesMarcha` (`perfil_movimiento.VARIANTES_P3`, PR #365) con la interfaz que el investigador fijó para el
  servidor: `espera_desde` dentro del viaje y `arranque` al encadenar viajes.
- **Candidatos.** `--candidato plan:V1`, `plan:V2` y `plan:V3`, frente a M (`plan`), con el navegador `plan`, el
  retraso de consulta de 0 a 20 s y el anclaje.
- **Comprobación.** M, medido de nuevo con el mismo código, reproduce al decimal la referencia publicada, y sus
  cambios de viaje son idénticos byte a byte.
- **Semáforos.**
  - La medida (A, B y las zonas) usa los 840 de P1 (sha256 `9d9426c30941…`), como dice la ficha.
  - Los candidatos y M leen `<DBUS_DATOS>/semaforos.json`, que no se versiona y se genera desde OSM con el mismo
    filtro y la misma zona. Para M y para las tres variantes es la misma lista de 840, en el formato del predictor
    (sha256 `5f0886fd6822…`).
- **SALTO-CAMBIO** es el oficial: `--comparar-cambios`, sobre la población de M.
- **Por día.** Las condiciones por día se han comprobado, pero solo se publica si se cumplen o no: ni fechas ni
  cifras de cada día.
- **Máquina.** Con `nice -n 15`, una medida cada vez, la carga por debajo de 4 y un tope de 40 min por medida. Pico
  de memoria de 599 a 610 MB, unos 7 a 10 minutos cada una. La conexión pasó por `DATABASE_URL`, nunca por la línea
  de órdenes.

## Cifras frente a M

✔ cumple, ✘ no cumple. Los umbrales son los de la ficha, sin cambios (adenda 1, punto 4). Mientras el director no
conteste a la pregunta de #367, los límites de error se aplican frente a M.

| Condición (ficha P3) | M | V1 | V2 | V3 |
| --- | --- | --- | --- | --- |
| A PARADAS-RACHA ≤ 8 por km | 15,66 | 6,84 ✔ | 9,35 **✘** | 9,35 **✘** |
| A cada día ≤ 10 por km | | ✔ | ✔ | ✔ |
| B ninguna espera en semáforo de más de 46 s | no | no **✘** | no **✘** | no **✘** |
| B espera en parada p90 ≤ M + 20 s | 57 s | 86 s **✘** | 75 s ✔ | 75 s ✔ |
| C SALTO-CAMBIO ≤ 1 % | 30,36 % | 0,26 % ✔ | 0,25 % ✔ | 0,25 % ✔ |
| C cada día ≤ 2 % | | ✔ | ✔ | ✔ |
| C SALTO-CAMBIO-TODOS ≤ M | 31,86 % | 2,58 % ✔ | 2,51 % ✔ | 2,51 % ✔ |
| C TODOS cada día ≤ M + 1 pp | | ✔ | ✔ | ✔ |
| D PARADO-FUERA ≤ M + 0,2 pp | 0,01 % | 0,01 % ✔ | 0,01 % ✔ | 0,01 % ✔ |
| D PARADO-FUERA cada día ≤ M + 0,5 pp | | ✔ | ✔ | ✔ |
| D QUIETO-FUERA-NAV ≤ M + 0,2 pp | 0,81 % | 0,53 % ✔ | 0,54 % ✔ | 0,55 % ✔ |
| D QUIETO-FUERA-NAV cada día ≤ M + 0,5 pp | | ✔ | ✔ | ✔ |
| D VEL-30-50 ≥ M − 2 pp | 89,23 % | 94,23 % ✔ | 92,81 % ✔ | 92,80 % ✔ |
| D VEL-30-50 cada día ≥ M − 3 pp | | ✔ | ✔ | ✔ |
| D VEL-ALTA ≤ M + 0,5 pp | 0 % | 0 % ✔ | 0 % ✔ | 0 % ✔ |
| D recolocaciones ≤ M + 0,5 pp | 0 % | 0 % ✔ | 0 % ✔ | 0 % ✔ |
| D LENTO-FUERA ≤ M + 0,5 pp | 0,01 % | 0,01 % ✔ | 0,01 % ✔ | 0,01 % ✔ |
| E error mediano ≤ M + 5 m | 111,0 m | 117,8 m **✘** | 114,7 m ✔ | 114,6 m ✔ |
| E error p90 ≤ M + 15 m | 334,7 m | 360,4 m **✘** | 355,5 m **✘** | 355,2 m **✘** |
| E cada línea, mediana ≤ M + 25 m (la peor) | | +29,9 m **✘** | +25,9 m **✘** | +25,9 m **✘** |
| E MAPA-DETRÁS ≤ M + 0,2 pp | 13,29 % | 14,24 % **✘** | 14,71 % **✘** | 14,71 % **✘** |
| E MAPA-DETRÁS cada día ≤ M + 0,5 pp | | **✘** | **✘** | **✘** |
| E MAPA-DETRÁS cada línea ≤ M + 2 pp (la peor) | | +4,82 pp **✘** | +6,41 pp **✘** | +6,41 pp **✘** |
| E MAPA-DETRÁS líneas prioritarias ≤ M + 1 pp (la peor) | | +2,10 pp **✘** | +2,32 pp **✘** | +2,35 pp **✘** |
| E MAPA-DETRÁS de 16 a 20 h ≤ M + 1 pp | 12,04 % | 13,03 % ✔ | 13,47 % **✘** | 13,47 % **✘** |
| E saltos > 300 m dentro del viaje ≤ M + 0,5 pp | 5,91 % | 7,78 % **✘** | 7,78 % **✘** | 7,76 % **✘** |
| E saltos > 300 m cada día ≤ M + 1 pp | | **✘** | **✘** | **✘** |
| E retrocesos > 10 m ≤ M + 0,1 pp | 0 % | 0 % ✔ | 0 % ✔ | 0 % ✔ |
| E salto p50 ≤ M + 10 m | 9,0 m | 9,0 m ✔ | 9,0 m ✔ | 9,0 m ✔ |
| E salto p90 ≤ M + 10 % | 229,5 m | 259,6 m **✘** | 262,7 m **✘** | 262,5 m **✘** |

**Medidas que solo se publican**

| Medida | M | V1 | V2 | V3 |
| --- | --- | --- | --- | --- |
| Esperas en semáforo de más de 46 s (% de las esperas en semáforo) | 6,24 % | 0,36 % | 0,33 % | 0,33 % |
| Espera en semáforo, p90 | 34 s | 44 s | 44 s | 44 s |
| Espera en parada, p50 / máximo | 19 / 1340 s | 30 / 1343 s | 24 / 1340 s | 24 / 1340 s |
| Esperas de más de 45 s solo por la retención | 0,03 % | 0 % | 0 % | 0 % |
| **Espera total por km** (adenda 1, sin umbral) | 122,9 s | 118,0 s | 117,6 s | 117,3 s |
| Error del navegador, mediana / p90 | 113 / 341 m | 119 / 369 m | 116 / 365 m | 116 / 365 m |
| Cruces de racha con un salto > 30 m | 0,03 % | 0,03 % | 0,03 % | 0,03 % |

El detalle de cada variante está en `datos/P3-variante-V1.json`, `-V2.json` y `-V3.json`: radios, zonas, líneas,
franjas, velocidades y P3. No llevan fechas ni recuentos. Su `cambio_viaje` usa la población propia de cada
variante, distinta de la de M. El SALTO-CAMBIO oficial es el de la tabla, sobre la población de M (`--comparar-cambios`):
0,26 / 0,25 / 0,25 % (V1 / V2 / V3), frente a 0,24 % en la población propia de cada variante, que es la cifra de los
JSON. SALTO-CAMBIO-TODOS no depende de la población y coincide en los dos sitios.

## a+b+c, solo para comprobar el adaptador

No forma parte de la elección: la adenda no lo prevé y a+b+c no es una variante. Se midió una sola vez, después de
las tres, para comprobar que el adaptador reproduce el sentido de lo que vio el investigador con su arnés (PR #365,
un día). Las cifras están en `datos/P3-variante-abc.json`:

- error 118,8 / 362,4 m (+7,8 / +27,7 m);
- PARADAS-RACHA 7,09 por km;
- espera en parada p90 de 80 s;
- SALTO-CAMBIO 0,05 % en la población de M (`--comparar-cambios`, como en la tabla), y 0,0 % en su población propia (la del JSON);
- saltos > 300 m 6,51 % (+0,6 pp).

Va en el mismo sentido que el arnés del investigador, que daba +0,4 pp de saltos y error peor. También falla B y E.

## Para leerlas

- **Lo que las variantes arreglan:**
  - el salto al cambiar de viaje, del 30 % a menos del 0,3 %;
  - los tirones en las rachas de semáforos (V1);
  - casi todas las esperas largas en semáforo, del 6,2 % al 0,3 %;
  - más tiempo a 30–50 km/h.
- **Lo que empeoran:** la posición frente a la real. El error p90 sube entre 20 y 26 m. El bus va más veces por detrás
  del real (MAPA-DETRÁS +1 a +1,4 pp), y en alguna línea hasta 6 pp. Los saltos de más de 300 m dentro del viaje
  suben cerca de 1,9 pp.
- **El cambio 2 (retención en parada) es el que más pesa en los saltos y en MAPA-DETRÁS.** Con a+b+c los saltos
  subían 0,6 pp, y con V1 suben 1,9 pp. Cuando falta un GPS, retener en la parada deja el bus más atrás, y al llegar
  el GPS salta. Es una lectura de las cifras, sin comprobar caso a caso.
- **El cambio 3 baja el error mediano y la espera en parada, pero sube PARADAS-RACHA por encima de 8.** El
  investigador ya lo había previsto: «el margen es poco y hay que vigilarlo».
- **El cambio 4 apenas mueve nada,** como esperaba el investigador.
- **Ninguna variante llega a «ninguna espera de más de 46 s».** Queda un 0,3 % de las esperas en semáforo.

## Limitaciones

- La interfaz del adaptador es la que dejó escrita el investigador en #365. El servidor (el PR 2 de backend) aún no
  existe. Si se implementa de otra forma, hay que volver a medir antes de cualquier veredicto.
- **LL-ANTES no se mide en investigación.** Las variantes solo cambian el dibujo (`Predictor.dibujo`), no la
  llegada. En el veredicto se mide con la guarda de llegada.
- La posición «real» sale de `Recorrido.situar`, con la pista de la parada de Dbus (#344), igual que en P2 y en la
  referencia.
