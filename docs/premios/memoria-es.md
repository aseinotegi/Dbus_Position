# Garaiz: bus, tren y bici de Gipuzkoa, en tiempo real

URL: https://gipuzkoa.garaiz.eus · Categoría: General · Autor: Ander Sein Otegui

**Qué es.** Garaiz es una aplicación web gratuita, no oficial, sin anuncios ni cuentas, que reúne en un mapa el transporte público de Gipuzkoa: autobuses, trenes y bicicleta pública. Responde a una pregunta: ¿salgo ya hacia la parada? Para ello calcula su propia previsión de llegada de los autobuses de Dbus y estima dónde va cada autobús entre un GPS y el siguiente, en lugar de repetir el dato del operador.

**Datos utilizados**
- Moveuskadi (Open Data Euskadi, CC BY 4.0): horarios (GTFS) y tiempo real (GTFS-RT y SIRI) de 13 servicios: Dbus, Lurraldebus, Euskotren, Renfe Cercanías y los urbanos de Irun, Errenteria, Hernani, Lasarte-Oria, Oiartzun, Eibar, Zarautz, Arrasate y Oñati. [PENDIENTE: recontar las líneas el día de presentar; el 2/12/2026 eran 168.]
- Fuera de los catálogos: tiempo real de Renfe (Renfe Data), bicicleta pública dBizi [DIRECTOR: licencia de dBizi y si figura en Datos Abiertos de Donostia], avisos de Dbus (solo titular, fecha y enlace) y OpenStreetMap (calles, vías y bidegorris).

**a) Valor público y social**
- Transparencia: cada hora indica su origen («en directo», «+N min» u «horario») y nunca se da un autobús por pasado sin confirmarlo. La precisión se mide cada noche contra las llegadas reales. [PENDIENTE #316: publicar esa medición. PENDIENTE #312: página «Datos y fuentes» con enlaces a los catálogos.]
- Impacto social: quien depende del transporte público reduce la espera y la incertidumbre en la parada. [PENDIENTE: dato con fuente oficial sobre quién usa más el transporte público (mujeres, mayores, jóvenes); sin fuente no se afirma.] No hay registro ni seguimiento: la ubicación no se guarda en el servidor.
- ODS: meta 11.2 (transporte público accesible y sostenible), porque facilita elegir bus, tren o bici frente al coche; meta 16.10 (acceso público a la información), porque hace comprensibles datos públicos.
- Euskera: toda la interfaz está en euskera, castellano e inglés, con las mismas funciones. La traducción al euskera la hizo la IA. [PENDIENTE: revisión humana, encargada.]

**b) Valor económico**
- Modelo de negocio: [DIRECTOR: propuesta de valor, clientes y fuentes de ingreso. Hoy: gratuita, sin anuncios y sin ingresos.]
- Impacto económico: [DIRECTOR/PENDIENTE: estimación razonada con cifras públicas citadas; hoy no hay ninguna calculada.]
- Escalabilidad: una plataforma común y una carpeta por operador. El recolector lee el índice de Moveuskadi, que cubre todo Euskadi: extenderla a Bizkaia o Álava es añadir operadores, no rehacerla. La dirección ya es por territorio (gipuzkoa.garaiz.eus).

**c) Carácter innovador**
- Originalidad: las tres aplicaciones comparables revisadas (Euskadi Go, Rutalo y Bide+, a 8/12/2026) muestran para Dbus la previsión del operador. Garaiz calcula la suya. Bide+ hace algo equivalente en Bizkaibus, no en Gipuzkoa.
- Uso innovador: guarda el histórico de posiciones y llegadas de los datos abiertos y lo usa para ajustar modelos estadísticos (tiempos por tramo, retraso por GPS). Combina transporte, bici y calles de OpenStreetMap en un planificador propio.
- Mejora medida (Dbus, 14 días hasta el 10/12/2026): error medio de la llegada, 1 min 16 s, frente a 3 min 02 s de la previsión publicada; el 82 % de las previsiones falla 2 minutos o menos. El GPS se publica con unos 107 s de retraso: dibujar el último GPS daba 622 m de error mediano; la posición estimada, 135 m (108 m en la última medición). [PENDIENTE: actualizar con el informe del evaluador a la fecha de presentación.]

**d) Utilidad**
- Problema: la previsión publicada de Dbus se desvía de media unos 3 minutos y el GPS abierto llega con casi 2 de retraso; quien espera no sabe si correr o esperar.
- Usuarios potenciales: quien se mueve en transporte público por Gipuzkoa, residentes y visitantes (por eso el inglés). [PENDIENTE: viajeros anuales con fuente oficial.] Hoy es un prototipo público sin promoción: la usa su autor.
- Datos: la movilidad es una de las categorías de datos de alto valor de la Directiva (UE) 2019/1024.

**e) Facilidad de uso y accesibilidad**
- Usabilidad: cuatro pestañas (Mapa, Líneas, Cerca e Información), un único selector de transportes y un único buscador. [PENDIENTE #295–#300: uso completo sin dar la ubicación.]
- Multiplataforma: web instalable, probada en anchos de 360 a 1.280 px. No está en las tiendas. [PENDIENTE: Safari y móviles reales.]
- Accesibilidad: el análisis automático con axe-core no da fallos en cuatro anchos y tres lenguas (v0.80.4); texto grande; contraste mínimo de 4,5:1 en los números de línea. Faltan la prueba con VoiceOver y TalkBack y la declaración de accesibilidad. [PENDIENTE #315 y #306.]

**f) Calidad técnica**
- Funcionamiento y estabilidad: más de 1.000 pruebas automáticas obligatorias en cada cambio, copia diaria verificada y despliegue nocturno que vuelve solo a la versión anterior si algo no queda sano. Se aloja en una Raspberry Pi doméstica. [PENDIENTE #313: vigía externo y cifra de disponibilidad; hoy no hay cifra.]
- Estándares: GTFS, GTFS-RT, SIRI, GBFS y OpenAPI; Python, PostgreSQL 17, Leaflet y MapLibre. El código y el diario de desarrollo son públicos en GitHub.

**Uso de inteligencia artificial (base cuarta.6)**

La mayor parte del código, las pruebas, la documentación y las traducciones las ha escrito Claude Code (Anthropic). Hasta el 9/12/2026, a petición del autor, cambio a cambio; desde entonces, como un equipo de agentes con funciones fijas (programar, revisar, probar, medir, operar) que decide las tareas, fusiona y despliega dentro de las reglas y los límites que fijó el autor. Las imágenes de la marca y de los vehículos las generó el autor con ChatGPT (OpenAI). [DIRECTOR: confirmar si usó Codex (OpenAI) en la fase inicial.] Este texto también lo redactó la IA y lo revisó el autor.

El autor concibió el proyecto y aportó el capturador de datos inicial; eligió el problema, las fuentes y las prioridades; decidió el diseño; fijó las reglas de calidad; da órdenes escritas que quedan registradas; y prueba la aplicación en la calle, donde encontró fallos que las pruebas automáticas no veían. Las decisiones del autor y las de la IA están registradas por separado en el repositorio. [PENDIENTE: enlace a la declaración completa, si la organización lo admite.] La aplicación no usa IA generativa: las previsiones son modelos estadísticos.

---
Recuento (fuera del texto, `wc -w`, 15/12/2026): 1.036 palabras con las marcas y 877 sin ellas. Al sustituir las marcas por el texto final no debe pasar de 1.000.
