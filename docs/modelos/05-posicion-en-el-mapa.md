# 5. Posición del bus en el mapa

Cada GPS de Dbus llega **1:46 después** de tomarse y el siguiente llega **2 min** más tarde. Si dibujamos el bus en
el último GPS, siempre está atrasado entre 1:46 y casi 4 min: unos **630 m** de media. La pregunta es cómo
dibujarlo entre dos GPS sin que haga cosas raras (saltos, retrocesos, cortar curvas).

## Lo que medimos (`evaluar-posicion`)

Se reproduce el pasado cada 10 s: dónde dibujaría el bus cada estrategia con lo recibido hasta entonces, y dónde
estaba de verdad (interpolado entre el GPS anterior y el posterior, que en el pasado sí conocemos). 1.092.145
instantes de 7.635 viajes.

| Estrategia | Error mediano | ≤ 100 m | Retrocesos al llegar el GPS |
| --- | --- | --- | --- |
| Quieto en el último GPS | 630 m | 8 % | 0 % (salta 450 m de golpe) |
| Avanzar desde la recepción (primera versión) | 410 m | 10 % | 33 % |
| Un paso intermedio a los 60 s | 472 m | 12 % | 16 % |
| Por paradas | 386 m | 16 % | 3 % |
| Avanzar desde la hora del GPS | 142 m | 39 % | 16 % |
| **Avanzar desde la hora del GPS, sin retroceder** | **144 m** | **39 %** | **0 %** |

## La clave: recuperar el retraso de publicación

Al recibir un GPS, ese dato ya tiene ~1:46. La estrategia ganadora no lo dibuja tal cual: calcula **cuánto habrá
avanzado el bus desde que se tomó**, con los tiempos de tramo ([04](04-tiempos-de-tramo.md)) (desde la v0.46.0, sin el ritmo del bus: empeoraba la posición).
Las estrategias que parten del momento de recepción (incluida la del paso intermedio) siguen arrastrando ese
retraso y por eso apenas mejoran.

## Reglas (`servidor.py`, `estimacion`)

1. **Punto de partida**: la posición del GPS sobre el recorrido y su hora.
2. **Avance**: tiempos de tramo, desde la hora del GPS hasta ahora (el ritmo del bus solo se usa en las llegadas).
3. **Cabecera**: si está en la primera parada, no avanza hasta su hora de salida.
4. **Tope**: no pasa de la **5.ª parada** por delante del último GPS (hasta la v0.64.0, la 2.ª; ver abajo).
5. **Retención**: si pasan **4 min** desde que se recibió el GPS sin otro nuevo, deja de avanzar (algo pasa).
6. **Caducidad**: con un GPS de más de **10 min**, no se estima.
7. **Nunca hacia atrás**: si el GPS nuevo deja la estimación por detrás de lo ya dibujado, el bus **espera** donde
   está hasta que la estimación lo alcanza.

## Por defecto, estimado (desde el 7/12/2026)

Del 2/12 al 7/12 el mapa dibujaba el bus **en su último GPS** (la estimación era una opción escondida): 622 m de
error mediano, frente a 135 m estimado (evaluación diaria del 23/11 al 7/12, 3,9 millones de instantes). Desde la
v0.43.0 la estimación vuelve a ser lo normal; quien la desactiva en «Acerca de los datos» la mantiene desactivada.

## Cómo se mueve en pantalla (`app.js`)

Medir bien no basta: también tiene que verse bien.

- **Por la calle, no en línea recta.** El navegador recibe el trazado de cada línea (puntos y metros acumulados) y
  mueve el bus a lo largo de él. En las curvas sigue la calle.
- **Gira con la calle.** La orientación se calcula entre 15 m antes y 15 m después del bus (suaviza trazados con
  muchos vértices) y nunca da vueltas de 360°.
- **Persigue, no salta.** El bus se acerca a su posición objetivo un ~28 % de lo que le falta cada segundo
  (constante de 3 s), con un mínimo de 3 m/s y, desde la v0.65.0, **como mucho 22 m/s (~80 km/h)**: una corrección
  de 300 m se reparte en ~14 s en vez de verse como un acelerón de 3 s.
- **Salto directo** solo si cambia de viaje o la diferencia es mayor de 3 km.
- **El último GPS** se muestra como un punto pequeño sobre el recorrido, unido al bus por una línea de puntos.

## Qué esperar

Error mediano de ~110 m en el primer minuto tras recibir el GPS, ~175 m entre 1 y 2 min y ~255 m a partir de ahí.
El bus del mapa es una **referencia aproximada**; lo que se promete es la hora de llegada.

## Tope de 2 a 5 paradas (9/12/2026, v0.65.0)

**Problema (usuario)**: los buses se quedaban quietos 1–2 min y, al llegar el GPS, avanzaban de golpe. **Causa**: el
GPS se publica ~1:45 después de tomarse y el siguiente llega 2 min más tarde, así que el último GPS llega a tener
~3:45 (en el mapa, edad mediana 183 s); en ese tiempo el bus ya ha pasado más de dos paradas y la estimación chocaba
con el tope y se quedaba allí: en producción, el 54 % de los buses estaba
en el tope y el 53 % no se había movido en 10 s.

Medido con `evaluar-posicion --dias 7` (18.638 viajes, 2,76 millones de instantes). «Parado en el mapa»: el bus
dibujado se mueve menos de 5 m en 10 s mientras el real avanza más de 30 m.

| Tope | Error mediano | p90 | Saltos > 300 m al llegar el GPS | Parado en el mapa |
| --- | --- | --- | --- | --- |
| 2 paradas (hasta la v0.64.0) | 139 m | 498 m | 36 % | 52 % |
| 3 paradas | 116 m | 376 m | 17 % | 26 % |
| 4 paradas | 113 m | 351 m | 9 % | 16 % |
| **5 paradas** | **112 m** | **347 m** | **6 %** | **13 %** |
| 6 paradas | 112 m | 347 m | 5 % | 12 % |

Se elige 5: a partir de ahí apenas mejora y el tope sigue protegiendo de una estimación desbocada. Queda un 13 % de
tiempo parado en el mapa que no se ha desglosado (candidatos: retención tras 4 min sin GPS y espera tras un GPS que
queda por detrás de lo dibujado). La prueba es `tests/operadores/dbus/test_posicion_mapa.py`.

## Dibujo en marcha: pausas solo en paradas y semáforos (#326, #334; 17/12/2026, sin veredicto)

**Problema (director)**: entre GPS el bus avanzaba a ritmo uniforme y, cuando tenía que esperar, se quedaba quieto
donde estuviera, a veces en una rotonda; en el navegador, además, llegaba pronto al objetivo de cada petición (cada
15 s) y se paraba a media calle. Orden #334: en marcha, siempre a 30–50 km/h; solo para en paradas y semáforos; el
tiempo que sobra, esperando en ellos; sin empeorar el error ni ir hacia atrás.

**Qué hace** (`prediccion/perfil_movimiento.py`, `Predictor.dibujo(..., marcha=True)`; candidato M, ficha en
`experimentos/pausas_326/ficha-p2.md` de la rama de experimentos):

- **Anclas**: las paradas del viaje y los semáforos de OpenStreetMap a ≤ 20 m del trazado, uno por cruce. Los
  semáforos (`highway=traffic_signals` de Gipuzkoa, la misma lista que la medida del evaluador: 840 nodos) **no se
  versionan** (ODbL): se leen de `<DBUS_DATOS>/semaforos.json`, que genera `python -m
  operadores.dbus.backend.prediccion.semaforos --descargar` desde el extracto de Geofabrik. Sin ese fichero, el bus
  solo espera en las paradas y el registro lo avisa.
- **En marcha a 32,4 km/h** entre anclas. De cada ancla sale cuando la recta del modelo de tramos (lo que dibuja
  hoy el mapa) le deja a la par a mitad del segmento; llega antes que la recta y la espera en el ancla siguiente. La
  llegada a cada parada es a la misma hora que hoy. En los tramos más rápidos que eso, ritmo uniforme.
- **Esperas**: si el GPS nuevo lo deja por detrás de lo dibujado, sigue hasta el ancla siguiente y espera allí (nunca
  a media calle, nunca hacia atrás, nunca más allá del tope de 5 paradas); al retenerse, en la última ancla antes
  del punto.
- **Plan para el navegador** (`Dibujo.plan`): `{"paso_s": 1, "metros": [31 valores]}`, dónde debe estar el bus cada
  segundo de los 30 siguientes a la respuesta; el navegador lo sigue por tiempo (regla de la ficha P2). Contrato en
  la ficha del candidato M.
- **Por defecto no cambia nada**: `estimacion` sigue usando `Predictor.avanzar`; el dibujo en marcha solo entra si
  el servidor lo pide (`--plan-dibujo`, PR #337 de backend). La prueba es
  `tests/operadores/dbus/test_perfil_movimiento.py`.

**Cifras de investigación** (`exp_investigacion`, 7 días hasta el 17/12, `evaluar-posicion --pausas --navegador`;
**no son el veredicto**, que da el evaluador con los días reservados):

| Medida | Hoy | Dibujo en marcha | Umbral P2 |
| --- | --- | --- | --- |
| Quieto fuera de parada o semáforo (servidor) | 5,33 % | 0,01 % | ≤ 0,5 % |
| Quieto fuera de zona en el navegador | 20,9 % | 1,0 % | ≤ 1 % |
| Velocidad en marcha en ciudad en 30–50 km/h | 14,9 % | 85,6 % | ≥ 80 % |
| Error mediano / p90 | 103,0 / 311,8 m | 107,6 / 325,9 m | ≤ +1 / +3 m: **no cumple** |
| Saltos > 300 m al llegar el GPS | 5,2 % | 5,7 % | ≤ +0,5 pp |
| Dibujado > 150 m por detrás (MAPA-DETRÁS) | 14,7 % | 12,8 % | ≤ +0,2 pp |

El error sube sobre todo en tramos de ciudad (≤ 800 m: mediana 99,0 → 104,4 m) porque la posición «real» de la
medida es una recta entre GPS, sin paradas, y el bus en marcha va por delante de ella entre esperas (por eso baja
MAPA-DETRÁS). Por línea, B8 sube 21,8 m y la 41, 19,5 m (dato de investigación).

**Decisión del director (#334, opción 1)**: acepta un coste de error a cambio de lo que se ve; los límites para este
experimento son error mediano ≤ referencia + 5 m, p90 ≤ + 15 m y cada línea ≤ + 25 m (adenda 1 de
E-2026-12-17-P2). La adenda 2 cambia el método antes del veredicto: retraso de consulta del servidor simulado,
anclaje del dibujo de backend y **posiciones de parada corregidas**, con la referencia medida de nuevo. Las cifras de
arriba son de investigación con el método anterior y **no dicen si se cumplen los límites nuevos**: eso lo dice el
veredicto del evaluador con los días reservados.

### Plan v2: semáforos seguidos, tope de espera y arranque encadenado (#358, experimento P3; apagado)

Con el plan encendido (#350) el probador vio tres cosas; la causa de cada una, medida en `exp_investigacion` (1 día,
dibujo M, retraso y anclaje de la adenda 2):

- **Tirones en semáforos seguidos** (Herrera): cada semáforo era un ancla y la espera se reparte por distancia, así
  que con semáforos cada 40–60 m para en todos (18,8 esperas por km en las rachas de semáforos a < 80 m; el 55 % de
  los huecos entre semáforos del GTFS miden < 80 m).
- **Esperas de 90 s en un semáforo** (Gros): sin tope. El 62 % de las de más de 45 s son de un GPS nuevo que deja al
  bus por detrás de lo dibujado (espera en el ancla hasta que la estimación lo alcanza); el 38 %, del propio perfil
  en tramos lentos.
- **Salto al empezar viaje** (Larratxo): la continuidad (`base`) solo vale dentro de un viaje; el primer GPS del
  siguiente arranca ya adelantado (~107 s de retraso del GPS) y el navegador recoloca porque cambia el trazado.
  Salto p50 de 218 m y el 40 % de más de 300 m en los cambios de viaje del mismo vehículo.

Con `Predictor.dibujo(..., marcha=True, ajustes=perfil_movimiento.PLAN_V2)` (sin `ajustes`, idéntico a M):
semáforos encadenados a < 70 m, en grupos de hasta 150 m, son una sola espera (en la parada si el grupo tiene una, si no en su primer
semáforo); en un semáforo espera como mucho 45 s y el resto pasa a la parada siguiente (en el perfil y con el GPS
por detrás; `espera_desde` = `Dibujo.quieto_desde` del dibujo anterior para que el tope siga contando con el GPS
siguiente); y al cambiar de viaje con el punto dibujado a ≤ 150 m del trazado nuevo (`arranque_encadenado`) sale de
allí y alcanza la estimación a 45 km/h. Pruebas: `tests/operadores/dbus/test_plan_v2.py`. Sin veredicto; el
servidor aún no lo pide (lo hará un ajuste apagado de backend).

En investigación (1 día) a+b+c resolvía lo que vio el probador, pero fallaba el error, la espera en parada,
PARADO-FUERA y quedaban 22 esperas largas. La adenda 1 de P3 registra tres variantes acumuladas, también apagadas
(`perfil_movimiento.VARIANTES_P3`): **V1** (el arranque solo se encadena si la estimación va por delante; la
retención se queda en la última parada), **V2** (V1 y la parada solo absorbe los semáforos a ≤ 30 m) y **V3** (V2 y
lo que pasa del tope se gasta primero yendo hasta la siguiente ancla a máx(8,5, d/(d/9 + S)) m/s). Va al veredicto
la primera que cumpla en investigación todas las condiciones. Pruebas: `tests/operadores/dbus/test_plan_v2_variantes.py`.

Ninguna de las tres cumplió en investigación. El diagnóstico (un día, por causas) mostró que el cambio 2 provocaba
los saltos y parte de MAPA-DETRÁS sin arreglar ninguna espera larga, y que las esperas de más de 46 s que quedaban se
reiniciaban al llegar un GPS que movía el plan unos metros. La adenda 2 registra una sola variante, **W**
(`VARIANTES_P3['W']`, apagada): a+b+c y el cambio 1, la absorción en cadena (3′: un semáforo suelto a más de 30 m de
la parada sigue siendo ancla y no une a nadie), la continuidad de la espera (5: el reloj del tope sigue la regla de
la medida B, también a través de los GPS, redondeado hacia abajo al segundo) y el arranque acotado (6: el dibujo
empieza en mín(e, p + 200 m) y persigue el resto). No pide argumentos nuevos a `Predictor.dibujo`. Pruebas:
`tests/operadores/dbus/test_plan_v2_w.py`.

## Mejoras previstas

- Ajustar la constante de persecución y el tope de paradas con los datos diarios.
- Usar los buses de delante como sensor de tráfico ([07](07-hoja-de-ruta.md)).

## Experimentos del 7/12/2026 (el ritmo, retirado de la posición en la v0.46.0)

Con 22.134 viajes (29/11–7/12), el **ritmo del propio bus** que aplica el mapa empeora la posición: 153 m de mediana
frente a 135 m sin él (p90 509 frente a 486 m); suavizado, 140 m. El retraso de un tramo apenas predice el del
siguiente (correlación 0,21). El **bus de delante** en el mismo tramo, tampoco (0,11–0,15, sin mejora medible). Los
**semáforos** (391 en Donostia según OpenStreetMap; sus ciclos no son públicos) no explican la dispersión de los
tramos (0,04). Conclusión: el modelo por tramo, tipo de día y hora ya recoge lo predecible; lo que queda es ruido.

**«El letrero manda» (v0.58.1, retirado en la v0.58.2)**: forzar el bus pasada toda parada cuya hora prevista
(horario + retraso del último GPS) + 60 s ya pasó empeoraba la posición (135 → 149 m de mediana; ≤ 100 m, 41 → 37 %).
La hora prevista se adelanta cuando el bus va perdiendo tiempo; el avance por tramos acierta más.

**¿Cuándo ha pasado un bus? (7/12/2026, `evaluar-pasos`)**: con certeza, solo cuando llega un GPS más allá de la
parada (2–4 min después del paso real). Sobre 312.986 pasos, dar el bus por pasado con su hora prevista + 60 s se
adelantaba el 7,9 % de las veces; con la de Dbus, el 32,9 %; con el GPS, nunca. Desde la v0.59.0 el letrero dice
«Pasando» hasta esa confirmación, y el análisis diario lo vigila.

**Fuera de alcance**: un GPS más frecuente o con menos retraso. Depende de la infraestructura de Dbus y no va a
cambiar (7/12/2026): las mejoras tienen que salir del modelo, con un GPS cada 120 s publicado 107 s después.
