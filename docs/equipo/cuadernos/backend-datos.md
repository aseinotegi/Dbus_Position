# Cuaderno de backend-datos

Ingesta, tiempo real, persistencia y capas de OpenStreetMap. Máximo 80 líneas; lo viejo se borra. Cada línea con su PR
o issue.

## Qué cambió y por qué
- **Capas de OSM sin Overpass (#226)**: vías y bidegorris salen del extracto semanal de Geofabrik (`planificador/osm.py`;
  Overpass nos vetó la IP, director 13/12/2026), con `datos_osm_utc` junto a `generado_utc`.
- **Trazados de tren (#220, #240)**: `red_multimodal/saneado.py` quita desvíos a vía vieja, espuelas y giros > 90°;
  `red.VERSION` 6. Si dos PR suben `red.VERSION`, al fusionar el segundo se sube una más.
- **Nombre hacia fuera en un sitio (#276)**: `plataforma/comun/identidad.py` (nombre, web, `USER_AGENT`, contacto).
  Toda petición nueva a terceros lo importa de ahí; los User-Agent de `despliegue/` y `vigilancia/` son de operacion.
- **Moveuskadi con respaldo por la pública (#314)**: toda descarga de `PREFIJO_DIRECTO` pasa por `catalogo.abrir`:
  con 403/404/error de red reintenta **una vez** por `PREFIJO_PUBLICO` (que redirige). La clave del feed sigue
  siendo la URL directa (idempotencia). Para bajar un GTFS a mano, la directa (la pública da 302 a un HTML corto).
- **Plan del navegador en `/api/datos` (#326, orden #334)**: con `--plan-dibujo` `via.m` sale de
  `Predictor.dibujo(..., marcha=True)` (zona del investigador) y `via.plan` lleva 31 metros a 1 s; LRU de dibujos en
  `Motor.dibujos` y respuesta guardada 1 s con `plan.edad_s`. Contrato en el README de Dbus.
- **Interruptores (#350, #358)**: `MAPA_PLAN_DIBUJO` («1», «si», «sí», «true») y `MAPA_PLAN_V2` (`VARIANTES_P3`, solo
  con el plan; otro valor = byte a byte lo de antes). Semáforos: una vez por proceso (reiniciar tras regenerarlos).
- **Festivos (#494)**: «qué service_id circulan un día» sale **solo** de `festivos.servicios_del_dia`
  (`red_de_transporte/festivos.py`), que usan `red_multimodal/gtfs.py` (red de «Ir», horarios, fichas) y
  `GtfsEstatico` (llegadas de Dbus). Festivo oficial sin marcar por el operador → servicio de domingo y
  `servicio_estimado: "festivo"` en `/linea`, `/horario`, cada línea de `/parada` y `/planificar` (arriba y por
  tramo); el frontal lo lee con `esFestivoEstimado` (#500): mismo nombre y sitios. Sin festivo, sin campo.
  Lista de festivos: datos abiertos del calendario laboral de Euskadi (CAE + Gipuzkoa); 2028 hay que añadirlo.
  Cambiar la regla de servicio sube `red.VERSION` (y `horarios.VERSION`): las redes guardadas de 7 días se rehacen.
- **Buses aparcados con su último viaje (#515)**: Dbus siguió publicando el 491 con la B1 del domingo (GPS fresco,
  116.700 s de retraso el lunes). `Motor.aparcado`: a más de `RETRASO_IMPOSIBLE_S` (2 h) del horario de su fecha de
  servicio, o con el retraso de Dbus si queda fuera del trazado, no sale en `datos()`, `buses_por_viaje` (feed y
  heredados) ni `detalle_parada`. `previsto.recoger` tira las previsiones de más de 2 h salvo que el módulo del
  operador declare `MAX_RETRASO_S` (Renfe y Euskotren: `None`). `operadores/dbus/backend/tiempo_real.py` es del
  investigador: el límite de Dbus vive en `previsto`, no allí.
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
- **La fecha de fin del GTFS no basta (#520)**: Euskotren llegaba al 31/01 sin un tren de L–V en enero; el hueco solo
  se ve por línea y tipo de día, filtrando por paradas en la zona (su tranvía de Bilbao seguía) y con regularidad
  (2 días en 2 semanas) para no avisar de un servicio especial de un día.
- **Horas de una parada cerca de medianoche**: probar 23:55, 00:03 y 03:00 de sábado, domingo y vísperas de festivo
  comparando mapa e «Ir» con lo que circula (`test_medianoche.py`, #480); la API de «Ir» da 86400 + s («24:21»).
- **Memoria del planificador**: 1 GiB de límite, ~340 MB en uso (13/12). pyosmium `with_locations` suma 290–390 MB
  de pico e `IdFilter` con ids de nodo reserva **1,3 GB**: leer las vías y luego los nodos en Python
  (`osm.ubicaciones`, ~30 s, 100–150 MB por capa) y nunca IdFilter (#226, #241).
- **Límites municipales**: anillos par/impar en orden de miembros (`osm.anillos`, #241). **Python en la API** comparte el GIL; sin `TagFilter` previo, el millón de vías a Python tarda 25 s, no 2 (#226).
  Lo que se calcula por petición dentro de `Motor.lock` limita las peticiones/s del mapa: medirlo con hilos (#337).
- **Geofabrik**: «latest» redirige (307) solo dentro de `download.geofabrik.de`; md5 cambiante: se reintenta (6 h
  entre capas, 60 y 300 s entre descargas; #226). Cambiar la consulta de una capa cambia su `ARCHIVO` (#222).
- **Antes de arreglar o encender, mirar qué código corre en producción** (#240, #350).

## Pruebas
- PBF de prueba: `osmium.SimpleWriter` en un temporal; descarga con un `abrir` falso con su md5 (`test_osm.py`, #226).
- Permiso negativo de una capa: listar el temporal tras generar (solo `osm/`, `vias/`, `bici/`; cwd vacío; #226).
- «Falla antes»: solo pruebas nuevas que fallen por aserción, `ImportError` o `AttributeError` de un módulo o una
  clase (de una instancia no vale: `Clase.metodo(obj)`, #520; `TypeError` tampoco, #226). Un módulo nuevo se importa
  dentro de la prueba (#494); un `HTTPError` se convierte en `self.fail` (`_sin_fallo`, #314).
- «Sin la opción, igual que hoy»: comparar byte a byte el JSON de `datos()` de main y de la rama (#326). Motor sin
  construirlo: `object.__new__(Motor)` con lo justo (`test_plan_dibujo_mapa.py`).

## Errores que no se repiten
- **Un campo vacío nunca es 0** (#524): Renfe dejó de publicar `delay` (solo `arrival.time` de una estación) y
  `int(retraso or 0)` convirtió el vacío en «En hora» para todos los trenes. Sin dato, `None` hasta el final
  (`previsto.aplicar` y `/vehiculos`); el retraso sale de la hora publicada menos la programada (`_retraso_por_hora`).
  Al leer un feed de terceros, contar cada día cuántas filas traen cada campo: un formato puede cambiar sin aviso.
- **Los Motor de prueba hechos con `__new__` no tienen todos los atributos** (#515): `test_viaje_anterior` (del
  investigador) no pone `retrasos`; un método nuevo llamado desde `buses_por_viaje` lo tolera con `getattr`.
- **El servidor ve un GPS hasta `--intervalo` s después de recibirlo** (revisor de #337): el dibujo se ancla a
  `visto` (primera petición que lo ve), no a `recibido`. Prueba: GPS visto 20 s tarde (`test_plan_dibujo_mapa`).
- **Una prueba que no falla al quitar el argumento no cubre la interfaz** (revisor de #378): cada argumento nuevo
  hacia `dibujo` lleva una prueba de comportamiento comprobada quitándolo en local (45 s con él, 63 s sin él).
- **Los datos abiertos oficiales traen huecos** (revisor de #495): el JSON de festivos de Euskadi 2027 omitía el 1/11
  (fiesta nacional fija). Contrastar con la ley (12 fiestas al año, RD 2001/1983 art. 45) y fijar el número por año.
