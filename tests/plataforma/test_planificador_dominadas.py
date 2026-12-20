"""Opciones dominadas y buses peores que andar (#486, CAMBIOS del probador en #488), con trozos de la red que usó el
probador (GTFS de Dbus y Euskotren del 19/12/2026, domingo 20/12), sin tiempo real.

Nunca se enseña una opción peor en todo que otra posible, ir andando incluido: anda lo mismo o más de verdad, no tiene
menos transbordos, llega en el mismo minuto o más tarde y sale en el mismo minuto o antes (#491). «Más rápida» o «sale
ya», solo si lo que se gana en la llegada es al menos 0,75 min por cada minuto que se anda de más.

- Loiola → Egia a las 22:15: salía primero el 28 (28 min a pie, llega 22:59), peor en todo que ir andando (19 min,
  22:34).
- Antiguo → Ondarreta a las 18:48: andando son 3 min, y salían además el 16 y el 5 como «más rápida» (19:07).
- Casa del director → Sagüés a las 11:10: volvía el 14 desde Ulia como «sale ya», 6 min antes por 9 min más a pie.

Mismo formato que ``test_planificador_niveles``.
"""

import unittest

from plataforma.planificador import criterio
from plataforma.red_multimodal.red import VELOCIDAD_PIE
from tests.plataforma.test_planificador_coste import H8, elegir, hecho
from tests.plataforma.test_planificador_niveles import consultar, resumen

LOIOLA_EGIA = {'origen': (43.30799, -1.96611),
 'destino': (43.316784, -1.972239),
 'salida': 80100,
 'paradas': {'dbus:1': ('Boulevard 9', 43.322473, -1.983021, 'bus'),
             'dbus:10': ('Loiola 12', 43.308724, -1.966949, 'bus'),
             'dbus:103': ('Askatasuna 21', 43.319493, -1.982034, 'bus'),
             'dbus:104': ('Pinudi / Pinares M.16', 43.321949, -1.974717, 'bus'),
             'dbus:105': ('Euskal Herria / Vasconia', 43.322266, -1.971863, 'bus'),
             'dbus:106': ('Jai Alai', 43.322042, -1.967044, 'bus'),
             'dbus:107': ('Erlojua / Reloj', 43.321674, -1.960243, 'bus'),
             'dbus:157': ('Askatasuna / Libertad 7', 43.320101, -1.980458, 'bus'),
             'dbus:17': ('Easo 19', 43.317115, -1.983936, 'bus'),
             'dbus:225': ('Askatasuna / Libertad 31', 43.318992, -1.983399, 'bus'),
             'dbus:26': ('Madrid 19', 43.303443, -1.975447, 'bus'),
             'dbus:261': ('Begiristain II', 43.300917, -1.967944, 'bus'),
             'dbus:27': ('Madrid 5', 43.305105, -1.977108, 'bus'),
             'dbus:28': ('Antso Jakituna / Sancho Sabio 35', 43.308215, -1.979485, 'bus'),
             'dbus:29': ('Antso Jakituna / Sancho Sabio 11', 43.310371, -1.979881, 'bus'),
             'dbus:30': ('Easo plaza', 43.31378, -1.981587, 'bus'),
             'dbus:32': ('Okendo 11', 43.320648, -1.980313, 'bus'),
             'dbus:34': ('Boulevard 17', 43.322112, -1.983915, 'bus'),
             'dbus:37': ('Okendo 5', 43.320911, -1.980481, 'bus'),
             'dbus:38': ('Loiola Parking II', 43.311248, -1.969274, 'bus'),
             'dbus:402': ('Barcelona 26', 43.311099, -1.971743, 'bus'),
             'dbus:405': ('Barcelona 10', 43.30927, -1.971613, 'bus'),
             'dbus:452': ('Okendo 18', 43.321446, -1.980892, 'bus'),
             'dbus:5': ('Antso Jakituna / Sancho Sabio 28', 43.30801, -1.979748, 'bus'),
             'dbus:643': ('Madrid 20', 43.303837, -1.97623, 'bus'),
             'dbus:8': ('Toribio Alzaga', 43.305056, -1.973657, 'bus'),
             'dbus:81': ('Epaitegiak / Juzgados', 43.319785, -1.974408, 'bus'),
             'dbus:82': ('Tabakalera', 43.317305, -1.974968, 'bus'),
             'dbus:83': ('Egia 24', 43.316364, -1.972443, 'bus'),
             'dbus:84': ('Ametzagaña 14', 43.316375, -1.970655, 'bus'),
             'dbus:85': ('María Reina', 43.317584, -1.967909, 'bus'),
             'dbus:86': ('Polloe - Ametzagaña 58', 43.318142, -1.965951, 'bus'),
             'dbus:87': ('Tolaregoia', 43.315608, -1.964502, 'bus'),
             'dbus:88': ('Beharko', 43.313737, -1.960785, 'bus'),
             'dbus:9': ('La Salle', 43.3099, -1.967583, 'bus'),
             'euskotren:ES:Euskotren:Quay:2590_Plataforma_Q2:': ('Anoeta', 43.302124, -1.975369, 'tren'),
             'euskotren:ES:Euskotren:Quay:2608_Plataforma_Q2:': ('Loiola', 43.310455, -1.968129, 'tren'),
             'euskotren:ES:Euskotren:Quay:2648_Plataforma_Q2:': ('Intxaurrondo', 43.314087, -1.954786, 'tren'),
             'euskotren:ES:Euskotren:Quay:2802_Plataforma_Q2:': ('Amara', 43.310355, -1.982234, 'tren'),
             'euskotren:ES:Euskotren:Quay:2804_Plataforma_Q2:': ('Kontxa-Zentroa', 43.317072, -1.983645, 'tren')},
 'patrones': [('28', 'bus',
               ['dbus:261', 'dbus:26', 'dbus:27', 'dbus:28', 'dbus:29', 'dbus:30', 'dbus:17', 'dbus:32', 'dbus:1'],
               [[78412, 78555, 78661, 78782, 78858, 78931, 79061, 79209, 79338],
                [78892, 79035, 79141, 79262, 79338, 79411, 79541, 79689, 79818],
                [80026, 80155, 80267, 80389, 80468, 80542, 80675, 80826, 80957],
                [82597, 82725, 82826, 82946, 83014, 83080, 83206, 83342, 83469]]),
              ('5', 'bus', ['dbus:225', 'dbus:37', 'dbus:34'],
               [[79307, 79435, 79578], [79907, 80035, 80178], [82209, 82317, 82420]]),
              ('9', 'bus',
               ['dbus:452', 'dbus:157', 'dbus:81', 'dbus:82', 'dbus:83', 'dbus:84', 'dbus:85', 'dbus:86', 'dbus:87',
                'dbus:88'],
               [[79800, 79857, 80078, 80135, 80202, 80266, 80327, 80381, 80437, 80494],
                [81000, 81063, 81267, 81321, 81393, 81464, 81521, 81572, 81626, 81687],
                [82800, 82863, 83067, 83121, 83193, 83264, 83321, 83372, 83426, 83487]]),
              ('26', 'bus',
               ['dbus:5', 'dbus:643', 'dbus:8', 'dbus:405', 'dbus:402', 'dbus:38', 'dbus:9', 'dbus:10'],
               [[78338, 78471, 78622, 78731, 78777, 78862, 78923, 78972],
                [79597, 79721, 79870, 79974, 80021, 80123, 80183, 80230],
                [80797, 80921, 81070, 81174, 81221, 81323, 81383, 81430],
                [82267, 82453, 82592, 82689, 82734, 82815, 82882, 82927]]),
              ('28', 'bus', ['dbus:261', 'dbus:26', 'dbus:27', 'dbus:28', 'dbus:29', 'dbus:30', 'dbus:17'],
               [[79606, 79735, 79847, 79969, 80048, 80122, 80255],
                [80506, 80635, 80747, 80869, 80948, 81022, 81155],
                [80926, 81055, 81167, 81289, 81368, 81442, 81575],
                [81397, 81525, 81626, 81746, 81814, 81880, 82006],
                [84997, 85125, 85226, 85346, 85414, 85480, 85606]]),
              ('13', 'bus', ['dbus:103', 'dbus:104', 'dbus:105', 'dbus:106', 'dbus:107'],
               [[81126, 81299, 81371, 81425, 81520], [85026, 85199, 85271, 85325, 85420]]),
              ('T1', 'tren',
               ['euskotren:ES:Euskotren:Quay:2648_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2608_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2590_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2802_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2804_Plataforma_Q2:'],
               [[79440, 79560, 79680, 79800, 79920], [81240, 81360, 81480, 81600, 81720],
                [83040, 83160, 83280, 83400, 83520]])]}

ANTIGUO_ONDARRETA = {'origen': (43.31524, -2.00242),
 'destino': (43.316707, -2.002012),
 'salida': 67680,
 'paradas': {'dbus:167': ('Satrustegi I', 43.315623, -2.001632, 'bus'),
             'dbus:168': ('Satrustegi II', 43.316698, -2.00508, 'bus'),
             'dbus:169': ('Funikularra', 43.319131, -2.006323, 'bus'),
             'dbus:170': ('La Sirena', 43.314632, -2.007728, 'bus'),
             'dbus:171': ('Igeldo 81', 43.314708, -2.0124, 'bus'),
             'dbus:172': ('Cristóbal Balenciaga 2', 43.318444, -2.016459, 'bus'),
             'dbus:188': ('Cristóbal Balenciaga 1', 43.317938, -2.016282, 'bus'),
             'dbus:189': ('Igeldo 57', 43.314292, -2.012247, 'bus'),
             'dbus:190': ('Iruñea', 43.314435, -2.004772, 'bus'),
             'dbus:226': ('Aiete 53', 43.307358, -1.992495, 'bus'),
             'dbus:227': ('Iza', 43.309983, -1.99096, 'bus'),
             'dbus:228': ('Aiete 1', 43.310772, -1.98964, 'bus'),
             'dbus:239': ('Zumalakarregi 10', 43.314721, -2.002449, 'bus'),
             'dbus:240': ('Antiguoko Anbulatorioa', 43.313464, -2.004997, 'bus'),
             'dbus:241': ('Majisteritza Tol 14', 43.311455, -2.008976, 'bus'),
             'dbus:273': ('Mikeleteak 4', 43.313961, -2.00002, 'bus'),
             'dbus:275': ('Portuenea 2', 43.310646, -1.998779, 'bus'),
             'dbus:277': ('Unibertsitatea Tol.70 I', 43.307912, -2.009576, 'bus'),
             'dbus:289': ('Igeldo 25', 43.314827, -2.007404, 'bus'),
             'dbus:298': ('Mirakontxa', 43.314335, -1.992319, 'bus'),
             'dbus:299': ('Miramar jauregia/ Palacio Miramar', 43.314297, -1.996179, 'bus'),
             'dbus:300': ('Baenako Dukea', 43.313057, -1.996545, 'bus'),
             'dbus:301': ('Sanserreka', 43.311337, -1.993466, 'bus'),
             'dbus:302': ('Sanserreka-Polikiroldegia', 43.30934, -1.993622, 'bus'),
             'dbus:314': ('Lazkano', 43.309354, -1.990157, 'bus'),
             'dbus:315': ('Melodi-Pío Baroja 55', 43.308297, -1.991728, 'bus'),
             'dbus:316': ('Sanserreka 33', 43.309356, -1.993375, 'bus'),
             'dbus:317': ('Sanserreka 25', 43.311617, -1.993535, 'bus'),
             'dbus:318': ('Baenako Dukea 1', 43.313166, -1.996641, 'bus'),
             'dbus:319': ('Mirakontxa 42', 43.314203, -1.995811, 'bus'),
             'dbus:320': ('Mirakontxa 28', 43.314313, -1.991924, 'bus'),
             'dbus:322': ('Gantxegi', 43.308998, -1.996685, 'bus'),
             'dbus:323': ('Portuenea 20 I', 43.309919, -1.997015, 'bus'),
             'dbus:324': ('Portuenea 49', 43.309333, -1.995977, 'bus'),
             'dbus:325': ('Dr. Marañón', 43.308222, -1.994491, 'bus'),
             'dbus:326': ('Muntomar', 43.308198, -1.996859, 'bus'),
             'dbus:327': ('Pinu bidea / C. de los Pinos', 43.307207, -1.997825, 'bus'),
             'dbus:328': ('Gurutzealde- Heriz 153', 43.307838, -2.000034, 'bus'),
             'dbus:329': ('Itsasaurre', 43.30878, -2.000696, 'bus'),
             'dbus:330': ('Seminarioa-Heriz 82', 43.31078, -2.002846, 'bus'),
             'dbus:331': ('Avanco', 43.308561, -2.004399, 'bus'),
             'dbus:339': ('Pío Baroja 4', 43.313856, -1.999355, 'bus'),
             'dbus:340': ('Pío Baroja 10', 43.311324, -1.996018, 'bus'),
             'dbus:344': ('Pio Baroja 15', 43.311268, -1.995797, 'bus'),
             'dbus:345': ('Pío Baroja 5', 43.314054, -1.99934, 'bus'),
             'dbus:350': ('Zumalakarregi 9', 43.314771, -2.002016, 'bus'),
             'dbus:375': ('Aizkorri', 43.308951, -2.003714, 'bus'),
             'dbus:39': ('Zubieta plaza', 43.315713, -1.987326, 'bus'),
             'dbus:52': ('Resurrección Mª de Azkue 32', 43.308256, -2.007684, 'bus'),
             'dbus:53': ('Resurrección Mª de Azkue', 43.31059, -2.007868, 'bus'),
             'dbus:54': ('Bentaberri', 43.312319, -2.004831, 'bus'),
             'dbus:55': ('Matia', 43.314228, -2.001655, 'bus'),
             'dbus:576': ('Julianategi-Unibertsitatea', 43.309921, -2.010739, 'bus'),
             'dbus:577': ('Tontorgoxo', 43.310661, -2.011936, 'bus'),
             'dbus:578': ('Arriola 26', 43.311192, -2.014036, 'bus'),
             'dbus:595': ('Igeldo pasealekua 72', 43.313948, -2.00986, 'bus')},
 'patrones': [('18', 'bus',
               ['dbus:273', 'dbus:275', 'dbus:322', 'dbus:323', 'dbus:324', 'dbus:325', 'dbus:326', 'dbus:327',
                'dbus:328', 'dbus:329', 'dbus:330', 'dbus:375', 'dbus:331'],
               [[65927, 66026, 66066, 66108, 66157, 66212, 66268, 66297, 66333, 66359, 66406, 66465, 66480],
                [67098, 67194, 67240, 67282, 67326, 67379, 67430, 67463, 67501, 67537, 67590, 67666, 67680],
                [68298, 68394, 68440, 68482, 68526, 68579, 68630, 68663, 68701, 68737, 68790, 68866, 68880],
                [69530, 69620, 69665, 69707, 69757, 69810, 69865, 69894, 69928, 69961, 70006, 70065, 70080],
                [70708, 70793, 70842, 70882, 70923, 70979, 71035, 71062, 71096, 71134, 71185, 71249, 71280],
                [71908, 71993, 72042, 72082, 72123, 72179, 72235, 72262, 72296, 72334, 72385, 72449, 72480]]),
              ('5', 'bus', ['dbus:55', 'dbus:54', 'dbus:53', 'dbus:52'],
               [[66125, 66219, 66303, 66376], [66665, 66759, 66843, 66916], [67684, 67784, 67876, 67951],
                [68164, 68264, 68356, 68431], [68704, 68804, 68896, 68971], [69751, 69849, 69940, 70013],
                [70294, 70392, 70483, 70557], [71270, 71366, 71446, 71519], [71750, 71846, 71926, 71999],
                [72290, 72386, 72466, 72539]]),
              ('16', 'bus',
               ['dbus:298', 'dbus:299', 'dbus:300', 'dbus:301', 'dbus:302', 'dbus:344', 'dbus:345', 'dbus:167',
                'dbus:168', 'dbus:169', 'dbus:170', 'dbus:595', 'dbus:171', 'dbus:172'],
               [[67004, 67060, 67091, 67128, 67169, 67243, 67316, 67440, 67507, 67556, 67667, 67706, 67752, 67855],
                [68843, 68902, 68933, 68971, 69020, 69086, 69158, 69265, 69326, 69383, 69487, 69521, 69560, 69674],
                [70617, 70667, 70695, 70743, 70793, 70875, 70955, 71069, 71129, 71176, 71271, 71300, 71349, 71461],
                [72417, 72480, 72522, 72562, 72602, 72669, 72743, 72833, 72901, 72944, 73048, 73087, 73140,
                 73245]]),
              ('16', 'bus',
               ['dbus:188', 'dbus:189', 'dbus:289', 'dbus:168', 'dbus:169', 'dbus:190', 'dbus:350', 'dbus:339',
                'dbus:340', 'dbus:316', 'dbus:317', 'dbus:318', 'dbus:319', 'dbus:320', 'dbus:39'],
               [[66150, 66287, 66356, 66440, 66504, 66683, 66781, 66892, 66963, 67041, 67102, 67140, 67181, 67241,
                 67338],
                [67948, 68071, 68138, 68207, 68256, 68432, 68530, 68634, 68717, 68803, 68848, 68884, 68925, 68972,
                 69058],
                [69783, 69921, 69987, 70053, 70110, 70271, 70356, 70455, 70525, 70619, 70673, 70708, 70749, 70800,
                 70898],
                [71503, 71599, 71663, 71737, 71784, 71910, 71979, 72082, 72162, 72249, 72309, 72354, 72386, 72441,
                 72534]]),
              ('45', 'bus', ['dbus:239', 'dbus:240', 'dbus:241', 'dbus:277'],
               [[67012, 67098, 67195, 67279], [68824, 68917, 68998, 69081], [70684, 70764, 70846, 70920],
                [72416, 72495, 72598, 72679]]),
              ('25', 'bus', ['dbus:239', 'dbus:240', 'dbus:241', 'dbus:277'],
               [[67086, 67169, 67258, 67343], [69226, 69299, 69394, 69476], [70753, 70829, 70927, 71010],
                [72750, 72839, 72936, 73010]]),
              ('35', 'bus',
               ['dbus:226', 'dbus:227', 'dbus:228', 'dbus:314', 'dbus:315', 'dbus:344', 'dbus:345', 'dbus:239',
                'dbus:240', 'dbus:241', 'dbus:576', 'dbus:577', 'dbus:578'],
               [[69233, 69320, 69343, 69391, 69441, 69517, 69571, 69676, 69712, 69777, 69825, 69856, 69885],
                [72859, 72936, 72965, 73011, 73056, 73133, 73195, 73284, 73338, 73426, 73486, 73517, 73550]])]}

SAGUES_19 = {'origen': (43.3142, -1.9555),
 'destino': (43.327219, -1.971195),
 'salida': 40200,
 'paradas': {'dbus:100': ('Frantziskotarrak', 43.317447, -1.974743, 'bus'),
             'dbus:101': ('Mandasko Dukea 3', 43.320071, -1.974095, 'bus'),
             'dbus:102': ('Boulevard 3', 43.322622, -1.982549, 'bus'),
             'dbus:107': ('Erlojua / Reloj', 43.321674, -1.960243, 'bus'),
             'dbus:108': ('Intxaurrondo Zaharra', 43.321377, -1.953267, 'bus'),
             'dbus:109': ('Mirakruzgaña / Alto Miracruz', 43.321247, -1.94989, 'bus'),
             'dbus:131': ('Mirakruzgaña / Alto Miracruz II', 43.321376, -1.950209, 'bus'),
             'dbus:132': ('Ulia', 43.321505, -1.953475, 'bus'),
             'dbus:133': ('Toki Eder', 43.321782, -1.959229, 'bus'),
             'dbus:134': ('Jesuitak', 43.323306, -1.967417, 'bus'),
             'dbus:135': ('Mariaren Bihotza', 43.325939, -1.970839, 'bus'),
             'dbus:136': ('Kursaal', 43.324741, -1.976816, 'bus'),
             'dbus:156': ('Gipuzkoa Plaza', 43.321483, -1.981976, 'bus'),
             'dbus:159': ('Elosegi 283', 43.321346, -1.945042, 'bus'),
             'dbus:165': ('Ategorrieta 65', 43.321935, -1.96215, 'bus'),
             'dbus:166': ('Ategorrieta 41', 43.322143, -1.967203, 'bus'),
             'dbus:192': ('Galtzada Nagusia / Gran Vía 27', 43.32348, -1.972767, 'bus'),
             'dbus:205': ('Puente Maria Kristina zubia', 43.317773, -1.978906, 'bus'),
             'dbus:206': ('Groseko Anbulatorioa', 43.32544, -1.970415, 'bus'),
             'dbus:207': ('Askatasuna/Libertad 18', 43.319973, -1.981262, 'bus'),
             'dbus:25': ('Zurriola', 43.325133, -1.975354, 'bus'),
             'dbus:286': ('Matigotxotegi', 43.318391, -1.963554, 'bus'),
             'dbus:288': ('Karmengo Andre Maria 3', 43.31655, -1.972058, 'bus'),
             'dbus:367': ('Otxoki', 43.31087, -1.954434, 'bus'),
             'dbus:368': ('Baratzategi 2', 43.313902, -1.959056, 'bus'),
             'dbus:369': ('Zarategi 71', 43.316321, -1.95381, 'bus'),
             'dbus:421': ('Puente Zubiaurre zubia', 43.319898, -1.952022, 'bus'),
             'dbus:452': ('Okendo 18', 43.321446, -1.980892, 'bus'),
             'dbus:494': ('Euskadi plaza', 43.321134, -1.977222, 'bus'),
             'dbus:524': ('Garroko zubia', 43.317884, -1.946544, 'bus'),
             'dbus:56': ('Boulevard 15', 43.322227, -1.983666, 'bus'),
             'dbus:57': ('Iparragirre 8', 43.322388, -1.975486, 'bus'),
             'dbus:587': ('Txingurri 40', 43.315669, -1.94165, 'bus'),
             'dbus:591': ('Kotxerak - Mons', 43.318851, -1.960673, 'bus'),
             'dbus:60': ('Nafarroa 34', 43.323837, -1.968333, 'bus'),
             'dbus:62': ('Arbós Musikaria / Maestro Arbós', 43.321204, -1.964974, 'bus'),
             'dbus:64': ('Renfe Ategorrieta', 43.320315, -1.960327, 'bus'),
             'dbus:68': ('Basotxiki', 43.317164, -1.951416, 'bus'),
             'dbus:69': ('Julimasene', 43.317376, -1.947083, 'bus'),
             'dbus:70': ('Zubiaurre 117', 43.318444, -1.948705, 'bus'),
             'dbus:71': ('Zubiaurre 70', 43.319773, -1.951161, 'bus'),
             'dbus:72': ('Zabaltoki', 43.320106, -1.954189, 'bus'),
             'dbus:73': ('Zubiaurre 39', 43.320203, -1.957813, 'bus'),
             'dbus:74': ('Ategorrieta 31', 43.322213, -1.967991, 'bus'),
             'dbus:75': ('Galtzada Nagusia / Gran Vía 21', 43.323763, -1.973132, 'bus'),
             'dbus:76': ('Colón 17', 43.323167, -1.976941, 'bus'),
             'dbus:77': ('Askatasuna / Libertad 6', 43.3205, -1.979822, 'bus'),
             'dbus:92': ('Baratzategi 21', 43.312626, -1.952456, 'bus'),
             'dbus:93': ('Txara II', 43.314034, -1.95581, 'bus'),
             'dbus:94': ('Elosegi 43', 43.321661, -1.95679, 'bus'),
             'dbus:95': ('Mons 77', 43.316539, -1.955989, 'bus'),
             'dbus:96': ('Dbus Kotxerak', 43.318474, -1.961851, 'bus'),
             'dbus:97': ('Karmengo Andre Maria 65', 43.318905, -1.966592, 'bus'),
             'dbus:98': ('Karmengo Andre Maria 43', 43.317908, -1.968915, 'bus')},
 'patrones': [('13', 'bus', ['dbus:131', 'dbus:132', 'dbus:133', 'dbus:134', 'dbus:135', 'dbus:136', 'dbus:102'],
               [[39369, 39423, 39485, 39622, 39696, 39810, 39924],
                [39969, 40023, 40085, 40222, 40296, 40410, 40524],
                [41235, 41297, 41365, 41502, 41590, 41710, 41828],
                [41835, 41897, 41965, 42102, 42190, 42310, 42428],
                [43019, 43077, 43142, 43265, 43343, 43463, 43587],
                [43619, 43677, 43742, 43865, 43943, 44063, 44187],
                [44778, 44839, 44906, 45035, 45112, 45228, 45361],
                [45378, 45439, 45506, 45635, 45712, 45828, 45961]]),
              ('9', 'bus',
               ['dbus:92', 'dbus:93', 'dbus:369', 'dbus:95', 'dbus:96', 'dbus:286', 'dbus:97', 'dbus:98',
                'dbus:288', 'dbus:100', 'dbus:101', 'dbus:494', 'dbus:77', 'dbus:452'],
               [[38820, 38933, 39018, 39109, 39284, 39351, 39407, 39478, 39554, 39673, 39762, 39883, 40011, 40056],
                [40020, 40129, 40200, 40286, 40484, 40566, 40624, 40710, 40793, 40900, 41000, 41110, 41215, 41260],
                [41220, 41329, 41400, 41486, 41684, 41766, 41824, 41910, 41993, 42100, 42200, 42310, 42415, 42460],
                [42120, 42187, 42263, 42352, 42537, 42603, 42654, 42735, 42835, 42936, 43021, 43138, 43259, 43304],
                [43020, 43087, 43163, 43252, 43437, 43503, 43554, 43635, 43735, 43836, 43921, 44038, 44159, 44204],
                [43920, 43997, 44070, 44155, 44326, 44402, 44465, 44563, 44650, 44754, 44845, 44961, 45068, 45113],
                [44820, 44897, 44970, 45055, 45226, 45302, 45365, 45463, 45550, 45654, 45745, 45861, 45968,
                 46013]]),
              ('29', 'bus',
               ['dbus:92', 'dbus:93', 'dbus:369', 'dbus:68', 'dbus:69', 'dbus:524', 'dbus:70', 'dbus:71', 'dbus:72',
                'dbus:73', 'dbus:64', 'dbus:62', 'dbus:74', 'dbus:75', 'dbus:136', 'dbus:56'],
               [[39420, 39500, 39568, 39632, 39709, 39771, 39818, 39868, 39939, 40007, 40049, 40110, 40205, 40327,
                 40494, 40641],
                [40620, 40704, 40780, 40852, 40940, 41016, 41061, 41116, 41197, 41263, 41327, 41393, 41506, 41630,
                 41802, 41950],
                [41700, 41800, 41876, 41948, 42032, 42097, 42146, 42203, 42276, 42336, 42386, 42453, 42552, 42663,
                 42829, 42973],
                [42600, 42700, 42776, 42848, 42932, 42997, 43046, 43103, 43176, 43236, 43286, 43353, 43452, 43563,
                 43729, 43873],
                [43500, 43590, 43675, 43750, 43835, 43895, 43940, 43997, 44070, 44129, 44190, 44248, 44333, 44459,
                 44631, 44764],
                [44400, 44490, 44575, 44650, 44735, 44795, 44840, 44897, 44970, 45029, 45090, 45148, 45233, 45359,
                 45531, 45664],
                [45300, 45407, 45488, 45557, 45638, 45698, 45744, 45794, 45862, 45921, 45973, 46034, 46123, 46259,
                 46428, 46568]]),
              ('33', 'bus',
               ['dbus:587', 'dbus:367', 'dbus:368', 'dbus:93', 'dbus:369', 'dbus:95', 'dbus:591', 'dbus:165',
                'dbus:166', 'dbus:192', 'dbus:76', 'dbus:207'],
               [[38777, 38930, 39040, 39114, 39205, 39287, 39396, 39485, 39558, 39702, 39875, 40045],
                [40597, 40730, 40832, 40888, 40978, 41047, 41145, 41255, 41331, 41461, 41624, 41805],
                [42398, 42541, 42628, 42700, 42790, 42871, 42977, 43091, 43153, 43299, 43476, 43610],
                [44201, 44347, 44447, 44527, 44597, 44679, 44777, 44865, 44965, 45113, 45283, 45400]]),
              ('13', 'bus', ['dbus:107', 'dbus:108', 'dbus:109'],
               [[38442, 38531, 38575], [40221, 40319, 40370], [42054, 42157, 42207], [43893, 44005, 44057]]),
              ('14', 'bus',
               ['dbus:159', 'dbus:131', 'dbus:132', 'dbus:94', 'dbus:165', 'dbus:134', 'dbus:135', 'dbus:136',
                'dbus:156'],
               [[38594, 38706, 38758, 38796, 38891, 38958, 39048, 39165, 39314],
                [39771, 39859, 39919, 39962, 40061, 40128, 40204, 40328, 40473],
                [40971, 41059, 41119, 41162, 41261, 41328, 41404, 41528, 41673],
                [42187, 42285, 42339, 42380, 42486, 42586, 42675, 42791, 42955],
                [43394, 43472, 43530, 43572, 43658, 43737, 43819, 43934, 44086],
                [44594, 44672, 44730, 44772, 44858, 44937, 45019, 45134, 45286]]),
              ('31', 'bus',
               ['dbus:421', 'dbus:131', 'dbus:132', 'dbus:133', 'dbus:134', 'dbus:135', 'dbus:136', 'dbus:56'],
               [[38400, 38456, 38514, 38569, 38708, 38778, 38889, 39300],
                [42000, 42061, 42136, 42207, 42325, 42395, 42513, 42900],
                [45600, 45690, 45736, 45804, 45929, 45993, 46113, 46500]]),
              ('17', 'bus', ['dbus:205', 'dbus:57', 'dbus:25', 'dbus:206', 'dbus:60', 'dbus:166'],
               [[39638, 39810, 39918, 40004, 40085, 40200], [40794, 40957, 41095, 41210, 41294, 41400],
                [41994, 42157, 42295, 42410, 42494, 42600], [43190, 43362, 43532, 43630, 43701, 43800],
                [44383, 44552, 44655, 44746, 44827, 44931], [45583, 45752, 45855, 45946, 46027, 46131]]),
              ('13', 'bus', ['dbus:131', 'dbus:132', 'dbus:133', 'dbus:134', 'dbus:135', 'dbus:136', 'dbus:102'],
               [[38776, 38830, 38892, 39029, 39103, 39217, 39331],
                [40617, 40679, 40747, 40884, 40972, 41092, 41210],
                [42419, 42477, 42542, 42665, 42743, 42863, 42987],
                [44240, 44301, 44368, 44497, 44574, 44690, 44823]])]}


class TestNadaPeorQueAndar(unittest.TestCase):
    def test_loiola_egia_de_noche_solo_andar(self):
        """El 28 (28 min a pie, 22:59) es peor en todo que ir andando (19 min, 22:34); dos transbordos que andan algo
        menos llegan a las 23:07, más de 20 min después que andar, la más rápida: ningún transporte cabe en el margen
        de la primera y va solo ir andando (#488)."""
        red, plan, res = consultar(LOIOLA_EGIA)
        self.assertEqual([(getattr(r, 'rol', None), r.vehiculos) for r in res], [('a_pie', 0)], resumen(plan, res))

    def test_antiguo_ondarreta_sin_buses_peores_que_andar(self):
        red, plan, res = consultar(ANTIGUO_ONDARRETA)
        self.assertEqual([(getattr(r, 'rol', None), r.vehiculos) for r in res], [('a_pie', 0)], resumen(plan, res))


class TestSagues(unittest.TestCase):
    def test_solo_el_33_y_no_el_14_desde_ulia(self):
        red, plan, res = consultar(SAGUES_19)
        self.assertEqual([x[:3] for x in resumen(plan, res)], [('menos_a_pie', '33', 'Txara II')])


def m(metros_calle):
    """Segundos andando ``metros_calle`` por la calle (``hecho`` recibe segundos)."""
    return metros_calle / VELOCIDAD_PIE


class TestDominancia(unittest.TestCase):
    def test_la_lejana_que_llega_antes_y_anda_menos_va_primera(self):
        """Egia → Catedral: la parada del 17 a 406 m y el 9 desde 155 m, que anda más y llega 15 min después: el 9 no
        sale y el 17 va primero. Desde #491 el 9 ya no está dominado (el 17 sale 7 min antes), pero cuesta 17 min más."""
        nueve = hecho(H8 + 600, H8 + 2340, m(155), final_s=7 * 60, linea=1)
        diecisiete = hecho(H8 + 180, H8 + 840 + 600, m(criterio.CERCA_M + 6), final_s=60, linea=2)
        self.assertEqual(elegir([nueve, diecisiete]), [('menos_a_pie', diecisiete)])

    def test_mismo_minuto_es_llegar_igual(self):
        from plataforma.planificador.raptor import a_pie_s, domina
        a = hecho(H8, H8 + 1800, m(100), final_s=120, linea=1)
        b = hecho(H8, H8 + 1830, m(100), final_s=180, linea=2)     # 30 s más tarde, en el mismo minuto, y anda más
        self.assertGreater(a_pie_s(b), a_pie_s(a))
        self.assertTrue(domina(a, b))
        c = hecho(H8, H8 + 1740, m(100), final_s=180, linea=3)     # un minuto antes: ya no
        self.assertFalse(domina(a, c))
        self.assertFalse(domina(a, a))

    def test_sin_equivalencias_el_transbordo_que_anda_menos_no_esta_dominado(self):
        """Peor en todo, sin contar el transbordo como minutos a pie (#488, segundo bloqueo del revisor): un transbordo
        que anda 1 min menos y llega a la vez no está dominado por el directo; con lo mismo a pie, el directo sí lo
        domina (menos transbordos). Lo andado se compara en minutos, como se ve (#491)."""
        from plataforma.planificador.raptor import domina
        directo = hecho(H8, H8 + 1800, m(100), final_s=600, linea=1)
        menos = hecho(H8, H8 + 1800, m(100), transbordos=1, final_s=540, linea=2)
        igual = hecho(H8, H8 + 1800, m(100), transbordos=1, final_s=600, linea=3)
        self.assertFalse(domina(directo, menos))
        self.assertFalse(domina(menos, directo))
        self.assertTrue(domina(directo, igual))
        self.assertFalse(domina(igual, directo))


class TestAhorroPorMinutoAndado(unittest.TestCase):
    """Las dos salen de lejos (850 m, como el 14 desde Ulia): el empate de coste de #491 no cuenta."""

    def otra(self, gana_s, mas_a_pie_s):
        from plataforma.planificador.raptor import a_pie_s
        lejos = m(850)
        primera = hecho(H8 + 1800, H8 + 3600, lejos, final_s=120, linea=1)
        otra = hecho(H8 + 600, H8 + 3600 - gana_s, lejos, final_s=120 + mas_a_pie_s, linea=2)
        self.assertAlmostEqual(a_pie_s(otra) - a_pie_s(primera), mas_a_pie_s)
        res = elegir([primera, otra])
        self.assertIs(res[0][1], primera)
        return [rol for rol, _ in res[1:]]

    def test_los_casos_del_director_y_del_probador(self):
        """0,75 min ganados por minuto andado de más: el 14 desde Ulia a Sagüés (6 min por 9, 0,67) no sale; el 8
        alcanzado de Zurriola (9,7 por 10,3, 0,94) y el 31 de Aiete → Boulevard (8 por 9,1, 0,88) sí."""
        self.assertEqual(self.otra(6 * 60, 9 * 60), [])
        self.assertEqual(self.otra(582, 616), ['sale_ya'])
        self.assertEqual(self.otra(8 * 60, 546), ['sale_ya'])

    def test_mas_rapida_a_los_dos_lados(self):
        """Gana 12 min: sale con 16 min más a pie (12 / 16 = 0,75) y no con 16 min y 1 s."""
        self.assertEqual(self.otra(12 * 60, 16 * 60), ['mas_rapida'])
        self.assertEqual(self.otra(12 * 60, 16 * 60 + 1), [])

    def test_sale_ya_a_los_dos_lados(self):
        self.assertEqual(self.otra(6 * 60, 8 * 60), ['sale_ya'])
        self.assertEqual(self.otra(6 * 60, 8 * 60 + 1), [])
