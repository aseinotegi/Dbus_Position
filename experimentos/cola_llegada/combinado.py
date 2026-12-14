"""Experimento #260: la cola de errores grandes de la llegada (fichas H1, H2 y H3 en ``fichas.md``).

Reproduce las mismas previsiones que ``evaluacion.evaluar`` (en cada GPS recibido, paradas por delante a ≤ 60 min,
solo donde Dbus tenía retraso publicado, tramos y esperas en cabecera entrenados sin el día evaluado), las guarda
una a una y compara, con validación cruzada por día:

- **C**: horario + retraso medido por GPS (lo que ve hoy el usuario; la referencia).
- **D**: tiempos de tramo del histórico.
- **H1**: ``C + w · (D − C)``, ``w`` por situación × antelación prevista × tipo de día.
- **H1+H2**: H1 menos el sesgo encogido de cada (línea, parada, antelación prevista ≤ 10 / > 10 min).
- **H1+H3**: D con su tiempo restante multiplicado por ``s`` (antelación prevista × tipo de día × franja) y H1
  reajustada encima.

Los parámetros de cada día se ajustan con los demás días. Las celdas usan la antelación **prevista** por C, nunca
la real. Solo lee la base (conexión de solo lectura) y escribe el informe fuera del repositorio.

Uso (base local ``exp_investigacion``, nunca la de producción ni ``exp_completa``):

    python -m experimentos.cola_llegada.combinado --dsn "dbname=exp_investigacion" --dias 14
"""

from __future__ import annotations

import argparse
import json
from array import array
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from operadores.dbus.backend.historico import pasos_por_parada as hist
from operadores.dbus.backend.prediccion import evaluacion as ev
from operadores.dbus.backend.prediccion.tiempos_de_tramo import Predictor, tipo_dia

CORTES_S = (180, 360, 600, 1200, 2400)                 # 0–3, 3–6, 6–10, 10–20, 20–40, 40–60 min
NOMBRES_CUBO = ('0–3 min', '3–6 min', '6–10 min', '10–20 min', '20–40 min', '40–60 min')
DIAS = ('L', 'S', 'D')
FRANJAS = tuple(n for _a, _b, n in ev.FRANJAS)
REJILLA_W = tuple(i / 20 for i in range(21))            # 0; 0,05; …; 1
REJILLA_S = tuple(round(0.90 + 0.02 * i, 2) for i in range(16))   # 0,90; 0,92; …; 1,20
ENCOGIMIENTO = 200
MIN_OBS_PARADA = 50
LIMITE_PARADA_S = 600
MIN_LINEA = 300
METODOS = ('C', 'D', 'H1', 'H1+H2', 'H1+H3')


def cubo(segundos):
    """Índice de antelación (0–5) de unos segundos; lo negativo cuenta como 0–3 min y lo de > 60 min como 40–60."""
    return sum(1 for c in CORTES_S if segundos >= c)


# ---------------------------------------------------------------------------------------------- previsiones
class Previsiones:
    """Una fila por previsión comparada, en columnas compactas (caben millones)."""

    def __init__(self):
        self.fechas, self.lineas, self.paradas = [], [], []
        self._codigos = ({}, {}, {})
        self.fecha, self.linea, self.parada = array('i'), array('i'), array('i')
        self.sit, self.dia, self.franja = array('b'), array('b'), array('b')
        self.h_real, self.h_prev, self.rest_d = array('f'), array('f'), array('f')
        self.e_c, self.e_d = array('f'), array('f')

    def _codigo(self, k, lista, valor):
        cod = self._codigos[k]
        if valor not in cod:
            cod[valor] = len(lista)
            lista.append(valor)
        return cod[valor]

    def anadir(self, *, fecha, linea, parada, en_cabecera, dia, franja, h_real, h_prev, rest_d, e_c, e_d):
        self.fecha.append(self._codigo(0, self.fechas, fecha))
        self.linea.append(self._codigo(1, self.lineas, linea))
        self.parada.append(self._codigo(2, self.paradas, f'{linea}|{parada}'))
        self.sit.append(1 if en_cabecera else 0)
        self.dia.append(DIAS.index(dia))
        self.franja.append(FRANJAS.index(franja))
        for col, v in ((self.h_real, h_real), (self.h_prev, h_prev), (self.rest_d, rest_d), (self.e_c, e_c),
                       (self.e_d, e_d)):
            col.append(v)

    def __len__(self):
        return len(self.e_c)

    def celda_h1(self, i):
        return (self.sit[i], cubo(self.h_prev[i]), self.dia[i])

    def celda_h3(self, i):
        return (cubo(self.h_prev[i]), self.dia[i], self.franja[i])


def extraer(gtfs, viajes, pasos_por_viaje, retrasos, modelos_por_fecha, tablas_cabeceras=None):
    """Las previsiones de ``evaluacion.evaluar``, una a una (mismos filtros y mismas reglas de cabecera)."""
    from operadores.dbus.backend.prediccion import cabeceras as cab
    prev = Previsiones()
    nombre_linea = {rid: r['corto'] for rid, r in gtfs.resumen.get('rutas', {}).items()}
    predictores = {f: Predictor(gtfs, m) for f, m in modelos_por_fecha.items()}
    for clave, pasos in pasos_por_viaje.items():
        v = viajes[clave]
        info = gtfs.viaje(v['trip'])
        linea = nombre_linea.get(info['ruta'], info['ruta'])
        rec = gtfs.recorrido_de_viaje(v['trip'])
        horario = ev.horario_del_viaje(gtfs, v['trip'], v['fecha'], rec)
        if horario is None:
            continue
        observado = {idx: t for idx, _sid, t in pasos}
        pred = predictores.get(v['fecha'])
        _, situados = hist.pasos_de_viaje(gtfs, v['trip'], v['puntos'])
        for t_gps, metros, punto in situados:
            emitida = punto[4] if len(punto) > 4 and punto[4] else t_gps
            en_cabecera = metros <= rec.paradas[0][1] + ev.CABECERA_M
            delta_gps = (t_gps - ev.hora_programada_en(horario, rec, metros)).total_seconds()
            salida_tramos = t_gps
            if en_cabecera:
                delta_gps = cab.retraso_en_cabecera((tablas_cabeceras or {}).get(v['fecha']), linea,
                                                    rec.paradas[0][0], delta_gps)
                salida_tramos = max(t_gps, horario[0])
            if retrasos.vigente(clave, emitida) is None:
                continue                     # comparación en igualdad, como la evaluación oficial
            tramos = ev.llegadas_tramos(pred, info['shape'], rec, max(metros, rec.paradas[0][1]), salida_tramos) \
                if pred else {}
            t_loc = ev.local(emitida)
            dia, franja = tipo_dia(t_loc), ev.franja(t_loc)
            for idx, t_real in observado.items():
                if rec.paradas[idx][1] <= metros:
                    continue
                horizonte = (t_real - emitida).total_seconds()
                if horizonte <= 0 or horizonte > ev.MAX_HORIZONTE_S:
                    continue
                t_d = tramos.get(idx)
                if t_d is None:
                    continue
                t_c = horario[idx] + timedelta(seconds=delta_gps)
                prev.anadir(fecha=v['fecha'], linea=linea, parada=rec.paradas[idx][0], en_cabecera=en_cabecera,
                            dia=dia, franja=franja, h_real=horizonte,
                            h_prev=(t_c - emitida).total_seconds(), rest_d=(t_d - emitida).total_seconds(),
                            e_c=(t_c - t_real).total_seconds(), e_d=(t_d - t_real).total_seconds())
    return prev


# ---------------------------------------------------------------------------------------------- ajuste
def sumas_rejilla(prev, a, b, celda, rejilla, indices=None):
    """{(fecha, celda): [Σ|a + g·b| para cada g de la rejilla]}: basta sumar sin un día para ajustar sin él."""
    sumas = {}
    for i in (range(len(prev)) if indices is None else indices):
        k = (prev.fecha[i], celda(i))
        fila = sumas.get(k)
        if fila is None:
            fila = sumas[k] = [0.0] * len(rejilla)
        ai, bi = a[i], b[i]
        for j, g in enumerate(rejilla):
            fila[j] += abs(ai + g * bi)
    return sumas


def elegir(sumas, rejilla, excluir_fecha):
    """Por celda, el valor de la rejilla con menos error absoluto sumando todos los días salvo ``excluir_fecha``.

    Las celdas sin datos de entrenamiento no salen: quien consulta usa su valor neutro (C pura, factor 1)."""
    total = {}
    for (f, c), fila in sumas.items():
        if f == excluir_fecha:
            continue
        acc = total.setdefault(c, [0.0] * len(rejilla))
        for j, s in enumerate(fila):
            acc[j] += s
    return {c: rejilla[min(range(len(acc)), key=acc.__getitem__)] for c, acc in total.items()}


def _mediana(valores):
    v = sorted(valores)
    n = len(v)
    return (v[(n - 1) // 2] + v[n // 2]) / 2


def correccion_paradas(prev, errores, indices):
    """{(parada, ≤10 min): sesgo encogido} con los errores de ``indices`` (solo claves con ≥ 50 observaciones)."""
    grupos = defaultdict(list)
    for i in indices:
        grupos[(prev.parada[i], prev.h_prev[i] <= LIMITE_PARADA_S)].append(errores[i])
    return {k: _mediana(v) * len(v) / (len(v) + ENCOGIMIENTO) for k, v in grupos.items() if len(v) >= MIN_OBS_PARADA}


def validacion_cruzada(prev, con_h3=True, mostrar=print):
    """{método: array de errores} con los parámetros de cada día ajustados en los demás días."""
    n = len(prev)
    dif = array('f', (prev.e_d[i] - prev.e_c[i] for i in range(n)))
    por_fecha = defaultdict(list)
    for i in range(n):
        por_fecha[prev.fecha[i]].append(i)
    s1 = sumas_rejilla(prev, prev.e_c, dif, prev.celda_h1, REJILLA_W)
    s3 = sumas_rejilla(prev, prev.e_d, prev.rest_d, prev.celda_h3, tuple(s - 1 for s in REJILLA_S)) if con_h3 else {}
    salida = {m: array('f', [0.0]) * n for m in METODOS if con_h3 or m != 'H1+H3'}
    parametros = {}
    for f, prueba in sorted(por_fecha.items()):
        mostrar(f'  día {prev.fechas[f]}: {len(prueba)} previsiones')
        entreno = [i for g, idx in por_fecha.items() if g != f for i in idx]
        pesos = elegir(s1, REJILLA_W, f)
        h1 = array('f', [0.0]) * n
        for i in range(n):
            h1[i] = prev.e_c[i] + pesos.get(prev.celda_h1(i), 0.0) * dif[i]
        corr = correccion_paradas(prev, h1, entreno)
        for i in prueba:
            salida['C'][i] = prev.e_c[i]
            salida['D'][i] = prev.e_d[i]
            salida['H1'][i] = h1[i]
            salida['H1+H2'][i] = h1[i] - corr.get((prev.parada[i], prev.h_prev[i] <= LIMITE_PARADA_S), 0.0)
        fila = {'pesos_h1': {str(k): w for k, w in sorted(pesos.items())}, 'paradas_corregidas': len(corr)}
        if con_h3:
            menos1 = elegir(s3, tuple(s - 1 for s in REJILLA_S), f)
            e_d3 = array('f', (prev.e_d[i] + menos1.get(prev.celda_h3(i), 0.0) * prev.rest_d[i] for i in range(n)))
            dif3 = array('f', (e_d3[i] - prev.e_c[i] for i in range(n)))
            pesos3 = elegir(sumas_rejilla(prev, prev.e_c, dif3, prev.celda_h1, REJILLA_W, entreno), REJILLA_W, None)
            for i in prueba:
                salida['H1+H3'][i] = prev.e_c[i] + pesos3.get(prev.celda_h1(i), 0.0) * dif3[i]
            fila['factor_h3'] = {str(k): round(1 + m, 2) for k, m in sorted(menos1.items())}
            fila['pesos_h1_sobre_h3'] = {str(k): w for k, w in sorted(pesos3.items())}
        parametros[prev.fechas[f]] = fila
    return salida, parametros


# ---------------------------------------------------------------------------------------------- métricas
def metricas(errores):
    """Las mismas cifras y la misma definición de cuantil que ``evaluacion.Resultados.metricas``."""
    n = len(errores)
    if not n:
        return None
    abs_ = sorted(abs(e) for e in errores)
    ordenados = sorted(errores)

    def q(lista, p):
        return lista[min(n - 1, int(round(p * (n - 1))))]
    return {'n': n, 'mae_s': round(sum(abs_) / n, 1), 'mediana_abs_s': round(q(abs_, .5), 1),
            'p90_abs_s': round(q(abs_, .9), 1), 'sesgo_mediano_s': round(q(ordenados, .5), 1),
            'dentro_1min': round(sum(1 for e in abs_ if e <= 60) / n, 4),
            'dentro_2min': round(sum(1 for e in abs_ if e <= 120) / n, 4)}


def desglose(prev, errores, clave):
    """{valor: {método: métricas}} agrupando por ``clave(i)``."""
    grupos = defaultdict(list)
    for i in range(len(prev)):
        grupos[clave(i)].append(i)
    return {g: {m: metricas([e[i] for i in idx]) for m, e in errores.items()} for g, idx in sorted(grupos.items())}


def resumir(prev, errores):
    total = {m: metricas(e) for m, e in errores.items()}
    por_dia = desglose(prev, errores, lambda i: prev.fechas[prev.fecha[i]])
    por_linea = desglose(prev, errores, lambda i: prev.lineas[prev.linea[i]])
    por_antelacion = desglose(prev, errores, lambda i: NOMBRES_CUBO[cubo(prev.h_real[i])])   # la real: así se mide
    por_situacion = desglose(prev, errores, lambda i: 'en cabecera' if prev.sit[i] else 'en ruta')
    por_tipo = desglose(prev, errores, lambda i: DIAS[prev.dia[i]])
    cercanas = [i for i in range(len(prev)) if prev.h_real[i] <= LIMITE_PARADA_S]
    a_10min = {m: metricas([e[i] for i in cercanas]) for m, e in errores.items()}
    comprobacion = {}
    for m in errores:
        if m == 'C':
            continue
        gana = sum(1 for d in por_dia.values() if d[m]['p90_abs_s'] < d['C']['p90_abs_s'])
        lineas_mal = [ln for ln, d in por_linea.items() if d['C']['n'] >= MIN_LINEA and (
            d[m]['mediana_abs_s'] - d['C']['mediana_abs_s'] > 10 or d[m]['p90_abs_s'] - d['C']['p90_abs_s'] > 30)]
        antelacion_mal = [a for a, d in por_antelacion.items() if d[m]['mae_s'] - d['C']['mae_s'] > 2]
        comprobacion[m] = {'dias_gana_p90': gana, 'dias': len(por_dia), 'lineas_que_empeoran': lineas_mal,
                           'antelaciones_que_empeoran': antelacion_mal,
                           'delta_mediana_s': round(total[m]['mediana_abs_s'] - total['C']['mediana_abs_s'], 1),
                           'delta_p90_s': round(total[m]['p90_abs_s'] - total['C']['p90_abs_s'], 1)}
    return {'total': total, 'a_10min': a_10min, 'comprobacion': comprobacion, 'dia': por_dia, 'linea': por_linea,
            'antelacion': por_antelacion, 'situacion': por_situacion, 'tipo_dia': por_tipo}


def informe(res):
    lineas = ['# Experimento #260: cola de errores de llegada', '',
              '| Método | n | Error medio | Mediana | p90 | ≤ 2 min | Sesgo |', '| --- | --- | --- | --- | --- | --- | --- |']
    for m, x in res['total'].items():
        lineas.append(f"| {m} | {x['n']} | {x['mae_s']} | {x['mediana_abs_s']} | {x['p90_abs_s']} | "
                      f"{x['dentro_2min']:.1%} | {x['sesgo_mediano_s']} |")
    lineas += ['', '| Método | Δ mediana | Δ p90 | días que gana en p90 | líneas que empeoran | antelaciones que empeoran |',
               '| --- | --- | --- | --- | --- | --- |']
    for m, c in res['comprobacion'].items():
        lineas.append(f"| {m} | {c['delta_mediana_s']} | {c['delta_p90_s']} | {c['dias_gana_p90']}/{c['dias']} | "
                      f"{', '.join(c['lineas_que_empeoran']) or '—'} | {', '.join(c['antelaciones_que_empeoran']) or '—'} |")
    for titulo, clave in (('Por antelación real', 'antelacion'), ('Por situación', 'situacion'),
                          ('Por tipo de día', 'tipo_dia'), ('Por día', 'dia')):
        metodos = list(res['total'])
        lineas += ['', f'## {titulo} (error medio / p90)', '', '| | ' + ' | '.join(metodos) + ' |',
                   '| --- |' + ' --- |' * len(metodos)]
        for g, d in res[clave].items():
            lineas.append(f'| {g} | ' + ' | '.join(f"{d[m]['mae_s']} / {d[m]['p90_abs_s']}" for m in metodos) + ' |')
    return '\n'.join(lineas) + '\n'


# ---------------------------------------------------------------------------------------------- ejecución
def ejecutar(dsn, dias, hasta, salida, con_h3=True, mostrar=print):
    from operadores.dbus.backend.fuentes import cargar_gtfs
    from operadores.dbus.backend.historico import postgres as pg
    from operadores.dbus.backend.prediccion import cabeceras as cab
    from operadores.dbus.backend.prediccion import viaje_anterior as va
    from plataforma.comun.config import DATOS
    desde = hasta - timedelta(days=dias)
    gtfs = cargar_gtfs(DATOS)
    if not gtfs.disponible:
        raise RuntimeError(gtfs.mensaje)
    with pg.conectar(dsn) as con:
        viajes = pg.cargar_viajes(con, desde, hasta)
        retrasos = pg.cargar_retrasos(con, desde, hasta)
    mostrar(f'{len(viajes)} viajes; reconstruyendo pasos…')
    pasos = hist.calcular_pasos(gtfs, viajes)
    modelos = ev.modelos_validacion_cruzada(gtfs, viajes, pasos)
    obs = cab.observaciones(gtfs, viajes, pasos, va.Cadena(gtfs))
    fechas_obs = sorted({o['fecha'] for o in obs})
    tablas = {f: cab.ajustar(obs, excluir_fecha=f) for f in fechas_obs} if len(fechas_obs) >= 2 else None
    prev = extraer(gtfs, viajes, pasos, retrasos, modelos, tablas)
    del viajes, pasos, modelos
    mostrar(f'{len(prev)} previsiones; validación cruzada por día…')
    errores, parametros = validacion_cruzada(prev, con_h3=con_h3, mostrar=mostrar)
    res = resumir(prev, errores)
    carpeta = salida / f"cola-llegada-{datetime.now(timezone.utc):%Y%m%d-%H%M}"
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / 'informe.md').write_text(informe(res), encoding='utf-8')
    (carpeta / 'resultado.json').write_text(json.dumps({'resultado': res, 'parametros': parametros},
                                                       ensure_ascii=False, indent=1, default=str), encoding='utf-8')
    mostrar(f'Informe en {carpeta}')
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--dsn', required=True, help='base de experimentos (exp_investigacion); nunca producción')
    ap.add_argument('--dias', type=int, default=14)
    ap.add_argument('--hasta', help='fecha UTC AAAA-MM-DD (por defecto, ahora)')
    ap.add_argument('--salida', type=Path, default=None, help='carpeta del informe (por defecto datos/informes)')
    ap.add_argument('--sin-h3', action='store_true', help='omite H3 (la más lenta)')
    a = ap.parse_args()
    from plataforma.comun.config import INFORMES
    hasta = datetime.strptime(a.hasta, '%Y-%m-%d').replace(tzinfo=timezone.utc) if a.hasta else datetime.now(timezone.utc)
    ejecutar(a.dsn, a.dias, hasta, a.salida or INFORMES, con_h3=not a.sin_h3)


if __name__ == '__main__':
    main()
