# Cuaderno de backend-planificador

Planificador de viajes (`plataforma/planificador/raptor.py`, RAPTOR sobre `plataforma/red_multimodal`). Máximo 80
líneas; lo común está en [comun.md](comun.md). Cada entrada con su PR.

## Cambios recientes y su porqué
- **Acceso: 900 m en línea recta** (#224). Espera de transbordo ≤ 60 min (#251). A pie ≤ 30 min compite por coste.
- **Coste generalizado** (#491, sustituye a los niveles de #486; valores en `criterio.py`): primera = menor
  `coste_opcion` (llegada + pie + estación × 0,5 + 10 min/transbordo + 2 × lo andado hasta la 1.ª parada desde el
  5.º min). 2.ª y 3.ª en `elegir_opciones`: margen de 15 min si no andan más, pagar lo andado (0,75) siendo más
  rápida o saliendo antes, o empate ≤ 3 min desde ≤ 800 m; «cercana» solo si anda menos. El mismo recorrido (paradas
  de subida y bajada por nombre, sin línea) va a `siguientes`. Candidatas: todas las válidas + retrasadas + directos
  desde ≤ 800 m (`_directos`, F3); `domina` mira también la salida. Batería: `referencia_maps_491.json` (30 viajes).
- **Opciones de ruta y «llegar a»** (#503): `criterio.CRITERIOS` = pesos que solo cambian `elegir_opciones`; los
  filtros del conjunto usan siempre los de «mejor» (si no, la promesa «≤ que mejor» no se garantiza). Subir un solo
  peso no puede empeorar esa medida (estática comparativa). `llegada_max`: sondeo a T − 90 min → desde T − duración
  − 20 min, vueltas hasta que nada llega a tiempo (≤ 10); el sondeo entra en el conjunto (de noche el último tren sale
  antes); el coste cuenta T − salida y «ganar» es salir más tarde. Con filtro, `roles_ciertos` quita papeles falsos.
- **Topo: 3 min al entrar y 3 al salir** (#486): suman en `acceso()` y en `self.pie`; `Tramo.acceso` lo guarda y
  `con_accesos` lo separa en tramos 'acceso' al final de `opciones`. Lo andado en un transbordo es `segundos_a_pie`.
- **Búsqueda «andando poco»** (#224): segunda `_buscar` con paradas a < 400 m, solo en la primera vuelta (+50 % si no).
- **Poda de rodeos** (`sin_rodeos`): tramo que acaba 500 m más lejos del destino, o a bordo > 1,5 × la mejor + 10 min.
  Se salva si llega 5 min antes o anda 600 m menos que toda opción sin rodeo (#224).
- **Subir y bajar cerca** (#474): tras cada `_buscar`, `subir_cerca` (mismo viaje, parada que menos se anda,
  `salida_min`) y `bajar_cerca` (salvo que la otra llegue 5 min antes o más de lo que se ahorra, `BAJAR_ANTES_S`).

## Trampas
- **El coste solo mira la llegada: salir 15 min antes para andar 2 min menos salía primero** (E1 de #228, al meter
  las válidas sin depurar en #491). `sin_madrugar` compara costes (medio minuto por minuto de salir antes, desde 5
  min): con minutos a pie se perdía el 9 + 5 frente al 5 a 1,1 km; con menos de 5 min, el 33 del F3 (#491).
- **Todo lo que se busca «a partir de» necesita tope** (#491 F4: el 33 de las 22:41 para las 08:15; `SIGUIENTE_MAX_S`).
- **#474 no cubrió #486 porque el criterio no estaba en las pruebas**: probaban el mecanismo (mismo bus, parada más
  cercana), no qué se enseña. Probar el papel y el orden de cada opción con viajes reales.
- **El criterio por umbrales necesita un filtro de dominancia** (probador en #488), y **un filtro que compara con
  equivalencias puede deshacer la regla de niveles; dominar es ser peor en todo** (revisor en #488): con el transbordo
  = 9 min, el 17 a 823 m quitaba al 33+17 con 3 min a pie. `domina`: a pie real, transbordos y llegada al minuto.
- **Validar ajustando y midiendo en los mismos viajes infla el acierto** (#491: 26/26 → 22,8 con dejar-uno-fuera).
- **RAPTOR, con el mismo viaje, se queda la primera parada del recorrido** (#474: Otxoki en vez de Txara II). Y la
  vuelta siguiente de `opciones` debe avanzar con lo que da RAPTOR sin ajustar: con la opción ya subida antes no
  avanzaba (se perdía el 29). La poda por `mejor[s]` también oculta bajadas que llegan antes.
- **Podar la espera dentro de `_buscar` deja sin opciones** (#251): cada parada guarda solo la llegada más temprana.
- **Un filtro que quita opciones juzga las de andar poco ya retrasadas, y lleva su prueba** (#252: Donostizarra →
  Kursaal). Si una red real no reproduce el caso, fijar las búsquedas (`_planificar`) en la prueba.
- **Reloj en las pruebas (#214, #243)**: toda prueba con fecha usa `test_reloj_fijo.fijar(test, instante_con_zona,
  (servicio,), solo_datetime=(api,))`; en `api` solo `datetime` (`date` anota FastAPI); `zona=timezone.utc` = la CI.

## Paseos por la calle (#255)
- `pie.py`: grafo peatonal del extracto (arrays, componente mayor, ~49 MB, 80 s y 200 MB de pico al construirlo una
  vez por semana), en `datos/calles/`; `pie.Calles` lo comparte con todos los `Planificador` (puede llegar después).
- `Tramo.metros` es la **recta equivalente** (`a_pie(metros)` = tiempo); la API muestra `metros × RODEO` y `trazado`.
- Paseo corto: recta × 1,3 salvo `desvio()` (×1,25 **y** +150 m); > 15 min, la calle pero nunca menos que la recta.
- Pegar a la calle solo al nodo más cercano metía rodeos falsos: las paradas a ≤ 60 m comparten acceso
  (`pie.hermanas`, dos calzadas `CRUZAR_M`, andenes Q1/Q2; CAMBIOS del probador en #259).
- **Un fichero derivado que no se carga se aparta (`.corrupto`) y se rehace en la misma pasada, y se valida al
  cargarlo** (longitudes, índices, nada al final). Toda consulta al grafo cae a la recta si falla (bloqueo en #259).

## Días y medianoche (#480)
- **Regla única: «hoy» es el día del reloj en Madrid y cada salida va en el día del reloj en que ocurre.** El horario
  de línea de D = salidas < 24:00 del servicio D + las ≥ 24:00 del de D-1 (`@ayer`); las «24:04» de D son de D+1.
  Igual lo modele el operador como «24:04» del sábado (Euskotren, Dbus) o «00:34» del domingo (búhos). `VERSION` 2.
- `/api/v1/horario`: «hoy» con `datetime.now(LOCAL)`, como `planificar`, y lo devuelve en `hoy`. Contra «Ir»: el plan
  no mira más de `VENTANA_PLAN_S` del día siguiente; sin opción, el horario tampoco tiene nada antes.

## Batería de referencia (#228, #491)
- Los ZIP de las huellas del 14/12 siguen en el scratchpad (buscar por tamaño y sha256): `--gtfs` con
  `<carpeta>/<sha256>.zip` en enlaces. Casos reales en pruebas: trozo de red (paradas cerca, viajes de esa hora).
- **PELIGRO: nunca escribir ningún ZIP en `…/red/gtfs/<carpeta>/`.** `ultimo_por_carpeta` ordena por nombre: uno
  que ordene después de `AAAAMMDD-…` congela la red de producción sin aviso (bloqueo del revisor en #228).
- La batería mide el andar con la estación (`andado_m`; `opciones` la da en tramos `acceso`, no en `Tramo.acceso`).

## Errores que no se repiten
- **Un filtro con referencia (rodeos, dominadas) se aplica por grupos de cerca y lejos** (bloqueo del revisor en #499):
  con todo junto, el tren a 1 km era la referencia de `sin_rodeos` y quitaba el bus desde la puerta (Loiola y Aiete →
  Boulevard; un guarda de coste además estropeaba el viaje 6). Las métricas miran las válidas antes
  de los filtros (`opciones(..., traza=)`): con lo enseñado, «lejanas» salía 0 por construcción.
- «Falla antes» frente a main no sirve para un fallo que solo existió en la rama (#224, #491, #499): el caso va en otro
  fichero fuera de la rama de prueba; si se puede, una prueba de la función que sí falla en main (`TestRodeos`).
- Al recortar la red para una prueba, conservar las paradas intermedias de los viajes (si no, el tramo «es corto»).
- La rama `*/prueba-*` solo admite `tests/**/test_*.py`: los datos de una prueba van dentro del propio fichero; una
  prueba cambiada que también pasa en main la pone en rojo (#491).
