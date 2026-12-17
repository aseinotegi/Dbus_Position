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
- **Saneado de trazados (#220, PR #222)**: `red_multimodal/saneado.py` quita los desvíos a vía vieja de los trazados GTFS
  de Euskotren; `red.VERSION` 5. Si otro PR sube `red.VERSION`, al fusionar el segundo se sube una más.
- **Trenes sin espuelas ni quiebros (#240)**: en tren y metro el saneado quita espuelas cortas y giros de más de 90°;
  ninguna estación se aleja más de 15 m. `red.VERSION` 6.

- **Nombre hacia fuera en un sitio (#276)**: `plataforma/comun/identidad.py` (nombre, web, `USER_AGENT`, contacto de
  la documentación). Toda petición nueva a terceros lo importa de ahí, no de `ingesta.moveuskadi` (el planificador ya
  lo hacía y era un acoplamiento). Sin versión: la de la app solo está en el CHANGELOG. Los User-Agent de
  `despliegue/` y `vigilancia/` son de operacion.

- **Moveuskadi con respaldo por la pública (#314)**: toda descarga de la ruta directa del almacén S3
  (`PREFIJO_DIRECTO`) pasa por `catalogo.abrir`: con 403 (S3 da 403, no 404, si no existe), 404 o error de red
  reintenta **una vez** por `PREFIJO_PUBLICO` (que redirige) con las mismas cabeceras e imprime el fallo y la URL
  final (`geturl`). La usan el índice, `recolector.descargar_condicional` y `moveuskadi.descargar` (fuentes de
  Dbus, GTFS estático, captura). La clave del feed sigue siendo la URL directa (idempotencia). 304 y 5xx no.
  Una descarga nueva de Moveuskadi debe ir por `catalogo.abrir`, pasando el `urlopen` de su módulo (las pruebas lo
  parchean por módulo).

## Trampas de la zona
- **Memoria del planificador**: 1 GiB de límite y ~340 MB en uso (13/12). La caché de ubicaciones de pyosmium
  (`with_locations`, `with_areas`) suma 290–390 MB de pico con el extracto; `osmium.filter.IdFilter` con ids de
  nodo (hasta ~14.000 millones) reserva un conjunto denso de **1,3 GB**, y con los 1.828 tramos de los límites
  municipales (ids de vía) subía el callejero a 411 MB. Leer las vías, luego los nodos en Python (`osm.ubicaciones`,
  ~30 s; 100–150 MB de pico por capa con la capa hecha; callejero 382 → 231 MB) y nunca IdFilter (#226, #241).
- **Límites con papeles que no cuadran**: Zaldibia tiene como `inner` tramos que son su contorno y Aia un enclave de
  Zarautz. Usar todos los anillos y contar par/impar; unir tramos siguiendo el orden de miembros y prefiriendo el que
  cierra (`osm.anillos`); cuatro tramos se juntan en un punto entre Ataun y Zaldibia (#241).
- **Python en el proceso de la API** comparte el GIL: un bucle de 30 s, solo semanal (#226).
- **Filtros de pyosmium en C++**: sin `TagFilter` previo, pasar el millón de vías a Python tarda 25 s en vez de 2 (#226).
- **Geofabrik**: la ruta del País Vasco es `europe/spain/pais-vasco/pais-vasco-latest.osm.pbf` (la antigua sin
  subcarpeta da 301) y «latest» redirige (307) al fichero del día: aceptar redirecciones **solo** dentro de
  `download.geofabrik.de`. El md5 de «latest» puede cambiar entre bajar el md5 y el fichero: se reintenta (#226).
- **Reintentos**: `ESPERA_FALLO_S` (6 h) entre generaciones fallidas, 60 y 300 s entre intentos (#226, Q36).
- **Cambiar la consulta de una capa** cambia su `ARCHIVO`, o la guardada no se renueva en 7 días (#222).
- **Paradas sobre el trazado (`Recorrido.__init__`, #326)**: la pasada como siempre (con la posición sin ajustar) y
  luego se sigue el trazado mientras se acerca a la parada. Antes quedaba el final de un tramo anterior (mediana 18 m antes, 26 % a > 30 m). Medir con el GTFS
  público de Dbus antes y después. **`situar(…, parada_ref)` usa la parada como pista** (y producción siempre la
  pasa): todo efecto sobre buses se mide con ella, no sin ella (revisor, PR #343).

- **Antes de arreglar, mirar qué código corre en producción**: #240 describía el túnel viejo «en los trazados
  saneados», pero producción aún no tenía #222 (fusionado de día, se despliega de noche). `/api/v1/linea` de
  producción (192.168.1.144:8004) da el trazado aligerado a 400 puntos: los índices no son los de `shapes.txt` (#240).
- **Cortes de trazado**: con dos cortes posibles, «el que más recorrido quita» se llevaba vía buena (Zaldibar) y el
  umbral de 150 m de las estaciones dejaba quitar el punto de Amara. Para cortes pequeños: el que menos puntos quita
  y 15 m como mucho para cada estación (#240).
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

- «Falla antes del arreglo» no admite un `HTTPError`/`URLError` sin capturar como fallo: envolver la llamada y
  convertirlo en `self.fail` (`_sin_fallo` en `test_moveuskadi_publica.py`, #314).

## Errores que no se repiten
- Comparar el resultado nuevo con el de antes entrada a entrada con el extracto real (callejero: 14.327 iguales salvo 2,
  #241); así salieron los límites mal unidos.
- Límite por IP del mapa: pensar en varias personas tras una IP (jurado, oficina). Medir la sesión real (abrir = 52
  peticiones en 10 s + fondo) y subir la ráfaga, no el ritmo sostenido; `test_limite_misma_ip.py` (#318).
