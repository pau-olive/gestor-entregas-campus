#!/usr/bin/env python3
"""Capturas reales del panel en modo demo y portada del README (Playwright + Chromium headless).

  pip install playwright && python3 -m playwright install chromium
  python3 gestor.py demo --reiniciar
  python3 herramientas/capturas.py
"""
from __future__ import annotations

import html
import os
import socket
import tempfile
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

RAIZ = Path(__file__).resolve().parent.parent
DOCS = RAIZ / "docs"

PORTADA = """<!doctype html><html><head><meta charset="utf-8"><style>
body{margin:0;width:1280px;height:640px;background:#0f172a;color:#e2e8f0;font-family:Inter,system-ui,sans-serif;
display:flex;flex-direction:column;justify-content:center;padding:0 96px;box-sizing:border-box}
.k{color:#38bdf8;font-weight:600;letter-spacing:.16em;text-transform:uppercase;font-size:20px}
h1{font-size:64px;margin:18px 0 10px;letter-spacing:-.03em}
p{font-size:28px;color:#94a3b8;margin:0 0 44px;max-width:1000px;line-height:1.35}
.t{display:flex;gap:14px}.t span{border:1px solid #38bdf8;color:#38bdf8;border-radius:999px;padding:8px 20px;font-size:20px}
.bar{position:absolute;left:96px;right:96px;bottom:70px;height:4px;background:linear-gradient(90deg,#38bdf8,transparent)}
</style></head><body>
<div class="k">Proyecto de clase · Máster FP</div>
<h1>Gestor de entregas del campus</h1>
<p>Ordena las actividades por módulo con su enunciado, entrega y apoyo, da de alta las tareas nuevas del campus y avisa de lo que vence.</p>
<div class="t"><span>Python</span><span>Moodle API</span><span>rclone</span><span>HTML</span></div>
<div class="bar"></div></body></html>"""


def esperar(url: str) -> None:
    for _ in range(60):
        try:
            urllib.request.urlopen(url, timeout=1)
            return
        except Exception:
            time.sleep(0.5)
    raise SystemExit("el panel no arranca")


def terminal() -> str:
    """Salida real de la CLI sobre una copia nueva de la demo, pintada como un terminal."""
    env = {**os.environ, "GESTOR_DATOS": tempfile.mkdtemp() + "/datos"}
    bloques = []
    for orden in (["demo"], ["actualizar"], ["pendientes"]):
        r = subprocess.run([sys.executable, "gestor.py", *orden], cwd=RAIZ, env=env,
                           capture_output=True, text=True, check=True)
        salida = r.stdout.replace(env["GESTOR_DATOS"], "./datos").replace("; ", ";\n  ")
        bloques.append(f"<b>$ python3 gestor.py {' '.join(orden)}</b>\n{html.escape(salida)}")
    return ("<html><body style='margin:0;background:#0f172a;padding:24px'><pre style='margin:0;"
            "background:#020617;color:#cbd5e1;border:1px solid #1e2a44;border-radius:12px;padding:20px 24px;"
            "font:14px/1.55 ui-monospace,Menlo,Consolas,monospace;white-space:pre-wrap'>"
            + "\n".join(bloques).replace("<b>", "<b style='color:#38bdf8'>") + "</pre></body></html>")


def puerto_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main() -> None:
    PUERTO = puerto_libre()
    (DOCS / "screenshots").mkdir(parents=True, exist_ok=True)
    srv = subprocess.Popen([sys.executable, str(RAIZ / "gestor.py"), "servir", str(PUERTO)], cwd=RAIZ)
    base = f"http://127.0.0.1:{PUERTO}"
    try:
        esperar(base + "/INDICE.html")
        with sync_playwright() as p:
            b = p.chromium.launch()
            pg = b.new_page(viewport={"width": 1280, "height": 640})
            pg.set_content(PORTADA)
            pg.screenshot(path=str(DOCS / "cover.png"))

            pg = b.new_page(viewport={"width": 1280, "height": 900}, device_scale_factor=1)
            pg.goto(base + "/INDICE.html")
            pg.screenshot(path=str(DOCS / "screenshots/panel.png"))
            pg.locator("section.modulo").first.scroll_into_view_if_needed()
            pg.evaluate("window.scrollTo(0, document.querySelector('.filtros').offsetTop - 70)")
            pg.screenshot(path=str(DOCS / "screenshots/modulos.png"))
            pg.click(".filtros button[data-e='Pendiente']")
            pg.evaluate("window.scrollTo(0, document.querySelector('.filtros').offsetTop - 70)")
            pg.screenshot(path=str(DOCS / "screenshots/filtro-pendientes.png"))

            pg = b.new_page(viewport={"width": 1280, "height": 620})
            pg.set_content(terminal())
            pg.screenshot(path=str(DOCS / "screenshots/terminal.png"), full_page=True)

            m = b.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2)
            m.goto(base + "/INDICE.html")
            m.screenshot(path=str(DOCS / "screenshots/movil.png"))
            b.close()
    finally:
        srv.terminate()
    print("capturas en docs/")


if __name__ == "__main__":
    main()
