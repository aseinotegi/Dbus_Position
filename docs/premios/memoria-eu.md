# Garaiz: Gipuzkoako garraio publiko osoa, aplikazio bakarrean

URLa: https://gipuzkoa.garaiz.eus · Kategoria: Orokorra · Egilea: Ander Sein Otegui

**Zer da.** Garaizek Gipuzkoako garraio publikoa web-aplikazio bakarrean biltzen du: hiri-autobusak eta hiriartekoak, trenak eta bizikleta publikoa. Euskaraz, gaztelaniaz eta ingelesez dago. Doakoa da, ez-ofiziala, iragarkirik eta konturik gabea. Proiektu partikularra da, pertsona batek Gipuzkoatik egina [DIRECTOR: confirmar la redacción], eta etxeko zerbitzari batean dago ostatatuta.

**1. Berrerabilitako datu irekiak**
- Moveuskadi (Open Data Euskadi, CC BY 4.0): 13 zerbitzuren ordutegiak, geltokiak eta ibilbideak (GTFS): Dbus, Lurraldebus, Euskotren, Renfe Aldiriak, eta Irun, Errenteria, Hernani, Lasarte-Oria, Oiartzun, Eibar, Zarautz, Arrasate eta Oñatiko hiri-autobusak. [PENDIENTE: lineak berriro zenbatu; 2026/12/02an 168 ziren.] Baita denbora errealeko datuak ere (GTFS-RT eta SIRI): Dbuseko autobusen posizioa eta atzerapena 2 minututik behin, eta Euskotrenen geltokiz geltokiko ordu aurreikusia.
- Euskadiko katalogoetatik kanpo: Renferen posizioak eta atzerapenak (Renfe Data), dBizi bizikleta publikoa [DIRECTOR: licencia y si figura en Datos Abiertos de Donostia] eta OpenStreetMap (kaleak, trenbideak eta bidegorriak).

**2. Nola konbinatzen diren**
- Operadore guztien ordutegiak sare bakarrean batzen dira, eta oinezko aldaketak OpenStreetMapeko kaleetan zehar neurtzen dira.
- Dbuseko posizio bakoitza ibilbidearen gainean kokatzen da eta ordutegiarekin alderatzen da: hortik ateratzen dira benetako atzerapena, segundotan, eta iritsiera-aurreikuspen propioa.
- Jasotako posizio guztiak gordetzen dira. Historiko horrekin eredu estatistikoak doitzen dira, eta gauero neurtzen da haien errorea, benetako iritsierekin alderatuta.

**3. Zer eskaintzen duen**
- **«Gertu»**: hurbilen dauden geltokiak, tren-geltokiak eta bizikletak, hurrengo irteerekin.
- **«Nora zoaz?»** [PENDIENTE: izena aplikazioan agertzen den bezala]: planifikatzaile propioa, operadore guztien autobusa, trena eta oinezko tarteak konbinatzen dituena, irteteko eta iristeko orduekin.
- **Dbuserako aurreikuspen propioa.** Iritsierak: batez besteko errorea 1 min 14 s, mediana 50 s, eta % 82k 2 minutuko edo gutxiagoko errorea (592.005 iritsiera, 2026/11/30eko ebaluazioa). Posizioa: GPSa ia 2 minutuko atzerapenarekin iristen da; azken GPSa marraztuta errorearen mediana 622 m zen, eta posizio estimatuarekin 135 m da (3,9 milioi une, 2026/11/23tik 2026/12/07ra). [PENDIENTE: cifra y ventana actuales, las fija el evaluador.] [DIRECTOR: decidir si se cita la comparación con el retraso que publica Dbus.]
- **Trenak mapan.** Renfe: operadoreak argitaratzen duen GPS posizioa. Euskotrenek ez du posiziorik argitaratzen: geltokien artean kalkulatzen da, denbora errealeko ordu aurreikusitik abiatuta, eta estimazio bat da.
- **Bizikleta**: dBiziren geltokiak, bizikleta elektrikoekin, mekanikoekin eta toki libreekin, eta bidegorriak mapan.

**4. Balio publikoa eta soziala**
- Gardentasuna: aplikazioak adierazten du datu bakoitza nondik datorren eta zer den estimatua. [PENDIENTE #312: «Datuak eta iturriak» orria. PENDIENTE #316: zehaztasuna argitaratzea.]
- Eragin soziala: itxaronaldi eta ziurgabetasun gutxiago garraio publikoaren mende dagoenarentzat. [PENDIENTE: iturri ofizialeko datua.] Kokapena ez da zerbitzarian gordetzen.
- GIH: 11.2 helmuga (garraio publiko irisgarria eta jasangarria) eta 16.10 helmuga (informazioa eskuratzeko aukera publikoa).
- Euskara: interfaze osoa, gaztelaniaz dituen funtzio berberekin. Itzulpena AAk egin zuen. [PENDIENTE: giza berrikuspena.]

**5. Balio ekonomikoa**
- Negozio-eredua: [DIRECTOR. Gaur: doakoa, iragarkirik gabea eta diru-sarrerarik gabea.]
- Eragin ekonomikoa: [DIRECTOR/PENDIENTE: estimación con cifras públicas citadas.]
- Eskalagarritasuna: plataforma komun bat eta operadore bakoitzeko karpeta bat; biltzaileak Moveuskadiren aurkibidea irakurtzen du, Euskadi osoa hartzen duena.

**6. Berrikuntza eta erabilgarritasuna**
- Berezkoa: ez da datuak erakustera mugatzen; bere aurreikuspena eta autobusen eta trenen posizioa kalkulatzen ditu, eta gauero neurtzen du bere errorea. [DIRECTOR: decidir si se nombra a otras aplicaciones.]
- Arazoa: geltokira orain abiatu behar den jakitea, eta gaur bereiz kontsultatzen diren operadoreak konbinatuz nola iritsi jakitea.
- Erabiltzaile potentzialak: bertakoak eta bisitariak. [PENDIENTE: urteko bidaiariak, iturri ofizialarekin.] Gaur egun sustapenik gabeko prototipo publikoa da: egileak erabiltzen du.
- Mugikortasuna (EB) 2019/1024 Zuzentarauaren balio handiko datuen kategoria bat da.

**7. Erabilerraztasuna eta irisgarritasuna**
- Lau fitxa, garraio-hautatzaile bat eta bilatzaile bat. [PENDIENTE #295–#300: kokapena eman gabe erabat erabiltzea.]
- Web instalagarria, 360 eta 1.280 px bitarteko zabaleretan probatua. Ez dago aplikazio-dendetan.
- Irisgarritasuna: axe-core tresnaren analisi automatikoak ez du akatsik ematen lau zabaleratan eta hiru hizkuntzatan (v0.80.4, 2026/12/14); testu handia eta 4,5:1 kontrastea linea-zenbakietan. VoiceOver eta TalkBack bidezko probak falta dira. [PENDIENTE #315 eta #306.]

**8. Kalitate teknikoa**
- 1.000 proba automatiko baino gehiago, aldaketa bakoitzean nahitaezkoak; eguneroko babeskopia egiaztatua; eta gaueko hedapena, zerbaitek huts egiten badu aurreko bertsiora bere kabuz itzultzen dena. [PENDIENTE #313: erabilgarritasun-zifra.]
- Estandarrak: GTFS, GTFS-RT, SIRI, GBFS eta OpenAPI. Kodea eta garapen-egunkaria publikoak dira.

**9. Hurrengo urratsa: Lurraldebus**
Gaur Garaizek Lurraldebusen ordutegiak, geltokiak eta lineak ditu, eta mapan, «Gertu» atalean eta planifikatzailean erabiltzen ditu. Moveuskadiko haren denbora errealeko kanalak hutsik iristen ziren 2026/11/27ko eta 2026/11/30eko egiaztapenetan; beraz, ez dago posiziorik, ezta aurreikuspen propiorik ere. Hurrengo urratsa Dbusi emandako tratamendu bera ematea da, datuak dauden bezain laster; bitartean, haren orduak ordutegi gisa erakusten dira.

**10. Adimen artifizialaren erabilera (laugarren oinarria, 6. puntua)**

Garapena AArekin egin da, pertsona bakar batek, egileak, zuzenduta eta kontrolatuta. Tresnak eta faseak: Claude Code tresnak (Anthropic) idatzi du kodearen, proben, dokumentazioaren eta itzulpenen zatirik handiena 2026/11/27tik aurrera; markaren eta ibilgailuen irudiak egileak sortu zituen ChatGPTrekin (OpenAI). [DIRECTOR: confirmar si usó Codex (OpenAI) al principio.] Memoria hau AAk idatzi du, eta egileak berrikusi.

Egileak proiektua asmatu zuen eta hasierako datu-biltzailea ekarri zuen; arazoa, datuak eta lehentasunak aukeratu zituen; produktua eta diseinua erabaki zituen; kalitate-arauak eta mugak ezarri zituen; idatzizko aginduak ematen ditu, erregistratuta geratzen direnak; eta aplikazioa kalean balioztatzen du. 2026/12/09tik aurrera AAk agente-talde gisa lan egiten du: arau horien barruan, taldeak zereginak aukeratzen ditu, eta kodea berrikusi, bateratu eta hedatzen du, egileak aldaketa bakoitza onartu gabe. Egilearen kontrola helburuen, arauen eta emaitzaren gainean gauzatzen da, eta edozein erabaki baliogabetu dezake. Dena biltegian jasota dago, egileak erabakitakoa eta AAk erabakitakoa bereizita. Aplikazioak ez du AA sortzailerik erabiltzen: aurreikuspenak eredu estatistikoak dira.

---
Hitz-kopurua (testutik kanpo, `wc -w`, 2026/12/15): 794 hitz markarik gabe eta 907 markekin.

**Oharra: testu hau adimen artifizialak idatzi du euskaraz. Euskaldun batek berrikusi behar du aurkeztu aurretik.** Las marcas van en castellano a propósito.
