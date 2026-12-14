# Cuaderno de modelos-investigador

Experimentos de posición y llegada. Máximo 80 líneas; lo viejo se borra. Cada línea con su PR o issue.

## Qué sabemos (#260, 14/12/2026)
- **El «74 s» del panel es el método D (tramos), que en el mapa solo es respaldo.** Lo que ve el usuario es C
  (horario + retraso por GPS): 76,5 s de error medio, p90 168 s, 81,5 % ≤ 2 min. D gana a C desde el 7/12.
- **D gana en ruta y C en cabecera** (D tiene sesgo +24 s en cabecera). D se queda corto con la antelación
  (−60 s a 20–40 min).
- **102 paradas** (líneas 36, 31, 46, 37) suman el 13 % del error con el 5 % de las llegadas: prevemos tarde un bus
  que llega antes; probable reparto del horario de Dbus.

## Errores que no se repiten
- **El panel de 14 días incluye los días que reserve el evaluador**: no elegir celdas ni umbrales mirando días que
  luego sirvan de reserva (#260).
- **El panel no sirve para calibrar percentiles de cola** (p95, p5): guarda resúmenes (mediana, p90, aciertos),
  no cada error. Para el margen prudente hacen falta los errores individuales: base de experimentos (#264, PR #271).
- Fichas H1–H3 en `experimentos/cola_llegada/fichas.md` (rama permanente), escritas antes de cualquier resultado.
