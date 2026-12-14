"""Genera los PNG de la marca (#268) a partir de los SVG de `marca/` con Chromium sin cabeza. Manual, no es de la CI.

Uso (el mismo venv que el humo):
    .venv-humo/bin/python operadores/dbus/frontend/humo/generar_marca.py [--frontend <carpeta>]

- Iconos (32, 180, 192 y 512 px): `app.svg` tal cual, opaco sobre su verde. El de 16 px, de `app-16.svg`: la «g» con el punto agrandado (4×4 px)
  y sin la aguja, que a ese tamaño se queda en una mancha (director, 14/12).
- Maskable de 512 px: el mismo dibujo, más pequeño sobre el mismo fondo, para que quepa en la zona segura de Android
  (círculo de radio 40 % del lado, W3C «maskable icons»). La escala se calcula midiendo el símbolo: su punto más lejano
  queda en el 89 % del radio seguro (a 0,98 la «g» rozaba el círculo abajo a la izquierda; el director pidió un 8–10 % menos).
- Imagen al compartir (1200×630): el rótulo para fondo oscuro sobre el verde #003F40.
Los originales del director están en `marca/originales/` y no se tocan.
"""
import argparse
import base64
import re
from pathlib import Path

FRONTEND = Path(__file__).resolve().parents[1]
VERDE = '#003F40'
HOLGURA = 0.98 * 0.91   # radio del dibujo / radio seguro
ICONOS = (('icono-16.png', 16, 'app-16.svg'), ('icono-32.png', 32, 'app.svg'), ('apple-touch-icon.png', 180, 'app.svg'),
          ('icono-192.png', 192, 'app.svg'), ('icono-512.png', 512, 'app.svg'))


def uri(svg: str) -> str:
    return 'data:image/svg+xml;base64,' + base64.b64encode(svg.encode('utf-8')).decode('ascii')


def img(svg: str, ancho: int, alto: int) -> str:
    return f"<img src='{uri(svg)}' width='{ancho}' height='{alto}' style='display:block'>"


def pintar(pag, html: str, ancho: int, alto: int, ruta: Path, transparente: bool = False):
    pag.set_viewport_size({'width': ancho, 'height': alto})
    pag.set_content(f"<html><body style='margin:0;background:{'transparent' if transparente else '#fff'}'>{html}</body></html>")
    pag.wait_for_function('[...document.images].every((i) => i.complete && i.naturalWidth)')
    return pag.screenshot(path=str(ruta) if ruta else None, omit_background=transparente,
                          clip={'x': 0, 'y': 0, 'width': ancho, 'height': alto})


def radio_del_simbolo(pag, simbolo: str) -> float:
    """Distancia (en unidades del viewBox de 120) del punto pintado más lejano al centro del cuadro."""
    lado = 600
    pag.set_viewport_size({'width': lado, 'height': lado})
    pag.set_content(f"<html><body style='margin:0'><canvas width='{lado}' height='{lado}'></canvas></body></html>")
    return pag.evaluate("""async ([src, lado]) => {
      const i = new Image(); i.src = src; await i.decode();
      const c = document.querySelector('canvas').getContext('2d'); c.drawImage(i, 0, 0, lado, lado);
      const d = c.getImageData(0, 0, lado, lado).data; let r2 = 0;
      for (let y = 0; y < lado; y++) for (let x = 0; x < lado; x++)
        if (d[(y * lado + x) * 4 + 3] > 128) r2 = Math.max(r2, (x + .5 - lado / 2) ** 2 + (y + .5 - lado / 2) ** 2);
      return Math.sqrt(r2) * 120 / lado; }""", [uri(simbolo), lado])


def main(argv=None) -> int:
    from playwright.sync_api import sync_playwright
    ap = argparse.ArgumentParser()
    ap.add_argument('--frontend', default=str(FRONTEND))
    marca = Path(ap.parse_args(argv).frontend) / 'marca'
    app = (marca / 'app.svg').read_text(encoding='utf-8')
    simbolo = (marca / 'simbolo.svg').read_text(encoding='utf-8')
    oscuro = (marca / 'garaiz-gipuzkoa-oscuro.svg').read_text(encoding='utf-8')
    with sync_playwright() as p:
        nav = p.chromium.launch()
        pag = nav.new_page(device_scale_factor=1)
        for nombre, lado, fuente in ICONOS:
            pintar(pag, img((marca / fuente).read_text(encoding='utf-8'), lado, lado), lado, lado, marca / nombre)
        escala = round(0.4 * 120 / radio_del_simbolo(pag, simbolo) * HOLGURA, 3)
        trazos = ''.join(re.findall(r"<path fill='#(?:FFFFFF|009DFF)'[^>]*/>", app))
        maskable = (f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 120 120' width='120' height='120' fill-rule='evenodd'>"
                    f"<path fill='{VERDE}' d='M0 0H120V120H0Z'/>"
                    f"<g transform='translate(60 60) scale({escala}) translate(-60 -60)'>{trazos}</g></svg>")
        pintar(pag, img(maskable, 512, 512), 512, 512, marca / 'icono-maskable-512.png')
        pintar(pag, f"<div style='width:1200px;height:630px;background:{VERDE};display:grid;place-items:center'>{img(oscuro, 808, 240)}</div>",
               1200, 630, marca / 'compartir.png')
        nav.close()
    print(f'PNG generados en {marca} (maskable a escala {escala})')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
