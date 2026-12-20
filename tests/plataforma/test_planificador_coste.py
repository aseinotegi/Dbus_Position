"""Coste generalizado y reglas de la lista del planificador (#491), a los dos lados de cada umbral de ``criterio``.

Los itinerarios hechos a mano (``hecho``) fijan lo que importa al criterio: cuándo se sale y se llega, cuánto se anda
hasta la primera parada y al final, y los transbordos. Los casos con números reales vienen de la muestra del revisor de
#491 y de los 30 viajes comparados con Google Maps. Los casos sobre redes (directos desde cerca, topes, salidas siguientes
y Ategorrieta → Boulevard) están en ``test_planificador_491``.
"""

import types
import unittest

from plataforma.planificador import criterio
from plataforma.planificador.raptor import Itinerario, Planificador, Tramo, coste_opcion, domina, elegir_opciones
from plataforma.red_multimodal.red import RODEO, VELOCIDAD_PIE

H8 = 8 * 3600
MIN = 60


def metros(segundos):
    """Metros por la calle que se andan en ``segundos`` (``raptor.a_pie`` al revés)."""
    return segundos * VELOCIDAD_PIE


def hecho(sale, llega, ini_s, transbordos=0, final_s=0, linea=1, parada=None, ruta=None):
    """Itinerario que sale de casa a ``sale``, anda ``ini_s`` segundos por la calle hasta la primera parada (``parada``,
    por defecto una propia de la línea), va con ``transbordos`` cambios en la misma parada y anda ``final_s`` segundos al
    final. ``ruta``: el recorrido para la variedad de la lista (por defecto, uno propio de la línea)."""
    recta = metros(ini_s) / RODEO
    sube = sale + ini_s
    baja = llega - final_s
    tramos = [Tramo('pie', 'origen', 'p0', sale, sube, metros=recta)] if ini_s else []
    paso = (baja - sube) / (transbordos + 1)
    for k in range(transbordos + 1):
        if k:
            tramos.append(Tramo('pie', f'p{k}', f'p{k}', round(sube + paso * k), round(sube + paso * k), metros=0))
        tramos.append(Tramo('viaje', f'p{k}', f'p{k + 1}', round(sube + paso * k), round(sube + paso * (k + 1)),
                            patron=linea * 10 + k, i_sube=0, i_baja=3))
    if final_s:
        tramos.append(Tramo('pie', f'p{transbordos + 1}', 'destino', baja, llega, metros=metros(final_s) / RODEO))
    it = Itinerario(sale, llega, tramos)
    it.claves_prueba = (ruta or (f'L{linea}',), parada or f'P{linea}', linea)
    return it


def andando(sale, segundos):
    it = Itinerario(sale, sale + segundos, [Tramo('pie', 'origen', 'destino', sale, sale + segundos, metros=1)])
    it.claves_prueba = ((), None, None)
    return it


def claves(it):
    return it.claves_prueba


def elegir(candidatas, salida=H8, n=3):
    return [(r.rol, r) for r in elegir_opciones(candidatas, n, salida, claves)]


class TestCoste(unittest.TestCase):
    def test_recargo_desde_el_quinto_minuto_hasta_la_primera_parada(self):
        """Cada minuto por la calle hasta la primera parada cuesta 1; a partir del 5.º, ``RECARGO_PRIMERA`` más."""
        base = coste_opcion(hecho(H8, H8 + 1800, criterio.RECARGO_DESDE_S - MIN), H8)
        justo = coste_opcion(hecho(H8, H8 + 1800, criterio.RECARGO_DESDE_S), H8)
        mas = coste_opcion(hecho(H8, H8 + 1800, criterio.RECARGO_DESDE_S + MIN), H8)
        self.assertAlmostEqual(justo - base, criterio.COSTE_PIE)
        self.assertAlmostEqual(mas - justo, criterio.COSTE_PIE + criterio.RECARGO_PRIMERA)

    def test_el_recargo_no_cuenta_lo_andado_al_final(self):
        al_final = coste_opcion(hecho(H8, H8 + 1800, MIN, final_s=10 * MIN), H8)
        al_principio = coste_opcion(hecho(H8, H8 + 1800, 11 * MIN), H8)
        self.assertAlmostEqual(al_principio - al_final, criterio.RECARGO_PRIMERA * (11 * MIN - criterio.RECARGO_DESDE_S) / MIN)

    def test_entrar_en_la_estacion_cuenta_la_mitad(self):
        calle = hecho(H8, H8 + 1800, 4 * MIN)
        estacion = hecho(H8, H8 + 1800, 4 * MIN)
        estacion.tramos[0].acceso = (0, 3 * MIN)           # de esos 4 min, 3 son de la calle al andén
        self.assertAlmostEqual(coste_opcion(calle, H8) - coste_opcion(estacion, H8),
                               3 * (criterio.COSTE_PIE - criterio.COSTE_ESTACION))

    def test_un_transbordo_cuesta_como_10_min_mas_de_viaje(self):
        directo = hecho(H8, H8 + 40 * MIN, MIN)
        transbordo = hecho(H8, H8 + 40 * MIN - criterio.COSTE_TRANSBORDO_S, MIN, transbordos=1, linea=2)
        self.assertAlmostEqual(coste_opcion(directo, H8), coste_opcion(transbordo, H8))


class TestDominadas(unittest.TestCase):
    def test_salir_antes_para_llegar_a_la_vez_es_peor_en_todo(self):
        tarde = hecho(H8 + 10 * MIN, H8 + 40 * MIN, 2 * MIN)
        pronto = hecho(H8 + 5 * MIN, H8 + 40 * MIN, 2 * MIN, linea=2)
        self.assertTrue(domina(tarde, pronto))
        self.assertFalse(domina(pronto, tarde))

    def test_salir_antes_andando_menos_no_es_peor(self):
        tarde = hecho(H8 + 10 * MIN, H8 + 40 * MIN, 4 * MIN)
        pronto = hecho(H8 + 5 * MIN, H8 + 40 * MIN, 2 * MIN, linea=2)
        self.assertFalse(domina(tarde, pronto))


class TestMadrugar(unittest.TestCase):
    def test_salir_antes_para_andar_menos_solo_si_compensa(self):
        """Saliendo al menos ``MADRUGAR_DESDE_S`` antes, cada minuto cuesta ``COSTE_SALIR_ANTES``: salir 15 min antes para
        andar 2,4 min menos sobra (E1 de #228); salir 3 min antes para andar 3 min menos, no (el 29 y el 33)."""
        from plataforma.planificador.raptor import madruga, sin_madrugar
        tarde = hecho(H8 + 15 * MIN, H8 + 60 * MIN, 5 * MIN, linea=1)
        pronto = hecho(H8, H8 + 60 * MIN, round(2.6 * MIN), linea=2)
        self.assertTrue(madruga(tarde, pronto))
        self.assertEqual(sin_madrugar([pronto, tarde]), [tarde])
        tres = hecho(H8 + 12 * MIN, H8 + 60 * MIN, 2 * MIN, linea=3)
        self.assertFalse(madruga(tarde, tres))
        limite = round(3 * MIN / criterio.COSTE_SALIR_ANTES)         # 3 min andados de menos pagan 6 de salir antes
        self.assertFalse(madruga(hecho(H8 + limite, H8 + 60 * MIN, 5 * MIN), hecho(H8, H8 + 60 * MIN, 2 * MIN)))
        self.assertTrue(madruga(hecho(H8 + limite + 1, H8 + 60 * MIN, 5 * MIN), hecho(H8, H8 + 60 * MIN, 2 * MIN)))

    def test_con_menos_de_5_min_decide_el_coste(self):
        """Benta Berri → Intxaurrondo (F3): el 33 desde la esquina sale 1,5 min antes que el Topo y llega 2 min después
        andando 3,5 min menos; cuesta medio minuto menos y se queda. Si costara más, sobraría."""
        from plataforma.planificador.raptor import madruga
        topo = hecho(H8 + 3 * MIN, H8 + 25 * MIN, 7 * MIN, linea=1)
        bus = hecho(H8 + 90, H8 + 27 * MIN, round(3.5 * MIN), linea=33)
        self.assertLess(coste_opcion(bus, H8), coste_opcion(topo, H8))
        self.assertFalse(madruga(topo, bus))
        lento = hecho(H8 + 90, H8 + 33 * MIN, round(3.5 * MIN), linea=33)
        self.assertTrue(madruga(topo, lento))

    def test_un_transbordo_para_no_andar_1_km_no_madruga(self):
        """Egia → Antiguo: el 9 + 5 desde 146 m sale 5 min antes y llega con el 5 desde Urbieta (1,1 km): se queda."""
        from plataforma.planificador.raptor import madruga
        cinco = hecho(H8 + 27 * MIN, H8 + 52 * MIN, round(14.8 * MIN), final_s=round(5.7 * MIN), linea=5)
        nueve = hecho(H8 + 22 * MIN, H8 + 52 * MIN, 2 * MIN, transbordos=1, final_s=10 * MIN, linea=9)
        self.assertFalse(madruga(cinco, nueve))

    def test_un_transbordo_mas_para_andar_poco_menos_tambien_madruga(self):
        """Irun → Hondarribia (#227): el L1 + BI05 sale 2 min antes y llega con el BI05 directo, andando 2,4 min menos
        con un transbordo más: sobra."""
        from plataforma.planificador.raptor import madruga
        directo = hecho(H8 + 5 * MIN, H8 + 22 * MIN, round(5.2 * MIN), final_s=3 * MIN, linea=1)
        cadena = hecho(H8 + 3 * MIN, H8 + 22 * MIN, round(2.6 * MIN), transbordos=1, final_s=3 * MIN, linea=2)
        self.assertTrue(madruga(directo, cadena))
        self.assertFalse(madruga(directo, hecho(H8 + 3 * MIN, H8 + 22 * MIN, round(2.6 * MIN), final_s=3 * MIN)))


class TestPrimera(unittest.TestCase):
    def test_la_parada_lejana_tiene_que_ganar_mucho(self):
        """Desde la puerta (1 min) frente a una parada a 12 min: con el recargo, la lejana cuesta 12 + 2 × 7 = 26 min
        más de paseo. La de la puerta va primera si llega hasta 24 min después; con 26, ya no."""
        lejos = hecho(H8, H8 + 30 * MIN, 12 * MIN, linea=1)
        for tarde, primera in ((24, 'puerta'), (26, 'lejos')):
            puerta = hecho(H8, H8 + (30 + tarde) * MIN, MIN, linea=2)
            res = elegir([lejos, puerta])
            self.assertIs(res[0][1], puerta if primera == 'puerta' else lejos, tarde)
            self.assertEqual(res[0][0], 'menos_a_pie')

    def test_ir_andando_va_primera_si_cuesta_menos(self):
        bus = hecho(H8 + 20 * MIN, H8 + 50 * MIN, 2 * MIN, final_s=2 * MIN)       # coste 50 + 4
        res = elegir([bus, andando(H8, 25 * MIN)])                                # coste 25 + 25
        self.assertEqual([r for r, _ in res][0], 'a_pie')


class TestSegundaYTercera(unittest.TestCase):
    def test_sin_andar_mas_entra_si_cuesta_hasta_15_min_mas(self):
        primera = hecho(H8, H8 + 30 * MIN, 2 * MIN, linea=1)
        for retraso, entra in ((criterio.MARGEN_COSTE_S, True), (criterio.MARGEN_COSTE_S + 1, False)):
            otra = hecho(H8 + 5 * MIN, H8 + 30 * MIN + retraso, 2 * MIN, linea=2)      # sale después: no es peor
            self.assertEqual(elegir([primera, otra]), [('menos_a_pie', primera)] + ([('intermedia', otra)] if entra else []))

    def test_andando_mas_solo_si_lo_paga_y_llega_10_min_antes(self):
        """Anda 9 min más que la primera, 5 de ellos con recargo: le cuesta 9 + 10 = 19 min de más. Llegando 10 min
        antes lo paga (10 ≥ 0,75 × 9) y es «más rápida»; 9 min antes, ni más rápida ni sale antes: no entra."""
        primera = hecho(H8, H8 + 40 * MIN, MIN, linea=1)
        for gana, entra in ((criterio.MAS_RAPIDA_AHORRO_S, True), (criterio.MAS_RAPIDA_AHORRO_S - 1, False)):
            rapida = hecho(H8 + 5 * MIN, H8 + 40 * MIN - gana, 10 * MIN, linea=2)
            self.assertEqual(elegir([primera, rapida]),
                             [('menos_a_pie', primera)] + ([('mas_rapida', rapida)] if entra else []), gana)

    def test_andando_mas_si_sale_5_min_antes_y_llega_5_min_antes(self):
        primera = hecho(H8 + 20 * MIN, H8 + 50 * MIN, MIN, linea=1)
        for antes, entra in ((criterio.SALE_YA_ANTES_S, True), (criterio.SALE_YA_ANTES_S - 1, False)):
            pronto = hecho(H8 + 20 * MIN - antes, H8 + 50 * MIN - criterio.SALE_YA_AHORRO_S, 7 * MIN, linea=2)
            self.assertEqual(elegir([primera, pronto]),
                             [('menos_a_pie', primera)] + ([('sale_ya', pronto)] if entra else []), antes)

    def test_lo_que_anda_de_mas_no_compensa_si_gana_poco(self):
        """Sale antes y llega 6 min antes, pero anda 9 min más (6 < 0,75 × 9): no entra."""
        primera = hecho(H8 + 20 * MIN, H8 + 50 * MIN, MIN, linea=1)
        pronto = hecho(H8 + 10 * MIN, H8 + 44 * MIN, 10 * MIN, linea=2)
        self.assertEqual(elegir([primera, pronto]), [('menos_a_pie', primera)])

    def test_empate_de_coste_desde_el_tramo_medio(self):
        """Cuesta como mucho 3 min más que la primera y anda más sin pagarlo: entra si empieza a ``MEDIO_M`` o menos."""
        primera = hecho(H8, H8 + 30 * MIN, round((criterio.MEDIO_M - 10) / VELOCIDAD_PIE), linea=1)
        for ini_m, entra in ((criterio.MEDIO_M, True), (criterio.MEDIO_M + 2, False)):
            # llega 1,5 min antes andando 3,6 min más: no lo paga (1,5 < 0,75 × 3,6), y cuesta unos 2,4 min más
            otra = hecho(H8, H8 + 28 * MIN + 30, ini_m / VELOCIDAD_PIE, final_s=round(3.5 * MIN), linea=2)
            self.assertLessEqual(coste_opcion(otra, H8) - coste_opcion(primera, H8), criterio.EMPATE_COSTE_S / MIN)
            self.assertEqual([r for r, _ in elegir([primera, otra])][1:], ['mas_rapida'] if entra else [], ini_m)


class TestCercana(unittest.TestCase):
    def test_la_cercana_solo_si_anda_menos_en_total(self):
        """Observación del revisor (#491): la primera empieza a más de 400 m; la cercana entra si anda menos en total
        que ella, nunca si anda más."""
        lejos = hecho(H8, H8 + 30 * MIN, 8 * MIN, linea=1)              # 600 m por la calle, 8 min a pie
        menos = hecho(H8, H8 + 50 * MIN, 3 * MIN, final_s=4 * MIN, linea=2)
        mas = hecho(H8, H8 + 50 * MIN, 3 * MIN, final_s=6 * MIN, linea=2)
        self.assertEqual(elegir([lejos, menos]), [('menos_a_pie', lejos), ('cercana', menos)])
        self.assertEqual(elegir([lejos, mas]), [('menos_a_pie', lejos)])

    def test_la_cercana_hasta_30_min_despues_y_con_un_transbordo(self):
        lejos = hecho(H8, H8 + 30 * MIN, 8 * MIN, linea=1)
        justo = hecho(H8, H8 + 30 * MIN + criterio.CERCANA_MARGEN_S, 3 * MIN, linea=2)
        tarde = hecho(H8, H8 + 30 * MIN + criterio.CERCANA_MARGEN_S + MIN, 3 * MIN, linea=2)
        dos = hecho(H8, H8 + 55 * MIN, 3 * MIN, transbordos=2, linea=3)
        self.assertEqual(elegir([lejos, justo]), [('menos_a_pie', lejos), ('cercana', justo)])
        self.assertEqual(elegir([lejos, tarde]), [('menos_a_pie', lejos)])
        self.assertEqual(elegir([lejos, dos]), [('menos_a_pie', lejos)])

    def test_aiete_miramon_lunes_0716(self):
        """Muestra del revisor: el 31 desde 595 m (11,9 min a pie) va primero; el 19 + BU11 desde 393 m anda 17,6 min y
        llega 16 min después: ya no sale como «cercana». El bus desde Aiete Pasealekua 66 llega 4 min antes con 4,8 min
        más a pie, cuesta menos de 1 min más y empieza a 603 m: entra por empate."""
        s = 7 * 3600 + 16 * MIN
        t = s - H8
        ini31, ini19, ini66 = round(595 / VELOCIDAD_PIE), round(393 / VELOCIDAD_PIE), round(603 / VELOCIDAD_PIE)
        el31 = hecho(H8 + t + 14 * MIN + 38, H8 + t + 34 * MIN + 7, ini31, final_s=round(11.9 * MIN) - ini31, linea=31)
        el19 = hecho(H8 + t + 26 * MIN + 9, H8 + t + 49 * MIN + 59, ini19, transbordos=1,
                     final_s=round(17.6 * MIN) - ini19, linea=19)
        aiete = hecho(H8 + t + 8 * MIN, H8 + t + 29 * MIN + 59, ini66, final_s=round(16.7 * MIN) - ini66, linea=66)
        res = elegir([el31, el19, aiete], salida=s)
        self.assertEqual(res, [('menos_a_pie', el31), ('mas_rapida', aiete)])

    def test_morlans_zurriola_lunes_0706(self):
        """Muestra del revisor: la primera, con un transbordo desde 425 m y 8,7 min a pie; la que empieza a 84 m anda
        17,7 min con otro transbordo y llega 18 min después: no sale como «cercana»."""
        s = 7 * 3600 + 6 * MIN
        ini1, ini2 = round(425 / VELOCIDAD_PIE), round(84 / VELOCIDAD_PIE)
        primera = hecho(s + 13 * MIN + 20, s + 42 * MIN + 41, ini1, transbordos=1, final_s=round(8.7 * MIN) - ini1,
                        linea=27)
        cerca = hecho(s + 17 * MIN + 24, s + 60 * MIN + 30, ini2, transbordos=1, final_s=round(17.7 * MIN) - ini2,
                      linea=35)
        self.assertEqual(elegir([primera, cerca], salida=s), [('menos_a_pie', primera)])


class TestVariedad(unittest.TestCase):
    def test_el_mismo_recorrido_mas_tarde_no_es_otra_opcion(self):
        primera = hecho(H8, H8 + 30 * MIN, 2 * MIN, linea=1)
        luego = hecho(H8 + 10 * MIN, H8 + 40 * MIN, 2 * MIN, linea=1)
        self.assertEqual(elegir([primera, luego]), [('menos_a_pie', primera)])

    def test_casi_iguales_no_salen_juntas(self):
        """Menos de 3 min de diferencia en la llegada y en lo andado: se queda la que menos cuesta (Aiete → Boulevard,
        el 31 y no el T1, que sale 1 min antes andando 1,7 min más)."""
        primera = hecho(H8 + 30 * MIN, H8 + 60 * MIN, MIN, linea=1)
        mucho = hecho(H8 + 25 * MIN, H8 + 54 * MIN, round(4.4 * MIN), linea=2)
        poco = hecho(H8 + 26 * MIN, H8 + 55 * MIN, round(2.7 * MIN), linea=3)
        res = elegir([primera, mucho, poco])
        self.assertIn(poco, [r for _, r in res])
        self.assertNotIn(mucho, [r for _, r in res])

    def test_nunca_tres_desde_la_misma_parada(self):
        def tres(parada_3):
            return [hecho(H8, H8 + 30 * MIN, 2 * MIN, linea=1, parada='Txara II'),
                    hecho(H8 + 4 * MIN, H8 + 34 * MIN, 2 * MIN, linea=2, parada='Txara II'),
                    hecho(H8 + 8 * MIN, H8 + 38 * MIN, 2 * MIN, linea=3, parada=parada_3)]
        self.assertEqual(len(elegir(tres('Otxoki'))), 3)
        self.assertEqual(len(elegir(tres('Txara II'))), 2)

    def test_nunca_tres_con_la_misma_primera_linea(self):
        def tres(linea_3):
            return [hecho(H8, H8 + 30 * MIN, 2 * MIN, linea=1, ruta=('33', 'a')),
                    hecho(H8 + 4 * MIN, H8 + 34 * MIN, 2 * MIN, linea=1, ruta=('33', 'b'), parada='Otxoki'),
                    hecho(H8 + 8 * MIN, H8 + 38 * MIN, 2 * MIN, linea=linea_3, ruta=('c',), parada='Baratzategi')]
        self.assertEqual(len(elegir(tres(9))), 3)
        self.assertEqual(len(elegir(tres(1))), 2)


class TestRodeos(unittest.TestCase):
    """Los rodeos se quitan por grupos de cerca y lejos: una opción lejana no quita una cercana (revisor en #499)."""

    @staticmethod
    def sitio():
        # todas las paradas en el destino: aquí solo cuenta el tiempo a bordo frente a la referencia
        s = types.SimpleNamespace(coords=[(43.3218, -1.9844)], indice={p: 0 for p in ('p', 'q', 'a', 'b')})
        s.sin_rodeos = lambda its, la, lo, *resto: Planificador.sin_rodeos(s, its, la, lo, *resto)
        return s

    def quitar_rodeos(self, its):
        return Planificador.sin_rodeos(self.sitio(), its, 43.3218, -1.9844)

    def test_loiola_boulevard_el_bus_desde_la_puerta_no_es_rodeo_del_tren_lejano(self):
        """Los números reales de Loiola → Boulevard del domingo a las 07:25. El E1 desde Anoeta (818 m de recta, 4 min a
        bordo) sería la referencia y el 28 desde Txiskuenea va 16 min a bordo: más de 1,5 × 4 + 10; el 17 (840 m) impide
        la excepción de los 600 m menos. Juntas, el tren lo quita; por grupos, el 28 (cerca) no se compara con él."""
        tren = Itinerario(26869, 28870, [Tramo('pie', 'origen', 'a', 26869, 27900, metros=818, acceso=(0, 180)),
                                         Tramo('viaje', 'a', 'b', 27900, 28140, patron=0, i_sube=0, i_baja=2),
                                         Tramo('pie', 'b', 'destino', 28140, 28870, metros=529, acceso=(180, 0))])
        bus = Itinerario(28061, 29383, [Tramo('pie', 'origen', 'p', 28061, 28278, metros=209),
                                        Tramo('viaje', 'p', 'q', 28278, 29243, patron=1, i_sube=1, i_baja=10),
                                        Tramo('pie', 'q', 'destino', 29243, 29383, metros=134)])
        otro = Itinerario(33790, 35334, [Tramo('pie', 'origen', 'p', 33790, 34007, metros=209),
                                         Tramo('viaje', 'p', 'q', 34007, 34678, patron=2, i_sube=0, i_baja=6),
                                         Tramo('pie', 'q', 'destino', 34678, 35334, metros=631)])
        quedan = Planificador.sin_rodeos_por_grupos(self.sitio(), [tren, bus, otro], 43.3218, -1.9844)
        self.assertTrue(any(r is bus for r in quedan))
        self.assertFalse(any(r is bus for r in self.quitar_rodeos([tren, bus, otro])))

    def test_una_alternativa_que_es_rodeo_de_la_primera_no_sale(self):
        """E4 de #228 (Andoain → Hospital): el BU06 directo va 61 min a bordo frente a los 31 del C1 + 17, que es la
        primera, y no llega antes ni anda 600 m menos. Si llegara 5 min antes que la primera, ya no sería rodeo."""
        sitio = types.SimpleNamespace(coords=[(43.29, -1.97)], indice={p: 0 for p in ('p', 'q', 'a', 'b', 'c')})
        primera = Itinerario(27600, 30240, [Tramo('pie', 'origen', 'a', 27600, 27840, metros=240),
                                            Tramo('viaje', 'a', 'b', 27840, 29040, patron=0, i_sube=0, i_baja=5),
                                            Tramo('viaje', 'b', 'c', 29400, 30000, patron=1, i_sube=0, i_baja=5),
                                            Tramo('pie', 'c', 'destino', 30000, 30240, metros=90)])
        bu06 = Itinerario(27360, 31380, [Tramo('pie', 'origen', 'p', 27360, 27600, metros=150),
                                         Tramo('viaje', 'p', 'q', 27600, 31260, patron=2, i_sube=0, i_baja=30),
                                         Tramo('pie', 'q', 'destino', 31260, 31380, metros=100)])
        self.assertTrue(Planificador.rodeo_de(sitio, bu06, primera, 43.29, -1.97))
        primera.llegada = bu06.llegada + 300
        self.assertFalse(Planificador.rodeo_de(sitio, bu06, primera, 43.29, -1.97))

    def test_dentro_del_mismo_grupo_el_rodeo_se_sigue_quitando(self):
        tren = Itinerario(0, 1200, [Tramo('pie', 'origen', 'a', 0, 300, metros=200),
                                    Tramo('viaje', 'a', 'b', 300, 540, patron=0, i_sube=0, i_baja=2),
                                    Tramo('pie', 'b', 'destino', 540, 1200, metros=500)])
        vuelta = Itinerario(0, 2400, [Tramo('pie', 'origen', 'p', 0, 300, metros=200),
                                      Tramo('viaje', 'p', 'q', 300, 2300, patron=1, i_sube=0, i_baja=9),
                                      Tramo('pie', 'q', 'destino', 2300, 2400, metros=80)])
        self.assertEqual(Planificador.sin_rodeos_por_grupos(self.sitio(), [tren, vuelta], 43.3218, -1.9844), [tren])


if __name__ == '__main__':
    unittest.main()
