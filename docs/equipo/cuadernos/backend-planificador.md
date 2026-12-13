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
- **Poda de rodeos** (`sin_rodeos`): tramo que acaba 500 m más lejos del destino, o a bordo > 1,5 × la mejor + 10 min.
  Se salva si llega 5 min antes o anda 600 m menos que toda opción sin rodeo (#224).
- **Espera de transbordo ≤ 60 min y «solo a pie» siempre** (#251). Las de más de una hora se filtran en `opciones`
  (no en `_buscar`) y no cuentan para el corte `n + 2`; la vuelta siguiente salta lo justo (`salto`) para esperar
  una hora. A pie se ofrece si dura ≤ 30 min o llega antes que la mejor en transporte (tope 90 min): corto entra en
  `seleccionar` como referencia; largo solo ocupa el último hueco. Sale siempre a la hora pedida.
- **Sin peores en todo** (`sin_peores`, #252): fuera A si B sale igual o después, llega igual o antes, sin más
  transbordos, y A no ahorra 5 min a pie **por transbordo de más** (Egia → Lasarte: 2 más por 7 min). Horas en
  minutos, como se ven. Antes de recortar a `n`; las de andar poco que se irían se retrasan antes de juzgarlas.

## Trampas
- **Podar la espera dentro de `_buscar` deja sin opciones** (#251): cada parada guarda solo la llegada más temprana;
  la posterior que enlazaría no existe y el bucle de `opciones` se corta (de 40 a 50 sin opción de 400).
- **Comparar horas al segundo** (#252): «9 › 40 › T1» salía 12 s después del T1 y no era «peor». Y un
  `str.replace` cambió también la línea igual de `gemela`: comprobar el diff tras cada sustitución.
- **RAPTOR solo optimiza llegada y transbordos**: lo que anda menos y llega después sale de «andando poco».
- **Un filtro que quita opciones juzga las de andar poco ya retrasadas, y lleva su prueba** (#252, bloqueo del
  revisor): sin retrasar, Donostizarra → Kursaal perdía su mejor opción y ninguna prueba lo veía. Si una red real
  no reproduce el caso, fijar las búsquedas (`_planificar`) en la prueba y comprobarla con la mutación `if False:`.
- **Dominancia y cadenas.** Si cualquier opción puede descartar a otra, una opción ya descartada se lleva por delante
  a otra mejor (la 29 quitaba a T1+28). Solo descartan las que se quedan, en orden `(coste, llegada, -salida)` (#224).
- **Gemelas** (`sin_gemelas`): quita la que sale antes sin menos transbordos ni 400 m menos a pie (#224).
- **El corte `n + 2`** cuenta solo la búsqueda principal; con las de andar poco se perdían salidas (viaje 4, #228).
- **La regla de rodeo castiga la red radial de Dbus**: «36 al centro y 8 de vuelta» vale si ahorra un paseo (#224).
- **`cercanas()` lee `RADIO_ACCESO_M` al llamarla**: un valor por defecto en la firma se congela al importar.
- **Reloj en las pruebas (#214)**: la API decide «hoy» en Madrid y el servicio con `date.today()` (UTC en la CI).
  Toda prueba con fecha usa `test_reloj_fijo.fijar(test, instante_con_zona, (servicio,), solo_datetime=(api,))`;
  en `api` solo se cambia `datetime` (`date` anota parámetros de FastAPI); `zona=timezone.utc` imita la CI.
- **Instante «delicado» (#214)**: 23:37 UTC, 27/3/2027 y 30/10/2027 a las 22:30 UTC; solo detectan las que piden hoy.
- **Red por fecha** (`red.construir(feeds, dia)`, nunca `date.today()`): domingo y laborable dan resultados distintos.

## Buscador de lugares (#235)
- `paradas.buscar` y `callejero.buscar` con la misma escala; lo que no está en `INTERES` no existe; un cambio en lo
  indexado sube `VERSION`. Templos con `BONO_SUBTIPO`; Loiola es una relación. `cerca=` sube solo homónimos exactos.

## Paseos por la calle (#255)
- `pie.py`: grafo peatonal del extracto (arrays, componente mayor, ~49 MB, 80 s y 200 MB de pico al construirlo una
  vez por semana), en `datos/calles/`; `pie.Calles` lo comparte con todos los `Planificador` (puede llegar después).
- `Tramo.metros` sigue siendo la **recta equivalente** (`a_pie(metros)` = tiempo): los umbrales no cambian. La API
  muestra `metros × RODEO` (cuadra con los minutos) y `trazado` solo si lo hay.
- Paseo corto: recta × 1,3 salvo `desvio()` (×1,25 **y** +150 m); > 15 min, la calle pero nunca menos que la recta:
  acortarlos cambió opciones buenas (Fanderia, viaje 7). Sin el +150 m, a 0 m de la estación se perdía el tren (viaje 9).
- Pegar a la calle solo al nodo más cercano metía rodeos falsos en avenidas con dos calzadas (`CRUZAR_M`) y en
  andenes Q1/Q2 pegados a vías distintas: las paradas de un lugar a ≤ 60 m comparten acceso (`pie.hermanas`; Morlans
  → Amara salía por 1,4 km, CAMBIOS del probador en #259). Medir con `--calles` y `andenes.py` del probador.
- **Un fichero derivado que no se carga se aparta (`.corrupto`) y se rehace en la misma pasada, y se valida al
  cargarlo** (longitudes, índices, nada al final). Toda consulta al grafo cae a la recta si falla (bloqueo en #259).

## Batería de referencia (#228; de backend-planificador-2)
- Red fija del 14/12/2026 (huellas en `referencia_viajes.json`), ZIP por huella o `--descargar`; Maps, en minutos.
- **PELIGRO: nunca escribir ningún ZIP en `…/red/gtfs/<carpeta>/`.** `ultimo_por_carpeta` ordena por nombre: uno
  que ordene después de `AAAAMMDD-…` congela la red de producción sin aviso (bloqueo del revisor en #228).
- Medir una rama sin tocar `raptor.py`: `git show origin/<rama>:plataforma/planificador/raptor.py > /tmp/x.py` y
  después `python -m plataforma referencia --raptor nombre=/tmp/x.py`. Con `--red` se reutiliza la red ya construida.

## Errores que no se repiten
- Ordenar «por cercanía» sin umbral: desde Zumaia, la parada «Hondarribia» de Arrasate (30 km) adelantaba al
  municipio (45 km) (bloqueo del revisor en #249). Probar desde puntos lejanos de los dos, no solo desde cerca.
- Prueba con el reloj sin fijar (#214), o repetida «en los cambios de hora» sin una mutación que la haga fallar: 30
  de 36 no detectaban nada (bloqueo del revisor en #243).
- Medir solo la primera opción: las gemelas de #224 solo se vieron mirando todas.
- Medir la latencia con el reloj de pared en la Raspberry (carga hasta 12): tiempo de CPU, intercalado (#224).
- Cambiar un umbral sin la batería (#228) y 400 consultas de laborable y domingo, «ningún viaje peor que en main».
- Fijar en una prueba que «andando no compite» por la distancia: con «solo a pie» hasta 90 min, 2,2 km sí compite
  (`test_planificar_madrugada`, #251). Para que no salga, más de 5,2 km en línea recta.
- «Falla antes» frente a main no sirve para un fallo que solo existió en la rama (las gemelas de #224): se demuestra
  frente al commit anterior de la rama y se dice así en el PR.
