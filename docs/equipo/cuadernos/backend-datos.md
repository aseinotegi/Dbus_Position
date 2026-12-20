# Cuaderno de backend-datos

Ingesta, tiempo real, persistencia y capas de OpenStreetMap. Máximo 80 líneas; lo viejo se borra. Cada línea con su PR
o issue.

## Qué cambió y por qué
- **Capas de OSM sin Overpass (#226)**: vías (`/api/v1/vias`) y bidegorris (`/api/v1/bidegorris`) salen del extracto
  semanal del País Vasco de Geofabrik (`planificador/osm.py`), no de Overpass (nos vetó la IP; decisión del director
  del 13/12/2026). Contrato igual; se añade `datos_osm_utc` (fecha de los datos del extracto) junto a `generado_utc`.
- **Un solo extracto (#241)**: `Servicio.extracto` (`datos/osm/`) para callejero y capas, bajo `osm.UNA_A_LA_VEZ`;
  `/api/v1/estado` da en `osm` fechas y `ultimo_error` de cada uno.
- **Trazados de tren (#220, #240)**: `red_multimodal/saneado.py` quita desvíos a vía vieja, espuelas y giros > 90°;
  `red.VERSION` 6. Si dos PR suben `red.VERSION`, al fusionar el segundo se sube una más.
- **Nombre hacia fuera en un sitio (#276)**: `plataforma/comun/identidad.py` (nombre, web, `USER_AGENT`, contacto).
  Toda petición nueva a terceros lo importa de ahí; los User-Agent de `despliegue/` y `vigilancia/` son de operacion.
- **Moveuskadi con respaldo por la pública (#314)**: toda descarga de la ruta directa del almacén S3
  (`PREFIJO_DIRECTO`) pasa por `catalogo.abrir`: con 403 (S3 da 403, no 404, si no existe), 404 o error de red
  reintenta **una vez** por `PREFIJO_PUBLICO` (que redirige) con las mismas cabeceras e imprime el fallo y la URL
  final (`geturl`). La usan el índice, `recolector.descargar_condicional` y `moveuskadi.descargar` (fuentes de
  Dbus, GTFS estático, captura). La clave del feed sigue siendo la URL directa (idempotencia). 304 y 5xx no.
  Una descarga nueva de Moveuskadi va por `catalogo.abrir` con el `urlopen` de su módulo (las pruebas lo parchean).
- **Plan del navegador en `/api/datos` (#326, orden #334)**: con `--plan-dibujo` (apagado por defecto) `via.m` sale
  de `Predictor.dibujo(..., marcha=True)` (zona del investigador: no se copia) y `via.plan` lleva 31 metros a 1 s.
  Un dibujo por vehículo y GPS en `Motor.dibujos` (LRU, `MAX_DIBUJOS`, se olvidan con la fusión); respuesta
  guardada 1 s con `plan.edad_s` (de ~20 a ~106 peticiones/s con 150 buses). Contrato en el README de Dbus.
- **Interruptor por entorno (orden #350)**: `MAPA_PLAN_DIBUJO` («1», «si», «sí», «true»; lo raro apaga y avisa).
  `dbus-simulacion` hereda el entorno de `dbus-mapa` y el compose la apaga. Semáforos leídos una vez por proceso.
- **Medianoche (#479)**: Dbus pone los búhos en el servicio del día siguiente (B3 00:21 del sábado noche = domingo) y
  escribe «00:00:00», no «24:00», el último viaje que arranca a medianoche (9 a Okendo del sábado). `salidas` mira
  ayer, hoy y mañana; los viajes que arrancan antes de las 00:01 van +24 h en `GtfsEstatico` y en la red
  (`red.MEDIANOCHE_AL_FINAL`, solo Dbus; `red.VERSION` 7). Otros operadores también arrancan a las 00:00: sin mirar.
- **Plan v2 (#358, orden #371)**: `MAPA_PLAN_V2` = `abc`/`V1`/`V2`/`V3` (`VARIANTES_P3`), solo con el plan encendido;
  vacía, «0» u otro valor = byte a byte lo de antes. `_dibujo_v2`: `espera_desde` en el mismo viaje y `arranque`
  encadenado en otro viaje (hueco ≤ 900 s desde el último uso del dibujo; `rec` guardado con él). Banco con
  `Motor.datos()` real y una mañana de `exp_investigacion` (guion en el scratchpad, `DATABASE_URL` sin imprimirla).

## Trampas de la zona
- **Horas de una parada cerca de medianoche**: probar 23:55, 00:03 y 03:00 de sábado, domingo y vísperas de festivo
  comparando mapa e «Ir» con lo que circula (`test_medianoche.py`, #480); la API de «Ir» da 86400 + s («24:21»).
- **Memoria del planificador**: 1 GiB de límite y ~340 MB en uso (13/12). La caché de ubicaciones de pyosmium
  (`with_locations`, `with_areas`) suma 290–390 MB de pico con el extracto; `osmium.filter.IdFilter` con ids de
  nodo (hasta ~14.000 millones) reserva un conjunto denso de **1,3 GB**, y con los 1.828 tramos de los límites
  municipales (ids de vía) subía el callejero a 411 MB. Leer las vías, luego los nodos en Python (`osm.ubicaciones`,
  ~30 s; 100–150 MB de pico por capa con la capa hecha; callejero 382 → 231 MB) y nunca IdFilter (#226, #241).
- **Límites municipales**: `inner` que son contorno (Zaldibia), enclaves (Aia): todos los anillos, par/impar, y unir
  tramos en el orden de miembros prefiriendo el que cierra (`osm.anillos`, #241).
- **Python en el proceso de la API** comparte el GIL (bucles largos solo semanales); sin `TagFilter` previo, el millón
  de vías a Python tarda 25 s en vez de 2 (#226). Lo que se calcula por petición dentro de `Motor.lock` limita las
  peticiones/s de todo el mapa: medirlo con hilos (#337).
- **Geofabrik**: `europe/spain/pais-vasco/pais-vasco-latest.osm.pbf`; «latest» redirige (307): solo dentro de
  `download.geofabrik.de`. El md5 puede cambiar entre bajarlo y bajar el fichero: se reintenta (#226).
- **Reintentos**: 6 h entre capas fallidas; 60 y 300 s entre descargas (#226). Cambiar la consulta de una capa
  cambia su `ARCHIVO` (#222). Comparar con el extracto real entrada a entrada (#241).
- **Antes de arreglar o encender, mirar qué código corre en producción**: no tenía #222 (#240); #337/#338 se fusionaron
  tras el despliegue de las 04:00 y encender hoy pide despliegue manual (#350).
- **Cortes de trazado**: el que menos puntos quita, ≤ 15 m por estación; retroceso en los dos sentidos = curva (#240).

## Pruebas
- PBF de prueba: `osmium.SimpleWriter` en un temporal; descarga con un `abrir` falso con su md5 (`test_osm.py`, #226).
- Permiso negativo de una capa: listar el temporal tras generar (solo `osm/`, `vias/`, `bici/`; cwd vacío; #226).
- «Falla antes del arreglo»: cambiar la firma de una clase hace que las pruebas *adaptadas* fallen con `TypeError`, que
  el workflow no admite; a la rama `*/prueba-*` van solo las pruebas nuevas (#226).
- Las pruebas que solo comprueban lo que no cambia pasan en main: no van a la rama `*/prueba-*` (#240).
- Encadenar viajes en una prueba: dos recorridos (el segundo sale de donde acaba el primero). En una recta compartida
  `arranque_encadenado` toma el vértice más temprano a ≤ 150 m, hasta 150 m por detrás (#358). Una prueba que recorre
  `VARIANTES_P3` no fija el comportamiento de todas: la cota sale del campo de la variante (`getattr`, W salta ≤ 200 m).
- «Falla antes del arreglo» no admite un `HTTPError`/`URLError` sin capturar como fallo: envolver la llamada y
  convertirlo en `self.fail` (`_sin_fallo` en `test_moveuskadi_publica.py`, #314).
- «Sin la opción, igual que hoy»: además de la prueba, comparar byte a byte el JSON de `datos()` de main y de la rama
  con el mismo escenario (guion en el scratchpad, 27 peticiones, #326). Pruebas del Motor sin construirlo:
  `object.__new__(Motor)` con lo justo y la fusión a mano (`test_plan_dibujo_mapa.py`).

## Errores que no se repiten
- **El servidor ve un GPS hasta `--intervalo` s después de recibirlo** (revisor de #337): anclar el dibujo nuevo a
  `recibido` lo dejaba por detrás de lo que el navegador ya había seguido y el bus esperaba a media calle con cada
  GPS. Se ancla a `visto` (primera petición que lo ve). Prueba: GPS visto 20 s tarde (`test_plan_dibujo_mapa`).
- **Una prueba que no falla al quitar el argumento no cubre la interfaz** (revisor de #378): `espera_desde` pasaba sin
  prueba porque solo apuntaba `ajustes`. Cada argumento nuevo hacia `dibujo` lleva una prueba de comportamiento que
  se comprueba quitándolo en local (espera en semáforo con GPS a mitad: 45 s con él, 63 s sin él).
- Límite por IP: varias personas tras una IP; subir la ráfaga (abrir = 52 peticiones en 10 s), no el ritmo (#318).
