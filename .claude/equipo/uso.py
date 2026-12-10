"""Control de los límites de uso del equipo (ventana de 5 h y semanal) — equipo-agentes, núcleo común.

Cada proyecto lo configura en `equipo.json`, junto a este fichero: `nombre` (estado en
`~/.local/state/<nombre>/` y marca de su línea de cron), `carpeta` (donde se relanza al maestro) y `umbrales`.
Varios equipos con la misma cuenta de Claude miden lo mismo: el que deba ceder frena antes (umbrales más bajos).

Director (9/12/2026): «un agente que controle los límites de uso, tanto los de 5 h como los semanales. Cuando
quede poco, que ordene parar a los agentes y esperemos con una tarea cron hasta que reinicien y continúen con
la tarea».

Órdenes:
  medir              consulta el uso real (una llamada mínima a Claude con Haiku) y guarda el estado
  estado             muestra el último estado guardado y la decisión, sin consultar
  pausar --tarea T   activa la pausa: bloquea lanzar agentes y programa en cron la reanudación
  reanudar           (lo llama cron) vuelve a medir; si hay margen, quita la pausa y relanza al maestro
                     con la tarea
  hook               (PreToolUse de Agent) sale con 2 si hay pausa activa

El uso llega en el evento `rate_limit_event` de `claude -p --output-format stream-json`: utilización (0–1) y
reinicio (epoch) de las ventanas `five_hour` y `seven_day`. El estado vive fuera del repositorio
(`~/.local/state/<nombre>/`) para que lo compartan todos los worktrees y no se versione.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent


def _configuracion():
    """Configuración del proyecto. Sin ella no hay valores seguros (estado y cron de otro equipo): se para."""
    ruta = Path(os.environ.get("EQUIPO_CONFIG", AQUI / "equipo.json"))
    with open(ruta, encoding="utf-8") as fichero:
        datos = json.load(fichero)
    if not datos.get("nombre") or not datos.get("carpeta"):
        raise SystemExit(f"uso: {ruta} necesita «nombre» y «carpeta»")
    return datos


CONFIGURACION = _configuracion()
DIRECTORIO = Path(os.environ.get("EQUIPO_USO_DIR", Path.home() / ".local/state" / CONFIGURACION["nombre"]))
REPO = Path(os.environ.get("EQUIPO_REPO", os.path.expanduser(CONFIGURACION["carpeta"])))
CLAUDE = os.environ.get("EQUIPO_CLAUDE", shutil.which("claude") or str(Path.home() / ".local/bin/claude"))
MARCA_CRON = f"# {CONFIGURACION['nombre']}:reanudar"

# Umbrales (fracción usada). Ahorro: solo se termina lo empezado, sin trabajo nuevo. Pausa: se para todo.
UMBRALES = CONFIGURACION.get(
    "umbrales",
    {"five_hour": {"ahorro": 0.90, "pausa": 0.98}, "seven_day": {"ahorro": 0.90, "pausa": 0.98}},
)
MARGEN_REANUDAR_S = 5 * 60  # se reanuda 5 min después del reinicio
GRACIA_PAUSA_S = 15 * 60  # pasado este tiempo tras la reanudación prevista, la pausa ya no bloquea
CADUCIDAD_MEDIDA_S = 30 * 60  # una medida más vieja no sirve para decidir
NOMBRES = {"five_hour": "5 h", "seven_day": "semanal"}


def ruta_estado():
    return DIRECTORIO / "uso.json"


def ruta_pausa():
    return DIRECTORIO / "pausa.json"


def _escribir(ruta, datos):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_name(ruta.name + ".tmp")
    tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, ruta)


def _leer(ruta):
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as error:
        print(f"uso: no se puede leer {ruta}: {error}", file=sys.stderr)
        return None


def extraer_ventanas(lineas):
    """Ventanas {nombre: {'utilizacion', 'reinicio'}} del último rate_limit_event de la salida stream-json."""
    ventanas = None
    for linea in lineas:
        linea = linea.strip()
        if not linea.startswith("{") or "rate_limit_event" not in linea:
            continue
        try:
            evento = json.loads(linea)
        except ValueError:
            continue
        if evento.get("type") != "rate_limit_event":
            continue
        info = evento.get("rate_limit_info") or {}
        encontradas = {}
        for nombre, datos in (info.get("unifiedWindows") or {}).items():
            if nombre in UMBRALES and isinstance(datos.get("utilization"), (int, float)):
                encontradas[nombre] = {
                    "utilizacion": float(datos["utilization"]),
                    "reinicio": int(datos.get("resetsAt") or 0),
                }
        # Versiones que solo informan de la ventana dominante
        tipo = info.get("rateLimitType")
        if tipo in UMBRALES and tipo not in encontradas and isinstance(info.get("utilization"), (int, float)):
            encontradas[tipo] = {
                "utilizacion": float(info["utilization"]),
                "reinicio": int(info.get("resetsAt") or 0),
            }
        if encontradas:
            ventanas = encontradas
    return ventanas


def decidir(ventanas):
    """('normal' | 'ahorro' | 'pausa', ventana que manda o None). Sin datos no se presume margen."""
    if not ventanas:
        return "desconocido", None
    nivel, culpable = "normal", None
    orden = {"normal": 0, "ahorro": 1, "pausa": 2}
    for nombre, umbral in UMBRALES.items():
        datos = ventanas.get(nombre)
        if not datos:
            continue
        propio = (
            "pausa"
            if datos["utilizacion"] >= umbral["pausa"]
            else ("ahorro" if datos["utilizacion"] >= umbral["ahorro"] else "normal")
        )
        if orden[propio] > orden[nivel] or (
            propio == nivel != "normal" and culpable and datos["reinicio"] > ventanas[culpable]["reinicio"]
        ):
            nivel, culpable = propio, nombre
    return nivel, culpable


def instante_reanudar(ventanas, ahora):
    """Epoch en que reanudar: tras el reinicio más tardío de las ventanas en pausa (o en 1 h si no se sabe)"""
    candidatos = [
        d["reinicio"]
        for n, d in ventanas.items()
        if d["utilizacion"] >= UMBRALES[n]["pausa"] and d["reinicio"] > ahora
    ]
    if not candidatos:
        return ahora + 3600
    return max(candidatos) + MARGEN_REANUDAR_S


def linea_cron(epoch, orden):
    """Línea de crontab que se dispara una vez en ese instante (hora local) y que `reanudar` borra."""
    t = datetime.fromtimestamp(epoch).astimezone()
    return f"{t.minute} {t.hour} {t.day} {t.month} * {orden} {MARCA_CRON}"


def _crontab_actual():
    r = subprocess.run(["crontab", "-l"], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else ""


def _poner_crontab(texto):
    subprocess.run(["crontab", "-"], input=texto, text=True, check=True)


def sin_reanudar(texto):
    return "".join(linea for linea in texto.splitlines(keepends=True) if MARCA_CRON not in linea)


def programar(epoch):
    orden = (
        f"cd {REPO} && /usr/bin/python3 {REPO}/.claude/equipo/uso.py reanudar "
        f">> {DIRECTORIO}/reanudar.log 2>&1"
    )
    texto = sin_reanudar(_crontab_actual())
    if texto and not texto.endswith("\n"):
        texto += "\n"
    _poner_crontab(texto + linea_cron(epoch, orden) + "\n")


def desprogramar():
    actual = _crontab_actual()
    if MARCA_CRON in actual:
        _poner_crontab(sin_reanudar(actual))


def resumen(ventanas, ahora):
    partes = []
    for nombre in UMBRALES:
        d = (ventanas or {}).get(nombre)
        if d:
            reinicio = datetime.fromtimestamp(d["reinicio"]).astimezone().strftime("%a %d %H:%M")
            partes.append(f"{NOMBRES[nombre]} {d['utilizacion'] * 100:.0f} % (se reinicia {reinicio})")
        else:
            partes.append(f"{NOMBRES[nombre]} sin dato")
    return " · ".join(partes)


def medir():
    """Consulta el uso con una llamada mínima. Devuelve el estado guardado o None si no hay dato."""
    DIRECTORIO.mkdir(parents=True, exist_ok=True)  # usuario nuevo: sin carpeta de estado, «medir» fallaría
    try:
        r = subprocess.run(
            [
                CLAUDE,
                "-p",
                "responde solo: ok",
                "--model",
                "haiku",
                "--max-turns",
                "1",
                "--output-format",
                "stream-json",
                "--verbose",
            ],
            capture_output=True,
            text=True,
            timeout=120,
            cwd=str(DIRECTORIO),
        )
        salida = r.stdout
    except (OSError, subprocess.TimeoutExpired) as error:
        print(f"uso: no se pudo consultar: {error}", file=sys.stderr)
        return None
    ventanas = extraer_ventanas(salida.splitlines())
    if not ventanas:
        print("uso: la respuesta no trae rate_limit_event", file=sys.stderr)
        return None
    estado = {"medido": int(time.time()), "ventanas": ventanas}
    _escribir(ruta_estado(), estado)
    return estado


def pausa_activa():
    p = _leer(ruta_pausa())
    return p if p and p.get("activa") else None


def pausa_vencida(pausa, ahora):
    """La reanudación por cron no llegó (equipo apagado, cron parado): la pausa no bloquea para siempre."""
    return ahora > int(pausa.get("reanudar") or 0) + GRACIA_PAUSA_S


def pausar(tarea, ventanas, ahora):
    epoch = instante_reanudar(ventanas or {}, ahora)
    datos = {
        "activa": True,
        "desde": ahora,
        "reanudar": epoch,
        "tarea": tarea,
        "uso": resumen(ventanas, ahora),
    }
    _escribir(ruta_pausa(), datos)
    programar(epoch)
    return datos


def reanudar(ahora):
    try:
        import fcntl

        cerrojo = open(DIRECTORIO / "reanudar.lock", "a")
        fcntl.flock(cerrojo, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("uso: ya hay otra reanudación en curso")
        return 0
    except OSError as error:
        print(f"uso: sin cerrojo de reanudación ({error}); sigo", file=sys.stderr)
    pausa = pausa_activa()
    if not pausa:
        desprogramar()
        print("uso: no hay pausa activa")
        return 0
    estado = medir()
    nivel, _ = decidir(estado["ventanas"] if estado else None)
    if nivel in ("pausa", "desconocido"):
        datos = pausar(pausa.get("tarea", ""), estado["ventanas"] if estado else {}, ahora)
        cuando = datetime.fromtimestamp(datos["reanudar"]).astimezone()
        print(f"uso: aún sin margen ({nivel}); nueva reanudación {cuando}")
        return 0
    pausa["activa"] = False
    pausa["reanudada"] = ahora
    _escribir(ruta_pausa(), pausa)
    desprogramar()
    instruccion = (
        "/avanzar Reanudación tras la pausa por límite de uso. Antes de nada, "
        f"`python3 {REPO}/.claude/equipo/uso.py estado`. "
        f"Trabajo que quedó parado: {pausa.get('tarea', '(sin nota)')}"
    )
    with open(DIRECTORIO / "maestro.log", "a", encoding="utf-8") as registro:
        try:
            subprocess.Popen(
                [CLAUDE, "-p", instruccion, "--agent", "maestro", "--permission-mode", "auto"],
                cwd=str(REPO),
                stdout=registro,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
        except OSError as error:
            registro.write(
                f"{datetime.now().astimezone().isoformat()} no se pudo relanzar al maestro: {error}\n"
            )
            print(f"uso: pausa quitada, pero no se pudo relanzar al maestro: {error}", file=sys.stderr)
            return 1
    print(f"uso: reanudado ({nivel}); maestro relanzado")
    return 0


def hook(entrada):
    """PreToolUse del Agent: con pausa activa, no se lanzan agentes (código 2 y motivo para el modelo)."""
    pausa = pausa_activa()
    if not pausa:
        return 0
    if pausa_vencida(pausa, int(time.time())):
        print(
            "uso: pausa vencida sin reanudar (¿cron no se ejecutó?); no bloquea. Ejecuta `uso.py reanudar`.",
            file=sys.stderr,
        )
        return 0
    cuando = datetime.fromtimestamp(pausa["reanudar"]).astimezone().strftime("%a %d %H:%M")
    print(
        f"Pausa por límite de uso ({pausa.get('uso', '')}): no se lanzan agentes hasta {cuando}, cuando cron "
        "reanudará al maestro. Deja la nota de lo pendiente y termina el turno.",
        file=sys.stderr,
    )
    return 2


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = parser.add_subparsers(dest="orden", required=True)
    sub.add_parser("medir")
    sub.add_parser("estado")
    p = sub.add_parser("pausar")
    p.add_argument("--tarea", required=True, help="qué quedó a medias y cómo seguir")
    sub.add_parser("reanudar")
    sub.add_parser("hook")
    args = parser.parse_args(argv)
    ahora = int(time.time())

    if args.orden == "hook":
        try:
            return hook(sys.stdin.read())
        except Exception as error:  # noqa: BLE001 — el control no debe impedir trabajar por un fallo propio
            print(f"uso: hook con error, no bloquea: {error}", file=sys.stderr)
            return 0
    if args.orden == "reanudar":
        return reanudar(ahora)

    estado = medir() if args.orden in ("medir", "pausar") else _leer(ruta_estado())
    if estado and args.orden == "estado" and ahora - estado["medido"] > CADUCIDAD_MEDIDA_S:
        print("uso: la última medida tiene más de 30 min; usa `medir`", file=sys.stderr)
    ventanas = estado["ventanas"] if estado else None
    nivel, culpable = decidir(ventanas)
    if args.orden == "pausar":
        datos = pausar(args.tarea, ventanas or {}, ahora)
        print(
            f"PAUSA activa hasta {datetime.fromtimestamp(datos['reanudar']).astimezone():%a %d %H:%M}: "
            f"{datos['uso']}"
        )
        return 0
    pausa = pausa_activa()
    print(
        json.dumps(
            {
                "nivel": nivel,
                "manda": NOMBRES.get(culpable),
                "uso": resumen(ventanas, ahora),
                "pausa_hasta": pausa and datetime.fromtimestamp(pausa["reanudar"]).astimezone().isoformat(),
            },
            ensure_ascii=False,
        )
    )
    return {"normal": 0, "ahorro": 10, "pausa": 20}.get(nivel, 30)


if __name__ == "__main__":
    raise SystemExit(main())
