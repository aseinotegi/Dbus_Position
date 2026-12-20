"""Criterio del planificador: qué opciones se enseñan, con qué papel y en qué orden (#486, coste de #491).

Criterio del director (20/12/2026, #486) afinado con el coste generalizado de #491 (aprobado por el director el
20/12/2026 tras comparar con 30 viajes de Google Maps); son valores de configuración para ajustarlos con viajes reales
sin tocar ``raptor.py``. La persona de referencia es alguien a quien le cuesta andar, pero que no quiere perder media
hora para ahorrarse dos minutos de paseo.

- **Fuera lo peor en todo**: una opción que anda lo mismo o más, con los mismos transbordos o más, llega en el mismo
  minuto o más tarde y sale en el mismo minuto o antes que otra posible (ir andando incluido) no se enseña.
- **La primera opción es la de menor coste**, en minutos:
  llegada (desde la hora pedida) + ``COSTE_PIE`` × minutos a pie por la calle + ``COSTE_ESTACION`` × minutos de
  entrar y salir de estaciones + ``COSTE_TRANSBORDO_S`` por transbordo + ``RECARGO_PRIMERA`` × cada minuto andado por
  la calle hasta la primera parada a partir de ``RECARGO_DESDE_S``. El recargo hace que una parada lejana tenga que
  ganar mucho para ir primera (Ategorrieta → Boulevard, lunes 17:17: el 13 desde la puerta y no el 5 a 12 min).
- **La 2.ª y la 3.ª**, por orden de coste, si entran por una de estas puertas:
  - andan como mucho ``IGUAL_PIE_S`` más que la primera y cuestan como mucho ``MARGEN_COSTE_S`` más;
  - andan más, pero lo pagan (ganan en la llegada al menos ``AHORRO_POR_MIN_ANDADO`` min por minuto andado de más) y
    son «más rápida» (llegan ``MAS_RAPIDA_AHORRO_S`` antes) o «sale antes» (salen ``SALE_YA_ANTES_S`` antes que todas
    las elegidas y llegan ``SALE_YA_AHORRO_S`` antes que la primera);
  - empate: cuestan como mucho ``EMPATE_COSTE_S`` más que la primera y empiezan a ``MEDIO_M`` o menos (que elija la
    persona: el Topo desde Loiola frente al bus).
- **«Cercana»**: si la primera empieza a más de ``CERCA_M``, la mejor (por coste) de las que empiezan a ``CERCA_M`` o
  menos, con ``CERCANA_TRANSBORDOS`` transbordos como mucho, que llegue como mucho ``CERCANA_MARGEN_S`` después **y
  ande menos en total que la primera** (si anda más, no es la opción de quien no quiere andar).
- **Variedad**: el mismo recorrido (mismas líneas desde las mismas paradas) a otra hora no es otra opción, va en las
  «salidas siguientes» de la que se enseña (``SIGUIENTES_MAX``); dos casi iguales (menos de ``CASI_IGUAL_S`` de
  diferencia en la llegada y en lo andado) no salen juntas; y nunca tres desde la misma parada (``MISMA_PARADA_MAX``)
  ni con la misma primera línea (``MISMA_LINEA_MAX``).

Las distancias de este módulo son **por la calle**, como las enseña la API (``Tramo.metros`` × ``RODEO``).
"""

# «Cerca»: hasta 5 min a pie a la primera parada, unos 400 m por la calle (Txara II desde la casa del director, sí;
# Basotxiki, unos 600 m, no). Lo cercano se busca aparte para que no lo tapen opciones más rápidas de más lejos.
CERCA_M = 400
# Tramo medio: hasta 10–12 min, unos 800 m. Un bus que ya había pasado por una parada a esta distancia o menos, y se
# alcanza en otra más lejana, lleva la explicación («alcance») y se busca el siguiente desde la parada cercana.
MEDIO_M = 800
# Ir andando más de ``raptor.ANDAR_SIEMPRE_S`` solo se ofrece si no hay transporte o llega al menos 20 min antes que la
# primera opción
COMODA_MARGEN_S = 20 * 60
# «Más rápida» solo si llega al menos 10 min antes que la primera
MAS_RAPIDA_AHORRO_S = 10 * 60
# «Sale ya» solo si, además de salir antes, llega al menos 5 min antes que la primera: salir antes para llegar casi a la
# vez es solo andar más (a Sagüés, el bus desde Ulia salía 10 min antes, llegaba 3,5 min antes con 12 min más a pie)
SALE_YA_AHORRO_S = 5 * 60
# «Más rápida» y «sale ya» solo si lo que se gana en la llegada es al menos 0,75 min por cada minuto que se anda de
# más (decisión del equipo, pendiente del director): a Sagüés, el 14 desde Ulia (6 min por 9 más a pie, 0,67) no sale;
# el 8 alcanzado de Zurriola (0,94) y el 31 de Aiete → Boulevard (0,88) sí
AHORRO_POR_MIN_ANDADO = 0.75
# …y si sale al menos 5 min antes que todas las elegidas: salir 1 min antes no es «salir ya» (Aiete → Boulevard, el T1
# desde Lugaritz frente al 31 desde Oriamendi, que sale y llega 1 min después andando mucho menos)
SALE_YA_ANTES_S = 5 * 60
# Casi iguales: menos de 3 min de diferencia en la llegada y, además, a pie o en la salida
CASI_IGUAL_S = 3 * 60
# Como mucho tres opciones, de papeles distintos
MAX_OPCIONES = 3
# La «cercana» admite como mucho un transbordo
CERCANA_TRANSBORDOS = 1
# Si la primera empieza a más de ``CERCA_M``, la mejor de las que empiezan cerca con como mucho ``CERCANA_TRANSBORDOS``
# transbordos sale en la lista («cercana») si anda menos en total que la primera y no llega más de 30 min después. De
# Loiola a Lasarte, el 37+T1 desde 290 m llegaba una hora más tarde que el 28+T1 desde 436 m: no sale
CERCANA_MARGEN_S = 30 * 60

# ---------------------------------------------------------------------------------------------- coste (#491)
# Cada minuto a pie por la calle cuesta como un minuto de viaje; entrar y salir de una estación, medio (es andar, pero
# a cubierto y sin cuestas)
COSTE_PIE = 1.0
COSTE_ESTACION = 0.5
# Cada transbordo, como 10 min más de viaje
COSTE_TRANSBORDO_S = 10 * 60
# Recargo de la primera parada: cada minuto por la calle hasta ella a partir del 5.º cuenta el doble más (2 × encima de
# ``COSTE_PIE``). Con 1, el 5 a 12 min ganaba al 13 desde la puerta en Ategorrieta → Boulevard (lunes 17:17); con 8
# (o más) se perdía la Topo + 28 de Bidebieta y el C1 + 13 de Atotxa
RECARGO_PRIMERA = 2.0
RECARGO_DESDE_S = 5 * 60
# Opciones de ruta (#503): cada una es un juego de pesos que sustituye a los de arriba en la elección de la lista
# (``raptor.elegir_opciones``); los filtros de sentido común (peor en todo, madrugar, rodeos por grupos, repetidas,
# estación del Topo) son los mismos con todas. «mejor» son los pesos de #491 tal cual. Subir solo el peso de los
# transbordos, o solo el de andar (calle, estación y recargo a la vez), no puede dar una primera con más transbordos, o
# que ande más, que la de «mejor»; con andar y transbordos a 0, la primera es la que antes llega.
CRITERIOS = {
    'mejor': {},
    'transbordos': {'COSTE_TRANSBORDO_S': 60 * 60},
    'a_pie': {'COSTE_PIE': 6 * COSTE_PIE, 'COSTE_ESTACION': 6 * COSTE_ESTACION, 'RECARGO_PRIMERA': 6 * RECARGO_PRIMERA},
    'llegada': {'COSTE_PIE': 0.0, 'COSTE_ESTACION': 0.0, 'COSTE_TRANSBORDO_S': 0, 'RECARGO_PRIMERA': 0.0},
}
CRITERIO_POR_DEFECTO = 'mejor'
# «Llegar a» una hora (#503): se busca desde la duración del viaje más este margen antes, a partir de una primera
# búsqueda que sale ``LLEGADA_SONDEO_S`` antes de esa hora; y si con ella nada llega a tiempo, desde
# ``LLEGADA_VENTANA_MAX_S`` antes. Las búsquedas siguientes avanzan hasta que nada llega a tiempo, como mucho
# ``LLEGADA_VUELTAS`` (tope de coste: nunca todo el día)
LLEGADA_SONDEO_S = 90 * 60
LLEGADA_MARGEN_S = 20 * 60
LLEGADA_VENTANA_MAX_S = 3 * 60 * 60
LLEGADA_VUELTAS = 10
# y al final, como mucho estas pasadas desde la salida más tardía que llega a tiempo (si una encuentra otra más tardía)
LLEGADA_PASADAS = 2
# «Llegar a» antes de esta hora sería planificar sobre el día de servicio anterior (con horas de más de 24:00): aún no
# se hace, y la API lo rechaza con un 422 en vez de mandar salidas de la víspera (revisor en #504)
LLEGADA_MIN_S = 4 * 60 * 60
# Una alternativa que no anda más que la primera (como mucho 1 min) entra si cuesta como mucho 15 min más
IGUAL_PIE_S = 60
MARGEN_COSTE_S = 15 * 60
# Empate: si cuesta como mucho 3 min más que la primera y empieza a ``MEDIO_M`` o menos, que elija la persona
EMPATE_COSTE_S = 3 * 60
# Nunca tres opciones desde la misma parada (por nombre) ni con la misma primera línea
MISMA_PARADA_MAX = 2
MISMA_LINEA_MAX = 2
# Salir antes para llegar a la vez: si es al menos 5 min antes, cada minuto que hace salir antes de casa cuesta medio
# minuto (sin recargo, un minuto andado de menos paga dos de salir antes). Salir 15 min antes para andar 2,4 min menos
# no se enseña (E1 de #228). Con menos de 5 min decide solo el coste: el 33 desde la esquina, que sale 1,6 min antes
# que el Topo y cuesta lo mismo, se queda (Benta Berri → Intxaurrondo)
COSTE_SALIR_ANTES = 0.5
MADRUGAR_DESDE_S = 5 * 60
# Salidas siguientes del mismo recorrido que se dicen con cada opción (``siguientes`` en la API)
SIGUIENTES_MAX = 3
# Los directos desde las paradas a ``MEDIO_M`` o menos se buscan aparte (RAPTOR solo guarda la llegada más temprana con
# cada número de transbordos y perdía el 33 desde la esquina que llega 2 min después que el Topo, #491 F3)
DIRECTOS_M = 800
# La salida siguiente de la línea desde la parada cercana (``alcance``) solo si sale como mucho 1 h después: para las
# 08:15 aparecía un 33 de las 22:41 (#491 F4)
SIGUIENTE_MAX_S = 60 * 60
# Ir andando todo el camino hasta ``raptor.ANDAR_SIEMPRE_S`` (30 min) compite por coste con el transporte; más largo,
# solo si no hay transporte o llega ``COMODA_MARGEN_S`` antes que la primera (de noche, 43 min a pie frente a esperar al
# topo de la mañana, #251)

# Entrar y salir de las estaciones (decisión del director, 20/12): en todas las de Euskotren (el Topo) se suman 3 min
# de la calle al andén al entrar y 3 min del andén a la calle al salir («es mejor llegar 2 minutos antes que perder un
# transbordo»); en Renfe, que va a pie de calle, nada. Cuenta para salir de casa, alcanzar el tren, los transbordos y la
# llegada, y como camino a pie al comparar opciones. Entre dos trenes de la misma estación no se sale a la calle.
ACCESO_EUSKOTREN_S = 3 * 60
# Por estación, si alguna se afina: {id de parada (``euskotren:<stop_id>``): segundos}. Vacío por ahora.
ACCESO_ESTACION_S = {}
# Dos paradas de tren con acceso y el mismo nombre, o a menos de esta distancia, son la misma estación (andenes)
MISMA_ESTACION_M = 60
