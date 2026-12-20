"""Andar lo menos posible (#486), con trozos de la red real de Dbus del domingo 20/12/2026 y redes sintéticas.

Desde casa del director (Hego Intxaurrondo, junto a Txara II), «salir ahora»:

- a Zurriola a las 11:04, la primera opción era el 8 alcanzado en Zubiaurre 39 (12 min a pie), porque el de las 11:10
  ya había salido de Basotxiki; el 33 pasa por Txara II, en la puerta;
- a Sagüés a las 11:10, la primera era un bus desde Ulia (18 min a pie en total), y el 33 desde Txara II llega solo
  unos minutos después.

Criterio (``plataforma/planificador/criterio.py``): primero la mejor del nivel más bajo (lo que pasa cerca) de entre
las que llegan como mucho 20 min después de la más rápida; después, si de verdad aportan, la más rápida (10 min
antes), la que sale ya (5 min antes, y llega 5 min antes) y una intermedia. Cada una con su ``rol``. Los niveles y sus
umbrales se prueban en ``test_planificador_niveles``.

Datos: GTFS de Dbus del 14/12/2026, red del domingo 20/12, recortada a las paradas a 1 km del origen o del destino y a
los viajes de esa hora: paradas ``id: (nombre, lat, lon)`` y patrones ``(línea, paradas, [salidas de cada viaje])``.
"""

import copy
import unittest

from plataforma.planificador import criterio
from plataforma.planificador.api import itinerario_json
from plataforma.planificador.raptor import Planificador
from tests.plataforma.test_planificador_andar import LAT, al_oeste, hm, parada, patron, red_de as red_sintetica
from tests.plataforma.test_planificador_parada_cercana import red_de

ZURRIOLA = {'origen': (43.3142, -1.9555),
 'destino': (43.3265, -1.976),
 'salida': 39840,
 'paradas': {'25': ('Zurriola', 43.325133, -1.975354),
             '56': ('Boulevard 15', 43.322227, -1.983666),
             '57': ('Iparragirre 8', 43.322388, -1.975486),
             '60': ('Nafarroa 34', 43.323837, -1.968333),
             '62': ('Arbós Musikaria / Maestro Arbós', 43.321204, -1.964974),
             '64': ('Renfe Ategorrieta', 43.320315, -1.960327),
             '68': ('Basotxiki', 43.317164, -1.951416),
             '69': ('Julimasene', 43.317376, -1.947083),
             '70': ('Zubiaurre 117', 43.318444, -1.948705),
             '71': ('Zubiaurre 70', 43.319773, -1.951161),
             '72': ('Zabaltoki', 43.320106, -1.954189),
             '73': ('Zubiaurre 39', 43.320203, -1.957813),
             '74': ('Ategorrieta 31', 43.322213, -1.967991),
             '75': ('Galtzada Nagusia / Gran Vía 21', 43.323763, -1.973132),
             '76': ('Colón 17', 43.323167, -1.976941),
             '77': ('Askatasuna / Libertad 6', 43.3205, -1.979822),
             '92': ('Baratzategi 21', 43.312626, -1.952456),
             '93': ('Txara II', 43.314034, -1.95581),
             '94': ('Elosegi 43', 43.321661, -1.95679),
             '95': ('Mons 77', 43.316539, -1.955989),
             '96': ('Dbus Kotxerak', 43.318474, -1.961851),
             '97': ('Karmengo Andre Maria 65', 43.318905, -1.966592),
             '98': ('Karmengo Andre Maria 43', 43.317908, -1.968915),
             '100': ('Frantziskotarrak', 43.317447, -1.974743),
             '101': ('Mandasko Dukea 3', 43.320071, -1.974095),
             '131': ('Mirakruzgaña / Alto Miracruz II', 43.321376, -1.950209),
             '132': ('Ulia', 43.321505, -1.953475),
             '134': ('Jesuitak', 43.323306, -1.967417),
             '135': ('Mariaren Bihotza', 43.325939, -1.970839),
             '136': ('Kursaal', 43.324741, -1.976816),
             '156': ('Gipuzkoa Plaza', 43.321483, -1.981976),
             '165': ('Ategorrieta 65', 43.321935, -1.96215),
             '166': ('Ategorrieta 41', 43.322143, -1.967203),
             '192': ('Galtzada Nagusia / Gran Vía 27', 43.32348, -1.972767),
             '200': ('Madrid 17', 43.303588, -1.975605),
             '201': ('Madrid 3', 43.305305, -1.977339),
             '202': ('Antso Jakituna / Sancho Sabio 33', 43.308359, -1.979507),
             '203': ('Bizkaia pas. - Mundaiz zubia', 43.310823, -1.979109),
             '204': ('Gernikako Arbola', 43.313905, -1.979353),
             '205': ('Puente Maria Kristina zubia', 43.317773, -1.978906),
             '206': ('Groseko Anbulatorioa', 43.32544, -1.970415),
             '207': ('Askatasuna/Libertad 18', 43.319973, -1.981262),
             '241': ('Majisteritza Tol 14', 43.311455, -2.008976),
             '261': ('Begiristain II', 43.300917, -1.967944),
             '263': ('Txiskuenea', 43.296167, -1.966434),
             '265': ('Donostia Ospitalea II', 43.293155, -1.968951),
             '267': ('Ospitalea / Hospital II', 43.292842, -1.970226),
             '270': ('Onkologikoa II', 43.291674, -1.973414),
             '271': ('Miramon', 43.290114, -1.983252),
             '284': ('Barcelona 15', 43.309174, -1.971923),
             '286': ('Matigotxotegi', 43.318391, -1.963554),
             '288': ('Karmengo Andre Maria 3', 43.31655, -1.972058),
             '311': ('Unibertsitatea-Tol. 70 II', 43.307041, -2.008789),
             '315': ('Melodi-Pío Baroja 55', 43.308297, -1.991728),
             '344': ('Pio Baroja 15', 43.311268, -1.995797),
             '345': ('Pío Baroja 5', 43.314054, -1.99934),
             '347': ('Pio XII.a', 43.307427, -1.979967),
             '351': ('Zumalakarregi 8', 43.314907, -2.002125),
             '366': ('Garbera', 43.308156, -1.94813),
             '367': ('Otxoki', 43.31087, -1.954434),
             '368': ('Baratzategi 2', 43.313902, -1.959056),
             '369': ('Zarategi 71', 43.316321, -1.95381),
             '399': ('Barcelona 35', 43.311048, -1.972015),
             '425': ('Mikeletegi 12', 43.288076, -1.98193),
             '426': ('Poliklinika II', 43.290245, -1.979761),
             '452': ('Okendo 18', 43.321446, -1.980892),
             '494': ('Euskadi plaza', 43.321134, -1.977222),
             '524': ('Garroko zubia', 43.317884, -1.946544),
             '525': ('Gregorio Ordoñez', 43.305832, -1.973841),
             '591': ('Kotxerak - Mons', 43.318851, -1.960673),
             '629': ('Loiola', 43.312503, -1.967637)},
 'patrones': [('9',
               ['92', '93', '369', '95', '96', '286', '97', '98', '288', '100', '101', '494', '77', '452'],
               [[38820, 38933, 39018, 39109, 39284, 39351, 39407, 39478, 39554, 39673, 39762, 39883, 40011,
                 40056],
                [40020, 40129, 40200, 40286, 40484, 40566, 40624, 40710, 40793, 40900, 41000, 41110, 41215,
                 41260],
                [41220, 41329, 41400, 41486, 41684, 41766, 41824, 41910, 41993, 42100, 42200, 42310, 42415,
                 42460],
                [42120, 42187, 42263, 42352, 42537, 42603, 42654, 42735, 42835, 42936, 43021, 43138, 43259,
                 43304],
                [43020, 43087, 43163, 43252, 43437, 43503, 43554, 43635, 43735, 43836, 43921, 44038, 44159,
                 44204],
                [43920, 43997, 44070, 44155, 44326, 44402, 44465, 44563, 44650, 44754, 44845, 44961, 45068,
                 45113],
                [44820, 44897, 44970, 45055, 45226, 45302, 45365, 45463, 45550, 45654, 45745, 45861, 45968,
                 46013]]),
              ('29',
               ['92', '93', '369', '68', '69', '524', '70', '71', '72', '73', '64', '62', '74', '75', '136',
                '56'],
               [[38220, 38300, 38368, 38432, 38509, 38571, 38618, 38668, 38739, 38807, 38849, 38910, 39005,
                 39127, 39294, 39441],
                [39420, 39500, 39568, 39632, 39709, 39771, 39818, 39868, 39939, 40007, 40049, 40110, 40205,
                 40327, 40494, 40641],
                [40620, 40704, 40780, 40852, 40940, 41016, 41061, 41116, 41197, 41263, 41327, 41393, 41506,
                 41630, 41802, 41950],
                [41700, 41800, 41876, 41948, 42032, 42097, 42146, 42203, 42276, 42336, 42386, 42453, 42552,
                 42663, 42829, 42973],
                [42600, 42700, 42776, 42848, 42932, 42997, 43046, 43103, 43176, 43236, 43286, 43353, 43452,
                 43563, 43729, 43873],
                [43500, 43590, 43675, 43750, 43835, 43895, 43940, 43997, 44070, 44129, 44190, 44248, 44333,
                 44459, 44631, 44764],
                [44400, 44490, 44575, 44650, 44735, 44795, 44840, 44897, 44970, 45029, 45090, 45148, 45233,
                 45359, 45531, 45664]]),
              ('33', ['367', '368', '93', '369', '95', '591', '165', '166', '192', '76', '207'],
               [[38930, 39040, 39114, 39205, 39287, 39396, 39485, 39558, 39702, 39875, 40045],
                [40730, 40832, 40888, 40978, 41047, 41145, 41255, 41331, 41461, 41624, 41805],
                [42541, 42628, 42700, 42790, 42871, 42977, 43091, 43153, 43299, 43476, 43610],
                [44347, 44447, 44527, 44597, 44679, 44777, 44865, 44965, 45113, 45283, 45400]]),
              ('14', ['131', '132', '94', '165', '134', '135', '136', '156'],
               [[38706, 38758, 38796, 38891, 38958, 39048, 39165, 39314],
                [39859, 39919, 39962, 40061, 40128, 40204, 40328, 40473],
                [41059, 41119, 41162, 41261, 41328, 41404, 41528, 41673],
                [42285, 42339, 42380, 42486, 42586, 42675, 42791, 42955],
                [43472, 43530, 43572, 43658, 43737, 43819, 43934, 44086],
                [44672, 44730, 44772, 44858, 44937, 45019, 45134, 45286]]),
              ('8', ['68', '69', '524', '70', '71', '72', '73', '64', '62', '74', '75', '76', '77', '56'],
               [[39000, 39069, 39130, 39183, 39237, 39311, 39369, 39417, 39485, 39585, 39708, 39876, 39962,
                 40151],
                [40200, 40287, 40359, 40408, 40465, 40537, 40596, 40649, 40702, 40810, 40923, 41082, 41226,
                 41435],
                [41400, 41473, 41542, 41595, 41651, 41723, 41790, 41833, 41886, 41982, 42092, 42255, 42344,
                 42514],
                [42300, 42373, 42442, 42495, 42551, 42623, 42690, 42733, 42786, 42882, 42992, 43155, 43244,
                 43414],
                [43200, 43265, 43336, 43386, 43444, 43516, 43569, 43629, 43692, 43792, 43922, 44081, 44188,
                 44386],
                [44100, 44165, 44236, 44286, 44344, 44416, 44469, 44529, 44592, 44692, 44822, 44981, 45088,
                 45286],
                [45000, 45072, 45135, 45184, 45237, 45305, 45359, 45411, 45477, 45574, 45700, 45857, 45990,
                 46196]]),
              ('27',
               ['366', '367', '368', '93', '369', '95', '96', '286', '97', '98', '288', '629', '399', '284',
                '525', '201', '347', '315', '344', '345', '351', '241', '311'],
               [[39861, 40018, 40105, 40160, 40263, 40334, 40450, 40518, 40567, 40625, 40703, 40842, 40945,
                 40999, 41077, 41192, 41415, 41607, 41685, 41750, 41951, 42130, 42240]]),
              ('17',
               ['271', '425', '426', '270', '267', '265', '263', '261', '200', '201', '202', '203', '204',
                '205', '57', '25', '206', '60', '166'],
               [[38400, 38497, 38560, 38648, 38736, 38774, 38849, 38898, 39092, 39186, 39329, 39502, 39560,
                 39638, 39810, 39918, 40004, 40085, 40200],
                [39600, 39691, 39754, 39848, 39927, 39973, 40037, 40090, 40252, 40345, 40520, 40679, 40725,
                 40794, 40957, 41095, 41210, 41294, 41400],
                [40800, 40891, 40954, 41048, 41127, 41173, 41237, 41290, 41452, 41545, 41720, 41879, 41925,
                 41994, 42157, 42295, 42410, 42494, 42600],
                [42000, 42096, 42155, 42254, 42346, 42367, 42438, 42491, 42652, 42749, 42901, 43068, 43119,
                 43190, 43362, 43532, 43630, 43701, 43800],
                [43200, 43315, 43366, 43459, 43539, 43564, 43632, 43680, 43837, 43927, 44062, 44238, 44292,
                 44383, 44552, 44655, 44746, 44827, 44931],
                [44400, 44515, 44566, 44659, 44739, 44764, 44832, 44880, 45037, 45127, 45262, 45438, 45492,
                 45583, 45752, 45855, 45946, 46027, 46131]])]}

SAGUES = {'origen': (43.3142, -1.9555),
 'destino': (43.3285, -1.9838),
 'salida': 40200,
 'paradas': {'56': ('Boulevard 15', 43.322227, -1.983666),
             '62': ('Arbós Musikaria / Maestro Arbós', 43.321204, -1.964974),
             '64': ('Renfe Ategorrieta', 43.320315, -1.960327),
             '68': ('Basotxiki', 43.317164, -1.951416),
             '69': ('Julimasene', 43.317376, -1.947083),
             '70': ('Zubiaurre 117', 43.318444, -1.948705),
             '71': ('Zubiaurre 70', 43.319773, -1.951161),
             '72': ('Zabaltoki', 43.320106, -1.954189),
             '73': ('Zubiaurre 39', 43.320203, -1.957813),
             '74': ('Ategorrieta 31', 43.322213, -1.967991),
             '75': ('Galtzada Nagusia / Gran Vía 21', 43.323763, -1.973132),
             '76': ('Colón 17', 43.323167, -1.976941),
             '77': ('Askatasuna / Libertad 6', 43.3205, -1.979822),
             '92': ('Baratzategi 21', 43.312626, -1.952456),
             '93': ('Txara II', 43.314034, -1.95581),
             '94': ('Elosegi 43', 43.321661, -1.95679),
             '95': ('Mons 77', 43.316539, -1.955989),
             '96': ('Dbus Kotxerak', 43.318474, -1.961851),
             '97': ('Karmengo Andre Maria 65', 43.318905, -1.966592),
             '98': ('Karmengo Andre Maria 43', 43.317908, -1.968915),
             '100': ('Frantziskotarrak', 43.317447, -1.974743),
             '101': ('Mandasko Dukea 3', 43.320071, -1.974095),
             '102': ('Boulevard 3', 43.322622, -1.982549),
             '131': ('Mirakruzgaña / Alto Miracruz II', 43.321376, -1.950209),
             '132': ('Ulia', 43.321505, -1.953475),
             '133': ('Toki Eder', 43.321782, -1.959229),
             '134': ('Jesuitak', 43.323306, -1.967417),
             '135': ('Mariaren Bihotza', 43.325939, -1.970839),
             '136': ('Kursaal', 43.324741, -1.976816),
             '156': ('Gipuzkoa Plaza', 43.321483, -1.981976),
             '165': ('Ategorrieta 65', 43.321935, -1.96215),
             '166': ('Ategorrieta 41', 43.322143, -1.967203),
             '192': ('Galtzada Nagusia / Gran Vía 27', 43.32348, -1.972767),
             '207': ('Askatasuna/Libertad 18', 43.319973, -1.981262),
             '286': ('Matigotxotegi', 43.318391, -1.963554),
             '288': ('Karmengo Andre Maria 3', 43.31655, -1.972058),
             '367': ('Otxoki', 43.31087, -1.954434),
             '368': ('Baratzategi 2', 43.313902, -1.959056),
             '369': ('Zarategi 71', 43.316321, -1.95381),
             '421': ('Puente Zubiaurre zubia', 43.319898, -1.952022),
             '452': ('Okendo 18', 43.321446, -1.980892),
             '494': ('Euskadi plaza', 43.321134, -1.977222),
             '524': ('Garroko zubia', 43.317884, -1.946544),
             '591': ('Kotxerak - Mons', 43.318851, -1.960673)},
 'patrones': [('13', ['131', '132', '133', '134', '135', '136', '102'],
               [[39369, 39423, 39485, 39622, 39696, 39810, 39924],
                [39969, 40023, 40085, 40222, 40296, 40410, 40524],
                [41235, 41297, 41365, 41502, 41590, 41710, 41828],
                [41835, 41897, 41965, 42102, 42190, 42310, 42428],
                [43019, 43077, 43142, 43265, 43343, 43463, 43587],
                [43619, 43677, 43742, 43865, 43943, 44063, 44187],
                [44778, 44839, 44906, 45035, 45112, 45228, 45361],
                [45378, 45439, 45506, 45635, 45712, 45828, 45961]]),
              ('9',
               ['92', '93', '369', '95', '96', '286', '97', '98', '288', '100', '101', '494', '77', '452'],
               [[38820, 38933, 39018, 39109, 39284, 39351, 39407, 39478, 39554, 39673, 39762, 39883, 40011,
                 40056],
                [40020, 40129, 40200, 40286, 40484, 40566, 40624, 40710, 40793, 40900, 41000, 41110, 41215,
                 41260],
                [41220, 41329, 41400, 41486, 41684, 41766, 41824, 41910, 41993, 42100, 42200, 42310, 42415,
                 42460],
                [42120, 42187, 42263, 42352, 42537, 42603, 42654, 42735, 42835, 42936, 43021, 43138, 43259,
                 43304],
                [43020, 43087, 43163, 43252, 43437, 43503, 43554, 43635, 43735, 43836, 43921, 44038, 44159,
                 44204],
                [43920, 43997, 44070, 44155, 44326, 44402, 44465, 44563, 44650, 44754, 44845, 44961, 45068,
                 45113],
                [44820, 44897, 44970, 45055, 45226, 45302, 45365, 45463, 45550, 45654, 45745, 45861, 45968,
                 46013]]),
              ('29',
               ['92', '93', '369', '68', '69', '524', '70', '71', '72', '73', '64', '62', '74', '75', '136',
                '56'],
               [[39420, 39500, 39568, 39632, 39709, 39771, 39818, 39868, 39939, 40007, 40049, 40110, 40205,
                 40327, 40494, 40641],
                [40620, 40704, 40780, 40852, 40940, 41016, 41061, 41116, 41197, 41263, 41327, 41393, 41506,
                 41630, 41802, 41950],
                [41700, 41800, 41876, 41948, 42032, 42097, 42146, 42203, 42276, 42336, 42386, 42453, 42552,
                 42663, 42829, 42973],
                [42600, 42700, 42776, 42848, 42932, 42997, 43046, 43103, 43176, 43236, 43286, 43353, 43452,
                 43563, 43729, 43873],
                [43500, 43590, 43675, 43750, 43835, 43895, 43940, 43997, 44070, 44129, 44190, 44248, 44333,
                 44459, 44631, 44764],
                [44400, 44490, 44575, 44650, 44735, 44795, 44840, 44897, 44970, 45029, 45090, 45148, 45233,
                 45359, 45531, 45664],
                [45300, 45407, 45488, 45557, 45638, 45698, 45744, 45794, 45862, 45921, 45973, 46034, 46123,
                 46259, 46428, 46568]]),
              ('33', ['367', '368', '93', '369', '95', '591', '165', '166', '192', '76', '207'],
               [[38930, 39040, 39114, 39205, 39287, 39396, 39485, 39558, 39702, 39875, 40045],
                [40730, 40832, 40888, 40978, 41047, 41145, 41255, 41331, 41461, 41624, 41805],
                [42541, 42628, 42700, 42790, 42871, 42977, 43091, 43153, 43299, 43476, 43610],
                [44347, 44447, 44527, 44597, 44679, 44777, 44865, 44965, 45113, 45283, 45400]]),
              ('14', ['131', '132', '94', '165', '134', '135', '136', '156'],
               [[38706, 38758, 38796, 38891, 38958, 39048, 39165, 39314],
                [39859, 39919, 39962, 40061, 40128, 40204, 40328, 40473],
                [41059, 41119, 41162, 41261, 41328, 41404, 41528, 41673],
                [42285, 42339, 42380, 42486, 42586, 42675, 42791, 42955],
                [43472, 43530, 43572, 43658, 43737, 43819, 43934, 44086],
                [44672, 44730, 44772, 44858, 44937, 45019, 45134, 45286]]),
              ('31', ['421', '131', '132', '133', '134', '135', '136', '56'],
               [[38400, 38456, 38514, 38569, 38708, 38778, 38889, 39300],
                [42000, 42061, 42136, 42207, 42325, 42395, 42513, 42900],
                [45600, 45690, 45736, 45804, 45929, 45993, 46113, 46500]])]}


def consultar(caso, red=None):
    red = red or red_de(caso)
    plan = Planificador(red)
    return red, plan, plan.opciones(*caso['origen'], *caso['destino'], caso['salida'])


def resumen(plan, res):
    """[(rol, línea del primer vehículo o None, parada de subida o None)]."""
    salida = []
    for r in res:
        t = next((t for t in r.tramos if t.tipo == 'viaje'), None)
        salida.append((getattr(r, 'rol', None), t and plan.patrones[t.patron]['datos']['linea'],
                       t and plan.red['paradas'][t.desde]['nombre']))
    return salida


def con_retraso(caso, linea, primera_parada, segundos):
    """El caso con los viajes de ``linea`` que salen de ``primera_parada`` a esa hora ``segundos`` más tarde (tiempo
    real simulado, como la red con horas previstas del servicio)."""
    caso = copy.deepcopy(caso)
    for l, ids, viajes in caso['patrones']:
        if l == linea and caso['paradas'][ids[0]][0] == primera_parada:
            for v in viajes:
                v[:] = [x + segundos for x in v]
    return caso


class TestZurriola(unittest.TestCase):
    def test_primero_desde_txara_ii_y_el_8_alcanzado_detras_explicado(self):
        red, plan, res = consultar(ZURRIOLA)
        roles = resumen(plan, res)
        self.assertEqual(roles[0][0], 'menos_a_pie')
        # #491: el 29, que llega con el 33 andando 3 min menos, o el 33 o el 9, siempre desde Txara II
        self.assertIn(roles[0][1:], [('29', 'Txara II'), ('33', 'Txara II'), ('9', 'Txara II')], roles)
        ocho = [r for r in res if resumen(plan, [r])[0][1] == '8']
        self.assertEqual(len(ocho), 1, roles)
        self.assertIn(getattr(ocho[0], 'rol', None), ('mas_rapida', 'sale_ya'))
        alcance = itinerario_json(red, plan, ocho[0], (*ZURRIOLA['origen'], 'casa'),
                                  (*ZURRIOLA['destino'], 'Zurriola')).get('alcance') or {}
        self.assertEqual((alcance.get('parada_cercana'), alcance.get('paso_cercana')), ('Basotxiki', '11:10'))
        self.assertEqual(alcance.get('parada_cercana_id'), 'dbus:68')
        self.assertIn(alcance.get('parada_alcance'), ('Zabaltoki', 'Zubiaurre 39', 'Zubiaurre 70', 'Zubiaurre 117'))
        # nada casi igual: ni dos con la misma línea y parada de subida, ni más de tres
        subidas = [x[1:] for x in roles]
        self.assertEqual(len(subidas), len(set(subidas)))
        self.assertLessEqual(len(res), criterio.MAX_OPCIONES)

    def test_campos_a_pie(self):
        red, plan, res = consultar(ZURRIOLA)
        j = itinerario_json(red, plan, res[0], (*ZURRIOLA['origen'], 'casa'), (*ZURRIOLA['destino'], 'Zurriola'))
        self.assertEqual(j.get('rol'), 'menos_a_pie')
        self.assertIn('alcance', j)
        self.assertIsNone(j['alcance'])
        self.assertLessEqual(j['a_pie_inicio_m'], criterio.CERCA_M)
        self.assertEqual(j['a_pie_total_m'], j['caminando_m'])
        self.assertAlmostEqual(j['a_pie_inicio_m'] + j['a_pie_final_m'], j['a_pie_total_m'], delta=1)  # redondeo
        self.assertEqual(j['a_pie_inicio_s'] + j['a_pie_final_s'], j['a_pie_total_s'])
        self.assertEqual(j['a_pie_inicio_s'], res[0].tramos[0].llegada - res[0].tramos[0].salida)

class TestZurriolaConTiempoReal(unittest.TestCase):
    def test_el_8_con_retraso_se_coge_en_basotxiki_sin_alcance(self):
        """Si el 8 sale de Basotxiki a las 11:13 (3 min tarde), a las 11:12 se llega a tiempo: es el mismo bus en
        Basotxiki, sin alcance. Desde #491 no sale en la lista: el 9 desde Txara II sale 3 min después y llega 4 min
        más tarde andando 3,7 min menos, y el 8 ya no sale 5 min antes que todas."""
        caso = con_retraso(ZURRIOLA, '8', 'Basotxiki', 3 * 60)
        red, plan, res = consultar(caso)
        self.assertEqual(resumen(plan, res), [('menos_a_pie', '29', 'Txara II'), ('mas_rapida', '9', 'Txara II')])
        rapida = plan.planificar(*caso['origen'], *caso['destino'], caso['salida'])
        self.assertIn(('8', 'Basotxiki'), [x[1:] for x in resumen(plan, rapida)])
        for r in res + rapida:
            self.assertIsNone(getattr(r, 'alcance', None))
            if resumen(plan, [r])[0][1] == '8':
                self.assertEqual(resumen(plan, [r])[0][2], 'Basotxiki')

    def test_con_4_min_de_retraso_el_9_casi_igual_sustituye_al_8(self):
        """Con 4 min de retraso el 8 (sale 11:05:55, llega 11:32:41, 14,7 min a pie) y el 9 desde Txara II (sale 11:08:17,
        llega 11:35:39, 11 min a pie) salen y llegan con menos de 3 min de diferencia: «sale ya» es el 9, que anda
        menos. Desde #491 va primero el 29 desde Txara II (llega con el 33 andando 3 min menos) y el 9 debajo, que
        llega antes que él; el 8 ya no sale 5 min antes que todas."""
        red, plan, res = consultar(con_retraso(ZURRIOLA, '8', 'Basotxiki', 4 * 60))
        self.assertEqual(resumen(plan, res), [('menos_a_pie', '29', 'Txara II'), ('mas_rapida', '9', 'Txara II')])

    def test_sale_ya_casi_igual_gana_la_que_menos_anda(self):
        """Dos que salen y llegan con menos de 3 min de diferencia: de las dos sale solo la que menos anda (Aiete →
        Boulevard, el 31 y no el T1). Los mismos datos que antes de #491: el ``hecho`` de las pruebas de coste recibe
        segundos a pie y no metros (100, 300 y 200 m son 80, 240 y 160 s a 1,25 m/s). Con el coste de #491, «poco»
        llega 5 min antes que «primera» y cuesta menos, así que va primera; «mucho» es casi igual que ella y no sale, y
        «primera», que anda menos, entra de 2.ª (no anda más y cuesta menos de 15 min más)."""
        from tests.plataforma.test_planificador_coste import elegir, hecho
        h = 8 * 3600
        primera = hecho(h + 1800, h + 3600, 80, linea=1)     # 100 m
        mucho = hecho(h + 1500, h + 3240, 240, linea=2)     # 300 m; sale 5 min antes que la primera; llega 6 min antes
        poco = hecho(h + 1560, h + 3300, 160, linea=3)      # 200 m; sale 1 min después y llega 1 min después que mucho
        self.assertEqual(elegir([primera, mucho, poco]), [('menos_a_pie', poco), ('intermedia', primera)])

    def test_el_8_en_hora_se_alcanza(self):
        red, plan, res = consultar(con_retraso(ZURRIOLA, '8', 'Basotxiki', 0))
        self.assertTrue(any(getattr(r, 'alcance', None) for r in res))


class TestSagues(unittest.TestCase):
    def test_primero_desde_txara_ii_y_ulia_no_sale(self):
        """El bus desde Ulia llega unos 3,5 min antes con 12 min más a pie: ni más rápida (10 min) ni sale ya
        (llegar 5 min antes). #491: primero el 33 o el 29 desde Txara II (el 29 anda 1,9 min menos, pero sale 3 min
        antes y llega 1 min después: con lo que cuesta salir antes, sobra al lado del 33)."""
        _red, plan, res = consultar(SAGUES)
        roles = resumen(plan, res)
        self.assertIn(roles[0], [('menos_a_pie', '33', 'Txara II'), ('menos_a_pie', '29', 'Txara II')])
        self.assertNotIn('Ulia', [x[2] for x in roles])


O = -1.950


def red_lineal(paradas_m, viajes):
    """Paradas a ``paradas_m`` metros al oeste del origen (``O``) con un bus cada una al destino ``D`` (6 km):
    ``viajes`` = [(salida, llegada)] por parada."""
    paradas = {f'bus:P{i}': parada('bus', f'P{i}', LAT + 0.0003 * i, al_oeste(O, m)) for i, m in enumerate(paradas_m)}
    paradas['bus:D'] = parada('bus', 'D', LAT, al_oeste(O, 6000))
    patrones = [patron(f'bus:{i}', f'L{i}', [f'bus:P{i}', 'bus:D'], [list(v)]) for i, v in enumerate(viajes)]
    return red_sintetica(paradas, patrones)


def opciones_lineal(paradas_m, viajes, salida=hm(8, 0)):
    red = red_lineal(paradas_m, viajes)
    plan = Planificador(red)
    return [(getattr(r, 'rol', None), plan.patrones[next(t for t in r.tramos if t.tipo == 'viaje').patron]['datos']['linea'])
            for r in plan.opciones(LAT, O, LAT, al_oeste(O, 6000), salida, 3, None, ['bus:D'])]


class TestSinNadaCerca(unittest.TestCase):
    def test_la_lejana_va_primera(self):
        """Solo hay una parada, a 700 m (unos 900 m por la calle): es la de menos a pie."""
        self.assertEqual(opciones_lineal([700], [(hm(8, 20), hm(8, 40))]), [('menos_a_pie', 'L0')])


class TestEmpateYMargen(unittest.TestCase):
    def test_lo_mismo_a_pie_decide_la_llegada(self):
        """Dos paradas a 100 y 140 m (menos de 1 min de diferencia): va primera la que llega antes."""
        res = opciones_lineal([100, 140], [(hm(8, 20), hm(8, 50)), (hm(8, 10), hm(8, 40))])
        self.assertEqual(res[0], ('menos_a_pie', 'L1'))

    def test_menos_a_pie_aunque_llegue_19_min_despues(self):
        """A 50 m, llega a las 9:09; a 600 m (unos 13 min por la calle), a las 8:50: va primero el de la puerta y el
        otro, que llega 19 min antes, como «más rápida»."""
        res = opciones_lineal([50, 600], [(hm(8, 39), hm(9, 9)), (hm(8, 20), hm(8, 50))])
        self.assertEqual(res, [('menos_a_pie', 'L0'), ('mas_rapida', 'L1')])

    def test_si_la_de_la_puerta_llega_21_min_despues_no_va_primera(self):
        res = opciones_lineal([50, 600], [(hm(8, 41), hm(9, 11)), (hm(8, 20), hm(8, 50))])
        self.assertEqual(res[0], ('menos_a_pie', 'L1'))

    def test_mas_rapida_solo_si_ahorra_10_min(self):
        """9 min antes no es «más rápida»; como sale antes y llega 5 min antes o más, y anda 7 min más (menos que lo que
        gana, #488), sale como «sale ya». Si llega solo 4 min antes, no sale."""
        res = opciones_lineal([50, 450], [(hm(8, 29), hm(8, 59)), (hm(8, 20), hm(8, 50))])
        self.assertEqual(res, [('menos_a_pie', 'L0'), ('sale_ya', 'L1')])
        res = opciones_lineal([50, 450], [(hm(8, 24), hm(8, 54)), (hm(8, 20), hm(8, 50))])
        self.assertEqual(res, [('menos_a_pie', 'L0')])


class TestTresPapeles(unittest.TestCase):
    def test_sale_ya_solo_si_sale_antes_que_las_demas(self):
        """L0 a 50 m llega a las 9:00 (menos a pie); L1 a 600 m sale a las 8:15 y llega a las 8:40 (más rápida); L2 a
        450 m sale a las 8:20 y llega a las 8:50: no es «sale ya» (sale después que L1) sino la intermedia."""
        res = opciones_lineal([50, 600, 450], [(hm(8, 30), hm(9, 0)), (hm(8, 15), hm(8, 40)), (hm(8, 20), hm(8, 50))])
        self.assertEqual(res, [('menos_a_pie', 'L0'), ('mas_rapida', 'L1'), ('intermedia', 'L2')])


if __name__ == '__main__':
    unittest.main()
