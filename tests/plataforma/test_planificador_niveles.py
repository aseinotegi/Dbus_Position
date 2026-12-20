"""Niveles del director para la primera opción (#486, bloqueo del revisor en #488), con trozos de la red real del
lunes 21/12/2026 (GTFS de Dbus, Euskotren y Renfe del 14/12) y sin tiempo real.

La primera opción («menos a pie») es la mejor del nivel más bajo que tenga alguna dentro de los 20 min de la más
rápida: 1, directo desde 400 m o menos; 2, un transbordo desde 400 m o menos (comparados juntos, con el transbordo
como 9 min a pie); 3, directo desde 800 m o menos; 4, el resto. Si la primera empieza lejos, la mejor de las cercanas
sale siempre.

- Intxaurrondo → Miramon a las 10:00: salía primero el 31 desde Ulia, a 978 m, cuando el Topo desde la estación de
  Intxaurrondo (183 m) y el 28 llegan 16 min antes.
- Egia → Miramon a las 18:43: salía solo el 17 desde Estaciones, a 880 m; el 27+28 desde Karmengo Andre Maria 43
  (307 m) sale a la vez y llega antes.
- Intxaurrondo → Buen Pastor a las 10:00: el Topo directo, con sus 3 min para entrar y 3 para salir.

Datos recortados a las paradas a 1,2 km del origen o del destino, más las de subida y bajada, y a los viajes de esa
hora: paradas ``id: (nombre, lat, lon, modo)`` y patrones ``(línea, modo, paradas, [salidas de cada viaje])``.
"""

import unittest

from plataforma.planificador import criterio
from plataforma.planificador.api import itinerario_json
from plataforma.planificador.raptor import Planificador, nivel
from plataforma.red_multimodal.red import RODEO, calcular_transbordos

MIRAMON = {'origen': (43.315, -1.956),
 'destino': (43.29, -1.983),
 'salida': 36000,
 'paradas': {'dbus:131': ('Mirakruzgaña / Alto Miracruz II', 43.321376, -1.950209, 'bus'),
             'dbus:132': ('Ulia', 43.321505, -1.953475, 'bus'),
             'dbus:133': ('Toki Eder', 43.321782, -1.959229, 'bus'),
             'dbus:134': ('Jesuitak', 43.323306, -1.967417, 'bus'),
             'dbus:135': ('Mariaren Bihotza', 43.325939, -1.970839, 'bus'),
             'dbus:136': ('Kursaal', 43.324741, -1.976816, 'bus'),
             'dbus:199': ('Anoeta', 43.302792, -1.975187, 'bus'),
             'dbus:208': ('Urbieta 6', 43.318347, -1.983805, 'bus'),
             'dbus:213': ('Lizarra', 43.314859, -1.985392, 'bus'),
             'dbus:260': ('Begiristain I', 43.299975, -1.968293, 'bus'),
             'dbus:262': ('Lorearte', 43.295971, -1.96666, 'bus'),
             'dbus:264': ('Donostia Ospitalea I', 43.293565, -1.968488, 'bus'),
             'dbus:266': ('Ospitalea / Hospital I', 43.29308, -1.970653, 'bus'),
             'dbus:267': ('Ospitalea / Hospital II', 43.292842, -1.970226, 'bus'),
             'dbus:268': ('Onkologikoa I', 43.291554, -1.974094, 'bus'),
             'dbus:270': ('Onkologikoa II', 43.291674, -1.973414, 'bus'),
             'dbus:271': ('Miramon', 43.290114, -1.983252, 'bus'),
             'dbus:291': ('Londaitz', 43.314022, -1.989537, 'bus'),
             'dbus:292': ('La Cumbre', 43.310617, -1.990444, 'bus'),
             'dbus:294': ('Munto', 43.307046, -1.992871, 'bus'),
             'dbus:295': ('Aiete jauregia I / Palacio Aiete I', 43.304385, -1.992372, 'bus'),
             'dbus:341': ('Larramendi', 43.315082, -1.98217, 'bus'),
             'dbus:421': ('Puente Zubiaurre zubia', 43.319898, -1.952022, 'bus'),
             'dbus:424': ('Oriamendi 112', 43.287038, -1.98774, 'bus'),
             'dbus:425': ('Mikeletegi 12', 43.288076, -1.98193, 'bus'),
             'dbus:426': ('Poliklinika II', 43.290245, -1.979761, 'bus'),
             'dbus:427': ('Poliklinika I', 43.290626, -1.9801, 'bus'),
             'dbus:434': ('Oriamendi-Etxadi', 43.3025, -1.990961, 'bus'),
             'dbus:435': ('Oriamendi 20', 43.29883, -1.991453, 'bus'),
             'dbus:436': ('Oriamendi 60', 43.29313, -1.991387, 'bus'),
             'dbus:439': ('Oriamendi 86', 43.290223, -1.990486, 'bus'),
             'dbus:509': ('Mikeletegi 6', 43.286935, -1.985301, 'bus'),
             'dbus:56': ('Boulevard 15', 43.322227, -1.983666, 'bus'),
             'dbus:590': ('Mikeletegi-Miramon', 43.287982, -1.982474, 'bus'),
             'euskotren:ES:Euskotren:Quay:2590_Plataforma_Q2:': ('Anoeta', 43.302124, -1.975369, 'tren'),
             'euskotren:ES:Euskotren:Quay:2608_Plataforma_Q2:': ('Loiola', 43.310455, -1.968129, 'tren'),
             'euskotren:ES:Euskotren:Quay:2621_Plataforma_Q2:': ('Lugaritz', 43.302499, -2.000706, 'tren'),
             'euskotren:ES:Euskotren:Quay:2647_Plataforma_Q2:': ('Añorga', 43.291618, -1.994592, 'tren'),
             'euskotren:ES:Euskotren:Quay:2648_Plataforma_Q2:': ('Intxaurrondo', 43.314087, -1.954786, 'tren'),
             'euskotren:ES:Euskotren:Quay:2802_Plataforma_Q2:': ('Amara', 43.310355, -1.982234, 'tren'),
             'euskotren:ES:Euskotren:Quay:2803_Plataforma_Q2:': ('Bentaberri', 43.310572, -2.004009, 'tren'),
             'euskotren:ES:Euskotren:Quay:2804_Plataforma_Q2:': ('Kontxa-Zentroa', 43.317072, -1.983645, 'tren')},
 'patrones': [('31', 'bus',
               ['dbus:421', 'dbus:131', 'dbus:132', 'dbus:133', 'dbus:134', 'dbus:135', 'dbus:136', 'dbus:56',
                'dbus:208', 'dbus:341', 'dbus:213', 'dbus:291', 'dbus:292', 'dbus:294', 'dbus:295', 'dbus:434',
                'dbus:435', 'dbus:436', 'dbus:439', 'dbus:424', 'dbus:509', 'dbus:425', 'dbus:426', 'dbus:270',
                'dbus:267'],
               [[34800, 34876, 34925, 34995, 35137, 35215, 35334, 35700, 35946, 36060, 36166, 36267, 36348, 36449,
                 36513, 36557, 36634, 36751, 36795, 36833, 36910, 36959, 37019, 37136, 37200],
                [36600, 36724, 36784, 36844, 36971, 37046, 37157, 37500, 37729, 37844, 37958, 38054, 38132, 38236,
                 38302, 38338, 38421, 38539, 38582, 38624, 38704, 38741, 38800, 38929, 39000],
                [38400, 38511, 38568, 38637, 38770, 38849, 38970, 39300, 39521, 39642, 39740, 39839, 39914, 40020,
                 40078, 40112, 40201, 40321, 40358, 40396, 40478, 40516, 40583, 40730, 40800],
                [40200, 40294, 40340, 40403, 40538, 40623, 40742, 41100, 41326, 41455, 41554, 41650, 41722, 41828,
                 41896, 41926, 42016, 42136, 42182, 42218, 42293, 42330, 42388, 42513, 42600]]),
              ('28', 'bus',
               ['dbus:199', 'dbus:260', 'dbus:262', 'dbus:264', 'dbus:266', 'dbus:268', 'dbus:427', 'dbus:590',
                'dbus:271'],
               [[34459, 34628, 34679, 34723, 34786, 34901, 35001, 35081, 35140],
                [34879, 35048, 35099, 35143, 35206, 35321, 35421, 35501, 35560],
                [35230, 35399, 35451, 35497, 35562, 35665, 35765, 35842, 35900],
                [35650, 35819, 35871, 35917, 35982, 36085, 36185, 36262, 36320],
                [36070, 36239, 36291, 36337, 36402, 36505, 36605, 36682, 36740],
                [36430, 36599, 36651, 36697, 36762, 36865, 36965, 37042, 37100],
                [36894, 37062, 37115, 37164, 37231, 37331, 37433, 37509, 37560],
                [37314, 37482, 37535, 37584, 37651, 37751, 37853, 37929, 37980],
                [37794, 37962, 38015, 38064, 38131, 38231, 38333, 38409, 38460],
                [38214, 38382, 38435, 38484, 38551, 38651, 38753, 38829, 38880],
                [38687, 38854, 38905, 38958, 39026, 39126, 39231, 39311, 39363],
                [39107, 39274, 39325, 39378, 39446, 39546, 39651, 39731, 39783],
                [39587, 39754, 39805, 39858, 39926, 40026, 40131, 40211, 40263],
                [40007, 40174, 40225, 40278, 40346, 40446, 40551, 40631, 40683],
                [40479, 40649, 40700, 40746, 40815, 40912, 41013, 41089, 41143],
                [40899, 41069, 41120, 41166, 41235, 41332, 41433, 41509, 41563],
                [41379, 41549, 41600, 41646, 41715, 41812, 41913, 41989, 42043]]),
              ('T0', 'tren',
               ['euskotren:ES:Euskotren:Quay:2648_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2608_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2590_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2802_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2804_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2803_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2621_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2647_Plataforma_Q2:'],
               [[35820, 35940, 36060, 36180, 36300, 36480, 36600, 36720],
                [37620, 37740, 37860, 37980, 38100, 38280, 38400, 38520],
                [39420, 39540, 39660, 39780, 39900, 40080, 40200, 40320],
                [41220, 41340, 41460, 41580, 41700, 41880, 42000, 42120]]),
              ('T1', 'tren',
               ['euskotren:ES:Euskotren:Quay:2648_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2608_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2590_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2802_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2804_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2803_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2621_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2647_Plataforma_Q2:'],
               [[34440, 34560, 34680, 34800, 34920, 35100, 35220, 35340],
                [36240, 36360, 36480, 36600, 36720, 36900, 37020, 37140],
                [38040, 38160, 38280, 38400, 38520, 38700, 38820, 38940],
                [39840, 39960, 40080, 40200, 40320, 40500, 40620, 40740]]),
              ('T1', 'tren',
               ['euskotren:ES:Euskotren:Quay:2648_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2608_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2590_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2802_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2804_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2803_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2621_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2647_Plataforma_Q2:'],
               [[35340, 35460, 35580, 35700, 35820, 36000, 36120, 36240],
                [37140, 37260, 37380, 37500, 37620, 37800, 37920, 38040],
                [38940, 39060, 39180, 39300, 39420, 39600, 39720, 39840],
                [40740, 40860, 40980, 41100, 41220, 41400, 41520, 41640]]),
              ('E1', 'tren',
               ['euskotren:ES:Euskotren:Quay:2648_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2608_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2590_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2802_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2804_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2803_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2621_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2647_Plataforma_Q2:'],
               [[34860, 34980, 35100, 35220, 35340, 35520, 35640, 35760],
                [38460, 38580, 38700, 38820, 38940, 39120, 39240, 39360]]),
              ('E1', 'tren',
               ['euskotren:ES:Euskotren:Quay:2648_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2608_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2590_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2802_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2804_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2803_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2621_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2647_Plataforma_Q2:'],
               [[36660, 36780, 36900, 37020, 37140, 37320, 37440, 37560],
                [40260, 40380, 40500, 40620, 40740, 40920, 41040, 41160]])]}

EGIA_MIRAMON = {'origen': (43.3158, -1.9692),
 'destino': (43.29, -1.983),
 'salida': 67380,
 'paradas': {'dbus:100': ('Frantziskotarrak', 43.317447, -1.974743, 'bus'),
             'dbus:101': ('Mandasko Dukea 3', 43.320071, -1.974095, 'bus'),
             'dbus:135': ('Mariaren Bihotza', 43.325939, -1.970839, 'bus'),
             'dbus:136': ('Kursaal', 43.324741, -1.976816, 'bus'),
             'dbus:156': ('Gipuzkoa Plaza', 43.321483, -1.981976, 'bus'),
             'dbus:157': ('Askatasuna / Libertad 7', 43.320101, -1.980458, 'bus'),
             'dbus:166': ('Ategorrieta 41', 43.322143, -1.967203, 'bus'),
             'dbus:192': ('Galtzada Nagusia / Gran Vía 27', 43.32348, -1.972767, 'bus'),
             'dbus:193': ('Estaciones- Renfe- Bus- Geltokiak', 43.317963, -1.977028, 'bus'),
             'dbus:194': ('Bilbo plaza', 43.317205, -1.979902, 'bus'),
             'dbus:195': ('Ehunurteurrena / Centenario', 43.312626, -1.980386, 'bus'),
             'dbus:199': ('Anoeta', 43.302792, -1.975187, 'bus'),
             'dbus:2': ('Urbieta 12', 43.31793, -1.983491, 'bus'),
             'dbus:201': ('Madrid 3', 43.305305, -1.977339, 'bus'),
             'dbus:23': ('Patxillardegi', 43.308486, -1.966534, 'bus'),
             'dbus:24': ('Loiola-Topo', 43.31036, -1.967637, 'bus'),
             'dbus:260': ('Begiristain I', 43.299975, -1.968293, 'bus'),
             'dbus:262': ('Lorearte', 43.295971, -1.96666, 'bus'),
             'dbus:264': ('Donostia Ospitalea I', 43.293565, -1.968488, 'bus'),
             'dbus:266': ('Ospitalea / Hospital I', 43.29308, -1.970653, 'bus'),
             'dbus:268': ('Onkologikoa I', 43.291554, -1.974094, 'bus'),
             'dbus:271': ('Miramon', 43.290114, -1.983252, 'bus'),
             'dbus:284': ('Barcelona 15', 43.309174, -1.971923, 'bus'),
             'dbus:286': ('Matigotxotegi', 43.318391, -1.963554, 'bus'),
             'dbus:288': ('Karmengo Andre Maria 3', 43.31655, -1.972058, 'bus'),
             'dbus:3': ('Urbieta 58', 43.314152, -1.980853, 'bus'),
             'dbus:321': ('Askatasuna / Libertad 20', 43.319849, -1.981535, 'bus'),
             'dbus:368': ('Baratzategi 2', 43.313902, -1.959056, 'bus'),
             'dbus:369': ('Zarategi 71', 43.316321, -1.95381, 'bus'),
             'dbus:399': ('Barcelona 35', 43.311048, -1.972015, 'bus'),
             'dbus:4': ('Antso Jakituna / Sancho Sabio 12', 43.310076, -1.980157, 'bus'),
             'dbus:427': ('Poliklinika I', 43.290626, -1.9801, 'bus'),
             'dbus:475': ('Nazaret', 43.320094, -1.971714, 'bus'),
             'dbus:492': ('Konkorrenea 23', 43.318906, -1.971697, 'bus'),
             'dbus:493': ('Aldakoenea-Zuhaizti', 43.320806, -1.973712, 'bus'),
             'dbus:494': ('Euskadi plaza', 43.321134, -1.977222, 'bus'),
             'dbus:498': ('Loiola - Parking', 43.311455, -1.969307, 'bus'),
             'dbus:5': ('Antso Jakituna / Sancho Sabio 28', 43.30801, -1.979748, 'bus'),
             'dbus:513': ('Ategorrietako Frontoia', 43.322464, -1.959908, 'bus'),
             'dbus:514': ('Bordatxipi-Lore Toki', 43.323801, -1.960404, 'bus'),
             'dbus:515': ('Larraga Arbola', 43.323642, -1.961726, 'bus'),
             'dbus:516': ('Rodil 91', 43.324736, -1.963212, 'bus'),
             'dbus:517': ('Rodil 69', 43.325352, -1.964632, 'bus'),
             'dbus:518': ('Rodil 55', 43.325839, -1.965734, 'bus'),
             'dbus:519': ('Manteo', 43.32556, -1.967737, 'bus'),
             'dbus:522': ('F. G. Lorca 6', 43.314285, -1.977559, 'bus'),
             'dbus:525': ('Gregorio Ordoñez', 43.305832, -1.973841, 'bus'),
             'dbus:570': ('Puente Mundaitz zubia', 43.312262, -1.977864, 'bus'),
             'dbus:589': ('Aldunaenea', 43.308617, -1.9761, 'bus'),
             'dbus:590': ('Mikeletegi-Miramon', 43.287982, -1.982474, 'bus'),
             'dbus:593': ('Baleazaleak / Balleneros 8', 43.305777, -1.974656, 'bus'),
             'dbus:594': ('Aldakoeneko Gaina', 43.319579, -1.972537, 'bus'),
             'dbus:6': ('Madrid 14', 43.3045, -1.976884, 'bus'),
             'dbus:601': ('Hipika - Kuartelak', 43.306842, -1.965982, 'bus'),
             'dbus:629': ('Loiola', 43.312503, -1.967637, 'bus'),
             'dbus:646': ('Barcelona 37', 43.311543, -1.972031, 'bus'),
             'dbus:76': ('Colón 17', 43.323167, -1.976941, 'bus'),
             'dbus:93': ('Txara II', 43.314034, -1.95581, 'bus'),
             'dbus:95': ('Mons 77', 43.316539, -1.955989, 'bus'),
             'dbus:96': ('Dbus Kotxerak', 43.318474, -1.961851, 'bus'),
             'dbus:97': ('Karmengo Andre Maria 65', 43.318905, -1.966592, 'bus'),
             'dbus:98': ('Karmengo Andre Maria 43', 43.317908, -1.968915, 'bus'),
             'dbus:99': ('Egia 17', 43.316235, -1.972075, 'bus'),
             'euskotren:ES:Euskotren:Quay:2590_Plataforma_Q2:': ('Anoeta', 43.302124, -1.975369, 'tren'),
             'euskotren:ES:Euskotren:Quay:2608_Plataforma_Q2:': ('Loiola', 43.310455, -1.968129, 'tren'),
             'euskotren:ES:Euskotren:Quay:2621_Plataforma_Q2:': ('Lugaritz', 43.302499, -2.000706, 'tren'),
             'euskotren:ES:Euskotren:Quay:2647_Plataforma_Q2:': ('Añorga', 43.291618, -1.994592, 'tren'),
             'euskotren:ES:Euskotren:Quay:2648_Plataforma_Q2:': ('Intxaurrondo', 43.314087, -1.954786, 'tren'),
             'euskotren:ES:Euskotren:Quay:2802_Plataforma_Q2:': ('Amara', 43.310355, -1.982234, 'tren'),
             'euskotren:ES:Euskotren:Quay:2803_Plataforma_Q2:': ('Bentaberri', 43.310572, -2.004009, 'tren'),
             'euskotren:ES:Euskotren:Quay:2804_Plataforma_Q2:': ('Kontxa-Zentroa', 43.317072, -1.983645, 'tren')},
 'patrones': [('9', 'bus',
               ['dbus:93', 'dbus:369', 'dbus:95', 'dbus:96', 'dbus:286', 'dbus:97', 'dbus:98', 'dbus:288',
                'dbus:100', 'dbus:101', 'dbus:494'],
               [[65645, 65724, 65817, 66016, 66086, 66146, 66219, 66321, 66439, 66537, 66658],
                [66545, 66624, 66717, 66916, 66986, 67046, 67119, 67221, 67339, 67437, 67558],
                [67464, 67544, 67628, 67828, 67904, 67972, 68045, 68135, 68256, 68348, 68474],
                [68364, 68444, 68528, 68728, 68804, 68872, 68945, 69035, 69156, 69248, 69374],
                [69267, 69341, 69429, 69619, 69697, 69750, 69817, 69908, 70022, 70117, 70231],
                [70167, 70241, 70329, 70519, 70597, 70650, 70717, 70808, 70922, 71017, 71131],
                [71060, 71135, 71219, 71395, 71468, 71526, 71597, 71680, 71792, 71881, 71993],
                [71960, 72035, 72119, 72295, 72368, 72426, 72497, 72580, 72692, 72781, 72893]]),
              ('17', 'bus',
               ['dbus:166', 'dbus:192', 'dbus:76', 'dbus:193', 'dbus:194', 'dbus:195', 'dbus:5', 'dbus:6',
                'dbus:199', 'dbus:260', 'dbus:262', 'dbus:264', 'dbus:266', 'dbus:268', 'dbus:427', 'dbus:590',
                'dbus:271'],
               [[66240, 66330, 66510, 66689, 66844, 67018, 67141, 67278, 67381, 67549, 67598, 67643, 67694, 67774,
                 67870, 67939, 67989],
                [66960, 67072, 67259, 67442, 67616, 67795, 67916, 68057, 68171, 68336, 68382, 68419, 68465, 68536,
                 68634, 68701, 68750],
                [67680, 67792, 67979, 68162, 68336, 68515, 68636, 68777, 68891, 69056, 69102, 69139, 69185, 69256,
                 69354, 69421, 69470],
                [68400, 68509, 68685, 68855, 69026, 69210, 69333, 69465, 69566, 69735, 69785, 69825, 69873, 69954,
                 70051, 70112, 70166],
                [69120, 69229, 69405, 69575, 69746, 69930, 70053, 70185, 70286, 70455, 70505, 70545, 70593, 70674,
                 70771, 70832, 70886],
                [69840, 69949, 70125, 70295, 70466, 70650, 70773, 70905, 71006, 71175, 71225, 71265, 71313, 71394,
                 71491, 71552, 71606],
                [70560, 70657, 70829, 70994, 71151, 71331, 71450, 71573, 71675, 71835, 71885, 71925, 71970, 72035,
                 72129, 72188, 72239],
                [71280, 71377, 71549, 71714, 71871, 72051, 72170, 72293, 72395, 72555, 72605, 72645, 72690, 72755,
                 72849, 72908, 72959],
                [72000, 72090, 72262, 72430, 72588, 72762, 72883, 73015, 73119, 73280, 73330, 73369, 73413, 73478,
                 73569, 73628, 73673],
                [72600, 72690, 72862, 73030, 73188, 73362, 73483, 73615, 73719, 73880, 73930, 73969, 74013, 74078,
                 74169, 74228, 74273]]),
              ('27', 'bus',
               ['dbus:368', 'dbus:93', 'dbus:369', 'dbus:95', 'dbus:96', 'dbus:286', 'dbus:97', 'dbus:98',
                'dbus:288', 'dbus:629', 'dbus:399', 'dbus:284', 'dbus:525', 'dbus:201'],
               [[67121, 67180, 67297, 67371, 67534, 67595, 67650, 67715, 67792, 67949, 68064, 68124, 68205, 68342],
                [68959, 69013, 69125, 69200, 69344, 69411, 69459, 69521, 69592, 69736, 69854, 69907, 69982, 70117],
                [70765, 70821, 70938, 71012, 71169, 71235, 71291, 71358, 71430, 71584, 71696, 71749, 71825, 71942],
                [72580, 72631, 72739, 72810, 72969, 73035, 73080, 73129, 73196, 73345, 73458, 73503, 73575,
                 73689]]),
              ('36', 'bus', ['dbus:492', 'dbus:594', 'dbus:475', 'dbus:493', 'dbus:494', 'dbus:321'],
               [[66600, 66664, 66694, 66732, 66853, 67200], [67800, 67864, 67894, 67932, 68053, 68400],
                [69000, 69069, 69098, 69143, 69233, 69600], [70200, 70265, 70298, 70338, 70426, 70800],
                [71400, 71465, 71498, 71538, 71626, 72000], [72600, 72658, 72689, 72722, 72811, 73200]]),
              ('41', 'bus',
               ['dbus:601', 'dbus:23', 'dbus:24', 'dbus:498', 'dbus:646', 'dbus:99', 'dbus:100', 'dbus:101',
                'dbus:494'],
               [[66396, 66427, 66492, 66555, 66634, 66879, 66976, 67054, 67166],
                [68183, 68221, 68280, 68345, 68424, 68664, 68768, 68868, 68979],
                [69958, 69993, 70047, 70116, 70194, 70443, 70552, 70631, 70748],
                [71783, 71818, 71876, 71943, 72015, 72255, 72371, 72448, 72557]]),
              ('37', 'bus',
               ['dbus:513', 'dbus:514', 'dbus:515', 'dbus:516', 'dbus:517', 'dbus:518', 'dbus:519', 'dbus:135',
                'dbus:136', 'dbus:156', 'dbus:157', 'dbus:193', 'dbus:522', 'dbus:570', 'dbus:589', 'dbus:593',
                'dbus:199'],
               [[66600, 66651, 66692, 66742, 66795, 66833, 66874, 66967, 67094, 67320, 67512, 67732, 67825, 67848,
                 67928, 68009, 68149],
                [68400, 68441, 68485, 68537, 68585, 68619, 68660, 68744, 68857, 69120, 69309, 69520, 69622, 69645,
                 69726, 69811, 69949],
                [70200, 70239, 70281, 70339, 70387, 70422, 70460, 70546, 70667, 70920, 71104, 71325, 71421, 71450,
                 71524, 71603, 71724],
                [72000, 72035, 72075, 72149, 72191, 72230, 72274, 72344, 72474, 72720, 72907, 73120, 73222, 73244,
                 73316, 73392, 73515]]),
              ('28', 'bus',
               ['dbus:2', 'dbus:3', 'dbus:4', 'dbus:5', 'dbus:6', 'dbus:199', 'dbus:260', 'dbus:262', 'dbus:264',
                'dbus:266', 'dbus:268', 'dbus:427', 'dbus:590', 'dbus:271'],
               [[66005, 66165, 66308, 66371, 66500, 66604, 66775, 66831, 66878, 66929, 67010, 67111, 67184, 67234],
                [66425, 66585, 66728, 66791, 66920, 67024, 67195, 67251, 67298, 67349, 67430, 67531, 67604, 67654],
                [66909, 67064, 67206, 67266, 67393, 67505, 67672, 67723, 67769, 67820, 67895, 67992, 68058, 68107],
                [67329, 67484, 67626, 67686, 67813, 67925, 68092, 68143, 68189, 68240, 68315, 68412, 68478, 68527],
                [67809, 67964, 68106, 68166, 68293, 68405, 68572, 68623, 68669, 68720, 68795, 68892, 68958, 69007],
                [68229, 68384, 68526, 68586, 68713, 68825, 68992, 69043, 69089, 69140, 69215, 69312, 69378, 69427],
                [68697, 68851, 68994, 69058, 69189, 69292, 69458, 69512, 69558, 69607, 69681, 69779, 69846, 69896],
                [69117, 69271, 69414, 69478, 69609, 69712, 69878, 69932, 69978, 70027, 70101, 70199, 70266, 70316],
                [69597, 69751, 69894, 69958, 70089, 70192, 70358, 70412, 70458, 70507, 70581, 70679, 70746, 70796],
                [70017, 70171, 70314, 70378, 70509, 70612, 70778, 70832, 70878, 70927, 71001, 71099, 71166, 71216],
                [70494, 70634, 70775, 70835, 70960, 71063, 71227, 71278, 71322, 71369, 71437, 71530, 71593, 71644],
                [70914, 71054, 71195, 71255, 71380, 71483, 71647, 71698, 71742, 71789, 71857, 71950, 72013, 72064],
                [71394, 71534, 71675, 71735, 71860, 71963, 72127, 72178, 72222, 72269, 72337, 72430, 72493, 72544],
                [71814, 71954, 72095, 72155, 72280, 72383, 72547, 72598, 72642, 72689, 72757, 72850, 72913, 72964],
                [72289, 72431, 72572, 72633, 72755, 72860, 73023, 73078, 73121, 73166, 73233, 73324, 73384, 73432],
                [72709, 72851, 72992, 73053, 73175, 73280, 73443, 73498, 73541, 73586, 73653, 73744, 73804,
                 73852]]),
              ('31', 'bus', ['dbus:601', 'dbus:23', 'dbus:24', 'dbus:399', 'dbus:284', 'dbus:525', 'dbus:199'],
               [[67231, 67263, 67323, 67479, 67546, 67625, 67819],
                [69010, 69044, 69098, 69264, 69323, 69408, 69573],
                [70823, 70860, 70926, 71091, 71150, 71240, 71396],
                [72600, 72641, 72703, 72852, 72910, 72989, 73138]]),
              ('T1', 'tren',
               ['euskotren:ES:Euskotren:Quay:2648_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2608_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2590_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2802_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2804_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2803_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2621_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2647_Plataforma_Q2:'],
               [[66840, 66960, 67080, 67200, 67320, 67500, 67620, 67740],
                [68640, 68760, 68880, 69000, 69120, 69300, 69420, 69540],
                [70440, 70560, 70680, 70800, 70920, 71100, 71220, 71340],
                [72240, 72360, 72480, 72600, 72720, 72900, 73020, 73140]])]}

CENTRO = {'origen': (43.315, -1.956),
 'destino': (43.3175, -1.9835),
 'salida': 36000,
 'paradas': {'dbus:165': ('Ategorrieta 65', 43.321935, -1.96215, 'bus'),
             'dbus:166': ('Ategorrieta 41', 43.322143, -1.967203, 'bus'),
             'dbus:192': ('Galtzada Nagusia / Gran Vía 27', 43.32348, -1.972767, 'bus'),
             'dbus:207': ('Askatasuna/Libertad 18', 43.319973, -1.981262, 'bus'),
             'dbus:35': ('Urbieta 20', 43.317269, -1.983021, 'bus'),
             'dbus:36': ('Zubieta-San Martin', 43.315497, -1.987293, 'bus'),
             'dbus:367': ('Otxoki', 43.31087, -1.954434, 'bus'),
             'dbus:368': ('Baratzategi 2', 43.313902, -1.959056, 'bus'),
             'dbus:369': ('Zarategi 71', 43.316321, -1.95381, 'bus'),
             'dbus:587': ('Txingurri 40', 43.315669, -1.94165, 'bus'),
             'dbus:591': ('Kotxerak - Mons', 43.318851, -1.960673, 'bus'),
             'dbus:76': ('Colón 17', 43.323167, -1.976941, 'bus'),
             'dbus:93': ('Txara II', 43.314034, -1.95581, 'bus'),
             'dbus:95': ('Mons 77', 43.316539, -1.955989, 'bus'),
             'euskotren:ES:Euskotren:Quay:2590_Plataforma_Q2:': ('Anoeta', 43.302124, -1.975369, 'tren'),
             'euskotren:ES:Euskotren:Quay:2608_Plataforma_Q2:': ('Loiola', 43.310455, -1.968129, 'tren'),
             'euskotren:ES:Euskotren:Quay:2648_Plataforma_Q2:': ('Intxaurrondo', 43.314087, -1.954786, 'tren'),
             'euskotren:ES:Euskotren:Quay:2802_Plataforma_Q2:': ('Amara', 43.310355, -1.982234, 'tren'),
             'euskotren:ES:Euskotren:Quay:2804_Plataforma_Q2:': ('Kontxa-Zentroa', 43.317072, -1.983645, 'tren')},
 'patrones': [('33', 'bus',
               ['dbus:587', 'dbus:367', 'dbus:368', 'dbus:93', 'dbus:369', 'dbus:95', 'dbus:591', 'dbus:165',
                'dbus:166', 'dbus:192', 'dbus:76', 'dbus:207', 'dbus:35', 'dbus:36'],
               [[34886, 35041, 35136, 35209, 35291, 35374, 35477, 35590, 35688, 35830, 36005, 36186, 36334, 36467],
                [36092, 36245, 36343, 36419, 36504, 36590, 36692, 36806, 36894, 37031, 37200, 37387, 37541, 37673],
                [37292, 37445, 37543, 37619, 37704, 37790, 37892, 38006, 38094, 38231, 38400, 38587, 38741, 38873],
                [38504, 38656, 38742, 38809, 38884, 38974, 39077, 39194, 39287, 39427, 39598, 39769, 39939, 40089],
                [39683, 39833, 39920, 39987, 40070, 40154, 40258, 40388, 40484, 40628, 40796, 40972, 41136, 41270],
                [40883, 41033, 41120, 41187, 41270, 41354, 41458, 41588, 41684, 41828, 41996, 42172, 42336,
                 42470]]),
              ('T0', 'tren',
               ['euskotren:ES:Euskotren:Quay:2648_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2608_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2590_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2802_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2804_Plataforma_Q2:'],
               [[35820, 35940, 36060, 36180, 36300], [37620, 37740, 37860, 37980, 38100],
                [39420, 39540, 39660, 39780, 39900], [41220, 41340, 41460, 41580, 41700]]),
              ('T1', 'tren',
               ['euskotren:ES:Euskotren:Quay:2648_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2608_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2590_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2802_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2804_Plataforma_Q2:'],
               [[34440, 34560, 34680, 34800, 34920], [36240, 36360, 36480, 36600, 36720],
                [38040, 38160, 38280, 38400, 38520], [39840, 39960, 40080, 40200, 40320]]),
              ('T1', 'tren',
               ['euskotren:ES:Euskotren:Quay:2648_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2608_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2590_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2802_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2804_Plataforma_Q2:'],
               [[35340, 35460, 35580, 35700, 35820], [37140, 37260, 37380, 37500, 37620],
                [38940, 39060, 39180, 39300, 39420], [40740, 40860, 40980, 41100, 41220]]),
              ('E1', 'tren',
               ['euskotren:ES:Euskotren:Quay:2648_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2608_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2590_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2802_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2804_Plataforma_Q2:'],
               [[34860, 34980, 35100, 35220, 35340], [38460, 38580, 38700, 38820, 38940]]),
              ('E1', 'tren',
               ['euskotren:ES:Euskotren:Quay:2648_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2608_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2590_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2802_Plataforma_Q2:',
                'euskotren:ES:Euskotren:Quay:2804_Plataforma_Q2:'],
               [[36660, 36780, 36900, 37020, 37140], [40260, 40380, 40500, 40620, 40740]])]}


def red_de(caso):
    paradas = {pid: {'nombre': n, 'lat': la, 'lon': lo, 'operador': pid.split(':')[0], 'modos': [modo]}
               for pid, (n, la, lo, modo) in caso['paradas'].items()}
    patrones = []
    for k, (linea, modo, ids, viajes) in enumerate(caso['patrones']):
        operador = ids[0].split(':')[0]
        patrones.append({'id': f'{operador}:{k}', 'operador': operador, 'linea': linea, 'modo': modo,
                         'destino': caso['paradas'][ids[-1]][0], 'paradas': list(ids),
                         'viajes': [{'id': f'{k}-{n}', 'llegadas': v, 'salidas': v, 'sube': None, 'baja': None}
                                    for n, v in enumerate(viajes)]})
    return {'fecha': '2026-12-21', 'paradas': paradas, 'patrones': patrones,
            'transbordos': calcular_transbordos(paradas)}


def consultar(caso):
    red = red_de(caso)
    plan = Planificador(red)
    return red, plan, plan.opciones(*caso['origen'], *caso['destino'], caso['salida'])


def resumen(plan, res):
    """[(rol, líneas, parada de subida, metros por la calle hasta ella)]."""
    salida = []
    for r in res:
        vs = [t for t in r.tramos if t.tipo == 'viaje']
        ini = r.tramos[0].metros or 0 if vs and r.tramos[0].tipo == 'pie' else 0
        salida.append((getattr(r, 'rol', None), '+'.join(plan.patrones[t.patron]['datos']['linea'] for t in vs),
                       plan.red['paradas'][vs[0].desde]['nombre'] if vs else None, round(ini * RODEO)))
    return salida


class TestIntxaurrondoMiramon(unittest.TestCase):
    def test_primero_el_topo_y_el_28_desde_la_estacion_no_el_31_desde_ulia(self):
        red, plan, res = consultar(MIRAMON)
        roles = resumen(plan, res)
        self.assertEqual(roles[0][:3], ('menos_a_pie', 'E1+28', 'Intxaurrondo'), roles)
        self.assertLessEqual(roles[0][3], criterio.CERCA_M)
        self.assertNotIn('Ulia', [x[2] for x in roles])
        for r in res[1:]:
            self.assertLess(r.llegada, res[0].llegada, roles)      # lo demás solo si llega antes

    def test_el_topo_con_entrar_y_salir_y_el_28(self):
        red, plan, res = consultar(MIRAMON)
        j = itinerario_json(red, plan, res[0], (*MIRAMON['origen'], 'Intxaurrondo'), (*MIRAMON['destino'], 'Miramon'))
        tipos = [(t['tipo'], t.get('accion'), t.get('estacion')) for t in j['tramos']]
        self.assertEqual([t[0] for t in tipos], ['pie', 'acceso', 'viaje', 'acceso', 'pie', 'viaje', 'pie'], tipos)
        self.assertEqual(tipos[1][1:], ('entrar', 'Intxaurrondo'))
        self.assertEqual(tipos[3][1], 'salir')
        self.assertEqual([t['duracion_s'] for t in j['tramos'] if t['tipo'] == 'acceso'], [3 * 60, 3 * 60])
        self.assertEqual((j['salida'], j['llegada']), ('10:05', '10:33'))


class TestEgiaMiramon(unittest.TestCase):
    def test_primero_el_27_y_el_28_desde_cerca_no_el_17_desde_estaciones(self):
        """El 17 desde Estaciones (880 m) llega 1 min después que el 27+28 desde 307 m: es del nivel 4 y no va primero;
        tampoco sale detrás, porque llega después y anda más."""
        red, plan, res = consultar(EGIA_MIRAMON)
        roles = resumen(plan, res)
        self.assertEqual(roles[0][:3], ('menos_a_pie', '27+28', 'Karmengo Andre Maria 43'), roles)
        self.assertNotIn('17', [x[1] for x in roles])


class TestTopoDirecto(unittest.TestCase):
    def test_intxaurrondo_buen_pastor_en_el_topo_con_3_y_3_min(self):
        red, plan, res = consultar(CENTRO)
        self.assertEqual(resumen(plan, res)[0][:3], ('menos_a_pie', 'E1', 'Intxaurrondo'))
        j = itinerario_json(red, plan, res[0], (*CENTRO['origen'], 'Intxaurrondo'), (*CENTRO['destino'], 'Centro'))
        accesos = [(t['accion'], t['estacion'], t['duracion_s']) for t in j['tramos'] if t['tipo'] == 'acceso']
        self.assertEqual(accesos, [('entrar', 'Intxaurrondo', 180), ('salir', 'Kontxa-Zentroa', 180)])
        viaje = next(t for t in j['tramos'] if t['tipo'] == 'viaje')
        self.assertEqual((viaje['salida'], viaje['llegada']), ('10:11', '10:19'))


# --- Los umbrales, a los dos lados, con itinerarios hechos a mano -------------------------------------------------

def hecho(sale, llega, ini_m, transbordos=0, final_s=0, linea=1):
    """Itinerario que sale de casa a ``sale``, anda ``ini_m`` metros por la calle hasta la primera parada, va con
    ``transbordos`` cambios en la misma parada y anda ``final_s`` segundos al final."""
    from plataforma.planificador.raptor import Itinerario, Tramo, a_pie
    recta = ini_m / RODEO
    sube = sale + a_pie(recta)
    baja = llega - final_s
    tramos = [Tramo('pie', 'origen', 'p0', sale, sube, metros=recta)]
    paso = (baja - sube) / (transbordos + 1)
    for k in range(transbordos + 1):
        if k:
            tramos.append(Tramo('pie', f'p{k}', f'p{k}', round(sube + paso * k), round(sube + paso * k), metros=0))
        tramos.append(Tramo('viaje', f'p{k}', f'p{k + 1}', round(sube + paso * k), round(sube + paso * (k + 1)),
                            patron=linea * 10 + k, i_sube=0, i_baja=3))
    if final_s:
        tramos.append(Tramo('pie', f'p{transbordos + 1}', 'destino', baja, llega))
    return Itinerario(sale, llega, tramos)


H8 = 8 * 3600


def roles(res):
    return [(r.rol, r) for r in res]


class TestNiveles(unittest.TestCase):
    def test_limites_de_cerca_y_medio(self):
        self.assertEqual(nivel(hecho(H8, H8 + 1800, criterio.CERCA_M)), 1)
        self.assertEqual(nivel(hecho(H8, H8 + 1800, criterio.CERCA_M + 2)), 3)
        self.assertEqual(nivel(hecho(H8, H8 + 1800, criterio.CERCA_M, transbordos=1)), 2)
        self.assertEqual(nivel(hecho(H8, H8 + 1800, criterio.CERCA_M, transbordos=2)), 4)
        self.assertEqual(nivel(hecho(H8, H8 + 1800, criterio.CERCA_M + 2, transbordos=1)), 4)
        self.assertEqual(nivel(hecho(H8, H8 + 1800, criterio.MEDIO_M)), 3)
        self.assertEqual(nivel(hecho(H8, H8 + 1800, criterio.MEDIO_M + 2)), 4)

    def test_lejos_no_va_primera_si_hay_cerca_con_un_transbordo_en_el_margen(self):
        from plataforma.planificador.raptor import elegir_roles
        lejos = hecho(H8, H8 + 1800, 900, linea=1)                                    # nivel 4, la más rápida
        cerca = hecho(H8, H8 + 1800 + criterio.COMODA_MARGEN_S, 100, transbordos=1, linea=2)
        self.assertEqual(roles(elegir_roles([lejos, cerca], 3))[0], ('menos_a_pie', cerca))

    def test_fuera_del_margen_la_cercana_sale_detras(self):
        from plataforma.planificador.raptor import elegir_roles
        lejos = hecho(H8, H8 + 1800, 900, linea=1)
        cerca = hecho(H8, H8 + 1800 + criterio.COMODA_MARGEN_S + 60, 100, transbordos=1, linea=2)
        self.assertEqual(roles(elegir_roles([lejos, cerca], 3)), [('menos_a_pie', lejos), ('cercana', cerca)])

    def test_la_cercana_hasta_30_min_despues_de_la_primera(self):
        from plataforma.planificador.raptor import elegir_roles
        lejos = hecho(H8, H8 + 1800, 900, linea=1)
        justo = hecho(H8, H8 + 1800 + criterio.CERCANA_MARGEN_S, 100, linea=2)
        tarde = hecho(H8, H8 + 1800 + criterio.CERCANA_MARGEN_S + 60, 100, linea=2)
        self.assertEqual(roles(elegir_roles([lejos, justo], 3)), [('menos_a_pie', lejos), ('cercana', justo)])
        self.assertEqual(roles(elegir_roles([lejos, tarde], 3)), [('menos_a_pie', lejos)])

    def test_dos_transbordos_desde_cerca_no_tienen_sitio_reservado(self):
        from plataforma.planificador.raptor import elegir_roles
        lejos = hecho(H8, H8 + 1800, 900, linea=1)
        cadena = hecho(H8, H8 + 1800 + criterio.COMODA_MARGEN_S + 60, 100, transbordos=2, linea=2)
        self.assertEqual(roles(elegir_roles([lejos, cadena], 3)), [('menos_a_pie', lejos)])

    def test_un_transbordo_desde_cerca_gana_al_directo_si_ahorra_mas_de_9_min_a_pie(self):
        """Niveles 1 y 2 juntos: el transbordo cuenta 9 min a pie y menos de 1 min de diferencia es empate (decide la
        llegada). El directo anda 16 min (1 al principio, 15 al final); el transbordo llega 1 min antes."""
        from plataforma.planificador.raptor import a_pie_s, elegir_roles
        directo = hecho(H8, H8 + 2400, 80, final_s=15 * 60, linea=1)
        anda = a_pie_s(directo)
        for final, gana in ((anda - criterio.TRANSBORDO_AHORRO_S + criterio.EMPATE_A_PIE_S, 'transbordo'),
                            (anda - criterio.TRANSBORDO_AHORRO_S + criterio.EMPATE_A_PIE_S + 5, 'directo')):
            transbordo = hecho(H8, H8 + 2340, 0, transbordos=1, final_s=final, linea=2)
            self.assertEqual(a_pie_s(transbordo), final)
            primera = elegir_roles([directo, transbordo], 3)[0]
            self.assertIs(primera, transbordo if gana == 'transbordo' else directo, (final, gana))

    def test_sale_ya_si_sale_al_menos_5_min_antes(self):
        from plataforma.planificador.raptor import elegir_roles
        for antes, sale in ((criterio.SALE_YA_ANTES_S, True), (criterio.SALE_YA_ANTES_S - 1, False)):
            primera = hecho(H8 + 1200, H8 + 3000, 100, linea=1)
            pronto = hecho(H8 + 1200 - antes, H8 + 3000 - criterio.SALE_YA_AHORRO_S, 420, linea=2)   # anda 4,3 min más
            res = roles(elegir_roles([primera, pronto], 3))
            self.assertEqual(res, [('menos_a_pie', primera)] + ([('sale_ya', pronto)] if sale else []), antes)
