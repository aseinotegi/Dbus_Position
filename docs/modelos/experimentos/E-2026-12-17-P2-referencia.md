# P2: referencia remedida con el método de la adenda 2 (17/12/2026)

Se publica **antes de cualquier medida con los días reservados**, como pide el punto 3 de la adenda 2 de
[la ficha P2](E-2026-12-17-P2-marcha-visible.md). Es la referencia (el mapa actual, `continuo_sin_retroceso`, y
el navegador `actual` de `movimiento.js`). Está medida en `exp_investigacion`, sin días reservados, en la misma
ventana que la referencia de P1, y no incluye el candidato. Solo sirve para que todos trabajen con las cifras del
método nuevo. **El veredicto vuelve a medir la referencia en los días reservados**, y los umbrales relativos se
aplican contra esa.

## Cómo se ha medido

- **Código de la medida**: main `d929716`, con el PR #345 fusionado.
  - `evaluacion_posicion.py`: sha256 `1e878620383f…`;
  - `evaluacion_navegador.py`: sha256 `8cbffbc64823…`.
- **Servidor con plan**: el PR #337, en main como `5f79636`, solo cambia el servidor del mapa y sus pruebas. No
  toca nada de lo que mide la referencia.
- **Retraso de consulta simulado** de 0 a 20 s (adenda 2, punto 1). La referencia no tiene anclaje (punto 2).
- **Semáforos**: los 840 de la ficha P1, sha256 `9d9426c30941…`.
- **Dos medidas**, que solo se diferencian en `plataforma/red_de_transporte/recorrido.py`:
  - **antiguas**: main `d929716` (`recorrido.py`, sha256 `5a25557e7a5d…`);
  - **corregidas**: main `d929716` con el PR #343 en `0aa4e92` (`recorrido.py`, sha256 `3e6e8d87f1a3…`,
    idéntico al de `0aa4e92`).
- `python -m operadores.dbus evaluar-posicion --pausas <semáforos de P1> --navegador actual`, con `nice -n 15`.
  Se lanzó cada medida con la carga por debajo de 4, una detrás de otra.
- **Coste** (lo pidió el revisor): pico de memoria (`ru_maxrss`) de **604 MB** en las antiguas y **605 MB** en las
  corregidas, unos 6 y 5 minutos.

## Cifras

| Medida (radio de zona 30 m) | Antes (P1, sin retraso) | Antiguas | Corregidas |
| --- | --- | --- | --- |
| Error mediano de posición (servidor) | 103,0 m | 106,1 m | 107,3 m |
| Error p90 de posición (servidor) | 311,8 m | 320,6 m | 321,7 m |
| Saltos > 300 m | 5,2 % | 5,42 % | 5,45 % |
| Retrocesos > 10 m | 0,0 % | 0,0 % | 0,0 % |
| Salto p50 / p90 | 0,0 / 218,5 m | 0,9 / 222,4 m | 0,0 / 222,8 m |
| MAPA-DETRÁS (#264) | 14,74 % | 15,3 % | 15,2 % |
| PARADO-FUERA | 5,33 % | 5,28 % | 5,51 % |
| LENTO-FUERA | 8,48 % | 8,48 % | 8,30 % |
| Parado en el mapa | 13,12 % | 13,1 % | 13,33 % |
| QUIETO-FUERA-NAV (navegador) | 20,9 % | 20,88 % | 21,18 % |
| VEL-30-50 (navegador) | 14,9 % | 14,87 % | 14,83 % |
| VEL-ALTA (navegador) | — | 16,34 % | 16,34 % |
| Recolocaciones del navegador | — | 0,0 % | 0,0 % |
| Error mediano / p90 (navegador) | — | 108 / 332 m | 109 / 332 m |

Lo de «antes» viene de la ficha P1 y de la medida del navegador del PR #336. **No es comparable**: le falta el
retraso de consulta y las posiciones corregidas.

Todo el detalle está en `datos/P2-referencia-antiguas.json` y `datos/P2-referencia-corregidas.json`: radios de
15, 30 y 50 m, cobertura y quieto por zona, por línea, por franja y velocidades del navegador. No incluye número de
viajes, de instantes ni de días.

## Vuelta a medir con las fronteras de velocidad corregidas (PR #348)

Se repitieron las dos medidas con el código del PR #348 (`3d25686`). Ese código redondea la velocidad del navegador
antes de clasificarla en las fronteras de 30 y 50 km/h (adenda 3, punto 1). Mismo método, `nice -n 15`, una medida
detrás de otra y con la carga por debajo de 4. Pico de memoria de 601 y 603 MB.

**El resultado sale idéntico, con las antiguas y con las corregidas**: todas las cifras del servidor y del navegador,
el histograma de velocidades incluido. El navegador `actual` persigue el objetivo con una curva exponencial y casi
nunca da un segundo clavado en 30 o 50 km/h. Los JSON de `datos/` siguen valiendo. El arreglo importa para el
navegador `plan` del candidato, que sí va clavado en su tope.

## Limitaciones

- La posición «real» sale de `Recorrido.situar`, que usa como pista la parada de referencia de Dbus (#344). Eso la
  acerca a esa parada hasta 40–60 m, igual en la referencia que en el candidato. Con las posiciones corregidas
  también se mueve la pista, así que las dos medidas no se comparan entre sí: cada una lleva su propia referencia
  (punto 5 de la adenda 2).
- El candidato espera en los semáforos de `operadores/dbus/backend/prediccion/semaforos.json` (653 puntos, del
  mismo origen y todos dentro de los 840). La medida usa los 840 registrados en P1, antes de ver datos. Eso no da
  ventaja al candidato: los 187 de más solo hacen que cuenten como correctas pausas donde él no espera, y eso vale
  igual para la referencia.
- La cifra de «ya ha pasado» con el bus en la parada que se citó con #343 (54,9 % → 0,1 %) estaba mal calculada y
  no se usa.
