"""Criterio «andar lo menos posible» del planificador (#486): qué opciones se enseñan, con qué papel y en qué orden.

Criterio del director (20/12/2026) con sus números de partida; son valores de configuración para ajustarlos con viajes
reales sin tocar ``raptor.py``. La persona de referencia es alguien a quien le cuesta andar: primero lo que pasa
cerca y deja cerca, aunque haya que esperar un poco; andar más, o un transbordo, solo si compensa de verdad.

- **Lo andado manda**, sumando principio, final, transbordos a pie y entrar y salir de las estaciones.
- Un transbordo cuenta como ``TRANSBORDO_AHORRO_S`` andando: compensa frente a andar si ahorra más que eso a pie.
- **La primera opción** («menos a pie»), de entre las que llegan como mucho ``COMODA_MARGEN_S`` después de la más
  rápida, sale de lo que pasa cerca, por niveles: 1, directo desde ``CERCA_M`` o menos; 2, con un transbordo desde
  ``CERCA_M`` o menos; 3, directo desde ``MEDIO_M`` o menos; 4, el resto. Es la mejor del nivel más bajo que tenga
  alguna: la que menos anda y, con lo mismo a pie, la que antes llega. Los niveles 1 y 2 se comparan juntos, con el
  transbordo como ``TRANSBORDO_AHORRO_S`` a pie: el directo desde la puerta que deja a 15 min del destino no gana a un
  transbordo desde la puerta que deja en él. Una opción que empieza a más de ``MEDIO_M`` nunca va primera si hay otra
  desde ``CERCA_M`` o menos con como mucho un transbordo dentro del margen.
- Si la primera empieza a más de ``CERCA_M``, la mejor de las cercanas (niveles 1 y 2) sale siempre detrás
  («cercana»), si no llega más de ``CERCANA_MARGEN_S`` después.
- Antes de todo, fuera las opciones peores en todo que otra posible, ir andando incluido: andan lo mismo o más de
  verdad (calle y estación, sin equivalencias), no tienen menos transbordos y llegan en el mismo minuto o más tarde.
- Como mucho tres opciones, cada una con un papel distinto: «más rápida» si llega al menos ``MAS_RAPIDA_AHORRO_S``
  antes que la primera; «sale ya», la que sale al menos ``SALE_YA_ANTES_S`` antes y llega al menos
  ``SALE_YA_AHORRO_S`` antes que la primera (de varias que salen y llegan casi a la vez, la que menos anda); las dos,
  solo si lo ganado en la llegada paga lo andado de más (``AHORRO_POR_MIN_ANDADO``);
  «intermedia», entre la primera y una de esas dos: llega al menos ``CASI_IGUAL_S`` antes que la primera y anda menos
  que la más rápida elegida. Dos opciones casi iguales (misma línea y parada de subida, o menos de ``CASI_IGUAL_S``
  de diferencia en la llegada y, además, a pie o en la salida) no salen juntas.

Las distancias de este módulo son **por la calle**, como las enseña la API (``Tramo.metros`` × ``RODEO``).
"""

# «Cerca»: hasta 5 min a pie a la primera parada, unos 400 m por la calle (Txara II desde la casa del director, sí;
# Basotxiki, unos 600 m, no). Lo cercano se busca aparte para que no lo tapen opciones más rápidas de más lejos.
CERCA_M = 400
# Tramo medio: hasta 10–12 min, unos 800 m. Un bus que ya había pasado por una parada a esta distancia o menos, y se
# alcanza en otra más lejana, lleva la explicación («alcance») y se busca el siguiente desde la parada cercana.
MEDIO_M = 800
# Un transbordo compensa frente a andar si ahorra más de 9 min a pie
TRANSBORDO_AHORRO_S = 9 * 60
# La de menos a pie va primera mientras llegue como mucho 20 min después que la más rápida (ir andando incluido, si
# dura hasta 30 min: si ningún transporte cabe en el margen, va primero ir andando y, debajo, el mejor transporte si
# llega como mucho ``CERCANA_MARGEN_S`` después)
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
# Para elegir la primera dentro de su nivel, menos de 1 min de diferencia a pie (unos 75 m) es andar lo mismo: decide
# la llegada (a Gros, el 33 y el 29 desde Txara II se diferencian en 42 m, y el 33 llega 7 min antes)
EMPATE_A_PIE_S = 60
# Como mucho tres opciones, de papeles distintos
MAX_OPCIONES = 3
# Niveles para la primera opción: un transbordo desde cerca (nivel 2) va antes que un directo desde el tramo medio
# (nivel 3); con más transbordos, aunque se empiece cerca, es del nivel 4
NIVEL_TRANSBORDOS = 1
# Si la primera empieza a más de ``CERCA_M``, la mejor de las que empiezan cerca con como mucho ``NIVEL_TRANSBORDOS``
# transbordos sale siempre en la lista («cercana»), mientras no llegue más de 30 min después que la primera. Tiene que
# pasar de ``COMODA_MARGEN_S``: una cercana dentro de ese margen ya sería la primera. De Loiola a Lasarte, el 37+T1
# desde 290 m llegaba una hora más tarde que el 28+T1 desde 436 m, andando 2 min menos: no sale
CERCANA_MARGEN_S = 30 * 60
# Ir andando todo el camino va primero si no pasa de 10 min. Hasta ``raptor.ANDAR_SIEMPRE_S`` (30 min) se ofrece en el
# último hueco; más largo, solo si no hay transporte o llega ``COMODA_MARGEN_S`` antes que la primera (de noche, 43 min
# a pie frente a esperar al topo de la mañana, #251)
A_PIE_PRIMERO_S = 10 * 60

# Entrar y salir de las estaciones (decisión del director, 20/12): en todas las de Euskotren (el Topo) se suman 3 min
# de la calle al andén al entrar y 3 min del andén a la calle al salir («es mejor llegar 2 minutos antes que perder un
# transbordo»); en Renfe, que va a pie de calle, nada. Cuenta para salir de casa, alcanzar el tren, los transbordos y la
# llegada, y como camino a pie al comparar opciones. Entre dos trenes de la misma estación no se sale a la calle.
ACCESO_EUSKOTREN_S = 3 * 60
# Por estación, si alguna se afina: {id de parada (``euskotren:<stop_id>``): segundos}. Vacío por ahora.
ACCESO_ESTACION_S = {}
# Dos paradas de tren con acceso y el mismo nombre, o a menos de esta distancia, son la misma estación (andenes)
MISMA_ESTACION_M = 60
