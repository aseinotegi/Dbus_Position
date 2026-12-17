# Garaiz: todo el transporte público de Gipuzkoa, en una sola aplicación

URL: https://gipuzkoa.garaiz.eus · Categoría: General · Autor: Ander Sein Otegui

**Qué es.** Garaiz reúne en una sola aplicación web el transporte público de Gipuzkoa: autobuses urbanos e interurbanos, trenes y bicicleta pública. Está en euskera, castellano e inglés. Es gratuita, no oficial, sin anuncios ni cuentas. Es un proyecto particular, hecho por una persona desde Gipuzkoa [DIRECTOR: confirmar la redacción] y alojado en un servidor doméstico.

**1. Datos abiertos reutilizados**
- Moveuskadi (Open Data Euskadi, CC BY 4.0): horarios, paradas y trazados (GTFS) de 13 servicios: Dbus, Lurraldebus, Euskotren, Renfe Cercanías y los urbanos de Irun, Errenteria, Hernani, Lasarte-Oria, Oiartzun, Eibar, Zarautz, Arrasate y Oñati. [PENDIENTE: recontar las líneas; el 2/12/2026 eran 168.] Y tiempo real (GTFS-RT y SIRI): posición y retraso de los autobuses de Dbus cada 2 minutos, y hora prevista por estación de Euskotren.
- Fuera de los catálogos de Euskadi: posiciones y retrasos de Renfe (Renfe Data), bicicleta pública dBizi [DIRECTOR: licencia y si figura en Datos Abiertos de Donostia] y OpenStreetMap (calles, vías y bidegorris).

**2. Cómo se combinan**
- Los horarios de todos los operadores se unen en una red única, con transbordos a pie medidos por las calles de OpenStreetMap.
- Cada posición de Dbus se sitúa sobre el trazado y se compara con el horario: de ahí sale el retraso real, en segundos, y la previsión propia de llegada.
- Todas las posiciones recibidas se guardan. Con ese histórico se ajustan los modelos estadísticos y se mide cada noche su error contra las llegadas reales.

**3. Qué ofrece**
- **«Gertu» (Cerca)**: las paradas, estaciones y bicis más próximas, con sus próximas salidas.
- **«¿A dónde vas?»**: planificador propio que combina autobús, tren y tramos a pie de todos los operadores, con la hora de salir y la de llegada.
- **Predicción propia de Dbus.** Llegadas: error medio de 1 min 14 s, mediana de 50 s, el 82 % con 2 minutos o menos de error (592.005 llegadas, evaluación del 30/11/2026). Posición: el GPS llega con casi 2 minutos de retraso; dibujar el último GPS daba 622 m de error mediano y la posición estimada da 135 m (3,9 millones de instantes, del 23/11 al 7/12/2026). [PENDIENTE: cifra y ventana actuales, las fija el evaluador.] [DIRECTOR: decidir si se cita la comparación con el retraso que publica Dbus; ver la nota.]
- **Trenes en el mapa.** Renfe: la posición GPS que publica el operador. Euskotren no publica posiciones: se calcula entre estaciones a partir de su hora prevista en tiempo real, y es una estimación.
- **Bici**: estaciones de dBizi con bicis eléctricas, mecánicas y huecos libres, y los bidegorris en el mapa.

**4. Valor público y social**
- Transparencia: la aplicación dice de dónde sale cada dato y qué es estimado. [PENDIENTE #312: página «Datos y fuentes». PENDIENTE #316: precisión publicada.]
- Impacto social: menos espera e incertidumbre para quien depende del transporte público. [PENDIENTE: dato con fuente oficial sobre quién lo usa más.] La ubicación no se guarda en el servidor.
- ODS: meta 11.2 (transporte público accesible y sostenible) y meta 16.10 (acceso público a la información).
- Euskera: toda la interfaz, con las mismas funciones que en castellano. La traducción la hizo la IA. [PENDIENTE: revisión humana.]

**5. Valor económico**
- Modelo de negocio: [DIRECTOR. Hoy: gratuita, sin anuncios y sin ingresos.]
- Impacto económico: [DIRECTOR/PENDIENTE: estimación con cifras públicas citadas.]
- Escalabilidad: una plataforma común y una carpeta por operador; el recolector lee el índice de Moveuskadi, que cubre todo Euskadi.

**6. Innovación y utilidad**
- Lo propio: no se limita a mostrar los datos; calcula su previsión y la posición de autobuses y trenes, y mide su error cada noche. [DIRECTOR: decidir si se nombra a otras aplicaciones; lo anotado sobre ellas es observación del 8/12/2026, no medición.]
- Problema: saber si hay que salir ya hacia la parada, y cómo llegar combinando operadores que hoy se consultan por separado.
- Usuarios potenciales: residentes y visitantes. [PENDIENTE: viajeros anuales con fuente oficial.] Hoy es un prototipo público sin promoción: la usa su autor.
- La movilidad es una categoría de datos de alto valor de la Directiva (UE) 2019/1024.

**7. Facilidad de uso y accesibilidad**
- Cuatro pestañas, un selector de transportes y un buscador. [PENDIENTE #295–#300: uso completo sin dar la ubicación.]
- Web instalable, probada en anchos de 360 a 1.280 px. No está en las tiendas.
- Accesibilidad: análisis automático con axe-core sin fallos en cuatro anchos y tres lenguas (v0.80.4, 14/12/2026), texto grande y contraste de 4,5:1 en los números de línea. Faltan las pruebas con VoiceOver y TalkBack. [PENDIENTE #315 y #306.]

**8. Calidad técnica**
- Más de 1.000 pruebas automáticas obligatorias en cada cambio, copia diaria verificada y despliegue nocturno que vuelve solo a la versión anterior si algo falla. [PENDIENTE #313: cifra de disponibilidad.]
- Estándares: GTFS, GTFS-RT, SIRI, GBFS y OpenAPI. El código y el diario de desarrollo son públicos.

**9. Siguiente paso: Lurraldebus**
Hoy Garaiz tiene de Lurraldebus los horarios, las paradas y las líneas, y los usa en el mapa, en «Gertu» y en el planificador. Sus canales de tiempo real en Moveuskadi llegaban vacíos en las comprobaciones del 27/11 y del 30/11/2026, así que no hay posiciones ni predicción propia. El siguiente paso es darles el mismo tratamiento que a Dbus en cuanto haya datos; mientras tanto, sus horas se muestran como horario.

**10. Uso de inteligencia artificial (base cuarta.6)**

El desarrollo se ha hecho con IA, dirigido y controlado por una sola persona, el autor. Herramientas y fases: Claude Code (Anthropic) ha escrito la mayor parte del código, las pruebas, la documentación y las traducciones desde el 27/11/2026; las imágenes de la marca y de los vehículos las generó el autor con ChatGPT (OpenAI). [DIRECTOR: confirmar si usó Codex (OpenAI) al principio.] Esta memoria la redactó la IA y la revisó el autor.

El autor concibió el proyecto y aportó el capturador inicial; eligió el problema, los datos y las prioridades; decidió el producto y el diseño; fijó las reglas de calidad y los límites; da órdenes escritas que quedan registradas; y valida la aplicación en la calle. Desde el 9/12/2026 la IA trabaja como un equipo de agentes que, dentro de esas reglas, elige tareas, revisa, fusiona y despliega sin que el autor apruebe cada cambio: su control se ejerce sobre los objetivos, las reglas y el resultado, y puede revocar cualquier decisión. Todo queda registrado en el repositorio, separando lo que decidió el autor de lo que decidió la IA. La aplicación no usa IA generativa: las previsiones son modelos estadísticos.

---
Recuento (fuera del texto, `wc -w`, 15/12/2026): 978 palabras sin las marcas y 1111 con ellas. Al sustituir las marcas por el texto final no debe pasar de 1.000: hay poco margen.
