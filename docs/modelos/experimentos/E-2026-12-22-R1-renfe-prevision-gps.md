# E-2026-12-22-R1 · Previsión propia de llegada de Renfe Cercanías C1 con su GPS

Pregunta del director (22/12/2026): ¿es fiable el retraso que publica Renfe y podemos informar mejor, como con Dbus?
Ficha del evaluador. **Es posterior a una medición exploratoria** (abajo), hecha sobre los días del 27/11 al 16/12/2026
de `exp_completa`: esos días ya están vistos y **no sirven para el veredicto**. Las condiciones de abajo se fijan hoy,
antes de ver ningún día posterior al 16/12/2026.

## Medición exploratoria ya vista (27/11–16/12/2026, 33 891 llegadas a estaciones de Gipuzkoa)

Llegada real: primer GPS `STOPPED_AT` en la estación (a ≤ 600 m) o paso a ≤ 150 m, con llegadas crecientes a lo largo
del viaje. Error = real − previsto, sobre trenes que ya tenían GPS en el instante de la previsión.

| Previsión, 10 min antes | mediana \|err\| | p90 \|err\| | ≤ 1 min | ≤ 2 min |
| --- | --- | --- | --- | --- |
| Hora programada (GTFS) | 102 s | 518 s | 33,7 % | 53,9 % |
| Renfe (programada + retraso publicado, o su hora prevista) | 58 s | 162 s | 50,2 % | 79,8 % |
| GPS propio (retraso medido y propagado, con cota si no ha llegado) | 60 s | 180 s | 52,6 % | 82,0 % |
| Formato de Renfe desde después del 16/12 (sin retraso) | 102 s | 503 s | 33,9 % | 54,3 % |
| Ese formato + GPS propio | 60 s | 180 s | 53,0 % | 82,1 % |

El 22/12/2026 el feed de Renfe (todo el país) ya no trae ningún campo `delay`: solo `arrival.time` de una estación por
tren. `operadores/renfe/backend/tiempo_real.py` lee el retraso de los campos de retraso, así que hoy vale 0 para todos
los trenes y el mapa dice «En hora» aunque haya trenes con 10 y 22 min de retraso.

## Hipótesis

Con el feed actual, una previsión propia que use la hora prevista de Renfe donde la haya y, en las demás estaciones,
la programada más el retraso medido por el GPS de Renfe (el de la última estación alcanzada, o la cota «aún no ha
llegado a la siguiente» si es mayor) baja claramente el error de llegada frente a lo que hace producción, sin aumentar
los casos en que el tren llega **antes** de lo dicho (el que hace perder el tren).

## Referencia y candidato

- Referencia: lo que haga producción en el commit del veredicto (hoy, la hora prevista de Renfe donde la hay y la
  programada más el retraso publicado, que vale 0, en las demás).
- Candidato: el del investigador, congelado antes del veredicto; sus parámetros se ajustan solo con datos que no sean
  los días del veredicto.

## Métricas y umbrales (fijados el 22/12/2026, sin ver ningún día posterior al 16/12)

Población: cada llegada real a una estación de Gipuzkoa (salvo la de origen), previsiones hechas 5, 10 y 20 min antes,
solo trenes con GPS en ese instante; las mismas llegadas para referencia y candidato (pareado).

- **Error**: a 10 min, bajan la mediana **y** el p90 de \|err\| en el conjunto; a 5 y 20 min, ninguno de los dos sube
  más de 10 s.
- **Días**: el candidato gana (mediana de \|err\| a 10 min) en ≥ 5 de 7 días del veredicto.
- **TREN-ANTES**: porcentaje de llegadas con `real < previsto − 60 s`; a cada horizonte, no sube más de 0,5 pp en el
  conjunto ni más de 1 pp en ningún día.
- **Texto del mapa**: porcentaje del tiempo de tren en marcha en que el texto dice «En hora» con retraso real ≥ 3 min
  (retraso de la siguiente llegada medida); tiene que bajar.

## Datos del veredicto

Siete días posteriores al 16/12/2026 que ni el investigador ni el evaluador hayan visto para Renfe, en `exp_completa`.
El 24, 25 y 31/12 y el 1/1 se marcan como atípicos y se miden aparte. Si el feed de Renfe vuelve a cambiar de formato
en medio, la ficha se cierra y se abre otra.
