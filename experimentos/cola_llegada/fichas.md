# Fichas del experimento «cola de errores grandes de llegada» (#260)

Fichas previas al resultado, para que el evaluador las registre en `docs/modelos/experimentos/`. Escritas el
14/12/2026 antes de ejecutar nada sobre el histórico: el commit que las añade es la fecha de registro. No se
reescriben después de ver resultados; cualquier cambio irá en una ficha nueva.

## Diagnóstico de partida (panel `/api/analitica` del 14/12, 14 días, 3.617.230 llegadas comparadas)

- Lo que ve el usuario es el método C (horario + retraso por GPS): error medio 76,5 s, p90 168,1 s, 81,5 % a ≤ 2 min.
  El método D (tramos, solo de respaldo en el mapa) ya gana en conjunto desde el 7/12: 74,1 s, p90 160,0 s, 82,7 %.
- En ruta D gana a C (71,0 / 153,5 frente a 75,3 / 165,2); en cabecera gana C (81,5 / 178,0 frente a 86,5 / 180,8).
  En laborables D gana claro (p90 157,9 frente a 171,2); en sábado pierde (173,2 frente a 163,7).
- Por antelación D gana hasta 20 min, empata a 20–40 y pierde a 40–60. Sesgo de D: −23 s a 10–20 min, −60 s a
  20–40 y −185 s a 40–60 (el bus llega más tarde de lo que prevé la suma de medianas).
- Por parada (previsión a ≤ 10 min): 102 paradas de línea con sesgo ≥ 60 s en valor absoluto concentran el 13,2 %
  del error con el 4,6 % de las llegadas; 17 con ≥ 180 s, el 5,1 %. Casi todas por exceso (76 de 102): líneas 36,
  31, 46 y 37 (Urbieta 38 en la 46: sesgo +382 s; Euskal Herria en la 31: +308 s).
- Por líneas, D mejora mucho a C en 36 (100,6 → 69,0 s), 46 (153,0 → 104,8), 37 (92,7 → 66,0), 31 (103,4 → 87,4),
  24 (104,4 → 88,6) y 32 (77,6 → 44,5), y empeora en 16 (72,0 → 81,1), 45 (77,3 → 87,1), 13 y 17.

## Reglas comunes a las tres fichas

- Datos: base local `exp_investigacion` (sin los días reservados), todos sus días de servicio. Mismas previsiones
  que `evaluacion.evaluar` (en cada GPS recibido, paradas por delante a ≤ 60 min, solo donde Dbus tenía retraso
  vigente) y mismos modelos de tramos y esperas en cabecera entrenados sin el día evaluado.
- Validación cruzada por día: los parámetros de cada día se ajustan con los demás días.
- Las celdas se eligen con la antelación **prevista** por C (no con la real, que es la verdad).
- Referencia: C (lo que hoy ve el usuario). Se informa también frente a D.
- Criterio por línea (≥ 300 llegadas): ninguna empeora más de +10 s de mediana ni +30 s de p90. Ningún tramo de
  antelación empeora más de 2 s de error medio.

## H1. Mezcla de retraso por GPS y tramos según situación y antelación

- Hipótesis: `previsión = C + w · (D − C)`, con `w` en {0; 0,05; …; 1} por celda situación (cabecera / en ruta) ×
  antelación prevista (0–3, 3–6, 6–10, 10–20, 20–40, 40–60 min) × tipo de día (L / S / D), ajustado minimizando el
  error medio en los días de entrenamiento. Como los errores de C y D no son iguales, la mezcla debe bajar la cola.
- Métrica principal: p90 y mediana del error absoluto global frente a C.
- Umbral para darla por buena: p90 −10 s o más y mediana −2 s o más; gana a C en p90 en ≥ 70 % de los días; criterio
  por línea y por antelación de arriba.
- Coste: bajo. El mapa ya calcula las dos previsiones; el margen se recalibraría con los errores de la mezcla.

## H2. Corrección del sesgo por parada (sobre H1)

- Hipótesis: en las paradas con sesgo sistemático (horario de Dbus mal repartido entre paradas), restar a la
  previsión de H1 el sesgo mediano aprendido por (línea, parada, antelación prevista ≤ 10 / > 10 min) en los días de
  entrenamiento, encogido `n / (n + 200)` y solo con ≥ 50 observaciones.
- Métrica principal: error medio de las previsiones a ≤ 10 min y p90 global, frente a H1.
- Umbral: error medio a ≤ 10 min −3 s o más y p90 global −3 s o más frente a H1, mediana global no peor; estable en
  ≥ 70 % de los días; criterio por línea.
- Riesgo a vigilar: si el sesgo de esas paradas viniera de la «verdad» (paso por parada mal reconstruido, por ejemplo
  en bucles) y no de la previsión, la corrección mejoraría la cifra y no al usuario. Antes de proponerla se revisa
  en la repetición una parada de la 46 y otra de la 31.

## H3. Sesgo de los tramos por antelación (sobre H1)

- Hipótesis: la suma de medianas de tramo se queda corta a más distancia. Multiplicar el tiempo restante de D por
  un factor `s` en {0,90; 0,92; …; 1,20} por celda antelación prevista × tipo de día × franja, ajustado en los días
  de entrenamiento, y volver a ajustar los pesos de H1.
- Métrica principal: error medio a 20–40 min y p90 global, frente a H1.
- Umbral: error medio a 20–40 min −5 s o más y p90 global −3 s o más frente a H1; ningún tramo de antelación peor de
  2 s; criterio por línea.

## Orden y estado

Orden por impacto esperado frente a coste: H1, H2, H3. Las tres necesitan las previsiones una a una del histórico
(el panel solo da agregados): quedan preparadas en `experimentos/cola_llegada/combinado.py` a la espera de la base
de experimentos (#91).
