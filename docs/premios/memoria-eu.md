# Garaiz: Gipuzkoako busa, trena eta bizikleta, denbora errealean

URLa: https://gipuzkoa.garaiz.eus · Kategoria: Orokorra · Egilea: Ander Sein Otegui

**Zer da.** Garaiz doako web-aplikazioa da, ez-ofiziala, iragarkirik eta konturik gabea. Gipuzkoako garraio publikoa mapa bakarrean biltzen du: autobusak, trenak eta bizikleta publikoa. Galdera bati erantzuten dio: orain abiatu behar al dut geltokira? Horretarako, Dbuseko autobusen iritsiera-aurreikuspen propioa kalkulatzen du, eta autobus bakoitza GPS seinale batetik hurrengora non dabilen estimatzen du, operadorearen datua errepikatu beharrean.

**Erabilitako datuak**
- Moveuskadi (Open Data Euskadi, CC BY 4.0): 13 zerbitzuren ordutegiak (GTFS) eta denbora errealeko datuak (GTFS-RT eta SIRI): Dbus, Lurraldebus, Euskotren, Renfe Aldiriak, eta Irun, Errenteria, Hernani, Lasarte-Oria, Oiartzun, Eibar, Zarautz, Arrasate eta Oñatiko hiri-autobusak. [PENDIENTE: lineak berriro zenbatu aurkezpen-egunean; 2026/12/02an 168 ziren.]
- Katalogoetatik kanpo: Renferen denbora errealeko datuak (Renfe Data), dBizi bizikleta publikoa [DIRECTOR: dBiziren lizentzia eta Donostiako Datu Irekietan ote dagoen], Dbusen abisuak (izenburua, data eta esteka soilik) eta OpenStreetMap (kaleak, trenbideak eta bidegorriak).

**a) Balio publikoa eta soziala**
- Gardentasuna: ordu bakoitzak bere jatorria adierazten du [PENDIENTE: etiketak aplikazioan euskaraz agertzen diren bezala jarri], eta autobus bat ez da inoiz pasatutzat ematen baieztatu gabe. Zehaztasuna gauero neurtzen da, benetako iritsierekin alderatuta. [PENDIENTE #316: neurketa hori argitaratzea. PENDIENTE #312: «Datuak eta iturriak» orria, katalogoetarako estekekin.]
- Eragin soziala: garraio publikoaren mende dagoenak itxaronaldia eta ziurgabetasuna murrizten ditu geltokian. [PENDIENTE: iturri ofizialeko datua, garraio publikoa nork erabiltzen duen gehien (emakumeak, adinekoak, gazteak); iturririk gabe ez da baieztatzen.] Ez dago erregistrorik, ezta jarraipenik ere: kokapena ez da zerbitzarian gordetzen.
- GIH: 11.2 helmuga (garraio publiko irisgarria eta jasangarria), autoaren ordez busa, trena edo bizikleta aukeratzea errazten duelako; 16.10 helmuga (informazioa eskuratzeko aukera publikoa), datu publikoak ulergarri egiten dituelako.
- Euskara: interfaze osoa euskaraz, gaztelaniaz eta ingelesez dago, funtzio berberekin. Euskarazko itzulpena AAk egin zuen. [PENDIENTE: giza berrikuspena, eskatuta dago.]

**b) Balio ekonomikoa**
- Negozio-eredua: [DIRECTOR: balio-proposamena, bezeroak eta diru-iturriak. Gaur: doakoa, iragarkirik gabea eta diru-sarrerarik gabea.]
- Eragin ekonomikoa: [DIRECTOR/PENDIENTE: estimazio arrazoitua, aipatutako zifra publikoekin; gaur ez dago kalkulaturik.]
- Eskalagarritasuna: plataforma komun bat eta operadore bakoitzeko karpeta bat ditu. Biltzaileak Moveuskadiren aurkibidea irakurtzen du, Euskadi osoa hartzen duena: Bizkaira edo Arabara zabaltzea operadoreak gehitzea da, ez berriro egitea. Helbidea lurraldekakoa da dagoeneko (gipuzkoa.garaiz.eus).

**c) Izaera berritzailea**
- Originaltasuna: aztertutako hiru aplikazio konparagarriek (Euskadi Go, Rutalo eta Bide+, 2026/12/08an) operadorearen aurreikuspena erakusten dute Dbuserako. Garaizek berea kalkulatzen du. Bide+ek antzeko zerbait egiten du Bizkaibusen, ez Gipuzkoan.
- Datu irekien erabilera berritzailea: datu irekietako posizioen eta iritsieren historikoa gordetzen du, eta eredu estatistikoak doitzeko erabiltzen du (tarte bakoitzeko denborak, GPSaren araberako atzerapena). Garraioa, bizikleta eta OpenStreetMapeko kaleak planifikatzaile propio batean konbinatzen ditu.
- Neurtutako hobekuntza (Dbus, 14 egun, 2026/12/10era arte): iritsieraren batez besteko errorea 1 min 16 s da, argitaratutako aurreikuspenaren 3 min 02 s-en aldean; aurreikuspenen % 82k 2 minutuko edo gutxiagoko errorea du. GPSa 107 segundo inguruko atzerapenarekin argitaratzen da: azken GPSa marraztuta, errorearen mediana 622 m zen; posizio estimatuarekin, 135 m (108 m azken neurketan). [PENDIENTE: ebaluatzailearen txostenarekin eguneratu aurkezpen-egunean.]

**d) Erabilgarritasuna**
- Arazoa: Dbusek argitaratutako aurreikuspena 3 minutu inguru desbideratzen da batez beste, eta GPS irekia ia 2 minutuko atzerapenarekin iristen da; zain dagoenak ez daki korrika egin ala itxaron.
- Erabiltzaile potentzialak: Gipuzkoan garraio publikoan mugitzen den oro, bertakoak eta bisitariak (horregatik dago ingelesez ere). [PENDIENTE: urteko bidaiariak, iturri ofizialarekin.] Gaur egun sustapenik gabeko prototipo publikoa da: egileak erabiltzen du.
- Datuak: mugikortasuna (EB) 2019/1024 Zuzentarauaren balio handiko datuen kategorietako bat da.

**e) Erabilerraztasuna eta irisgarritasuna**
- Erabilerraztasuna: lau fitxa, garraio-hautatzaile bakarra eta bilatzaile bakarra. [PENDIENTE #295–#300: kokapena eman gabe erabat erabili ahal izatea.]
- Plataforma anitzeko egokitzapena: web instalagarria, 360 eta 1.280 px bitarteko zabaleretan probatua. Ez dago aplikazio-dendetan. [PENDIENTE: Safari eta benetako mugikorrak.]
- Irisgarritasuna: axe-core tresnaren analisi automatikoak ez du akatsik ematen lau zabaleratan eta hiru hizkuntzatan (v0.80.4); testu handia; 4,5:1 gutxieneko kontrastea linea-zenbakietan. VoiceOver eta TalkBack bidezko probak eta irisgarritasun-adierazpena falta dira. [PENDIENTE #315 eta #306.]

**f) Kalitate teknikoa**
- Funtzionamendua eta egonkortasuna: 1.000 proba automatiko baino gehiago, aldaketa bakoitzean nahitaezkoak; eguneroko babeskopia egiaztatua; eta gaueko hedapena, zerbait ondo geratzen ez bada aurreko bertsiora bere kabuz itzultzen dena. Etxeko Raspberry Pi batean dago ostatatuta. [PENDIENTE #313: kanpoko zaintzailea eta erabilgarritasun-zifra; gaur ez dago zifrarik.]
- Estandarrak: GTFS, GTFS-RT, SIRI, GBFS eta OpenAPI; Python, PostgreSQL 17, Leaflet eta MapLibre. Kodea eta garapen-egunkaria publikoak dira GitHuben.

**Adimen artifizialaren erabilera (laugarren oinarria, 6. puntua)**

Kodearen, proben, dokumentazioaren eta itzulpenen zatirik handiena Claude Code tresnak (Anthropic) idatzi du. 2026/12/09ra arte, egileak aldaketa bakoitza eskatuta; ordutik aurrera, eginkizun finkoak dituen agente-talde gisa (programatu, berrikusi, probatu, neurtu, operatu): taldeak erabakitzen ditu zereginak, eta kodea bateratu eta hedatzen du, egileak ezarritako arauen eta mugen barruan. Markaren eta ibilgailuen irudiak egileak sortu zituen ChatGPTrekin (OpenAI). [DIRECTOR: hasierako fasean Codex (OpenAI) erabili zuen ala ez baieztatu.] Testu hau ere AAk idatzi du, eta egileak berrikusi.

Egileak proiektua asmatu zuen eta hasierako datu-biltzailea ekarri zuen; arazoa, iturriak eta lehentasunak aukeratu zituen; diseinua erabaki zuen; kalitate-arauak ezarri zituen; idatzizko aginduak ematen ditu, erregistratuta geratzen direnak; eta aplikazioa kalean probatzen du: han aurkitu ditu proba automatikoek ikusten ez zituzten akatsak. Egilearen erabakiak eta AArenak bereizita daude jasota biltegian. [PENDIENTE: adierazpen osorako esteka, antolatzaileek onartzen badute.] Aplikazioak ez du AA sortzailerik erabiltzen: aurreikuspenak eredu estatistikoak dira.

---
Hitz-kopurua (testutik kanpo, `wc -w`, 2026/12/15): 859 hitz markekin eta 723 markarik gabe.

**Oharra: testu hau adimen artifizialak idatzi du euskaraz. Euskaldun batek berrikusi behar du aurkeztu aurretik** (terminologia: «helmuga» GIHetan, «erabilerraztasuna», «hedapena», «biltzailea»; eta aplikazioko etiketak, bertan agertzen diren bezala). Las marcas [PENDIENTE] y [DIRECTOR] se dejan en castellano a propósito, para que el maestro las localice igual en los dos ficheros.
