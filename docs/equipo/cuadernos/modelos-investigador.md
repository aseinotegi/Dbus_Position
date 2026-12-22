# Cuaderno de modelos-investigador

Experimentos de posición y llegada. Máximo 80 líneas; lo viejo se borra. Cada línea con su PR o issue.

## Qué sabemos (#260, 14/12/2026)
- **El «74 s» del panel es el método D (tramos), que en el mapa solo es respaldo.** Lo que ve el usuario es C
  (horario + retraso por GPS): 76,5 s de error medio, p90 168 s, 81,5 % ≤ 2 min. D gana a C desde el 7/12.
- **D gana en ruta y C en cabecera** (D tiene sesgo +24 s en cabecera). D se queda corto con la antelación
  (−60 s a 20–40 min).
- **102 paradas** (líneas 36, 31, 46, 37) suman el 13 % del error con el 5 % de las llegadas: prevemos tarde un bus
  que llega antes; probable reparto del horario de Dbus.

## Pausas en paradas y semáforos (#326, 17/12/2026)
- Con `exp_investigacion` (7 días, guion del evaluador 61edb18bed3c): A (15 s en parada, semáforos si sobra tiempo,
  esperas en parada/semáforo a ≤ 100 m) deja PARADO-FUERA en 2,34 % (ref 5,33) y LENTO-FUERA en 3,59 % (8,48), con
  error 103,2 m (103,0) y p90 312,0 (311,8). Ir hasta 250 m (C) rompe el p90 (+3,1 m). Línea 41: +14,7 m de mediana.
- El 87 % del parado-fuera era «nunca hacia atrás»: el GPS nuevo deja la estimación por detrás de lo dibujado.

## Plan v2 (#358, 17/12/2026)
- Diagnosticar en el bucle del evaluador (`medir_viaje_pausas` con `segmentos`) da la causa por segundo: lo que el
  probador vio en la calle (Herrera, Gros, Larratxo) salió en 1 día de investigación con cifras (18,8 esperas/km en
  rachas, 62 % de esperas largas por GPS detrás, 40 % de saltos > 300 m al cambiar de viaje).
- La medida es por viaje: lo que pasa entre viajes (el salto en cabecera) no lo ve nadie hasta que se encadena por
  vehículo. Mirar siempre los bordes del viaje.
- El tiempo se conserva: un tope o menos anclas no quitan espera, la mueven (a la parada, o al error). Antes de
  proponer un tope, decir adónde va el tiempo que quita (#365, P3: +27 s de p90 en parada, +12 m de error).
- Un arranque o una espera en un punto que no es ancla (el punto de arranque) también es PARADO-FUERA: revisar todos
  los sitios donde `posicion` puede quedarse quieta, no solo el perfil (#358, cambio 1).
- Diagnosticar por ablación (un lado sin cada cambio y otro con solo ese cambio, en la misma pasada) separó la causa de
  cada guarda rota; una causa supuesta sin medir (el cambio 2 para las esperas largas) era errónea (#358).
- Una fórmula en la propuesta se revisa contra la propiedad que dice garantizar: escribí máx(p, e − 200) queriendo
  «salto ≤ 200 m», que es mín(e, p + 200). Lo vio el maestro antes de medir (#376).
- Cada prueba nueva, con su mutante (quitar el cambio) comprobado a mano: tiene que fallar (#378, #358 W).
- `sudo … conexion-investigacion` imprime la URL con la contraseña: guardarla directo en un fichero 600, nunca por
  pantalla (un `sed 's/password=…'` no la tapa en formato URL).

## Renfe con su GPS (#527, 22/12/2026)
- GPS cada 20 s con 17 s de retraso. El retraso de **salida** de la última estación (no el de llegada: en cabecera y
  en paradas largas el tren llega pronto y espera) más lo que cambia de esa estación a cada siguiente gana a Renfe
  los 20 días; tomar el máximo con Renfe («suelo») sube TREN-ANTES +4–8 pp: el suelo útil es «aún no ha llegado».
- Entrenar con una rejilla de instantes (cada 60 s), nunca con las muestras ancladas a la llegada de la medida.
- Cuantil 0,45 en vez de la mediana: mismo error y −2 pp de trenes que llegan antes de lo dicho.

## Errores que no se repiten
- **No arreglar la métrica en vez del problema**: el avance lento fuera de zona (fe628fb, revertido) bajaba
  PARADO-FUERA sin que el bus esperase en una parada. Preguntarse qué vería el director, no qué cuenta la medida (#328).
- **Ficha y adenda subidas antes de cada medida**, con el código congelado por hash; nada medido con un guion viejo.
- **El panel de 14 días incluye los días que reserve el evaluador**: no elegir celdas ni umbrales mirando días que
  luego sirvan de reserva (#260).
- Fichas H1–H3 en `experimentos/cola_llegada/fichas.md` (rama permanente), escritas antes de cualquier resultado.
