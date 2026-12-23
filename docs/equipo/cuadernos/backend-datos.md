# Cuaderno de backend-datos

Ingesta, tiempo real, persistencia y capas de OpenStreetMap. Máximo 80 líneas; lo viejo se borra. Cada línea con su PR
o issue.

## Qué cambió y por qué
- **Capas de OSM sin Overpass (#226)**: vías y bidegorris salen del extracto semanal de Geofabrik (`planificador/osm.py`;
  Overpass nos vetó la IP, director 13/12/2026), con `datos_osm_utc` junto a `generado_utc`.
- **Plan del navegador (#326, #358)**: `MAPA_PLAN_DIBUJO`, `MAPA_PLAN_V2`; vacío = byte a byte lo de antes.
- **Trenes que desaparecen del feed (#537)**: `renfe.viajes_vistos` (esquema v2, `CON_VIAJES_VISTOS`)
  guarda tramos de presencia de cada viaje en TripUpdates, escritos en la misma transacción que las previsiones.
  `renfe.previsiones` quita el tren cuyo último «visto» es > 2 min anterior a la última consulta «ok» (no a `ahora`:
  sin lecturas nuevas no caduca). Viaje sin tramos (datos de antes) = como antes. El GPS no cuenta como visto.
- **Edad del dato (#537 D)**: `aplicar` guarda `dato_ts` y la API resta al responder; Euskotren, vistos solo para edad.
- **Caché fija (#548)**: `CacheFijas` da el tiempo que le queda (`s-maxage`), navegador 60 s; sin `Age`, mapa +
  Cloudflare sumaban 2 h y lo «de hoy» pasaba de medianoche. Probar con reloj simulado parcheando `rs.datetime`.
- **Festivos (#494)**: «qué service_id circulan un día» sale **solo** de `festivos.servicios_del_dia`
  (`red_de_transporte/festivos.py`), que usan `red_multimodal/gtfs.py` (red de «Ir», horarios, fichas) y
  `GtfsEstatico` (llegadas de Dbus). Festivo oficial sin marcar por el operador → servicio de domingo y
  `servicio_estimado: "festivo"` en `/linea`, `/horario`, cada línea de `/parada` y `/planificar` (arriba y por
  tramo; frontal: `esFestivoEstimado`, #500). Lista: calendario laboral de Euskadi; 2028 hay que añadirlo.
  Cambiar la regla de servicio sube `red.VERSION` (y `horarios.VERSION`): las redes guardadas de 7 días se rehacen.
- **Buses aparcados con su último viaje (#515)**: `Motor.aparcado` (a más de `RETRASO_IMPOSIBLE_S`, 2 h, de su
  horario) los quita de `datos()`, `buses_por_viaje` y `detalle_parada`; `previsto.recoger` tira previsiones de más
  de 2 h salvo `MAX_RETRASO_S` del operador (Renfe, Euskotren: `None`). `dbus/backend/tiempo_real.py` es del investigador.
- **Caché, gzip y tope de «Ir» (#529)**: política por ruta en `mapa/respuestas.py` (tabla en el README de Dbus).
  `_json` acepta dict, bytes o `Codificada` (JSON, gzip perezoso y ETag débil); `PorObjeto` la reutiliza mientras el
  objeto de origen sea el mismo (`is`). `plan.edad_s` en pasos de 0,2 s: el directo se comprime ≤ 5 veces/s. Capas
  del planificador en `CacheFijas` (solo 200). Topes `BUSQUEDAS` 8 y `HACIA_PLANIFICADOR` 24: 503 `ocupado` al momento.
- **Horarios sin publicar (#520)**: `red_de_transporte/vigencia.py` da, por GTFS y línea con parada en la zona, el
  último día con viajes de cada tipo (L–V, sábado, domingo; festivos aparte) con `servicios_del_dia`. A 7 días o menos
  del primer día sin horario, `/api/v1/avisos` lleva un aviso `fuente: "garaiz"` con `sin_horario_desde`
  (`avisos.avisos_vigencia`; el frontal ya pinta avisos). `Servicio.revisar_vigencia` en `bucle_horarios` relee solo
  el GTFS que cambia (15 s y 21 MB con los 21). A mano: `python -m plataforma.red_de_transporte.vigencia --descargar`.

## Trampas de la zona
- **«Marcar un día» no es solo calendar_dates (#494)**: Renfe Cercanías no trae calendar_dates y publica cada fecha
  como un servicio de un día en calendar.txt (20261225-20261225); sin contarlo, el 25/12 se quedaba sin trenes. Un
  servicio que solo *empieza* ese día no cuenta (un GTFS nuevo puede arrancar el 1/1). Antes de cambiar una regla
  de calendario, pasarla por los GTFS reales de Moveuskadi (`python -m plataforma.red_de_transporte.vigencia`).
- **La fecha de fin del GTFS no basta (#520)**: el hueco se ve por línea y tipo de día, con paradas en la zona y
  regularidad (2 días en 2 semanas); Euskotren llegaba al 31/01 sin un tren de L–V en enero.
- **Horas de una parada cerca de medianoche**: probar 23:55, 00:03 y 03:00 de sábado, domingo y vísperas de festivo
  comparando mapa e «Ir» con lo que circula (`test_medianoche.py`, #480); la API de «Ir» da 86400 + s («24:21»).
- **Memoria del planificador**: 1 GiB de límite, ~340 MB en uso (13/12). pyosmium `with_locations` suma 290–390 MB
  de pico e `IdFilter` con ids de nodo reserva **1,3 GB**: leer las vías y luego los nodos en Python
  (`osm.ubicaciones`, ~30 s, 100–150 MB por capa) y nunca IdFilter (#226, #241).
- **Límites municipales**: anillos par/impar en orden de miembros (`osm.anillos`, #241). **El GIL**: lo que se hace
  por petición (y `json.dumps`: 35 ms el GeoJSON de líneas, #529) limita las peticiones/s del mapa (#226, #337).
- **Antes de arreglar o encender, mirar qué código corre en producción** (#240, #350).
- **`public` = igual para todos** (#529): nada con lat/lon o consulta personal; variantes inventadas fuera de la caché
  (`clave_fija`). El directo cacheado retrasa `reloj_utc` y `plan.edad_s` lo que diga `Age` (frontal).
- **Esquema versionado (#537)**: `esquema.sql` solo crece por el final con `-- Versión N`; la prueba de migración
  ejecuta lo anterior al marcador como base vieja con datos. Tabla nueva con columnas `_utc`: avisar a operacion
  para `COLUMNAS_RESERVADAS` de la base de experimentos (si no, sale en `columnas_sin_filtrar`).
- **Consulta «ok» solo si el contenido cambió** (304 o mismo sha: nada): comparar con ella, no con el reloj (#537).

## Pruebas
- PBF de prueba: `osmium.SimpleWriter` en un temporal; descarga con un `abrir` falso con su md5 (`test_osm.py`, #226).
- Permiso negativo de una capa: listar el temporal tras generar (solo `osm/`, `vias/`, `bici/`; cwd vacío; #226).
- Servidor en un hilo: nunca cambiar `limites.simultaneas` por otro semáforo a mitad de prueba; el hilo de la
  petición anterior suelta el suyo después de responder («released too many times», solo en el pre-push; #529).
- «Falla antes»: solo pruebas nuevas que fallen por aserción, `ImportError` o `AttributeError` de un módulo o una
  clase (de una instancia no vale: `Clase.metodo(obj)`, #520; `TypeError` tampoco, #226). Un módulo nuevo se importa
  dentro de la prueba (#494); un `HTTPError` se convierte en `self.fail` (`_sin_fallo`, #314).
- «Sin la opción, igual que hoy»: comparar byte a byte el JSON de `datos()` de main y de la rama (#326). Motor sin
  construirlo: `object.__new__(Motor)` con lo justo (`test_plan_dibujo_mapa.py`).
- **Medir un feed real**: `time.sleep(20)` literal y mirar el ritmo de la primera lectura (Renfe ~2/s 6 min, #537).

## Errores que no se repiten
- **Un campo vacío nunca es 0** (#524): Renfe dejó de publicar `delay` (solo `arrival.time` de una estación) y
  `int(retraso or 0)` convirtió el vacío en «En hora» para todos los trenes. Sin dato, `None` hasta el final
  (`previsto.aplicar` y `/vehiculos`); el retraso sale de la hora publicada menos la programada (`_retraso_por_hora`).
  Al leer un feed de terceros, contar cada día cuántas filas traen cada campo: un formato puede cambiar sin aviso.
- **El servidor ve un GPS hasta `--intervalo` s después de recibirlo** (revisor de #337): el dibujo se ancla a
  `visto` (primera petición que lo ve), no a `recibido`. Prueba: GPS visto 20 s tarde (`test_plan_dibujo_mapa`).
- **Una prueba que no falla al quitar el argumento no cubre la interfaz** (revisor de #378): comprobarla quitándolo.
  Los Motor de prueba con `__new__` no tienen todos los atributos (#515): lo nuevo los lee con `getattr`.
- **Los datos abiertos oficiales traen huecos** (revisor de #495): el JSON de festivos de Euskadi 2027 omitía el 1/11
  (fiesta nacional fija). Contrastar con la ley (12 fiestas al año, RD 2001/1983 art. 45) y fijar el número por año.
