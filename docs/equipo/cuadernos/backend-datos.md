# Cuaderno de backend-datos

Ingesta, tiempo real, persistencia y capas de OpenStreetMap. Máximo 80 líneas; lo viejo se borra. Cada línea con su PR
o issue.

## Qué cambió y por qué
- **Capas de OSM sin Overpass (#226)**: vías (`/api/v1/vias`) y bidegorris (`/api/v1/bidegorris`) salen del extracto
  semanal del País Vasco de Geofabrik (`planificador/osm.py`), no de Overpass (nos vetó la IP; decisión del director
  del 13/12/2026). Contrato igual; se añade `datos_osm_utc` (fecha de los datos del extracto) junto a `generado_utc`.
- **Un solo extracto para capas y callejero (#241)**: `Servicio.extracto` (`datos/osm/`) lo usan el callejero y, desde
  `crear_app`, las dos capas, todo bajo `osm.UNA_A_LA_VEZ`. El callejero ya no baja su copia (ruta antigua, sin md5).
  `/api/v1/estado` da en `osm` las fechas y el `ultimo_error` de vías, bidegorris y callejero (aditivo).
- **Capa de vías por el rectángulo de la red (#220, PR #222)**: `vias-2.geojson`; `vias.geojson` (la de Overpass del
  7/12) se sirve solo mientras no existe la nueva (`CapaOSM(anterior=…)`): mejor la vieja que un 503.
- **Saneado de trazados (#220, PR #222)**: `red_multimodal/saneado.py` quita los desvíos a vía vieja de los trazados GTFS
  de Euskotren; `red.VERSION` 5. Si otro PR sube `red.VERSION`, al fusionar el segundo se sube una más.
- **Trenes sin espuelas ni quiebros (#240)**: en los trazados de tren y metro (solo esos: un bus sí da la vuelta) el
  saneado quita además las espuelas cortas (Amara: salto de 130–160 m a la playa vieja y vuelta) y los vértices con giro
  de más de 90°; ninguna estación se aleja más de 15 m. `red.VERSION` 6. El túnel viejo de Lugaritz ya lo quitaba #222:
  lo que vio el revisor era producción sin #222 desplegado.

- **Nombre hacia fuera en un sitio (#276)**: `plataforma/comun/identidad.py` (nombre, web, `USER_AGENT`, contacto de
  la documentación). Toda petición nueva a terceros lo importa de ahí, no de `ingesta.moveuskadi` (el planificador ya
  lo hacía y era un acoplamiento). Sin versión: la de la app solo está en el CHANGELOG. Los User-Agent de
  `despliegue/` y `vigilancia/` son de operacion.

## Trampas de la zona
- **Memoria del planificador**: 1 GiB de límite y ~340 MB en uso (13/12). La caché de ubicaciones de pyosmium
  (`with_locations`, `with_areas`) suma 290–390 MB de pico con el extracto; `osmium.filter.IdFilter` con ids de
  nodo (hasta ~14.000 millones) reserva un conjunto denso de **1,3 GB**, y con los 1.828 tramos de los límites
  municipales (ids de vía) subía el callejero a 411 MB. Leer las vías, luego los nodos en Python (`osm.ubicaciones`,
  ~30 s; 100–150 MB de pico por capa con la capa hecha; callejero 382 → 231 MB) y nunca IdFilter (#226, #241).
- **Guardar solo las etiquetas útiles** (`callejero._utiles`): ~135.000 objetos con nombre en dicts completos pesan (#241).
- **Límites con papeles que no cuadran**: Zaldibia tiene como `inner` tramos que son su contorno y Aia un enclave de
  Zarautz. Usar todos los anillos y contar par/impar; unir tramos siguiendo el orden de miembros y prefiriendo el que
  cierra (`osm.anillos`); cuatro tramos se juntan en un punto entre Ataun y Zaldibia (#241).
- **Python dentro del proceso de la API**: un bucle de 30 s en segundo plano comparte el GIL con las peticiones;
  aceptable una vez por semana, no para algo frecuente (#226).
- **Filtros de pyosmium en C++**: sin `TagFilter` previo, pasar el millón de vías a Python tarda 25 s en vez de 2 (#226).
- **Geofabrik**: la ruta del País Vasco es `europe/spain/pais-vasco/pais-vasco-latest.osm.pbf` (la antigua sin
  subcarpeta da 301) y «latest» redirige (307) al fichero del día: aceptar redirecciones **solo** dentro de
  `download.geofabrik.de`. El md5 de «latest» puede cambiar entre bajar el md5 y el fichero: se reintenta (#226).
- **El extracto llega hasta 1,66° O**: cubre Hendaia. Fuera de él (Bizkaia más allá de Traña, Navarra) no hay datos (#226).
- **Reintentos sin espera**: una capa que falla relanzaba la generación con cada petición. Ahora `ESPERA_FALLO_S`
  (6 h) entre generaciones fallidas y esperas de 60 s y 300 s entre intentos de una descarga (#226, Q36).
- **Cambiar la consulta de una capa** cambia su fichero (`ARCHIVO`): si no, la guardada no se renueva hasta pasar sus
  7 días (#222). Cambiar solo la fuente sin cambiar el contenido (#226) no lo necesita.
- **Trazados GTFS**: `red['trazados']` es `shapes.txt` tal cual (redondeo 1e-5), no el aligerado de
  `/api/plan/lineas` (#222).

- **Antes de arreglar, mirar qué código corre en producción**: #240 describía el túnel viejo «en los trazados
  saneados», pero producción aún no tenía #222 (fusionado de día, se despliega de noche). `/api/v1/linea` de
  producción (192.168.1.144:8004) da el trazado aligerado a 400 puntos: los índices no son los de `shapes.txt` (#240).
- **Cortes de trazado**: con dos cortes posibles, «el que más recorrido quita» se llevaba vía buena (Zaldibar) y el
  umbral de 150 m de las estaciones dejaba quitar el punto de Amara. Para cortes pequeños: el que menos puntos quita
  y 15 m como mucho para cada estación (#240).
- **Coste del saneado**: `aceptable` medía la distancia de cada estación a todo el trazado dos veces por corte (6 s
  en Euskotren); basta con encontrar un segmento a menos de 150 m (`_cerca`) (#240).
- **Medir retrocesos**: el avance hacia la siguiente estación en línea recta da falsos positivos en curvas reales
  (Deba–Mendaro, Ermua): si sale igual en los dos sentidos es la vía; los defectos salen en uno (#240).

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

## Errores que no se repiten
- Comparar el resultado nuevo con el de antes entrada a entrada con el extracto real (callejero: 14.327 iguales salvo 2,
  #241); así salieron los límites mal unidos.
- Límite por IP del mapa: pensar en varias personas tras una IP (jurado, oficina). Medir la sesión real (abrir = 52
  peticiones en 10 s + fondo) y subir la ráfaga, no el ritmo sostenido; `test_limite_misma_ip.py` (#318).
