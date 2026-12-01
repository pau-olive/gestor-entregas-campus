#!/usr/bin/env python3
"""Gestor de entregas del campus: las actividades de clase ordenadas por modulo,
con su enunciado, lo entregado y el material de apoyo, y un panel con lo que
vence.

COMO FUNCIONA
  datos/actividades.json   la lista de actividades: modulo, nombre, estado, fecha
                           de entrega y que ficheros son enunciado, entrega y apoyo
                           (patrones glob del nombre o rutas).
  datos/entrada/           BUZON. Cualquier fichero de clase se deja aqui (o en las
                           carpetas de GESTOR_FUENTES) y en la siguiente pasada se
                           coloca solo en su actividad.
  datos/campus/<id>/       enunciados y adjuntos bajados del campus, uno por tarea.
  datos/arbol/<nombre>/    el arbol ordenado (el que se sube a Drive):
      INDICE.html                      panel con todas las actividades
      MP3 · Programación de IA/
        RA1 · Clasificador KNN/
          1 · Enunciado/  2 · Entrega/  3 · Apoyo/  4 · Vídeo explicativo/
      Por clasificar/                  lo que parece de clase y no esta en la lista

  De cada patron se coge el fichero MAS NUEVO (asi «Informe (3).pdf» gana a las
  versiones viejas) y se le quita el « (n)» del nombre.

ORDENES
  gestor.py demo [--reiniciar]   prepara datos/ con actividades y campus inventados
  gestor.py actualizar           importa, mira el campus, coloca todo, rehace el panel
                                 y sube a Drive (si hay rclone configurado)
  gestor.py estado               lista de actividades y su estado
  gestor.py pendientes           lo que no esta entregado, ordenado por fecha
  gestor.py nueva "<modulo>" "<actividad>" [estado] [fecha]
  gestor.py marcar "<texto>" "<estado>"
  gestor.py fecha  "<texto>" <fecha>      2026-10-24, 24/10, 24/10/2026 o «borrar»
  gestor.py hecha  "<texto>" <fecha>      dia en que se hizo
  gestor.py campus               da de alta las tareas NUEVAS del campus
  gestor.py importar             trae lo nuevo de la carpeta remota (SSH)
  gestor.py servir [puerto]      actualiza y sirve el panel en http://127.0.0.1:8000

Estados: Pendiente, Hecha, sin entregar, Entregada, No evaluable, Apuntes.
"""
from __future__ import annotations

import datetime as dt
import fnmatch
import functools
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import campus as campus_mod
import config
import panel

DATOS = config.DATOS
MANIFIESTO = DATOS / "actividades.json"
ENTRADA = DATOS / "entrada"
IMPORTADOS = DATOS / "importados"
CAMPUS_DIR = DATOS / "campus"
ARBOL = DATOS / "arbol"
RAIZ = ARBOL / config.NOMBRE
LOG = DATOS / "gestor.log"
DEMO = config.PROYECTO / "demo"
DEMO_BASE = dt.date(2026, 12, 1)     # fecha a la que estan referidos los datos de demo

SUB = {"enunciado": "1 · Enunciado", "entrega": "2 · Entrega", "apoyo": "3 · Apoyo",
       "video": "4 · Vídeo explicativo"}
ESTADOS = ("Pendiente", "Hecha, sin entregar", "Entregada", "No evaluable", "Apuntes")
EXT_CLASE = (".pdf", ".docx", ".pptx", ".ipynb", ".zip", ".py", ".xlsx", ".csv", ".txt", ".md", ".pbix", ".mp4")
EXT_SUELTOS = (".pdf", ".docx", ".pptx", ".ipynb", ".zip", ".py", ".xlsx", ".txt", ".md")
COPIA = re.compile(r" \(\d+\)(?=\.[^.]+$)")
PARECE_CLASE = re.compile(r"PR[ÁA]CTICA|Activitat|Actividad|Enunciado|RA\d|\bMP?\d\b ?[·:-]", re.I)
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
         "octubre", "noviembre", "diciembre"]


def anotar(msg: str) -> None:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(time.strftime("[%F %T] ") + msg + "\n")


# ---------------------------------------------------------------- fechas y datos

def leer_fecha(t: str, hoy: dt.date | None = None) -> str:
    """2026-10-24, 24/10/2026, 24-10 o 24/10 -> 2026-10-24 (sin ano: el proximo que toque)."""
    t = t.strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", t):
        return t
    m = re.fullmatch(r"(\d{1,2})[/-](\d{1,2})(?:[/-](\d{2,4}))?", t)
    if not m:
        raise ValueError(f"fecha no entendida: {t}")
    d, mes, a = int(m[1]), int(m[2]), m[3]
    if a:
        a = int(a) + (2000 if len(a) == 2 else 0)
    else:
        hoy = hoy or dt.date.today()
        a = hoy.year + (1 if (mes, d) < (hoy.month, hoy.day) else 0)
    return dt.date(a, mes, d).isoformat()


def fecha_bonita(f: str | None) -> str:
    if not f:
        return "sin fecha"
    a, m, d = f.split("-")
    return f"{d}/{m}/{a}"


def cargar() -> dict:
    if not MANIFIESTO.is_file():
        sys.exit(f"no existe {MANIFIESTO}. Prueba el modo demo: python3 gestor.py demo")
    return json.loads(MANIFIESTO.read_text(encoding="utf-8"))


def guardar(m: dict) -> None:
    MANIFIESTO.write_text(json.dumps(m, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def una(m: dict, texto: str) -> dict:
    hits = [a for a in m["actividades"] if texto.lower() in (a["modulo"] + " " + a["actividad"]).lower()]
    if len(hits) != 1:
        sys.exit(f"coinciden {len(hits)} actividades con «{texto}»; afina el texto"
                 + "".join(f"\n  - {a['modulo']} / {a['actividad']}" for a in hits))
    return hits[0]


def limpio(nombre: str) -> str:
    """Una «/» en el nombre crearia una subcarpeta."""
    return nombre.replace("/", " - ")


# ---------------------------------------------------------------- ficheros

def fuentes() -> list[Path]:
    return [ENTRADA, IMPORTADOS, CAMPUS_DIR, *config.FUENTES_EXTRA]


def candidatos() -> list[Path]:
    out = []
    for d in fuentes():
        if d.is_dir():
            out += [p for p in d.rglob("*") if p.is_file() and not p.name.startswith("~$")]
    return out


def buscar(patron: str, todos: list[Path]) -> Path | None:
    """Ruta tal cual (absoluta, ~ o relativa a datos/), o glob contra los nombres (el mas nuevo)."""
    if patron.startswith(("/", "~")) or "/" in patron:
        p = Path(os.path.expanduser(patron))
        p = p if p.is_absolute() else DATOS / p
        return p if p.is_file() else None
    hits = [p for p in todos if fnmatch.fnmatch(p.name.lower(), patron.lower())]
    return max(hits, key=lambda p: p.stat().st_mtime) if hits else None


def texto_inicio(p: Path) -> str:
    """Primeras lineas del documento, para adivinar el modulo de un fichero suelto."""
    try:
        suf = p.suffix.lower()
        if suf == ".pdf" and shutil.which("pdftotext"):
            return subprocess.run(["pdftotext", "-l", "1", str(p), "-"], capture_output=True,
                                  text=True, timeout=30).stdout[:3000]
        if suf in (".docx", ".pptx"):
            with zipfile.ZipFile(p) as z:
                n = "word/document.xml" if suf == ".docx" else "ppt/slides/slide1.xml"
                return re.sub(r"<[^>]+>", " ", z.read(n).decode("utf8", "ignore"))[:3000]
        if suf in (".txt", ".md", ".py"):
            return p.read_text(encoding="utf-8", errors="ignore")[:3000]
    except Exception:
        pass
    return ""


def modulo_por_texto(t: str, modulos: list[str]) -> str | None:
    for m in modulos:
        clave = m.split("·")[0].strip()          # «MP3», «M4»
        if re.search(rf"\b{re.escape(clave)}\b", t):
            return m
    return None


def fecha_hecha(fila: dict, todos: list[Path]) -> str | None:
    """Dia en que se hizo: el apuntado a mano o el del fichero de entrega mas nuevo."""
    if fila.get("hecha"):
        return fila["hecha"]
    if fila.get("estado") not in ("Entregada", "Hecha, sin entregar"):
        return None
    fechas = [buscar(x, todos) for x in fila.get("entrega", [])]
    fechas = [p.stat().st_mtime for p in fechas if p]
    return time.strftime("%Y-%m-%d", time.localtime(max(fechas))) if fechas else None


# ---------------------------------------------------------------- importar por SSH

def importar_remoto(m: dict) -> str:
    """Trae de una carpeta de otro equipo (p. ej. las Descargas del portatil de
    clase) lo que es de clase y ha cambiado. Solo lista y copia por SSH/SCP."""
    if not (config.IMPORT_SSH and config.IMPORT_RUTA):
        return "importar: sin equipo remoto configurado"
    ssh_op = ["-o", "BatchMode=yes", "-o", "ConnectTimeout=15"]
    if config.IMPORT_CLAVE:
        ssh_op += ["-i", os.path.expanduser(config.IMPORT_CLAVE), "-o", "IdentitiesOnly=yes"]
    listar = ("import os,json;r=%r;o=[]\n"
              "for d,ds,fs in os.walk(r):\n"
              " ds[:]=[] if d.count('/')-r.count('/')>=1 else ds\n"
              " for f in fs:\n"
              "  try: st=os.stat(os.path.join(d,f)); o.append([os.path.relpath(os.path.join(d,f),r),st.st_size,int(st.st_mtime)])\n"
              "  except OSError: pass\n"
              "print(json.dumps(o))") % config.IMPORT_RUTA
    try:
        r = subprocess.run(["ssh", *ssh_op, "-p", config.IMPORT_PUERTO, config.IMPORT_SSH, "python3", "-"],
                           input=listar, capture_output=True, text=True, timeout=60)
        lista = json.loads(r.stdout)
    except Exception:
        return "importar: equipo remoto apagado, uso lo ya importado"
    patrones = [x.lower() for a in m["actividades"] for k in SUB for x in a.get(k, []) if "/" not in x]
    IMPORTADOS.mkdir(parents=True, exist_ok=True)
    traidos = 0
    for rel, tam, mt in lista:
        nombre = Path(rel).name
        if tam > 200_000_000 or Path(nombre).suffix.lower() not in EXT_CLASE:
            continue
        sub = Path(rel).parent.name
        casa = any(fnmatch.fnmatch(nombre.lower(), x) for x in patrones)
        en_carpeta_clase = bool(sub) and bool(re.search(r"class|clase|pr[áa]ctica", sub, re.I))
        if not (casa or en_carpeta_clase or PARECE_CLASE.search(nombre)):
            continue
        local = IMPORTADOS / nombre
        if local.exists() and local.stat().st_size == tam and int(local.stat().st_mtime) == mt:
            continue
        r = subprocess.run(["scp", "-p", "-q", *ssh_op, "-P", config.IMPORT_PUERTO,
                            f"{config.IMPORT_SSH}:{config.IMPORT_RUTA}/{rel}", str(local)],
                           capture_output=True, text=True, timeout=600)
        if r.returncode == 0:
            traidos += 1
        else:
            anotar(f"no pude traer {rel}: {r.stderr.strip()[-200:]}")
    return f"importar: {traidos} ficheros nuevos"


# ---------------------------------------------------------------- campus

def modulo_de_curso(curso: str, m: dict) -> str:
    """«MP3 Programación...» del campus -> el nombre de modulo que ya usa la lista."""
    mp = re.match(r"M[PÒO]?\s*(\d+)", curso, re.I)
    if mp:
        for x in dict.fromkeys(b["modulo"] for b in m["actividades"]):
            if re.match(rf"M[PÒO]?\s*{mp[1]}\b", x, re.I):
                return x
    return curso


def fecha_cierre(enun: str) -> str | None:
    x = re.search(r"Cierre: (\d{4}-\d{2}-\d{2})", enun)
    if x:
        return x[1]
    x = re.search(r"Cierre: \w+, (\d{1,2}) de (\w+) de (\d{4})", enun)
    if x and x[2].lower() in MESES:
        return f"{x[3]}-{MESES.index(x[2].lower()) + 1:02d}-{int(x[1]):02d}"
    return None


def campus(m: dict, conector=None) -> str:
    """Cada tarea NUEVA del campus se da de alta sola (modulo, nombre, fecha de
    entrega y enunciado bajado) y en la siguiente pasada sale su carpeta. En la
    primera pasada solo se marcan como vistas, para no duplicar las que ya estaban
    en la lista con otro nombre."""
    try:
        conector = conector or campus_mod.abrir()
        if conector is None:
            return "campus: desactivado (GESTOR_CAMPUS=off)"
        tareas = conector.tareas()
    except Exception as e:  # campus caido o sin configurar: se salta
        return f"campus sin mirar ({str(e)[:160].strip()})"
    vistos = set(m.setdefault("campus_vistos", []))
    por_id = {a["campus_id"]: a for a in m["actividades"] if a.get("campus_id")}
    primera = not vistos
    nuevas = entregadas = 0
    for t in tareas:
        tid = t["id"]
        a = por_id.get(tid)
        if a and t.get("entregada") and a.get("estado") != "Entregada":
            a["estado"] = "Entregada"
            entregadas += 1
        if tid in vistos or a or primera:
            vistos.add(tid)
            continue
        modulo = modulo_de_curso(t["curso"], m)
        nombre = re.sub(r"\s+", " ", t["nombre"]).strip()
        if len(nombre) > 70:
            nombre = nombre[:70].rsplit(" ", 1)[0] + "…"
        if len(nombre) <= 6 or any(b["modulo"] == modulo and b["actividad"] == nombre for b in m["actividades"]):
            nombre += f" · campus {tid}"   # «P1», «P2»… se repiten entre bloques
        d = CAMPUS_DIR / tid
        try:
            enun = conector.enunciado(tid)
        except Exception as e:  # se reintenta en la siguiente pasada
            anotar(f"campus {tid}: sin enunciado, se reintenta ({str(e)[:120].strip()})")
            continue
        d.mkdir(parents=True, exist_ok=True)
        (d / "Enunciado (campus).txt").write_text(enun.rstrip() + f"\n\n{t.get('url', '')}\n", encoding="utf-8")
        bajado = True
        try:
            conector.descargar(tid, d)
        except Exception as e:
            bajado = False
            anotar(f"campus {tid}: adjuntos sin bajar, se reintenta ({str(e)[:120].strip()})")
        vistos.add(tid)
        fila = {"modulo": modulo, "actividad": nombre, "campus_id": tid,
                "estado": "Entregada" if t.get("entregada") else "Pendiente",
                "fecha": t.get("vence") or fecha_cierre(enun),
                "enunciado": [str(f.relative_to(DATOS)) for f in sorted(d.iterdir()) if f.is_file()],
                "entrega": [], "apoyo": [], "nota": f"Alta automática desde el campus ({time.strftime('%d/%m/%Y')})."}
        if not bajado:
            fila["campus_adjuntos_pendientes"] = True
        m["actividades"].append(fila)
        nuevas += 1
        anotar(f"campus: tarea nueva {tid} {modulo} / {nombre}")
    for a in m["actividades"]:   # altas cuyos adjuntos fallaron: se reintenta
        if a.get("campus_adjuntos_pendientes") and a.get("campus_id"):
            d = CAMPUS_DIR / a["campus_id"]
            try:
                conector.descargar(a["campus_id"], d)
            except Exception:
                continue
            a.pop("campus_adjuntos_pendientes")
            a["enunciado"] = [str(f.relative_to(DATOS)) for f in sorted(d.iterdir()) if f.is_file()]
    m["campus_vistos"] = sorted(vistos)
    guardar(m)
    if primera:
        return f"campus: {len(vistos)} tareas marcadas como vistas (primera pasada)"
    return f"campus: {nuevas} nuevas, {entregadas} pasan a entregadas"


# ---------------------------------------------------------------- arbol y panel

def colocar(m: dict) -> tuple[list[dict], list[Path]]:
    todos = candidatos()
    usados: set[Path] = set()
    if RAIZ.exists():
        shutil.rmtree(RAIZ)
    filas = []
    for a in m["actividades"]:
        dest = RAIZ / limpio(a["modulo"]) / limpio(a["actividad"])
        fila = {**a, "ficheros": {k: [] for k in SUB}, "carpeta": str(dest.relative_to(RAIZ))}
        fila["hecha"] = fecha_hecha(a, todos)
        for parte, carpeta in SUB.items():
            for patron in a.get(parte, []):
                src = buscar(patron, todos)
                if not src:
                    fila["ficheros"][parte].append("FALTA: " + Path(patron).name)
                    continue
                usados.add(src.resolve())
                (dest / carpeta).mkdir(parents=True, exist_ok=True)
                nombre = COPIA.sub("", src.name)
                shutil.copy2(src, dest / carpeta / nombre)
                fila["ficheros"][parte].append(nombre)
        dest.mkdir(parents=True, exist_ok=True)
        filas.append(fila)
    # Lo que parece de clase y no esta en la lista: solo del buzon y de lo importado
    # (las carpetas extra, como unas Descargas, tienen de todo y meterian ruido).
    sueltos = []
    modulos = [x["modulo"] for x in m["actividades"]]
    patrones = [x.lower() for a in m["actividades"] for k in SUB for x in a.get(k, [])]
    for p in todos:
        if p.resolve() in usados or not (p.is_relative_to(ENTRADA) or p.is_relative_to(IMPORTADOS)):
            continue
        if any(fnmatch.fnmatch(p.name.lower(), x) for x in patrones):
            continue                              # version vieja de algo ya colocado
        if p.suffix.lower() not in EXT_SUELTOS:
            continue
        t = texto_inicio(p) + " " + p.name
        if not p.is_relative_to(ENTRADA) and not PARECE_CLASE.search(t):
            continue
        mod = modulo_por_texto(t, modulos) or "Sin módulo"
        d = RAIZ / "Por clasificar" / limpio(mod)
        d.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, d / COPIA.sub("", p.name))
        sueltos.append(p)
    return filas, sueltos


def subir() -> str:
    if not config.RCLONE:
        return "sin subir (GESTOR_RCLONE vacío)"
    if not shutil.which("rclone"):
        return "sin subir: rclone no está instalado"
    r = subprocess.run(["rclone", "listremotes"], capture_output=True, text=True)
    if config.RCLONE not in r.stdout.split():
        return f"sin subir: no existe el remoto «{config.RCLONE}» de rclone"
    destino = f"{config.RCLONE}{config.DRIVE_DIR}"
    # copy --update y NO sync: en el Drive tambien se trabaja directamente, asi
    # que nunca se borra ni se pisa un fichero mas nuevo de alli.
    r = subprocess.run(["rclone", "copy", "--update", str(RAIZ), destino, "--exclude", "*.tmp",
                        "--create-empty-src-dirs"], capture_output=True, text=True, timeout=1800)
    if r.returncode != 0:
        return "ERROR rclone: " + r.stderr[-500:]
    return "subido a Drive: " + destino


def actualizar(m: dict) -> str:
    pasos = importar_remoto(m) + "; " + campus(m)
    filas, sueltos = colocar(m)
    panel.escribir(RAIZ / "INDICE.html", config.NOMBRE, filas, sueltos, SUB)
    faltan = sum(1 for f in filas for v in f["ficheros"].values() for x in v if x.startswith("FALTA"))
    msg = (f"{pasos}; {len(filas)} actividades, {len(sueltos)} por clasificar, "
           f"{faltan} ficheros sin encontrar; {subir()}")
    anotar(msg)
    return msg


# ---------------------------------------------------------------- modo demo

def _desplazar(fecha: str | None, dias: int) -> str | None:
    return (dt.date.fromisoformat(fecha) + dt.timedelta(days=dias)).isoformat() if fecha else fecha


def preparar_demo(reiniciar: bool = False) -> str:
    """Copia demo/ a datos/ moviendo las fechas para que «hoy» siga siendo hoy."""
    if MANIFIESTO.exists() and not reiniciar:
        return f"{DATOS} ya tiene datos (usa --reiniciar para empezar de cero)"
    if DATOS.exists():
        shutil.rmtree(DATOS)
    dias = (dt.date.today() - DEMO_BASE).days
    m = json.loads((DEMO / "actividades.json").read_text(encoding="utf-8"))
    for a in m["actividades"]:
        a["fecha"] = _desplazar(a.get("fecha"), dias)
        a["hecha"] = _desplazar(a.get("hecha"), dias)
        if a["hecha"] is None:
            a.pop("hecha")
    c = json.loads((DEMO / "campus.json").read_text(encoding="utf-8"))
    for t in c["tareas"]:
        t["vence"] = _desplazar(t.get("vence"), dias)
    DATOS.mkdir(parents=True)
    guardar(m)
    (DATOS / "campus-demo.json").write_text(json.dumps(c, ensure_ascii=False, indent=2), encoding="utf-8")
    shutil.copytree(DEMO / "entrada", ENTRADA)
    shutil.copytree(DEMO / "importados", IMPORTADOS)
    # Varias copias del mismo fichero: la mas nueva tiene que ganar.
    ahora = time.time()
    for p in IMPORTADOS.iterdir():
        n = re.search(r" \((\d+)\)\.", p.name)
        t = ahora - 86400 * (5 - (int(n[1]) if n else 0))
        os.utime(p, (t, t))
    return f"datos de demo listos en {DATOS} ({len(m['actividades'])} actividades, {len(c['tareas'])} tareas en el campus demo)"


# ---------------------------------------------------------------- servir

def servir(puerto: int) -> None:
    print(actualizar(cargar()))
    manejador = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(RAIZ))
    with http.server.ThreadingHTTPServer(("127.0.0.1", puerto), manejador) as srv:
        print(f"panel en http://127.0.0.1:{puerto}/INDICE.html  (Ctrl+C para parar)")
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass


# ---------------------------------------------------------------- CLI

def main(argv: list[str]) -> None:
    orden = argv[1] if len(argv) > 1 else "ayuda"
    args = argv[2:]
    if orden == "demo":
        print(preparar_demo("--reiniciar" in args))
        return
    if orden == "servir":
        servir(int(args[0]) if args else 8000)
        return
    if orden in ("ayuda", "-h", "--help"):
        print(__doc__)
        return
    ENTRADA.mkdir(parents=True, exist_ok=True)
    m = cargar()
    try:
        if orden == "actualizar":
            print(actualizar(m))
        elif orden == "importar":
            print(importar_remoto(m))
        elif orden == "campus":
            print(campus(m))
        elif orden == "estado":
            for a in m["actividades"]:
                hecha = f"hecha {fecha_bonita(a['hecha'])}" if a.get("hecha") else ""
                print(f"{a['modulo'][:34]:34} {a['actividad'][:50]:50} {a.get('estado', ''):20} "
                      f"{fecha_bonita(a.get('fecha')):10} {hecha}")
        elif orden == "pendientes":
            pend = [a for a in m["actividades"] if a.get("estado") in ("Pendiente", "Hecha, sin entregar")]
            for a in sorted(pend, key=lambda a: a.get("fecha") or "9999"):
                print(f"{fecha_bonita(a.get('fecha')):10}  {a['modulo']} / {a['actividad']}  ({a['estado']})")
        elif orden == "fecha" and len(args) >= 2:
            a = una(m, args[0])
            a["fecha"] = None if args[1] == "borrar" else leer_fecha(args[1])
            guardar(m)
            print(f"{a['actividad']} -> entrega {fecha_bonita(a['fecha'])}")
        elif orden == "hecha" and len(args) >= 2:
            a = una(m, args[0])
            a["hecha"] = None if args[1] == "borrar" else leer_fecha(args[1])
            guardar(m)
            print(f"{a['actividad']} -> hecha {fecha_bonita(a['hecha'])}")
        elif orden == "nueva" and len(args) >= 2:
            estado = args[2] if len(args) > 2 else "Pendiente"
            if estado not in ESTADOS:
                sys.exit(f"estado no válido: {estado}. Usa uno de: {', '.join(ESTADOS)}")
            m["actividades"].append({"modulo": args[0], "actividad": args[1], "estado": estado,
                                     "fecha": leer_fecha(args[3]) if len(args) > 3 else None,
                                     "enunciado": [], "entrega": [], "apoyo": []})
            guardar(m)
            print("añadida")
        elif orden == "marcar" and len(args) >= 2:
            if args[1] not in ESTADOS:
                sys.exit(f"estado no válido: {args[1]}. Usa uno de: {', '.join(ESTADOS)}")
            a = una(m, args[0])
            a["estado"] = args[1]
            guardar(m)
            print(f"{a['actividad']} -> {args[1]}")
        else:
            print(__doc__)
    except ValueError as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main(sys.argv)
