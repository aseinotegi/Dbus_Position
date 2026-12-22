# 10. Renfe C1: cómo cambia el retraso a lo largo de la línea

Medición del punto B de #537 (orden de la dirección del 22/12/2026), ficha E-2026-12-22-B1, escrita y subida antes de
medir (`experimentos/renfe_linea/ficha.md`, commit 7b81d17). Código: `experimentos/renfe_linea/retraso_linea.py`.

**Pregunta.** Hoy (#525) cogemos el retraso que publica Renfe para la siguiente estación y lo sumamos igual a todas las
demás hasta el final. ¿Se mantiene ese retraso por el camino, se recupera o se pierde? ¿Y cuánto nos equivocamos en
las estaciones lejanas?

## Datos y cómo se mide

- `exp_investigacion`, del 27/11 al 16/12/2026 (20 días, 1192 viajes de la C1 con GPS). **Nada posterior al 16/12**:
  esos días son la reserva del evaluador para #527.
- **Paso real** por cada estación: primer GPS «parado en» la estación a ≤ 600 m, o GPS a ≤ 150 m (la regla de la
  ficha E-2026-12-22-R1). Retraso real = paso real − llegada del horario.
- **Instantes**: cada 2 min de cada viaje con GPS de ≤ 5 min; se prevén todas las estaciones por delante a las que el
  tren llega de verdad en la hora siguiente. **Distancia** = minutos que de verdad faltaban para llegar.
  851 563 previsiones (799 820 con dato de Renfe).
- **Retraso observado**, dos maneras: **Renfe** (hora que publicaba para la siguiente estación menos la del horario:
  lo que da hoy el feed y usa #525) y **GPS** (retraso con que el tren salió de la última estación en que lo vimos).
- **(a) copiar igual** = horario + retraso observado. **(b) patrón** = horario + retraso observado + el cambio típico
  (mediana) del retraso entre la estación de la observación y la prevista. Variantes: b1 por sentido y minutos de
  horario entre ambas; b2 por par de estaciones; b3 por par de estaciones y tamaño del retraso (≤ 1, 1–3, 3–6, > 6 min).
- Todo con **validación cruzada dejando un día fuera** (el patrón nunca se mide en el día con que se ajusta), y por
  **mitades** (ajuste con 27/11–6/12 y medida en 7/12–16/12, y al revés).
- «Llega antes» = el tren pasa más de 1 min antes de lo anunciado (la medida TREN-ANTES de R1): es el error que hace
  perder el tren.

## Resultado: tabla principal (observación de Renfe, la de producción)

| Distancia | Método | Mediana \|err\| | p90 \|err\| | ≤ 2 min | Llega antes |
| --- | --- | --- | --- | --- | --- |
| 0–5 min | (a) copiar igual | 41 s | 102 s | 94,2 % | 15,9 % |
| | (b3) patrón | **24 s** | **80 s** | **96,2 %** | **10,6 %** |
| 5–15 min | (a) copiar igual | 56 s | 150 s | 82,9 % | 18,2 % |
| | (b3) patrón | **29 s** | **96 s** | **93,9 %** | **9,7 %** |
| **15–30 min** | (a) copiar igual | 63 s | 207 s | 74,3 % | 14,2 % |
| | (b3) patrón | **41 s** | **145 s** | **86,9 %** | 14,3 % |
| > 30 min | (a) copiar igual | 82 s | 342 s | 63,5 % | **10,4 %** |
| | (b3) patrón | **58 s** | **276 s** | **76,6 %** | 15,9 % |

Con la observación del **GPS**, a 15–30 min: copiar igual 82 s, p90 238 s, 67,1 % ≤ 2 min y 32,9 % llega antes;
patrón b3 49 s, 174 s, 82,8 % y 17,5 %. (Copiar igual el retraso de salida del GPS predice tarde en las estaciones
cercanas porque el horario cuenta el minuto de parada: de ahí su 33 % de «llega antes»; el patrón lo corrige.)

Las variantes más simples no bastan: b1 (por sentido y minutos) apenas mejora y dispara «llega antes» (24,9 % a
15–30 min); b2 (por par de estaciones) mejora casi igual que b3 (44 s, 86,5 %) pero sube «llega antes» 1,2 pp.

**Estabilidad.** b3 gana en mediana a 15–30 min **los 20 días de 20**, con las dos observaciones. Por mitades,
ajustando en una y midiendo en la otra: 63 → 43 s y 75,4 → 87,2 % (primera → segunda), 63 → 43 s y 73,1 → 85,6 %
(segunda → primera). El patrón de una mitad vale para la otra.

**Umbral de la ficha** (b frente a a, 15–30 min: −10 s de mediana y +2 pp a ≤ 2 min en validación por día, sin subir
el p90 ni más de 0,5 pp «llega antes», lo mismo en las dos mitades y ganando ≥ 2 de cada 3 días): **b3 lo cumple**
con las dos observaciones (−22 s y +12,6 pp con Renfe; −33 s y +15,7 pp con GPS; «llega antes» +0,1 pp con Renfe y
−15,4 pp con GPS).

**Lo que la ficha no pedía y hay que decir:** a **más de 25 min** el patrón sube «llega antes» (25–30 min: 13,4 →
15,5 %; > 30 min: 10,4 → 15,9 %). Copiar igual se queda corto y por eso casi nunca anuncia tarde de más; el patrón
centra la previsión y reparte el error hacia los dos lados. Antes de llevarlo a producción hay que corregirlo (cuantil
algo por debajo de la mediana lejos, como hace el candidato de #527) y medirlo con TREN-ANTES en cada distancia.

## Qué pasa con el retraso por el camino

Cambio del retraso (real − observado por Renfe), mediana:

| | 5–15 min después | 15–30 min | > 30 min |
| --- | --- | --- | --- |
| Hacia Irun | +3 s | +18 s | +37 s |
| Hacia Brinkola | +18 s | +47 s | +89 s |
| 6–9 h y 17–20 h | +17/+16 s | +39/+38 s | +78/+76 s |
| 9–14 h y 20–24 h | +7/+3 s | +22/+18 s | +42 s |
| Retraso observado ≤ 1 min | +17 s | +35 s | +62 s |
| Retraso observado 1–3 min | −3 s | +6 s | +23 s |
| Retraso observado > 6 min | +23 s | +46 s | +76 s |

- **En conjunto el retraso crece, no se recupera**: copiar el de Renfe se queda corto en las estaciones lejanas
  (sesgo +54 s a 15–30 min y +108 s a más de 30). Apoya la hipótesis de #536 de que «Renfe se queda corta», ahora con
  20 días y no con diez trenes.
- **Depende del tramo, y mucho más que del sentido o la hora**: hay pares de estaciones donde se recuperan de forma
  sistemática unos 2 min (Ordizia → Alegia −145 s, Hernani → Herrera −144 s, Donostia → Martutene −136 s) y otros donde
  se pierden 2–3 min (Tolosa-Centro → Legorreta +170 s, Irun → Pasaia +142 s, Pasaia → Lezo-Rentería +116 s).
- Sentido y hora se notan (hacia Brinkola y en las horas punta se pierde más), pero el par de estaciones ya recoge casi
  todo: por eso b3 no lleva hora.
- Los trenes con 1–3 min de retraso son los que recuperan (mediana casi 0), y los muy retrasados siguen perdiendo.

Cuidado: parte del patrón por estación puede ser de la propia regla del paso real (dónde está el andén frente a la
coordenada de la estación, si el tren se para antes); se mide igual en todos los métodos, pero un patrón de −2 min en
una estación concreta conviene mirarlo en el mapa antes de creérselo.

## Añadido del director: distancia y franja

**Error típico.** La mediana del error **no llega a 2 min a ninguna distancia** hasta 60 min (copiando igual, de 41 s a
0–5 min a 83 s a 55–60). Si «error típico» se entiende como lo que se cumple 8 de cada 10 veces (p80 de \|err\|):

- copiando igual (hoy) pasa de 2 min **a partir de 10–15 min** de la estación (122 s);
- con el patrón b3, **a partir de 35 min** (30–35: 116 s; 35–40: 128 s).

**Franja que acierta 8 de cada 10** (cuantiles 10 y 90 del error, ajustados con los otros días y medidos en el día
dejado fuera; el acierto medido sale entre el 80,0 y el 80,9 % en todas las filas). La franja **no es simétrica**: el
tren llega más veces tarde que antes de lo anunciado, así que se abre más por detrás.

| Distancia | Copiar igual: franja | Ancho | Patrón b3: franja | Ancho |
| --- | --- | --- | --- | --- |
| 0–5 min | −1:20 / +1:21 | 2:41 | −1:03 / +0:44 | 1:47 |
| 5–10 min | −1:30 / +1:54 | 3:24 | −0:57 / +1:02 | 1:59 |
| 10–15 min | −1:38 / +2:22 | 4:00 | −1:04 / +1:25 | 2:28 |
| 15–20 min | −1:22 / +2:47 | 4:09 | −1:11 / +1:42 | 2:53 |
| 20–25 min | −1:18 / +3:22 | 4:40 | −1:15 / +2:07 | 3:22 |
| 25–30 min | −1:18 / +3:54 | 5:10 | −1:19 / +2:39 | 3:57 |
| 30–35 min | −1:13 / +4:23 | 5:36 | −1:20 / +3:05 | 4:25 |
| 35–40 min | −1:12 / +5:02 | 6:13 | −1:21 / +3:36 | 4:58 |
| 40–45 min | −1:03 / +5:22 | 6:25 | −1:20 / +4:03 | 5:24 |
| 45–50 min | −0:58 / +5:50 | 6:49 | −1:20 / +4:38 | 6:00 |
| 50–55 min | −0:58 / +6:18 | 7:20 | −1:20 / +5:14 | 6:35 |
| 55–60 min | −0:57 / +6:42 | 7:39 | −1:15 / +5:40 | 6:55 |

(Franja = cuantiles 10 y 90 de real − previsto sobre todos los días: «−1:03 / +0:44» va de 1:03 antes a 0:44
después de la hora prevista. El ancho es la mediana del ajustado sin el día.)
Con el método de hoy, una franja de 8 de cada 10 ya mide unos 4 min a 10–15 min de la estación; el minuto exacto solo
es honrado en los primeros 5–10 min. Cómo decirlo en la app lo propone el estratega.

## Decisión

- **Sale un patrón claro y estable** por par de estaciones y tamaño del retraso (b3): cumple el umbral de la ficha con
  las dos observaciones, en las dos mitades y los 20 días.
- **No se cambia producción con esta medida.** Es un cambio de modelo: necesita el veredicto del evaluador con días que
  no haya visto el investigador, y antes hay que corregir el aumento de «llega antes» a más de 25 min.
- **Relación con #527 (A).** El candidato congelado de A ya aplica esta misma idea sobre el GPS (cambio del retraso por
  estación de salida, estación de llegada, estado y tamaño del retraso, cuantil 0,45). Si el veredicto del 24/12 es
  favorable, B queda dentro de A para los trenes con GPS y no hace falta otro cambio. Si no lo es, se propone B como
  candidato sobre #525 (patrón aplicado al retraso que publica Renfe) con su propia ficha para el evaluador, que mida
  TREN-ANTES en cada distancia. Mientras tanto, **se sigue copiando el retraso igual**.
- Para el añadido del director, las cifras de arriba valen ya, con cualquiera de los dos métodos.

## Cómo repetirlo

```
python retraso_linea.py cargar --dsn FICH --desde 2026-11-27 --hasta 2026-12-16 --salida datos.pkl  # entorno con psycopg
python3 retraso_linea.py medir --datos datos.pkl --gtfs DIR --salida resultado.json                # unos 10 min, 1,9 GB
```

`cargar` se niega a pasar del 16/12. `DIR` tiene `stops.txt` y `stop_times61.txt` del GTFS de Cercanías.
