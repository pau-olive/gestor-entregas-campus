"""Panel HTML (un solo fichero, sin dependencias) con todas las actividades:
proximas entregas, resumen por estado, cada modulo con sus actividades y los
ficheros de cada una enlazados a su carpeta del arbol."""
from __future__ import annotations

import datetime as dt
import html
import json
import urllib.parse
from pathlib import Path

COLORES = {"Entregada": "#22c55e", "Hecha, sin entregar": "#38bdf8", "Pendiente": "#f97316",
           "Apuntes": "#94a3b8", "No evaluable": "#94a3b8"}

CSS = """
*{box-sizing:border-box}body{margin:0;background:#0f172a;color:#e2e8f0;font:15px/1.5 Inter,system-ui,-apple-system,"Segoe UI",sans-serif}
a{color:inherit}main{max-width:1180px;margin:0 auto;padding:32px 24px 64px}
header{display:flex;justify-content:space-between;align-items:flex-end;gap:16px;flex-wrap:wrap;margin-bottom:24px}
h1{margin:0;font-size:28px;letter-spacing:-.02em}h1 span{color:#38bdf8}.sub{color:#94a3b8;font-size:14px;margin-top:4px}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin-bottom:28px}
.stat{background:#111c33;border:1px solid #1e2a44;border-radius:14px;padding:14px 16px}
.stat b{display:block;font-size:26px}.stat small{color:#94a3b8}
h2{font-size:18px;margin:32px 0 12px;display:flex;align-items:center;gap:10px}h2 .n{color:#64748b;font-weight:500;font-size:14px}
.prox{display:flex;flex-direction:column;gap:8px}
.pr{display:grid;grid-template-columns:110px 1fr auto;gap:14px;align-items:center;background:#111c33;border:1px solid #1e2a44;border-radius:12px;padding:10px 14px}
.dias{font-weight:600;font-size:13px;border-radius:8px;padding:4px 8px;text-align:center}
.vencida{background:#7f1d1d;color:#fecaca}.pronto{background:#78350f;color:#fde68a}.lejos{background:#0c4a6e;color:#bae6fd}.nofecha{background:#1e293b;color:#94a3b8}
.mod{color:#94a3b8;font-size:13px}
.filtros{display:flex;gap:8px;flex-wrap:wrap;margin:8px 0 4px}
.filtros button{background:#111c33;color:#cbd5e1;border:1px solid #1e2a44;border-radius:999px;padding:6px 12px;font:inherit;font-size:13px;cursor:pointer}
.filtros button.on{background:#38bdf8;color:#0f172a;border-color:#38bdf8;font-weight:600}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(340px,100%),1fr));gap:12px}
.act{background:#111c33;border:1px solid #1e2a44;border-radius:14px;padding:14px 16px}
.act h3{margin:0 0 6px;font-size:15px}.meta{display:flex;gap:8px;flex-wrap:wrap;align-items:center;font-size:12.5px;color:#94a3b8}
.pill{border-radius:999px;padding:2px 9px;font-weight:600;font-size:12px;color:#0f172a}
.nota{color:#94a3b8;font-size:13px;margin:8px 0 0}
.fs{margin-top:10px;display:flex;flex-direction:column;gap:6px}.fs div{font-size:12.5px}.fs em{color:#64748b;font-style:normal;margin-right:6px}
.chip{display:inline-block;background:#0b1428;border:1px solid #233150;border-radius:7px;padding:1px 7px;margin:2px 4px 2px 0;text-decoration:none}
.chip:hover{border-color:#38bdf8}.falta{border-color:#b91c1c;color:#fca5a5}
.suelto{color:#cbd5e1;font-size:13px}footer{color:#64748b;font-size:12px;margin-top:40px}
@media (max-width:640px){main{padding:20px 14px 48px}h1{font-size:22px}.stats{grid-template-columns:repeat(2,1fr)}.stat b{font-size:22px}.pr{grid-template-columns:96px 1fr;gap:6px 12px}.dias{font-size:12px;padding:4px 6px}.pr .pill{grid-column:2;justify-self:start}}
"""

JS = """
document.querySelectorAll('.filtros button').forEach(b=>b.onclick=()=>{
 document.querySelectorAll('.filtros button').forEach(x=>x.classList.toggle('on',x===b));
 const e=b.dataset.e;document.querySelectorAll('.act').forEach(a=>a.style.display=(!e||a.dataset.e===e)?'':'none');
 document.querySelectorAll('section.modulo').forEach(s=>s.style.display=[...s.querySelectorAll('.act')].some(a=>a.style.display!=='none')?'':'none');
});
"""


def _dias(fecha: str | None, hoy: dt.date) -> tuple[str, str]:
    if not fecha:
        return "sin fecha", "nofecha"
    n = (dt.date.fromisoformat(fecha) - hoy).days
    if n < 0:
        return f"vencida {-n} d", "vencida"
    if n == 0:
        return "hoy", "pronto"
    return (f"en {n} d", "pronto" if n <= 7 else "lejos")


def _bonita(f: str | None) -> str:
    if not f:
        return "sin fecha"
    a, m, d = f.split("-")
    return f"{d}/{m}/{a}"


def _href(*partes: str) -> str:
    return "/".join(urllib.parse.quote(p) for p in "/".join(partes).split("/"))


def escribir(destino: Path, nombre: str, filas: list[dict], sueltos: list[Path], sub: dict,
             hoy: dt.date | None = None) -> None:
    hoy = hoy or dt.date.today()
    e = html.escape
    cuenta = {k: sum(1 for f in filas if f.get("estado") == k) for k in COLORES}
    faltan = sum(1 for f in filas for v in f["ficheros"].values() for x in v if x.startswith("FALTA"))
    pend = sorted([f for f in filas if f.get("estado") in ("Pendiente", "Hecha, sin entregar")],
                  key=lambda f: f.get("fecha") or "9999")
    h = [f"<!doctype html><html lang='es'><head><meta charset='utf-8'><meta name='viewport' "
         f"content='width=device-width,initial-scale=1'><title>{e(nombre)} · Entregas</title><style>{CSS}</style></head>"
         "<body><main><header><div>"
         f"<h1>Entregas <span>·</span> {e(nombre)}</h1>"
         f"<div class='sub'>Actualizado el {dt.datetime.now().strftime('%d/%m/%Y a las %H:%M')} · "
         f"{len(filas)} actividades en {len({f['modulo'] for f in filas})} módulos</div></div></header>",
         "<div class='stats'>",
         f"<div class='stat'><b style='color:#f97316'>{cuenta['Pendiente']}</b><small>Pendientes</small></div>",
         f"<div class='stat'><b style='color:#38bdf8'>{cuenta['Hecha, sin entregar']}</b><small>Hechas, sin entregar</small></div>",
         f"<div class='stat'><b style='color:#22c55e'>{cuenta['Entregada']}</b><small>Entregadas</small></div>",
         f"<div class='stat'><b style='color:{'#f87171' if faltan else '#e2e8f0'}'>{faltan}</b><small>Ficheros sin encontrar</small></div>",
         f"<div class='stat'><b>{len(sueltos)}</b><small>Por clasificar</small></div></div>"]
    if pend:
        h.append(f"<h2>Próximas entregas <span class='n'>{len(pend)}</span></h2><div class='prox'>")
        for f in pend:
            txt, cls = _dias(f.get("fecha"), hoy)
            h.append(f"<div class='pr'><span class='dias {cls}'>{txt}</span><div><b>{e(f['actividad'])}</b>"
                     f"<div class='mod'>{e(f['modulo'])} · {_bonita(f.get('fecha'))}</div></div>"
                     f"<span class='pill' style='background:{COLORES[f['estado']]}'>{e(f['estado'])}</span></div>")
        h.append("</div>")
    h.append("<h2>Actividades por módulo</h2><div class='filtros'><button class='on' data-e=''>Todas</button>"
             + "".join(f"<button data-e='{e(k)}'>{e(k)}</button>" for k in COLORES if cuenta[k]) + "</div>")
    modulos: dict[str, list[dict]] = {}
    for f in filas:
        modulos.setdefault(f["modulo"], []).append(f)
    for mod, acts in modulos.items():
        h.append(f"<section class='modulo'><h2>{e(mod)} <span class='n'>{len(acts)}</span></h2><div class='grid'>")
        for f in acts:
            est = f.get("estado", "")
            meta = [f"<span class='pill' style='background:{COLORES.get(est, '#94a3b8')}'>{e(est)}</span>"]
            if f.get("fecha"):
                meta.append(f"<span>Entrega {_bonita(f['fecha'])}</span>")
            if f.get("hecha"):
                meta.append(f"<span>Hecha el {_bonita(f['hecha'])}</span>")
            if f.get("campus_id"):
                meta.append(f"<span>Campus #{e(str(f['campus_id']))}</span>")
            h.append(f"<article class='act' data-e='{e(est)}'><h3>{e(f['actividad'])}</h3>"
                     f"<div class='meta'>{''.join(meta)}</div>")
            if f.get("nota"):
                h.append(f"<p class='nota'>{e(f['nota'])}</p>")
            partes = []
            for parte, carpeta in sub.items():
                fs = f["ficheros"][parte]
                if not fs:
                    continue
                chips = "".join(
                    f"<span class='chip falta'>{e(x)}</span>" if x.startswith("FALTA") else
                    f"<a class='chip' href='{_href(f['carpeta'], carpeta, x)}'>{e(x)}</a>" for x in fs)
                partes.append(f"<div><em>{e(carpeta)}</em>{chips}</div>")
            if partes:
                h.append(f"<div class='fs'>{''.join(partes)}</div>")
            h.append("</article>")
        h.append("</div></section>")
    if sueltos:
        h.append(f"<h2>Por clasificar <span class='n'>{len(sueltos)}</span></h2>")
        h += [f"<div class='suelto'>{e(p.name)}</div>" for p in sueltos]
    h.append("<footer>Generado por gestor-entregas-campus · cada actividad tiene su carpeta con "
             "1 · Enunciado, 2 · Entrega, 3 · Apoyo y 4 · Vídeo explicativo.</footer>"
             f"</main><script>{JS}</script></body></html>")
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text("\n".join(h), encoding="utf-8")
    (destino.parent / "actividades.json").write_text(
        json.dumps([{k: v for k, v in f.items()} for f in filas], ensure_ascii=False, indent=1), encoding="utf-8")
