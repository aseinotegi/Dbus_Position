# Ficha previa del experimento «pausas en paradas y semáforos» (#326)

Escrita el 17/12/2026 **antes de medir nada sobre el histórico** (solo con datos sintéticos, ver abajo): el commit que
la añade es la fecha de registro. No se reescribe después de ver resultados; un cambio irá en una ficha nueva.

## Hipótesis

Entre dos GPS el mapa avanza el bus a ritmo uniforme dentro de cada tramo y, cuando tiene que esperar (el GPS nuevo
lo deja por detrás de lo dibujado, o 4 min sin GPS), se queda quieto donde esté, a veces en una rotonda. Repartiendo
el mismo tiempo de tramo de otra manera y llevando las esperas a paradas y semáforos, el tiempo con el bus dibujado
quieto **fuera** de una parada o un semáforo baja claramente, sin empeorar la posición ni los saltos.

Código: `operadores/dbus/backend/prediccion/perfil_movimiento.py` (rama `modelos-investigador/pausas-paradas`,
fusionada aquí) y el adaptador `experimentos/pausas_326/candidato.py` para `medir_pausas.py` del evaluador.

## Candidatos (los dos se fijan ahora; constantes del módulo, sin ajustar con datos)

- **A** (`candidato.py:fabrica`): perfil dentro del tramo (15 s de espera en cada parada intermedia al salir de
  ella; si sobra tiempo frente a 25 km/h, pausas de hasta 20 s en los semáforos del trazado; el resto, en marcha;
  la llegada a cada parada, a la misma hora que hoy) **más** las reglas de espera de B.
- **B** (`candidato.py:fabrica_b`): dentro del tramo, ritmo uniforme como hoy; solo cambian las reglas de espera:
  1. Retención (240 s sin GPS nuevo): el bus se queda en la última parada o semáforo antes del punto donde lo
     dejaría la estimación, nunca detrás del GPS (si no hay ninguno, donde lo deje, como hoy).
  2. GPS nuevo por detrás de lo dibujado (nunca hacia atrás): si el bus está a ≤ 25 m después de una parada o
     semáforo, espera ahí; si la siguiente está a ≤ 100 m, sigue hasta ella (a 25 km/h) y espera allí; si está más
     lejos y la estimación llega a ella antes de retenerse, avanza despacio y llega a la vez que la estimación; si
     no, espera donde está, como hoy.
- Semáforos: `highway=traffic_signals` de OpenStreetMap a ≤ 20 m del trazado (los que da la medida), uno por cruce
  (nodos a menos de 30 m se juntan) y sin los que están a menos de 25 m de una parada.
- Tiempos de tramo: los del Predictor del pliegue (sin el día evaluado), sin el ritmo del bus, igual que hoy.

## Métrica principal y umbral

- **PARADO-FUERA** de `medir_pausas.py` con radio 30 m: porcentaje de pasos de 10 s con el bus dibujado quieto
  (< 5 m) a más de 30 m de toda parada y semáforo. Umbral: **baja a la mitad o menos** de la referencia (el mapa
  actual), en el conjunto y en al menos el 80 % de los días.
- Guardas: las de la ficha del evaluador E-2026-12-17-P1 (rama `modelos-evaluador/pausas-326`), que mandan:
  error mediano ≤ ref + 1 m, p90 ≤ ref + 3 m, por línea ≤ +15 m de mediana, saltos > 300 m ≤ +0,5 pp, retrocesos
  > 10 m ≤ +0,1 pp, salto p90 ≤ +10 %, salto p50 ≤ ref + 10 m, MAPA-DETRÁS con los umbrales de #264 y, por línea con
  ≥ 3.000 pasos, PARADO-FUERA no sube más de +1 pp. (Añadido el 17/12 antes de medir, al leer la nota del evaluador;
  sustituye a unas guardas más laxas de la primera versión de esta ficha.)
- Qué se ajusta y con qué días: **nada**. Todas las constantes están fijadas arriba sin mirar datos reales; los
  tiempos de tramo son los del pliegue que da la medida (sin el día evaluado). La espera es la constante de 15 s, no
  la medida por parada.
- Elección, fijada ahora: si A cumple el umbral y todas las guardas, A (es lo que pide el director: pausas en las
  paradas). Si A falla alguna guarda y B las cumple, B. Si ninguno, descarte medido.

## Datos

`exp_investigacion` (sin los días reservados), los 7 días anteriores a hoy (`--dias 7`, como la referencia de la
nota del evaluador), con su arnés `medir_pausas.py` (misma población que `evaluar-posicion`) y validación cruzada por
día. Nada de `exp_completa`.

## Sesgo conocido de la medida (no se cambia; se declara)

La posición «real» es la interpolación lineal entre dos GPS (separados ~120 s): no tiene paradas. Cualquier pausa
dibujada se aleja de esa referencia aunque sea realista, así que el error de A sale penalizado frente a B. En el
ensayo sintético (abajo) el bus real sí para y aun así A suma ~+0,6 pp de MAPA-DETRÁS.

## Ensayo en seco, solo sintético (no es un resultado)

300 viajes sintéticos (paradas cada 250 m, esperas de 8–35 s en el 85 % de las paradas, 15 semáforos, GPS cada
120 s publicado 95–120 s tarde) con el bucle de `medir_pausas.py`: PARADO-FUERA 3,3 % → A 0,0 % y B 0,0 %; error
mediano 81,3 → 80,5 (A) y 81,7 m (B); MAPA-DETRÁS 15,3 → 16,0 (A) y 14,9 % (B); saltos > 300 m 0,62 → 0,71 (A) y
0,62 % (B). Sirve para comprobar que el código corre y que A puede chocar con MAPA-DETRÁS; no dice nada de Dbus.

## Fuera de esta ficha

- La espera por parada medida con el GPS (`pasos_por_parada.Esperas`) se medirá en otra ficha: primero hay que
  comprobar en los datos que la hora del GPS no depende de la posición (si Dbus emite al llegar a la parada, la
  estimación se infla).
- El navegador persigue un objetivo que cambia cada 15 s (`movimiento.js`, constante de 3 s): el bus llega en
  ~8–10 s y se queda quieto el resto, en mitad de la calle. La medida a 10 s del servidor no lo ve. Propuesta aparte:
  el servidor manda un plan de los próximos 30 s (`Dibujo.plan`) y el navegador lo sigue por tiempo.

## Adenda 1 (17/12/2026, antes de medir con el guion vigente `61edb18bed3c…`)

- **Retirado** el avance lento de la regla 2 de B (commit `fe628fb`, revertido en `c34548d`): bajaba PARADO-FUERA
  sin que el bus esperase en una parada. El tercer caso de la regla 2 («si está más lejos… avanza despacio») ya no
  existe: si la parada o semáforo siguiente está a más de la distancia fijada, el bus espera donde está, como hoy.
  La exploración del 17/12 por la mañana con `fe628fb` (guion `da4d7103941d…`) no cuenta.
- Guardas: además de las de la ficha, LENTO-FUERA y QUIETO-O-LENTO-FUERA de E-2026-12-17-P1 y cobertura ≤ +20 pp.
- Código congelado para esta medida: `perfil_movimiento.py` de `cdb1930` (rama `modelos-investigador/pausas-paradas`;
  igual que `c34548d` salvo que la distancia de la regla 2 pasa a ser un parámetro, con el mismo valor por defecto).
- Candidatos: A (`fabrica`) y B (`fabrica_b`) como en la ficha, y uno nuevo, fijado ahora sin datos:
  **C** (`fabrica_c`) = A con la distancia de la regla 2 en **250 m** en vez de 100 m, para el caso «siguiente parada
  a más de 100 m». Riesgo esperado: más error y saltos (el bus sigue por delante del GPS nuevo hasta la parada).
- Elección: el que cumpla el umbral y todas las guardas; entre varios, por este orden de preferencia: A, C, B (A y C
  dibujan las pausas en las paradas, que es lo que pide el director; entre A y C, la distancia menor). Si ninguno,
  descarte medido y ficha nueva.
- Datos: `exp_investigacion`, `--dias 7`, referencia medida con el mismo guion y en la misma tanda.
