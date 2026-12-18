# P3: el único intento de W, en investigación (18/12/2026)

**Cifras de investigación. No son el veredicto.** Es el único intento de W que fija la adenda 2 de
[la ficha P3](E-2026-12-17-P3-semaforos-y-cambio-de-viaje.md). No se ha tocado ningún día reservado.

## Resultado: **W no cumple**

W falla cinco condiciones de la ficha: A, B (ninguna espera de más de 46 s), el error mediano y el p90 (E) y
MAPA-DETRÁS por línea (E). Según la adenda 2, punto 3, **no va al veredicto y no se miden más variantes de P3 con
estos límites.**

| Condición que falla | M | W | Umbral | Se pasa por |
| --- | --- | --- | --- | --- |
| A PARADAS-RACHA | 15,66 por km | 8,37 por km | ≤ 8 por km | 0,37 por km |
| B ninguna espera en semáforo de más de 46 s | no | no (el 0,50 % pasa de 46 s; máximo 371 s) | ninguna | 0,50 % de las esperas |
| E error mediano | 111,0 m | 116,4 m | ≤ M + 5 m | 0,4 m (+5,4 m) |
| E error p90 | 334,7 m | 354,3 m | ≤ M + 15 m | 4,6 m (+19,6 m) |
| E MAPA-DETRÁS por línea | | +4,03 pp (B2); también 19, B9 y 23 por encima de +2 pp | ≤ M + 2 pp | 2,03 pp en la peor |

**No falla solo por el error p90 o por la espera en parada.** La espera en parada cumple (75 s, con M + 20 s =
77 s). Fallan también A, las esperas de más de 46 s, el error mediano y MAPA-DETRÁS por línea. La conclusión
condicional del investigador (adenda 2, punto 5) no se da tal como estaba escrita. Aun así, con W fuera y sin más
variantes, lo que queda de P3 con estos límites es decisión del director: la opción 2 o la 3 de #358.

## Cómo se ha medido

Es el mismo método que V1–V3 ([elección en investigación](E-2026-12-17-P3-variantes-investigacion.md)):

- **Datos.** `exp_investigacion`, en la misma ventana que la referencia de P2 (#347), la referencia M de P3 y V1–V3.
- **Código.** Main `f84abdf`, con W (#383) y la huella de los semáforos (#384). Se midió con
  `--candidato plan:W` frente a `plan` (M), con el navegador `plan`, el retraso de consulta de 0 a 20 s, el anclaje
  y las mismas condiciones A–E. El SALTO-CAMBIO es el oficial, sobre la población de M (`--comparar-cambios`).
- **Huellas de los semáforos** (adenda 2): coinciden.
  - Medida: fichero `9d9426c30941…`.
  - Candidato: fichero `5f0886fd6822…`.
  - Puntos de las dos listas: `443c729bd069…`.
- **M.** Medido de nuevo con este código, da las mismas cifras que con el de V1–V3 (solo se añaden las huellas), y
  sus cambios de viaje son idénticos byte a byte.
- **Máquina.** Con `nice -n 15`, una medida cada vez, la carga por debajo de 4 y un tope de 40 min. Unos 6 min por
  medida y un pico de 600–605 MB. La conexión pasó por `DATABASE_URL`, nunca por la línea de órdenes. Las salidas
  con datos por día están en el estado privado del evaluador (600).

## Todas las condiciones

✔ cumple, ✘ no cumple. Umbrales sin cambios. Los límites de error se cuentan frente a M, mientras el director no
conteste a la pregunta de #367.

| Condición (ficha P3) | M | W |
| --- | --- | --- |
| A PARADAS-RACHA ≤ 8 por km | 15,66 | 8,37 **✘** |
| A cada día ≤ 10 por km | | ✔ |
| B ninguna espera en semáforo de más de 46 s | no | no **✘** |
| B espera en parada p90 ≤ M + 20 s | 57 s | 75 s ✔ |
| C SALTO-CAMBIO ≤ 1 % | 30,36 % | 0,26 % ✔ |
| C cada día ≤ 2 % | | ✔ |
| C SALTO-CAMBIO-TODOS ≤ M | 31,86 % | 2,49 % ✔ |
| C TODOS cada día ≤ M + 1 pp | | ✔ |
| D PARADO-FUERA ≤ M + 0,2 pp | 0,01 % | 0,01 % ✔ |
| D PARADO-FUERA cada día ≤ M + 0,5 pp | | ✔ |
| D QUIETO-FUERA-NAV ≤ M + 0,2 pp | 0,81 % | 0,59 % ✔ |
| D QUIETO-FUERA-NAV cada día ≤ M + 0,5 pp | | ✔ |
| D VEL-30-50 ≥ M − 2 pp | 89,23 % | 93,49 % ✔ |
| D VEL-30-50 cada día ≥ M − 3 pp | | ✔ |
| D VEL-ALTA ≤ M + 0,5 pp | 0 % | 0 % ✔ |
| D recolocaciones ≤ M + 0,5 pp | 0 % | 0 % ✔ |
| D LENTO-FUERA ≤ M + 0,5 pp | 0,01 % | 0,01 % ✔ |
| E error mediano ≤ M + 5 m | 111,0 m | 116,4 m **✘** |
| E error p90 ≤ M + 15 m | 334,7 m | 354,3 m **✘** |
| E cada línea, mediana ≤ M + 25 m (la peor) | | +20,0 m ✔ |
| E MAPA-DETRÁS ≤ M + 0,2 pp | 13,29 % | 12,94 % ✔ |
| E MAPA-DETRÁS cada día ≤ M + 0,5 pp | | ✔ |
| E MAPA-DETRÁS cada línea ≤ M + 2 pp (la peor) | | +4,03 pp **✘** |
| E MAPA-DETRÁS líneas prioritarias ≤ M + 1 pp (la peor) | | −0,36 pp ✔ |
| E MAPA-DETRÁS de 16 a 20 h ≤ M + 1 pp | 12,04 % | 11,73 % ✔ |
| E saltos > 300 m dentro del viaje ≤ M + 0,5 pp | 5,91 % | 6,33 % ✔ |
| E saltos > 300 m cada día ≤ M + 1 pp | | ✔ |
| E retrocesos > 10 m ≤ M + 0,1 pp | 0 % | 0 % ✔ |
| E salto p50 ≤ M + 10 m | 9,0 m | 9,0 m ✔ |
| E salto p90 ≤ M + 10 % | 229,5 m | 234,9 m ✔ |

**Medidas que solo se publican**

| Medida | M | W |
| --- | --- | --- |
| Esperas en semáforo de más de 45 s / de más de 46 s (% de las esperas en semáforo) | 6,47 / 6,24 % | 2,65 / 0,50 % |
| De las de más de 45 s, con el GPS por detrás | 77,39 % | 88,72 % |
| Esperas de más de 45 s solo por la retención | 0,03 % | 0,09 % |
| Espera en semáforo, p50 / p90 / máximo | 9 / 34 / 547 s | 19 / 44 / 371 s |
| Espera en semáforo junto a parada, p90 | 30 s | 46 s |
| Espera en parada, p50 / máximo | 19 / 1340 s | 27 / 1340 s |
| **Espera total por km** (sin umbral) | 122,9 s | 119,8 s |
| Error del navegador, mediana / p90 | 113 / 341 m | 117 / 358 m |
| SALTO-CAMBIO en la población propia de W (la del JSON) | | 0,23 % |
| Salto al cambiar de viaje, p50 / p90 (población propia) | 165,3 / 565,6 m | 118,7 / 253,7 m |

El detalle está en `datos/P3-variante-W.json`, sin fechas ni recuentos. Su `cambio_viaje` usa la población propia
de W; el oficial es el de la tabla.

## Para leerlo

- **Frente a V1–V3, W mejora MAPA-DETRÁS, los saltos y el salto p90, que ahora cumplen.** También acota el salto
  al cambiar de viaje: p90 de 254 m, por debajo de los 300 m del issue.
- **Lo que sigue fallando:** el error (+5,4 / +19,6 m), por poco las paradas en las rachas (8,37 por km) y algunas
  líneas en MAPA-DETRÁS.
- **El cambio 5 no deja las esperas por debajo de 46 s.** Las esperas de más de 45 s pasan del 0,37 % de V3 al
  2,65 %, casi todas de 46 s justos. Quedan un 0,50 % de más de 46 s, con un máximo de 371 s; el 89 % de las de más
  de 45 s empieza con el GPS por detrás. Es una lectura de las cifras, sin revisar caso a caso. No he mirado el
  código de #383 ni si el caso de la guía con el GPS por detrás está cubierto.

## Limitaciones

- Sin veredicto: W no cumple en investigación.
- LL-ANTES no se mide en investigación. W solo cambia el dibujo.
- La posición «real» sale de `Recorrido.situar`, con la pista de la parada de Dbus (#344).
