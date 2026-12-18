# Guarda de llegada de las paradas sobre el trazado (#343), en investigación (18/12/2026)

**Cifras de investigación. No son el veredicto.** La guarda decide si se despliegan las posiciones de parada
corregidas del PR #343, y la que cuenta es la de los días reservados, dentro del veredicto de P2 (#334). Esta medida
solo adelanta lo que se puede esperar. No se ha tocado ningún día reservado.

## La guarda ya estaba registrada y programada

- **Registro.** La adenda 2 de [la ficha P2](E-2026-12-17-P2-marcha-visible.md), punto 4, se escribió antes de
  cualquier medida. Los minutos que ve el usuario no deben empeorar. Se compara la llegada de producción (C)
  calculada con las posiciones antiguas frente a la calculada con las corregidas:
  - **la misma verdad:** los pasos observados con las posiciones corregidas;
  - **la misma población:** los pares (GPS, parada) con previsión de las dos versiones y paso en 0–60 min;
  - **sin el retraso de consulta:** la llegada se calcula al recibir cada GPS.
- **Umbrales** (corregidas − antiguas):
  - error absoluto mediano ≤ +2 s y p90 ≤ +5 s;
  - cada línea con ≥ 300 llegadas, mediana ≤ +10 s y p90 ≤ +30 s;
  - LL-ANTES con los umbrales de #264: conjunto +0,2 pp, cada día +0,5 pp, cada línea +2 pp, de 16 a 20 h +1 pp y
    las prioritarias +1 pp.
- **Consecuencia** (punto 5):
  - si la guarda pasa, cuenta P2 con las posiciones corregidas, y estas se despliegan;
  - si falla, no se despliegan, y el veredicto de P2 es el de las posiciones antiguas, con su propia referencia.
- **Código.** `evaluacion_llegada_paradas.py` (`exportar` en cada árbol y `comparar`), con sus pruebas y la de
  «falla antes», fusionado en el PR #345. Esta medida no cambia nada del método.

## Cómo se ha medido

- **Datos.** `exp_investigacion`, en la misma ventana que la referencia de P2 (#347) y la de P3: 7 días.
- **Antiguas.** Main `7f4d031` (`recorrido.py`, sha256 `5a25557e7a5d…`).
- **Corregidas.** Main `7f4d031` con el PR #343 fusionado en local (`recorrido.py`, sha256 `3e6e8d87f1a3…`, el
  mismo de `0aa4e92` y de la referencia de P2). Esa fusión solo cambia `recorrido.py`, su prueba y el cuaderno.
- **Modelos.** Los de tramos y las esperas de cabecera de cada día se entrenan con los demás días, en cada árbol con
  sus posiciones (`evaluacion.preparar`).
- **Máquina.** Con `nice -n 15`, una exportación cada vez, la carga por debajo de 4 y un tope de 40 min. Pico de
  memoria de 749 y 754 MB, unos 7 minutos cada una. La conexión pasó por `DATABASE_URL`. Los ficheros exportados
  llevan claves y fechas y están en el estado privado del evaluador.

## Resultado en investigación: **no pasa**, por LL-ANTES

| Medida (corregidas − antiguas) | Antiguas | Corregidas | Diferencia | Umbral | |
| --- | --- | --- | --- | --- | --- |
| Error absoluto mediano | 49,7 s | 49,8 s | +0,1 s | ≤ +2 s | ✔ |
| Error absoluto p90 | 165,0 s | 164,7 s | −0,3 s | ≤ +5 s | ✔ |
| Cada línea con ≥ 300 llegadas (la peor) | | | mediana +2,3 s, p90 +5,0 s | ≤ +10 s, ≤ +30 s | ✔ |
| LL-ANTES, conjunto | 12,97 % | 13,81 % | **+0,83 pp** | ≤ +0,2 pp | **✘** |
| LL-ANTES, cada día | | | de +0,70 a +1,09 pp | ≤ +0,5 pp | **✘** (ningún día cumple) |
| LL-ANTES, de 16 a 20 h | 13,53 % | 14,37 % | +0,85 pp | ≤ +1 pp | ✔ |
| LL-ANTES, cada línea con ≥ 300 (la peor) | | | +2,95 pp (línea 42); +2,50 pp (línea 9) | ≤ +2 pp | **✘** |
| LL-ANTES, prioritarias con ≥ 300 (la peor) | | | +0,92 pp (línea 24) | ≤ +1 pp | ✔ |

- Pares en los que solo las corregidas dan paso: un 0,09 %.
- Todas las líneas pasan el umbral de 300 llegadas.

## Para leerlo

- **Los minutos no empeoran en conjunto.** El error de la llegada queda igual: +0,1 s de mediana, −0,3 s de p90, y
  ninguna línea pasa de +2,3 s.
- **Lo que cambia es el sesgo.** Con las paradas en su marca real, unos 18 m más adelante de media, la llegada
  prevista se retrasa unos segundos. Así, los casos en que el bus llega más de 1 min antes de lo dicho suben en todas
  las franjas, de +0,45 a +0,93 pp. Es la estimación de «+4 s» del PR #343, ahora medida sobre LL-ANTES. Es una
  lectura de las cifras, sin comprobar caso a caso.
- **LL-ANTES es la guarda que protege de perder el bus por llegar a la parada confiando en lo dicho**, y es
  justamente la que falla. Los umbrales no cambian por esta medida.

## Qué falta para fusionar #343

1. **El veredicto de P2, con la guarda en los días reservados.** P2 se mide con las dos posiciones en la misma tanda.
   La guarda de llegada decide cuál cuenta y si las corregidas se despliegan. Sin esa medida, #343 no se fusiona: lo
   dicen la condición del revisor y el punto 5 de la adenda 2.
   - **Cuándo:** cuando se cierre la reserva actual.
   - **Qué se espera:** si los días reservados se parecen a estos, la guarda fallará por LL-ANTES. Entonces las
     posiciones corregidas no se despliegan y P2 se juzga con las antiguas.
2. **Si falla, para volver a intentarlo** hace falta compensar el sesgo de la llegada con las posiciones corregidas,
   por ejemplo con el margen prudente de #264 (PR #271). Eso es trabajo del investigador, con su propia ficha y su
   guarda, antes de otra medida reservada.
3. **Lo mecánico** (revisor, #343): juntar con main (`MINIMO_PRUEBAS` y el cuaderno) con la CI en verde. No hace falta
   otra revisión de código.

## Limitaciones

- La posición «real» de los buses sale de `Recorrido.situar`, que usa la parada de referencia de Dbus como pista
  (#344). Con las posiciones corregidas también se mueve la pista. La guarda lo incluye, porque cada versión sitúa los
  GPS con su `Recorrido`, pero la verdad es la de las corregidas.
- Es una sola ventana de investigación. La que decide es la de los días reservados.
