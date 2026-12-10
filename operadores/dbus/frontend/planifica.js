/* Pestaña «Planifica»: viajes con todos los operadores de Gipuzkoa, con horas previstas donde hay tiempo real.
   Usa la API del servicio planificador a través del propio mapa (/api/plan/…). Depende de app.js (mapa, estado,
   cambiarTab, alternarHoja; los publica en window) y de util.js (esc, color). */
import { esc, color } from './util.js';
(function () {
  const tt = (texto, datos) => window.t(texto, datos);
  const $p = (s) => document.querySelector(s);
  mapa.createPane('plan').style.zIndex = 460;            // por encima de las líneas y las paradas
  const capaPlan = L.layerGroup().addTo(mapa);
  const contenedor = document.getElementById('mapa');
  const plan = { desde: null, hasta: null, resultados: null, elegido: 0 };

  // ---------------------------------------------------------------- autocompletado de lugares
  function campo(id, clave) {
    const input = $p(`#plan-${id}`), lista = $p(`#sug-${id}`);
    let temporizador = null, ultimo = '';
    input.addEventListener('input', () => {
      plan[clave] = null;
      clearTimeout(temporizador);
      const q = input.value.trim();
      if (q.length < 2) { lista.hidden = true; return; }
      temporizador = setTimeout(async () => {
        ultimo = q;
        try {
          const r = await fetch(`/api/plan/lugares?q=${encodeURIComponent(q)}&n=6`);
          if (!r.ok) throw new Error(`HTTP ${r.status}`);
          const d = await r.json();
          if (q !== ultimo) return;
          lista.innerHTML = (d.lugares || []).map((l, i) => `<li><button type="button" data-i="${i}">
            <span class="ico" aria-hidden="true">${icono(l.tipo)}</span><span><b>${esc(l.nombre)}</b>
            <small>${[l.municipio, tipoTexto(l.tipo), l.operadores.join(', ')].filter(Boolean).map(esc).join(' · ')}</small></span></button></li>`).join('')
            || '<li class="vacio">Sin resultados</li>';
          lista.hidden = false;
          lista.querySelectorAll('button').forEach((b) => b.addEventListener('click', () => {
            const l = d.lugares[Number(b.dataset.i)];
            plan[clave] = { valor: l.valor || l.id, texto: l.municipio ? `${l.nombre} · ${l.municipio}` : l.nombre };
            input.value = plan[clave].texto;
            lista.hidden = true;
          }));
        } catch { lista.hidden = true; }
      }, 200);
    });
    input.addEventListener('blur', () => setTimeout(() => { lista.hidden = true; }, 200));
  }
  function icono(tipo) {
    return { 'estación': '🚆', parada: '🚏', calle: '🛣️', barrio: '🏘️', municipio: '🏙️', lugar: '📍' }[tipo] || '⭐';
  }
  function tipoTexto(tipo) {
    return { 'estación': 'estación', parada: 'parada de bus', lugar: 'auzoa o paraje' }[tipo] || tipo;
  }
  campo('desde', 'desde');
  campo('hasta', 'hasta');

  $p('#plan-aqui').addEventListener('click', () => {
    const usar = (lat, lon) => {
      plan.desde = { valor: `${lat.toFixed(6)},${lon.toFixed(6)}`, texto: 'Mi ubicación' };
      $p('#plan-desde').value = 'Mi ubicación';
    };
    if (estado.yo) return usar(estado.yo.lat, estado.yo.lon);
    if (!navigator.geolocation || !window.isSecureContext) return nota(tt('Este navegador no da la ubicación aquí: escribe una parada o un municipio.'));
    nota(tt('Buscando tu ubicación…'));
    navigator.geolocation.getCurrentPosition((p) => { nota(''); usar(p.coords.latitude, p.coords.longitude); },
      () => nota(tt('No se pudo obtener la ubicación: escribe una parada o un municipio.')), { timeout: 10000 });
  });
  $p('#plan-invertir').addEventListener('click', () => {
    [plan.desde, plan.hasta] = [plan.hasta, plan.desde];
    [$p('#plan-desde').value, $p('#plan-hasta').value] = [$p('#plan-hasta').value, $p('#plan-desde').value];
  });
  const ahoraHHMM = () => new Date().toLocaleTimeString('es-ES', { hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Madrid' });
  $p('#plan-hora').value = ahoraHHMM();

  function nota(t) { $p('#plan-nota').textContent = t; }

  // ---------------------------------------------------------------- búsqueda
  $p('#form-plan').addEventListener('submit', async (e) => {
    e.preventDefault();
    const desde = plan.desde?.valor || $p('#plan-desde').value.trim();
    const hasta = plan.hasta?.valor || $p('#plan-hasta').value.trim();
    if (!desde || !hasta) return nota(tt('Escribe de dónde sales y a dónde vas.'));
    nota('Buscando…');
    $p('#plan-resultados').innerHTML = '';
    try {
      const q = new URLSearchParams({ desde, hasta, hora: $p('#plan-hora').value || ahoraHHMM() });
      const r = await fetch(`/api/plan/planificar?${q}`);
      const d = await r.json();
      if (!r.ok) return nota(d.detail || tt('No se pudo calcular el viaje.'));
      plan.resultados = d;
      pintarResultados(d);
      if (d.itinerarios.length) dibujar(0);
    } catch { nota(tt('El planificador no responde. Inténtalo de nuevo en unos segundos.')); }
  });

  function insignia(it) {
    if (!it.vehiculos) return `<span class="insignia pie">${tt('andando')}</span>`;
    if (it.con_tiempo_real === it.vehiculos) return `<span class="insignia vivo">${tt('en tiempo real')}</span>`;
    if (it.con_tiempo_real) return `<span class="insignia parcial">${tt('tiempo real parcial')}</span>`;
    return `<span class="insignia prog">${tt('horario programado')}</span>`;
  }

  function textoRetraso(t) {
    if (!t.tiempo_real) return `<small class="prog">${tt('programado: este viaje no publica tiempo real')}</small>`;
    const d = t.retraso_salida_min;
    const cuanto = d === 0 ? tt('en hora') : d > 0 ? tt('{d} min tarde (programado {h})', { d, h: t.salida_programada }) : tt('{d} min antes (programado {h})', { d: -d, h: t.salida_programada });
    return `<small class="vivo">${cuanto} · ${esc(t.tiempo_real)}</small>`;
  }

  function pintarResultados(d) {
    const tr = d.tiempo_real;
    const conDatos = tr ? Object.keys(tr.viajes) : [];
    nota(conDatos.length ? tt('Horas previstas con el tiempo real de {x}. Lurraldebus y los urbanos aún no lo publican: su hora es la programada.', { x: conDatos.join(', ') })
      : tt('Sin tiempo real en este momento: horas programadas.'));
    if (!d.itinerarios.length) { $p('#plan-resultados').innerHTML = `<p class="nota">${tt('No hay viajes en las próximas horas.')}</p>`; return; }
    $p('#plan-resultados').innerHTML = d.itinerarios.map((it, i) => `
      <article class="plan-it${i === plan.elegido ? ' elegido' : ''}" data-i="${i}" tabindex="0">
        <header><b>${it.salida} → ${it.llegada}</b><span>${it.duracion_min} min · ${it.transbordos} transbordo${it.transbordos === 1 ? '' : 's'}</span>${insignia(it)}${it.etiqueta ? `<span class="insignia etiqueta">${esc(it.etiqueta)}</span>` : ''}</header>
        <ol>${it.tramos.map((t) => t.tipo === 'pie'
          ? `<li class="pie"><span class="hora">${t.salida}</span><span>🚶 Andando ${t.metros} m (${t.minutos} min) hasta ${esc(t.hasta.nombre)}</span></li>`
          : `<li class="vehiculo"><span class="hora">${t.salida}</span><span><span class="chip-linea" style="--c:${t.color || color(t.linea)}">${esc(t.linea)}</span>
              ${esc(t.modo_texto)} · ${esc(t.operador)} → ${esc(t.destino_linea)}<br>
              <small>${esc(t.desde.etiqueta || t.desde.nombre)} → ${esc(t.hasta.etiqueta || t.hasta.nombre)}, llega ${t.llegada}</small><br>
              ${t.intermedias && t.intermedias.length ? `<details class="intermedias"><summary>${t.paradas} parada${t.paradas === 1 ? '' : 's'}</summary><ul>${t.intermedias.map((x) => `<li><span>${x.hora}</span> ${esc(x.nombre)}</li>`).join('')}</ul></details>` : `<small>${t.paradas} parada${t.paradas === 1 ? '' : 's'}</small><br>`}
              ${textoRetraso(t)}</span></li>`).join('')}</ol>
      </article>`).join('');
    $p('#plan-resultados').querySelectorAll('.plan-it').forEach((a) => {
      const elegir = () => { dibujar(Number(a.dataset.i)); };
      a.addEventListener('click', elegir);
      a.addEventListener('keydown', (e) => { if (e.key === 'Enter') elegir(); });
    });
  }

  // ---------------------------------------------------------------- dibujo en el mapa
  function dibujar(i) {
    plan.elegido = i;
    document.querySelectorAll('.plan-it').forEach((a) => a.classList.toggle('elegido', Number(a.dataset.i) === i));
    capaPlan.clearLayers();
    contenedor.classList.add('planificando');               // el resto de líneas se atenúa
    const it = plan.resultados.itinerarios[i];
    const puntos = [];
    for (const t of it.tramos) {
      puntos.push(...t.trazo);
      if (t.tipo === 'pie') {
        L.polyline(t.trazo, { pane: 'plan', color: '#5f656b', weight: 4, dashArray: '2 8', lineCap: 'round' }).addTo(capaPlan);
      } else {
        const c = t.color || color(t.linea);
        L.polyline(t.trazo, { pane: 'plan', color: '#ffffff', weight: 9, opacity: 0.9 }).addTo(capaPlan);
        L.polyline(t.trazo, { pane: 'plan', color: c, weight: 6 }).addTo(capaPlan)
          .bindTooltip(`${t.linea} · ${t.salida} → ${t.llegada}`);
        L.circleMarker(t.trazo[0], { pane: 'plan', radius: 6, color: c, weight: 3, fillColor: '#fff', fillOpacity: 1 }).addTo(capaPlan)
          .bindTooltip(`Sube: ${t.desde.nombre} · ${t.salida}`);
      }
    }
    const fin = it.tramos[it.tramos.length - 1].trazo.slice(-1)[0];
    L.circleMarker(it.tramos[0].trazo[0], { pane: 'plan', radius: 8, color: '#1b1d1f', weight: 3, fillColor: '#66b32e', fillOpacity: 1 }).addTo(capaPlan).bindTooltip('Salida');
    L.circleMarker(fin, { pane: 'plan', radius: 8, color: '#1b1d1f', weight: 3, fillColor: '#c62828', fillOpacity: 1 }).addTo(capaPlan).bindTooltip('Destino');
    plan.limites = puntos.length ? L.latLngBounds(puntos) : null;
    encuadrar();
    setTimeout(encuadrar, 400);                              // cuando el mapa termina de recolocarse
  }

  // La pestaña inferior «Planifica» abre este panel
  document.querySelectorAll('.pestanas .pestana').forEach((a) => {
    if (a.textContent.trim() === 'Planifica') {
      a.removeAttribute('aria-disabled');
      a.addEventListener('click', () => { cambiarTab('planifica'); alternarHoja(true); });
    }
  });
  // Enlaces que abren un viaje: ?desde=Gros&hasta=Tolosa[&hora=08:00] (para compartir o enseñar)
  const qs = new URLSearchParams(location.search);
  if (qs.get('tab') === 'planifica' || (qs.get('desde') && qs.get('hasta'))) { cambiarTab('planifica'); alternarHoja(true); }
  if (qs.get('desde') && qs.get('hasta')) {
    $p('#plan-desde').value = qs.get('desde');
    $p('#plan-hasta').value = qs.get('hasta');
    if (qs.get('hora')) $p('#plan-hora').value = qs.get('hora');
    $p('#form-plan').requestSubmit();
  }
  function encuadrar() {
    if (!plan.limites) return;
    mapa.invalidateSize();
    // En el móvil la hoja tapa la mitad inferior: el viaje se encuadra en la parte visible
    const movil = matchMedia('(max-width: 899px)').matches;
    mapa.fitBounds(plan.limites, movil ? { paddingTopLeft: [30, 70], paddingBottomRight: [30, Math.round(innerHeight * 0.55)] }
      : { padding: [50, 50] });
  }
  window.vistaPlan = () => { if (plan.limites && capaPlan.getLayers().length) { encuadrar(); return true; } return false; };
  window.limpiarPlan = () => { capaPlan.clearLayers(); plan.limites = null; contenedor.classList.remove('planificando'); };
})();
