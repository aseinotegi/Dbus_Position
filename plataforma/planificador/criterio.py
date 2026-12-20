"""Criterio «andar lo menos posible» del planificador (#486): qué opciones se enseñan, con qué papel y en qué orden.

Criterio del director (20/12/2026) con sus números de partida; son valores de configuración para ajustarlos con viajes
reales sin tocar ``raptor.py``. La persona de referencia es alguien a quien le cuesta andar: primero lo que pasa
cerca y deja cerca, aunque haya que esperar un poco; andar más, o un transbordo, solo si compensa de verdad.

- **Lo andado manda**, sumando principio, final y transbordos a pie: un minuto andando pesa ``PESO_ANDAR`` minutos de
  espera o de viaje.
- Un transbordo cuenta como ``TRANSBORDO_AHORRO_S`` andando: compensa frente a andar si ahorra más que eso a pie.
- **La primera opción** («menos a pie») es la que menos se anda (con los transbordos así contados) de entre las que
  llegan como mucho ``COMODA_MARGEN_S`` después de la más rápida. Si la de la puerta tarda demasiado, queda fuera del
  margen y la primera pasa a ser la de menos a pie de las alternativas (transbordo o tramo medio a pie).
- Como mucho tres opciones, cada una con un papel distinto: «más rápida» si llega al menos ``MAS_RAPIDA_AHORRO_S``
  antes que la primera; «sale ya», la que sale antes si llega al menos ``SALE_YA_AHORRO_S`` antes que la primera;
  «intermedia», entre la primera y una de esas dos: llega al menos ``CASI_IGUAL_S`` antes que la primera y anda menos
  que la más rápida elegida. Dos opciones casi iguales (misma línea y parada de subida, o menos de ``CASI_IGUAL_S``
  de diferencia a pie y en la llegada) no salen juntas.

Las distancias de este módulo son **por la calle**, como las enseña la API (``Tramo.metros`` × ``RODEO``).
"""

# Un minuto andando pesa como tres de espera o de viaje (coste con el que se eligen las alternativas)
PESO_ANDAR = 3
# «Cerca»: hasta 5 min a pie a la primera parada, unos 400 m por la calle (Txara II desde la casa del director, sí;
# Basotxiki, unos 600 m, no). Lo cercano se busca aparte para que no lo tapen opciones más rápidas de más lejos.
CERCA_M = 400
# Tramo medio: hasta 10–12 min, unos 800 m. Un bus que ya había pasado por una parada a esta distancia o menos, y se
# alcanza en otra más lejana, lleva la explicación («alcance») y se busca el siguiente desde la parada cercana.
MEDIO_M = 800
# Un transbordo compensa frente a andar si ahorra más de 9 min a pie
TRANSBORDO_AHORRO_S = 9 * 60
# La de menos a pie va primera mientras llegue como mucho 20 min después que la más rápida
COMODA_MARGEN_S = 20 * 60
# «Más rápida» solo si llega al menos 10 min antes que la primera
MAS_RAPIDA_AHORRO_S = 10 * 60
# «Sale ya» solo si, además de salir antes, llega al menos 5 min antes que la primera: salir antes para llegar casi a la
# vez es solo andar más (a Sagüés, el bus desde Ulia salía 10 min antes, llegaba 3,5 min antes con 12 min más a pie)
SALE_YA_AHORRO_S = 5 * 60
# Casi iguales: menos de 3 min de diferencia a pie y en la llegada
CASI_IGUAL_S = 3 * 60
# Para elegir la primera, menos de 1 min de diferencia a pie (unos 75 m) es andar lo mismo: decide el coste con
# ``PESO_ANDAR`` (a Gros, el 33 y el 29 desde Txara II se diferencian en 42 m, y el 33 llega 7 min antes)
EMPATE_A_PIE_S = 60
# Como mucho tres opciones, de papeles distintos
MAX_OPCIONES = 3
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
