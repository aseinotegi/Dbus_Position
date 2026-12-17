# Cuaderno de backend-datos

Ingesta, tiempo real, persistencia y capas de OpenStreetMap. Máximo 80 líneas; lo viejo se borra. Cada línea con su PR
o issue.

## Qué cambió y por qué
- **Capas de OSM sin Overpass (#226)**: vías (`/api/v1/vias`) y bidegorris (`/api/v1/bidegorris`) salen del extracto
  semanal del País Vasco de Geofabrik (`planificador/osm.py`), no de Overpass (nos vetó la IP; decisión del director
  del 13/12/2026). Contrato igual; se añade `datos_osm_utc` (fecha de los datos del extracto) junto a `generado_utc`.
- **Un solo extracto (#241)**: `Servicio.extracto` (`datos/osm/`) para callejero y capas, bajo `osm.UNA_A_LA_VEZ`;
  `/api/v1/estado` da en `osm` fechas y `ultimo_error` de cada uno.
- **Saneado de trazados (#220, PR #222)**: `red_multimodal/saneado.py` quita los desvíos a vía vieja de los trazados GTFS
  de Euskotren; `red.VERSION` 5. Si otro PR sube `red.VERSION`, al fusionar el segundo se sube una más.
- **Trenes sin espuelas ni quiebros (#240)**: espuelas cortas y giros > 90° fuera; estación a ≤ 15 m. `red.VERSION` 6.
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
- **Interruptor por entorno (orden #350)**: `--plan-dibujo` toma su valor por defecto de `MAPA_PLAN_DIBUJO` (solo
  «1», «si», «sí», «true» encienden; un valor raro deja apagado y avisa). Apagar = variable a 0 y
  `docker compose up -d dbus-mapa`. `dbus-simulacion` hereda el `environment` de `dbus-mapa` (`extends`): el compose
  la apaga a propósito. Los semáforos se leen **una vez** por proceso (`tiempos_de_tramo._SEMAFOROS`, también la
  lista vacía si falta el fichero): tras generar `semaforos.json`, reiniciar el mapa.

## Trampas de la zona
- **Memoria del planificador**: 1 GiB de límite y ~340 MB en uso (13/12). La caché de ubicaciones de pyosmium
  (`with_locations`, `with_areas`) suma 290–390 MB de pico con el extracto; `osmium.filter.IdFilter` con ids de
  nodo (hasta ~14.000 millones) reserva un conjunto denso de **1,3 GB**, y con los 1.828 tramos de los límites
  municipales (ids de vía) subía el callejero a 411 MB. Leer las vías, luego los nodos en Python (`osm.ubicaciones`,
  ~30 s; 100–150 MB de pico por capa con la capa hecha; callejero 382 → 231 MB) y nunca IdFilter (#226, #241).
- **Límites con papeles que no cuadran**: Zaldibia tiene como `inner` tramos que son su contorno y Aia un enclave de
  Zarautz. Usar todos los anillos y contar par/impar; unir tramos siguiendo el orden de miembros y prefiriendo el que
  cierra (`osm.anillos`); cuatro tramos se juntan en un punto entre Ataun y Zaldibia (#241).
- **Python en el proceso de la API** comparte el GIL (bucles largos solo semanales); sin `TagFilter` previo, el millón
  de vías a Python tarda 25 s en vez de 2 (#226). Lo que se calcula por petición dentro de `Motor.lock` limita las
  peticiones/s de todo el mapa: medirlo con hilos (#337).
- **Geofabrik**: la ruta del País Vasco es `europe/spain/pais-vasco/pais-vasco-latest.osm.pbf` (la antigua sin
  subcarpeta da 301) y «latest» redirige (307) al fichero del día: aceptar redirecciones **solo** dentro de
  `download.geofabrik.de`. El md5 de «latest» puede cambiar entre bajar el md5 y el fichero: se reintenta (#226).
- **Reintentos sin espera**: una capa que falla relanzaba la generación con cada petición. Ahora `ESPERA_FALLO_S`
  (6 h) entre generaciones fallidas y esperas de 60 s y 300 s entre intentos de una descarga (#226, Q36).
- **Cambiar la consulta de una capa** cambia su fichero (`ARCHIVO`): si no, la guardada no se renueva hasta pasar sus
  7 días (#222). Cambiar solo la fuente sin cambiar el contenido (#226) no lo necesita.
- **Antes de arreglar o encender, mirar qué código corre en producción**: no tenía #222 (#240); #337/#338 se fusionaron
  tras el despliegue de las 04:00 y encender hoy pide despliegue manual (#350).
- **Cortes de trazado**: el que menos puntos quita y 15 m como mucho por estación; «el que más quita» se llevaba vía
  buena (Zaldibar, Amara). Retrocesos: si salen en los dos sentidos es la curva real, no un defecto (#240).

## Pruebas
- PBF de prueba: `osmium.SimpleWriter` en un temporal (nodos, vías, relación del límite); la descarga con un `abrir`
  falso que sirve el cuerpo y su md5. Nada en el árbol ni en la red (`tests/plataforma/test_osm.py`, #226).
- Permiso negativo de una capa: recorrer todo el directorio temporal tras generar y comparar la lista de ficheros
  (solo `osm/`, `vias/`, `bici/`; `red/gtfs/` intacto; cwd vacío) (#226).
- «Falla antes del arreglo»: cambiar la firma de una clase hace que las pruebas *adaptadas* fallen con `TypeError`, que
  el workflow no admite; a la rama `*/prueba-*` van solo las pruebas nuevas (#226).
- Retroceso de un tren estimado: `vehiculos.Geometria` refrescada cada 30 s desde cualquier instante, sobre una vía
  sintética recta (x no baja). Las pruebas que solo comprueban lo que no cambia pasan en main: no van a la rama
  `*/prueba-*` (#240).
- «Falla antes del arreglo» no admite un `HTTPError`/`URLError` sin capturar como fallo: envolver la llamada y
  convertirlo en `self.fail` (`_sin_fallo` en `test_moveuskadi_publica.py`, #314).
- «Sin la opción, igual que hoy»: además de la prueba, comparar byte a byte el JSON de `datos()` de main y de la rama
  con el mismo escenario (guion en el scratchpad, 27 peticiones, #326). Pruebas del Motor sin construirlo:
  `object.__new__(Motor)` con lo justo y la fusión a mano (`test_plan_dibujo_mapa.py`).

## Errores que no se repiten
- **El servidor ve un GPS hasta `--intervalo` s después de recibirlo** (revisor de #337): anclar el dibujo nuevo a
  `recibido` lo dejaba por detrás de lo que el navegador ya había seguido y el bus esperaba a media calle con cada
  GPS. Se ancla a `visto` (primera petición que lo ve). Prueba: GPS visto 20 s tarde (`test_plan_dibujo_mapa`).
- Comparar el resultado nuevo con el de antes entrada a entrada con el extracto real (callejero: 14.327 iguales salvo 2,
  #241); así salieron los límites mal unidos.
- Límite por IP del mapa: pensar en varias personas tras una IP (jurado, oficina). Medir la sesión real (abrir = 52
  peticiones en 10 s + fondo) y subir la ráfaga, no el ritmo sostenido; `test_limite_misma_ip.py` (#318).
