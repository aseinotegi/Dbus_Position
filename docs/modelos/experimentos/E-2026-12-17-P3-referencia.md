# P3: referencia M con las medidas de la ficha (17/12/2026)

Se publica **antes de medir ninguna variante y antes de cualquier medida con los días reservados**. Es M, el modelo
de [la ficha P3](E-2026-12-17-P3-semaforos-y-cambio-de-viaje.md): servidor con plan (`dibujo_plan`, el de
producción tras #337) y navegador `plan`, con todas las medidas de P3. Está medida en `exp_investigacion`, sin días
reservados, en **la misma ventana que la referencia de P2** ([#347](E-2026-12-17-P2-referencia.md)), y no incluye
ningún candidato. Sirve para que el investigador y la elección de la variante trabajen con las mismas cifras.
**El veredicto vuelve a medir M en los días reservados**, y los umbrales relativos se aplican contra esa medida.

## Cómo se ha medido

- **Código de la medida**: rama `modelos-evaluador/p3-medida` en `3493ab0`, sobre main `28e6103`. Es el código de
  este PR; desde entonces solo han cambiado las pruebas y la fusión con main, que no toca la medida.
  - `evaluacion_posicion.py`: sha256 `17410856c583…`;
  - `evaluacion_navegador.py`: sha256 `1e1c88df6507…`.
- **Semáforos de la medida**: los 840 de la ficha P1, sha256 `9d9426c30941…` (`--pausas`), como dice la ficha.
- **Semáforos de M**: M lee `<DBUS_DATOS>/semaforos.json`. Se le dio la misma lista de 840, en el formato del
  predictor (sha256 `5f0886fd6822…`): el generador de `semaforos.py` usa el mismo filtro y la misma zona.
  - La primera tanda no valía: en `DBUS_DATOS` no había ese fichero y M solo paraba en las paradas. Se tiró entera.
    Desde este PR, la medida no arranca si un candidato con plan no tiene semáforos.
- **Retraso de consulta simulado** de 0 a 20 s (adenda 2 de P2) y anclaje del plan, como en P2.
- `python -m operadores.dbus evaluar-posicion --pausas <semáforos de P1> --candidato plan --navegador plan
  --cambios <fichero>`, con `nice -n 15`, la carga por debajo de 4 y una sola medida a la vez.
- **Coste**: pico de memoria (`ru_maxrss`) de **609 MB**, unos 7 minutos.
- **Repetible**: una tanda anterior, con el código de antes de añadir la espera total por km (`ebdc846`), dio
  las mismas cifras al decimal.

## Cifras de M

| Medida | M |
| --- | --- |
| Error mediano / p90 de posición (servidor) | 111,0 / 334,7 m |
| Saltos > 300 m | 5,91 % |
| Retrocesos > 10 m | 0,0 % |
| Salto p50 / p90 | 9,0 / 229,5 m |
| MAPA-DETRÁS (#264) | 13,29 % |
| PARADO-FUERA (zona de 30 m) | 0,01 % |
| LENTO-FUERA (zona de 30 m) | 0,01 % |
| QUIETO-FUERA-NAV (navegador) | 0,81 % |
| VEL-30-50 / VEL-ALTA / VEL-BAJA (navegador) | 89,23 / 0,0 / 10,77 % |
| Recolocaciones del navegador | 0,0 % |
| Error mediano / p90 (navegador) | 113 / 341 m |
| **A. PARADAS-RACHA** | 15,66 por km (2,91 por cruce) |
| Cruces de racha con un salto > 30 m | 0,03 % |
| **B. ESPERA-SEM-45**: ninguna de más de 46 s | no (6,24 % de las esperas en semáforo pasan de 46 s) |
| Esperas en semáforo de más de 45 s | 6,47 %; el 77,39 % de ellas, con el GPS por detrás |
| Esperas en semáforo con el GPS por detrás | 52,76 % |
| Esperas de más de 45 s solo por retención (> 240 s) | 0,03 % |
| Espera en semáforo p50 / p90 / máx. | 9 / 34 / 547 s |
| **Espera en parada** p50 / p90 / máx. | 19 / 57 / 1340 s |
| Espera en semáforo junto a parada p50 / p90 / máx. | 5 / 30 / 585 s |
| **Espera total por km** (adenda 1, sin umbral) | 122,9 s por km |
| **C. SALTO-CAMBIO** (> 300 m, población de M) | 30,36 % (p50 165,3 m, p90 565,6 m) |
| SALTO-CAMBIO-TODOS | 31,86 % (p50 166,7 m, p90 587,3 m) |
| Cambios de viaje en la población (M ≤ 150 m del trazado nuevo) | 97,6 % |
| Cambios de viaje sin estimación anterior (más de 600 s sin GPS) | 3,2 % |

Todo el detalle está en `datos/P3-referencia-M.json`: radios de 15, 30 y 50 m, cobertura y quieto por zona, por
línea, por franja y velocidades del navegador. No incluye número de viajes, de esperas, de instantes ni de días. Los
cambios de viaje uno a uno (la población de M para comparar los de cada variante) no se publican, porque llevan
fechas y recuentos. Quedan en el estado del evaluador, fuera del repositorio, y la comparación los usa desde allí.

## Para leerlas

- Sobre las cifras del diagnóstico de la ficha (18,8 por km, p90 de 38 s, 40 %): eran de un día, con el arnés del
  investigador. Estas son de 7 días, con el código de la medida. Lo que cuenta para elegir la variante son estas.
- La espera total por km suma las esperas en parada y en semáforo, junto a parada incluidas (definición de B). Las
  divide entre los metros que avanza el bus dibujado en los mismos segmentos. Las esperas en parada pesan mucho: su
  máximo es de 1340 s.

## Limitaciones

- La posición «real» sale de `Recorrido.situar`, con la pista de la parada de Dbus (#344), igual que en P2.
- El fichero de semáforos de producción no se puede leer desde la Raspberry. Antes del veredicto se compara su
  número y su huella con los 840.
- En el histograma de velocidades del navegador quedan tres tramos de más de 11 000 km/h, por debajo del 0,01 % del
  tiempo en marcha. Parecen saltos de recolocación (adenda 3 de P2). En el veredicto se revisan y se publican
  aparte.
