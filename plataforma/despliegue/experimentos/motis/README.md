# MOTIS: segunda opinión de «Ir» (#492)

Herramienta de **pruebas**, fuera de la aplicación: nadie que use Garaiz pasa por MOTIS. Pasa cientos de viajes por
«Ir» y por MOTIS y da la lista de los que discrepan mucho. Esa lista dice dónde mirar; MOTIS no es el juez.

- **Versión**: MOTIS v2.11.4 `linux-arm64`, de la publicación oficial
  <https://github.com/motis-project/motis/releases/tag/v2.11.4>, con sha256
  `76f41df5bb4db14ccd163dad0a23dd85bebbb9f21a9736834e9b3d4201080f3b` (comprobado por `motis.sh instalar`).
  Licencia MIT.
- **Dónde**: en la Raspberry, como usuario `equipo`. El binario y los datos están en `~/.local/share/garaiz-motis/`,
  nunca en el repositorio. No toca producción ni su Compose.
- **Límites**: unidad transitoria de systemd de usuario con `MemoryMax=2G`, sin swap y con `Nice=19`. Escucha solo
  en `127.0.0.1:8093`. No hay servicio permanente: se enciende para las pruebas y se apaga al acabar.

## Uso

```sh
M=plataforma/despliegue/experimentos/motis
sh $M/motis.sh instalar          # una vez: baja la versión fija y comprueba el sha256
sh $M/motis.sh preparar          # GTFS y OSM de hoy, de las mismas fuentes que «Ir», recortados a su zona
sh $M/motis.sh importar          # unos 35 s y menos de 1 GB en la Raspberry
sh $M/motis.sh encender
python3 -m plataforma.despliegue.experimentos.motis.muestra aleatoria --paradas paradas.json > viajes.csv
python3 -m plataforma.despliegue.experimentos.motis.comparar viajes.csv --ir http://<planificador>:8004 --salida informe
sh $M/motis.sh apagar
```

`paradas.json` es la respuesta de `/api/v1/paradas` de «Ir» (de ahí salen los puntos y la comarca de cada parada).
Los días de la muestra se calculan desde `--desde` (hoy por defecto): los dos próximos laborables, el próximo sábado
y el próximo domingo, y un festivo si lo hay. Con `--gtfs <zip de Dbus>` los festivos se reconocen con el calendario
de la red (`red_de_transporte.calendario`).
`muestra.py` también convierte la batería de #227 (`referencia`) y las listas `n|hora|origen|lat,lon|destino|lat,lon`
(`tuberias`).

**Lista de viajes**: CSV o JSON con `origen_lat, origen_lon, destino_lat, destino_lon, fecha (AAAA-MM-DD), hora
(HH:MM), modo (salir|llegar)` y, opcionales, `id, grupo, origen, destino, comarca_origen, comarca_destino`. Así se
podrá alimentar más adelante con búsquedas reales. «Ir» aún no tiene «llegar a» en la API: esos viajes salen como
«sin comparar».

A MOTIS se le pasan los **límites a pie de «Ir»** (`ALINEADO_CON_IR`: 1,25 m/s, hasta 17 min andando en cada
extremo y hasta 90 min «solo a pie»). Con los suyos por defecto (15 min) salen viajes «solo Ir» que solo se deben a
ese límite. `--motis-param clave=valor` los cambia. Un informe `.json` anterior se puede **reclasificar** con otros
umbrales sin volver a preguntar: `comparar informe.json --salida otro --llegada 10`.

**Errores**: todas las filas se validan antes de la primera consulta (campos, fecha, `HH:MM`, coordenadas y modo);
si una falla, se para diciendo qué fila. Antes de empezar se comprueba que `--ir` es el planificador
(`/api/v1/estado`) y que MOTIS responde. Un 404 durante la pasada para todo (con coordenadas «Ir» nunca lo da: es una
URL mal escrita), y un corte de red cuenta como error de ese viaje. El informe se escribe cada 10 viajes y al
terminar o pararse. Si más de la mitad de los viajes son error o «sin viaje», el informe lo avisa arriba.

«Ir» se consulta igual que lo hace la app (tres opciones, «salir a las»), de uno en uno, con `--pausa` segundos
entre consultas (1,5 por defecto) y respetando los 503 y 429. Los viajes se ordenan por fecha para que cada red de
otro día se prepare una sola vez. La fecha tiene que caer entre hoy y dentro de 7 días, y dentro de los días que
cargó MOTIS (`preparar --dias`).

## Discrepancias y umbrales

| Tipo | Cuándo | Opción (por defecto) |
| --- | --- | --- |
| `sin_viaje` | uno da viaje y el otro no; dice cuánto después de la hora pedida sale la propuesta | siempre arriba (antes, la que sale antes) |
| `llegada_tarde` | nuestra mejor llegada, N min o más después que la mejor de MOTIS | `--llegada 15` |
| `anda_mas` | nuestra primera opción anda N min más que la de MOTIS que menos anda entre las que llegan como mucho `--parecida` min después | `--pie 5`, `--parecida 5` |
| `mas_transbordos` | nuestra primera opción tiene más transbordos que una de MOTIS que llega como mucho `--parecida` min después y no anda más de `--pie-tolerancia` min de más | `--pie-tolerancia 3` |

Andar se compara en **minutos**, no en metros: los metros de MOTIS no cuentan el trozo desde el punto pedido hasta la
calle (salían 42 m para 5 min andando), así que en metros «Ir» parecía andar mucho más con las mismas paradas.
«Primera opción» es la que la app enseña primero (mismo orden que `ordenarOpciones` en `viaje.js`). La gravedad va
en minutos: de llegada, andando y `--minutos-transbordo` (10) por transbordo. El informe `<salida>.md` trae las
cuentas por tipo y por comarca de origen y la tabla ordenada, con las dos primeras propuestas de cada uno en cada
fila. `<salida>.json` guarda todo.

**Límites conocidos**: MOTIS trabaja en minutos y acepta transbordos que con los segundos del GTFS no dan tiempo
(74 s para cruzar 30 m en Azpeitia); de noche propone esperar hasta la mañana; a «Ir» se le pregunta por fechas
futuras, y para un día a más de 1 de hoy no suma la madrugada siguiente (los búhos del sábado noche no salen).

**Cómo leerlo**: MOTIS busca llegar antes con pocos transbordos y mide a pie por la calle (OSM); «Ir» prefiere
andar menos. Cada fila se clasifica a mano como fallo nuestro, criterio distinto o dato del operador; nunca se
«corrige» sola hacia MOTIS.
