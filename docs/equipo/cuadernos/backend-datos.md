# Cuaderno de backend-datos

Ingesta, tiempo real, persistencia y capas de OpenStreetMap. Máximo 80 líneas; lo viejo se borra. Cada línea con su PR
o issue.

## Qué cambió y por qué
- **Capas de OSM sin Overpass (#226)**: vías (`/api/v1/vias`) y bidegorris (`/api/v1/bidegorris`) salen del extracto
  semanal del País Vasco de Geofabrik (`planificador/osm.py`), no de Overpass (nos vetó la IP; decisión del director
  del 13/12/2026). Contrato igual; se añade `datos_osm_utc` (fecha de los datos del extracto) junto a `generado_utc`.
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
- **Interruptor por entorno (orden #350)**: `--plan-dibujo` toma su defecto de `MAPA_PLAN_DIBUJO` («1», «si», «sí»,
  «true»; otro valor apaga y avisa). `dbus-simulacion` hereda el `environment` de `dbus-mapa` (`extends`). Los
  semáforos se leen una vez por proceso: tras generar `semaforos.json`, reiniciar el mapa.
- **Plan v2 (#358, orden #371)**: `MAPA_PLAN_V2` = `abc`/`V1`/`V2`/`V3` (`VARIANTES_P3`), solo con el plan encendido;
  vacía, «0» u otro valor = byte a byte lo de antes. `_dibujo_v2`: `espera_desde` en el mismo viaje y `arranque`
  encadenado en otro viaje (hueco ≤ 900 s desde el último uso del dibujo; `rec` guardado con él). Banco con
  `Motor.datos()` real y una mañana de `exp_investigacion` (guion en el scratchpad, `DATABASE_URL` sin imprimirla).
- **Festivos (#494)**: «qué service_id circulan un día» sale **solo** de `festivos.servicios_del_dia`
  (`red_de_transporte/festivos.py`), que usan `red_multimodal/gtfs.py` (red de «Ir», horarios, fichas) y
  `GtfsEstatico` (llegadas de Dbus). Festivo oficial sin marcar por el operador → servicio de domingo y
  `servicio_estimado: "festivo"` en `/linea` y `/horario` (solo ese día; `/parada` y `/planificar`, pendientes).
  Lista de festivos: datos abiertos del calendario laboral de Euskadi (CAE + Gipuzkoa); 2028 hay que añadirlo.
  Cambiar la regla de servicio sube `red.VERSION` (y `horarios.VERSION`): las redes guardadas de 7 días se rehacen.

## Trampas de la zona
- **«Marcar un día» no es solo calendar_dates (#494)**: Renfe Cercanías no trae calendar_dates y publica cada fecha
  como un servicio de un día en calendar.txt (20261225-20261225); sin contarlo, el 25/12 se quedaba sin trenes. Un
  servicio que solo *empieza* ese día no cuenta (un GTFS nuevo puede arrancar el 1/1). Antes de cambiar una regla
  de calendario, pasarla por los GTFS reales de Moveuskadi (guion de vigencia en el PR #494).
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
- **Antes de arreglar o encender, mirar qué código corre en producción** (#240, #350). Cortes de trazado: el que menos
  puntos quita, ≤ 15 m por estación; retroceso en los dos sentidos = curva (#240).

## Pruebas
- PBF de prueba: `osmium.SimpleWriter` en un temporal; descarga con un `abrir` falso con su md5 (`test_osm.py`, #226).
- Permiso negativo de una capa: listar el temporal tras generar (solo `osm/`, `vias/`, `bici/`; cwd vacío; #226).
- «Falla antes»: a la rama `*/prueba-*` solo pruebas nuevas que fallen (una adaptada a otra firma da `TypeError`, que
  no vale; las que solo guardan lo que no cambia pasan en main y se quedan fuera; #226, #240). Un módulo nuevo se
  importa dentro de su prueba, no arriba: así las de la API fallan por aserción, no todas por `ImportError` (#494).
- Encadenar viajes: dos recorridos, el segundo desde donde acaba el primero; en recta compartida `arranque_encadenado`
  toma el vértice más temprano a ≤ 150 m (#358). La cota de cada variante sale de su campo (`getattr`).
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
- **Los datos abiertos oficiales traen huecos** (revisor de #495): el JSON de festivos de Euskadi 2027 omitía el 1/11
  (fiesta nacional fija). Contrastar con la ley (12 fiestas al año, RD 2001/1983 art. 45) y fijar el número por año.
