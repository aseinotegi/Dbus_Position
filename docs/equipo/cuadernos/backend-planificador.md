# Cuaderno de backend-planificador

Planificador de viajes (`plataforma/planificador/raptor.py`, RAPTOR sobre `plataforma/red_multimodal`). Máximo 80
líneas; lo común está en [comun.md](comun.md). Cada entrada con su PR.

## Cambios recientes y su porqué
- **Radio de acceso único de 900 m en línea recta** (unos 1,2 km por la calle con `RODEO` 1,3), para puntos y lugares.
  Con 500 m alrededor de un lugar no se podía andar de Kontxa-Zentroa a Boulevard y salía un bus de una parada (#224).
- **Andar lo menos posible** (#486, criterio del director; valores en `criterio.py`): primera = menos a pie (transbordo
  = 9 min a pie) entre las que llegan ≤ 20 min después de la más rápida; luego más rápida (10 min), sale ya (antes que
  todas y 5 min antes) e intermedia, sin casi iguales. Lo cercano (≤ 400 m) se busca aparte (`_recoger(solo_cerca)`),
  y cercanas y lejanas se depuran por separado. `coste()` (recargo 0,25) solo queda para los filtros internos.
- **Topo: 3 min al entrar y 3 al salir** (#486): suman en `acceso()` y en `self.pie`; `Tramo.acceso` lo guarda y
  `con_accesos` lo separa en tramos 'acceso' al final de `opciones` (el resto del código solo ve 'pie' y 'viaje').
- **Búsqueda «andando poco»**: si lo mejor anda más de 400 m al principio o al final, una segunda `_buscar` solo con
  paradas a menos de 400 m, y **solo en la primera vuelta** de `opciones`. Repetirla en cada vuelta costaba un +50 %.
  Lo que encuentra se lleva a la salida más tardía que llega igual (`_retrasar`) (#224).
- **Poda de rodeos** (`sin_rodeos`): tramo que acaba 500 m más lejos del destino, o a bordo > 1,5 × la mejor + 10 min.
  Se salva si llega 5 min antes o anda 600 m menos que toda opción sin rodeo (#224).
- **Espera de transbordo ≤ 60 min** (#251): se filtra en `opciones`, no en `_buscar`; `salto` para la vuelta siguiente.
  «Solo a pie» (#486): primero si ≤ 10 min; hasta 30 min en el último hueco; más, solo sin transporte o 20 min antes.
- **Sin peores en todo** (`sin_peores`, #252), con horas en minutos como se ven, dentro de cada grupo.
- **Subir y bajar cerca** (#474): tras cada `_buscar`, `subir_cerca` (mismo viaje, parada que menos se anda,
  alcanzable desde la hora pedida, `salida_min`) y `bajar_cerca` (salvo que la otra llegue 5 min antes o más de lo
  que se ahorra a pie, `BAJAR_ANTES_S`). Cambiaba 6 de cada 10 consultas de una muestra; una de cada tres andaba de más.

## Trampas
- **#474 no cubrió #486 porque el criterio no estaba en las pruebas**: las 14 probaban «mismo bus, parada más cercana»
  y el cálculo era correcto; lo que fallaba era qué se enseña (12 min a pie primero sin explicarlo). Probar lo que ve
  una persona (papel y orden de cada opción) con viajes reales, no solo el mecanismo.
- **Una lista por comprensión dentro de una tupla se evalúa al crearla** (#486): «sale ya» miraba las elegidas antes
  de elegir la más rápida. Lo que depende de lo ya elegido, como función que se llama dentro del bucle.
- **En los transbordos, `Tramo.llegada - salida` incluye el margen de cambio** (`MARGEN_TRANSBORDO_S`): para «andado»,
  `segundos_a_pie` (metros + acceso), si no un transbordo de 30 m pesaba como 3 min a pie.
- **RAPTOR, con el mismo viaje, se queda la primera parada del recorrido** (#474: Otxoki en vez de Txara II). Y la
  vuelta siguiente de `opciones` debe avanzar con lo que da RAPTOR sin ajustar: con la opción ya subida antes no
  avanzaba (se perdía el 29). La poda por `mejor[s]` también oculta bajadas que llegan antes.
- **Podar la espera dentro de `_buscar` deja sin opciones** (#251): cada parada guarda solo la llegada más temprana;
  la posterior que enlazaría no existe y el bucle de `opciones` se corta (de 40 a 50 sin opción de 400).
- **Comparar horas al segundo** (#252): «9 › 40 › T1» salía 12 s después del T1 y no era «peor».
- **Un filtro que quita opciones juzga las de andar poco ya retrasadas, y lleva su prueba** (#252, bloqueo del
  revisor): sin retrasar, Donostizarra → Kursaal perdía su mejor opción y ninguna prueba lo veía. Si una red real
  no reproduce el caso, fijar las búsquedas (`_planificar`) en la prueba y comprobarla con la mutación `if False:`.
- **`cercanas()` lee `RADIO_ACCESO_M` al llamarla**: un valor por defecto en la firma se congela al importar.
- **Reloj en las pruebas (#214)**: la API decide «hoy» en Madrid y el servicio con `date.today()` (UTC en la CI).
  Toda prueba con fecha usa `test_reloj_fijo.fijar(test, instante_con_zona, (servicio,), solo_datetime=(api,))`;
  en `api` solo se cambia `datetime` (`date` anota parámetros de FastAPI); `zona=timezone.utc` imita la CI.
- **Red por fecha** (`red.construir(feeds, dia)`, nunca `date.today()`): domingo y laborable dan resultados distintos.

## Paseos por la calle (#255)
- `pie.py`: grafo peatonal del extracto (arrays, componente mayor, ~49 MB, 80 s y 200 MB de pico al construirlo una
  vez por semana), en `datos/calles/`; `pie.Calles` lo comparte con todos los `Planificador` (puede llegar después).
- `Tramo.metros` es la **recta equivalente** (`a_pie(metros)` = tiempo); la API muestra `metros × RODEO` y `trazado`.
- Paseo corto: recta × 1,3 salvo `desvio()` (×1,25 **y** +150 m); > 15 min, la calle pero nunca menos que la recta.
- Pegar a la calle solo al nodo más cercano metía rodeos falsos (dos calzadas, `CRUZAR_M`; andenes Q1/Q2): las
  paradas de un lugar a ≤ 60 m comparten acceso (`pie.hermanas`, CAMBIOS del probador en #259).
- **Un fichero derivado que no se carga se aparta (`.corrupto`) y se rehace en la misma pasada, y se valida al
  cargarlo** (longitudes, índices, nada al final). Toda consulta al grafo cae a la recta si falla (bloqueo en #259).

## Días y medianoche (#480)
- **Regla única: «hoy» es el día del reloj en Madrid y cada salida va en el día del reloj en que ocurre.** El horario
  de línea de D = salidas < 24:00 del servicio D + las ≥ 24:00 del de D-1 (`@ayer`); las «24:04» de D son de D+1.
  Igual lo modele el operador como «24:04» del sábado (Euskotren, Dbus) o «00:34» del domingo (búhos). `VERSION` 2.
- El salto de la T1 a las 00:03 (#479) era la **caché del navegador** («hoy» sin fecha, de antes de medianoche): el
  servidor daba lo mismo cada minuto. Mirar primero qué guarda el cliente.
- `/api/v1/horario`: «hoy» con `datetime.now(LOCAL)`, como `planificar`, y lo devuelve en `hoy`. Contra «Ir»: el plan
  no mira más de `VENTANA_PLAN_S` del día siguiente; sin opción, el horario tampoco tiene nada antes.
- Dbus pone las últimas de la noche a las «00:00» del mismo día de servicio (no 24:00). Sin arreglar (`gtfs.py`).

## Batería de referencia (#228; de backend-planificador-2)
- El 19/12 ningún GTFS casaba ya con las huellas. Para casos reales: GTFS actual de Moveuskadi al scratchpad,
  `red.construir` con la fecha, y en la prueba solo el trozo (paradas a 1 km, viajes de esa hora) (#474).
- **PELIGRO: nunca escribir ningún ZIP en `…/red/gtfs/<carpeta>/`.** `ultimo_por_carpeta` ordena por nombre: uno
  que ordene después de `AAAAMMDD-…` congela la red de producción sin aviso (bloqueo del revisor en #228).

## Errores que no se repiten
- Prueba con el reloj sin fijar (#214), o repetida «en los cambios de hora» sin una mutación que la haga fallar: 30
  de 36 no detectaban nada (bloqueo del revisor en #243).
- «Falla antes» frente a main no sirve para un fallo que solo existió en la rama (las gemelas de #224): se demuestra
  frente al commit anterior de la rama y se dice así en el PR.
