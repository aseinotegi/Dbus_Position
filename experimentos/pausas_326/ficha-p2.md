# Ficha del candidato M, «marcha visible» (#334, registro E-2026-12-17-P2)

Escrita el 17/12/2026, después de la orden #334 y de la ficha P2 del evaluador (PR #335), **antes de escribir el
código del candidato y antes de medir nada con él**. El commit que la añade es la fecha de registro. No se reescribe
después de ver resultados: los cambios van en adendas fechadas, cada una con su commit anterior a la medida.

Parte de `cdb1930` (candidato A de P1), que ya da la curva por tramos, los semáforos y las reglas de espera.

## Qué ve quien mira el mapa (los cuatro puntos del director)

1. En marcha, el bus va siempre a la misma velocidad: **`V_MARCHA` = 9,0 m/s (32,4 km/h)**, medida sobre el trazado.
2. Solo se detiene en **anclas**: las paradas del viaje y los semáforos de OpenStreetMap a ≤ 20 m del trazado, uno por
   cruce (nodos a < 30 m se juntan) y sin los que están a < 25 m de una parada (como en A).
3. El tiempo que sobra (el bus real va más despacio que 32 km/h de media contando paradas) se gasta **esperando en las
   anclas**, no yendo más despacio.
4. Nunca hacia atrás, nunca quieto fuera de un ancla, y la llegada a cada parada a la hora del modelo de tramos.

## Reglas (constantes fijadas aquí, sin datos)

**Perfil de un tramo** (de la parada `a` a la `b`, duración `D` del modelo de tramos del pliegue, sin el ritmo del bus):

- Si `L / D ≥ V_MARCHA` (tramo rápido), el bus va a `L / D` sin esperas: va más rápido que 32 km/h, nunca más lento.
- Si no, entre cada par de anclas consecutivas `x_k → x_{k+1}` del tramo (incluidas `a` y `b`) el bus va a
  `V_MARCHA` y **sale de `x_k` cuando la recta del modelo** (ritmo uniforme, la del mapa actual) **le deja a la par a
  mitad de camino**: salida = `(T(x_k) + T(x_{k+1})) / 2 − τ_k / 2`, con `T` la hora de la recta y `τ_k` el tiempo
  de recorrer el segmento a `V_MARCHA`. Llega a `x_{k+1}` antes que la recta y la espera allí. Así la separación con
  la recta es como mucho `±(s/2)·(1 − v̄/V_MARCHA)` en un segmento de `s` metros, la mitad que si esperase al principio.
- Si un segmento no cabe a `V_MARCHA` (más corto que la recta), sale en cuanto llega y lo recorre a la velocidad que le
  deje alcanzar su hora en el siguiente ancla; el retraso lo absorben las esperas siguientes. El tramo acaba en `b` a
  la hora `D`.
- Un GPS en un ancla (a ≤ 25 m) se sitúa a mitad de su espera, como en A.

**Esperas** (el GPS nuevo deja la estimación por detrás de lo dibujado):

- Si el bus estaba esperando en un ancla (≤ 25 m después de ella), sigue esperando ahí.
- Si estaba en marcha entre dos anclas, **sigue a `V_MARCHA` hasta la siguiente y espera allí**, esté a la distancia
  que esté (sin el límite de 100 m de A), salvo que pase del tope de 5 paradas (que es una parada). Esto adelanta el
  dibujo frente a la estimación como mucho un segmento entre anclas (77 m de mediana, 333 m en el p90 según P2): es
  el precio de no pararse a media calle y se mide con las guardas de error, saltos y MAPA-DETRÁS.
- Retención (240 s sin GPS): el bus se queda en la última ancla antes del punto (como en A).

## El plan para el navegador (contrato entre modelos, backend y frontend-mapa)

El servidor añade a cada vehículo, dentro de `via`, el campo **`plan`**:

```json
"via": {"shape": "…", "m_gps": 1234.5, "m": 1300.0,
        "plan": {"paso_s": 1, "metros": [1300.0, 1309.0, 1318.0, …]}}
```

- `metros[i]` son los metros a lo largo del trazado `shape` donde debe estar el bus **`i · paso_s` segundos después
  del instante de la respuesta** (`reloj_utc`). `paso_s` = 1 y hay 31 valores (horizonte de **30 s**). Entre dos
  valores, interpolación lineal; valores iguales seguidos = espera. `metros[0]` es `via.m`. Monótono no decreciente.
- El navegador hace corresponder el segundo 0 al momento en que **recibe** la respuesta (así no depende del reloj del
  móvil; la latencia es de décimas de segundo).
- **Encadenamiento**: cada respuesta (cada 15 s) trae un plan nuevo que sustituye al anterior desde que llega. Para
  el mismo GPS el dibujo es una función fija del tiempo, así que el plan nuevo coincide con lo que quedaba del
  anterior. Al llegar un GPS nuevo, el servidor construye el dibujo nuevo con `base` = lo que el anterior dibujaba en
  ese instante; el plan nuevo empieza en `max(estimación, base)` y nunca por detrás.
- Regla del navegador (la de P2): ir al punto del plan para ese instante a 50 km/h (13,9 m/s) como mucho; si el plan
  queda por detrás de lo dibujado, esperar; recolocar sin animar si queda > 150 m atrás o > 3 km adelante; sin plan
  nuevo, quedarse en el último punto. Sin `plan` (servidor antiguo), el comportamiento de hoy.

## Métricas y umbrales

Los de E-2026-12-17-P2 (servidor: PARADO-FUERA ≤ 0,5 %; navegador: QUIETO-FUERA-NAV ≤ 1 %, VEL-30-50 ≥ 80 %,
VEL-ALTA ≤ 5 %; y las guardas de P1 sin cambios). Nada más: no se añade ni se afloja ningún umbral.

## Qué se ajusta y con qué datos

Nada. `V_MARCHA`, el radio de ancla (25 m), el tope y la retención están fijados arriba. Medida solo en
`exp_investigacion` (`--dias 7`), con `evaluar-posicion --pausas` y la medida del navegador del evaluador cuando estén
en `main`, **después de fusionar el PR #335**. Nunca `exp_completa`.

## Choque esperado (se dice antes de medir)

Como avisa P2 (sección D): ir a 32 km/h y esperar en las anclas separa el dibujo de la «real» de la medida (recta entre
GPS). La regla de salida a mitad de camino reduce esa separación, pero el seguir hasta el ancla siguiente al llegar un
GPS que deja al bus por delante la aumenta. Si no caben a la vez la velocidad, las pausas solo en anclas y el error, se
lleva al maestro con cifras por tipo de tramo (longitud del segmento entre anclas, tramos ≤ 800 m frente a largos) y
decide el director; no se afloja nada.
