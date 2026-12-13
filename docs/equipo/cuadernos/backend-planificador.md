# Cuaderno de backend-planificador

Planificador de viajes (`plataforma/planificador/raptor.py`, RAPTOR sobre `plataforma/red_multimodal`). Máximo 80
líneas; lo común está en [comun.md](comun.md). Cada entrada con su PR.

## Cambios recientes y su porqué
- **Radio de acceso único de 900 m en línea recta** (unos 1,2 km por la calle con `RODEO` 1,3), para puntos y lugares.
  Con 500 m alrededor de un lugar no se podía andar de Kontxa-Zentroa a Boulevard y salía un bus de una parada (#224).
- **Recargo por andar** en `coste()`: 0,25 min por minuto andado a partir de 400 m. Con 0,5 se imponía un transbordo
  para llegar 3 min antes (E3 de la batería, Azpeitia); con 0 se perdía la mejora de E2, Beasain (#224, #228).
- **Búsqueda «andando poco»**: si lo mejor anda más de 400 m al principio o al final, una segunda `_buscar` solo con
  paradas a menos de 400 m, y **solo en la primera vuelta** de `opciones`. Repetirla en cada vuelta costaba un +50 %.
  Lo que encuentra se lleva a la salida más tardía que llega igual (`_retrasar`) (#224).
- **Poda de rodeos** (`sin_rodeos`): un tramo que acaba más de 500 m más lejos del destino, o ir a bordo más de
  1,5 veces la mejor con vehículo + 10 min. Se salva si llega 5 min antes o anda 600 m menos que toda opción sin
  rodeo (#224).
- **Espera de transbordo ≤ 60 min y «solo a pie» siempre** (#251). Las de más de una hora se filtran en `opciones`
  (no en `_buscar`) y no cuentan para el corte `n + 2`; la vuelta siguiente salta lo justo (`salto`) para esperar
  una hora. A pie se ofrece si dura ≤ 30 min o llega antes que la mejor en transporte (tope 90 min): corto entra en
  `seleccionar` como referencia; largo solo ocupa el último hueco. Sale siempre a la hora pedida.
- **Sin peores en todo** (`sin_peores`, #252): fuera A si B sale igual o después, llega igual o antes, sin más
  transbordos, y A no ahorra 5 min a pie **por transbordo de más** (Egia → Lasarte: 2 más por 7 min). Horas en
  minutos, como se ven. Antes de recortar a `n`; las de andar poco que se irían se retrasan antes de juzgarlas.

## Trampas
- **Podar la espera dentro de `_buscar` deja sin opciones** (#251): la etiqueta de cada parada es la llegada más
  temprana; si con ella la espera pasa de una hora, la llegada posterior que enlazaría no existe, `_buscar` no
  devuelve nada y el bucle de `opciones` se corta. Pasaba de 40 a 50 consultas sin opción de 400. Filtrar después.
- **Comparar horas al segundo** (#252): «9 › 40 › T1» salía 12 s después del T1 y no era «peor». Y un
  `str.replace` cambió también la línea igual de `gemela`: comprobar el diff tras cada sustitución.
- **RAPTOR solo optimiza llegada y transbordos**: lo que anda menos y llega después sale de «andando poco».
- **Dominancia y cadenas.** Si cualquier opción puede descartar a otra, una opción ya descartada se lleva por delante
  a otra mejor (la 29 quitaba a T1+28). Solo descartan las que se quedan, en orden `(coste, llegada, -salida)` (#224).
- **Gemelas** (misma llegada, sale antes; 19 de 400 consultas): `sin_gemelas` quita la que sale antes si no tiene
  menos transbordos ni anda 400 m menos; de la salida más tardía a la más temprana, también tras `_retrasar` (#224).
- **El corte `n + 2` de `opciones`** cuenta solo la búsqueda principal: las opciones de «andar poco» lo llenaban y se
  perdían salidas siguientes (viaje 4 de la batería, Lasarte → Ibaeta) (#224, #228).
- **Referencia a bordo de los rodeos**: solo con vehículo; «ir andando» (0 min a bordo) haría rodeo de todo (#224).
- **La regla geométrica de rodeo castiga la red radial de Dbus**: «36 al centro y 8 de vuelta» es legítima si ahorra
  un paseo largo (por eso existe el rescate de 600 m), y «27 hasta la estación + T1» lo es si gana 5 min (#224).
- **`cercanas()` lee `RADIO_ACCESO_M` al llamarla**: un valor por defecto en la firma se congela al importar.
- **Reloj en las pruebas (#214)**: la API decide «hoy» en Madrid y el servicio con `date.today()` (UTC en la CI).
  Toda prueba con fecha usa `test_reloj_fijo.fijar(test, instante_con_zona, (servicio,), solo_datetime=(api,))`;
  en `api` solo se cambia `datetime` (`date` anota parámetros de FastAPI); `zona=timezone.utc` imita la CI.
- **Instante «delicado» = el que cambia de día con la zona equivocada (#214)**: 23:37 UTC, 27/3/2027 22:30 UTC y
  30/10/2027 22:30 UTC. 00:37 UTC o la hora del cambio no prueban nada; solo detectan las pruebas que piden **hoy**.
- **Red por fecha**: la batería y las comparaciones usan la red del día pedido (`red.construir(feeds, dia)`), nunca
  `date.today()`. Domingo y laborable dan resultados muy distintos (el rodeo de Altza solo salía en domingo).

## Buscador de lugares (#235)
- Dos fuentes, cada una con su `buscar` y la misma escala de puntos: `paradas.buscar` (lugares de la red) y
  `callejero.buscar` (OSM); `Servicio.lugares` las junta y ordena. Lo que no está en `INTERES` del callejero no
  existe: la catedral del Buen Pastor (`place_of_worship`) no salía. Un cambio en lo que se indexa sube `VERSION`
  para que el callejero guardado se rehaga sin esperar a la semana.
- Templos (`BONO_SUBTIPO`, en lugar del +2 de interés): iglesias −2, con wikidata 0, catedral/basílica/santuario
  +2,5 (por `building` o por el nombre: Arantzazu y Dorleta son building=church). Loiola es una **relación**: el
  callejero solo leía nodos y vías. Comparar las 8 primeras de 23 búsquedas con el callejero real (~1,5 min).
- `cerca=lat,lon`: suben solo los homónimos exactos del municipio más cercano, y solo si están a ≤ 5 km y 3 veces
  más cerca que el primero. Subirlos todos echaba otros lugares («San Juan» tiene 8 homónimos).

## Batería de referencia (#228; de backend-planificador-2)
- Red fija: día 2026-12-14 y huellas SHA-256 de los 21 GTFS en `plataforma/planificador/referencia_viajes.json`.
  Se construye con `red.construir(feeds, date(2026, 12, 14))`, nunca con `date.today()`.
- Los ZIP salen del archivo de los recolectores, buscados por huella, o de `--descargar CARPETA`, que solo guarda
  lo que casa con la huella.
- **PELIGRO: nunca escribir ningún ZIP en `…/red/gtfs/<carpeta>/` del archivo.** `ultimo_por_carpeta` da por hecho
  que el orden por nombre es el orden por fecha. Un nombre que ordene después de `AAAAMMDD-…` congela la red de
  producción sin aviso (bloqueo del revisor en #228).
- Medir una rama sin tocar `raptor.py`: `git show origin/<rama>:plataforma/planificador/raptor.py > /tmp/x.py` y
  después `python -m plataforma referencia --raptor nombre=/tmp/x.py`. Con `--red` se reutiliza la red ya construida.
- Maps da minutos enteros: la comparación va en minutos.

## Errores que no se repiten
- Ordenar «por cercanía» sin umbral: desde Zumaia, la parada «Hondarribia» de Arrasate (30 km) adelantaba al
  municipio (45 km) (bloqueo del revisor en #249). Probar desde puntos lejanos de los dos, no solo desde cerca.
- Prueba con el reloj sin fijar (#214), o repetida «en los cambios de hora» sin una mutación que la haga fallar: 30
  de 36 no detectaban nada (bloqueo del revisor en #243).
- Medir solo la primera opción: las gemelas de #224 solo se vieron mirando todas.
- Medir la latencia con el reloj de pared en la Raspberry: la carga llega a 12. Mejor tiempo de CPU, intercalando
  antes y después consulta a consulta (#224).
- Cambiar un umbral sin pasar la batería de referencia (#228) y las 400 consultas de laborable y domingo, con «ningún
  viaje peor que en main».
- Fijar en una prueba que «andando no compite» por la distancia: con «solo a pie» hasta 90 min, 2,2 km sí compite
  (`test_planificar_madrugada`, #251). Para que no salga, más de 5,2 km en línea recta.
- «Falla antes» frente a main no sirve para un fallo que solo existió en la rama (las gemelas de #224): se demuestra
  frente al commit anterior de la rama y se dice así en el PR.
