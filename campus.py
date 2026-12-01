"""Conectores con el campus virtual.

Todos exponen lo mismo para que el gestor no sepa de donde salen los datos:

    tareas()                -> [{"id", "curso", "nombre", "vence", "entregada", "url"}]
    enunciado(id)           -> texto del enunciado
    descargar(id, carpeta)  -> ficheros adjuntos bajados a esa carpeta

  DemoCampus    lee demo/campus.json (datos inventados). No necesita nada.
  MoodleCampus  API REST de Moodle con un token de servicio web
                (MOODLE_URL + MOODLE_TOKEN en el .env).
"""
from __future__ import annotations

import datetime as dt
import html
import json
import re
import urllib.parse
import urllib.request
from pathlib import Path

import config


class CampusError(RuntimeError):
    pass


def _sin_html(t: str) -> str:
    t = re.sub(r"<br\s*/?>|</p>|</li>", "\n", t or "", flags=re.I)
    t = html.unescape(re.sub(r"<[^>]+>", "", t))
    return re.sub(r"\n{3,}", "\n\n", t).strip()


class DemoCampus:
    """Campus de mentira: un JSON con tareas, enunciados y adjuntos inventados."""

    def __init__(self, fichero: Path | None = None):
        self.fichero = fichero or (config.DATOS / "campus-demo.json")
        if not self.fichero.is_file():
            raise CampusError(f"no existe {self.fichero} (ejecuta antes: python3 gestor.py demo)")
        self.datos = json.loads(self.fichero.read_text(encoding="utf-8"))

    def _tarea(self, tid: str) -> dict:
        for t in self.datos["tareas"]:
            if t["id"] == tid:
                return t
        raise CampusError(f"la tarea {tid} no existe en el campus demo")

    def tareas(self) -> list[dict]:
        return [{"id": t["id"], "curso": t["curso"], "nombre": t["nombre"], "vence": t.get("vence"),
                 "entregada": bool(t.get("entregada")), "url": f"demo://tarea/{t['id']}"}
                for t in self.datos["tareas"]]

    def enunciado(self, tid: str) -> str:
        t = self._tarea(tid)
        return f"{t['nombre']}\n\nCierre: {t.get('vence') or 'sin fecha'}\n\n{t.get('enunciado', '')}"

    def descargar(self, tid: str, carpeta: Path) -> list[Path]:
        carpeta.mkdir(parents=True, exist_ok=True)
        out = []
        for adj in self._tarea(tid).get("adjuntos", []):
            p = carpeta / adj["nombre"]
            p.write_text(adj["contenido"], encoding="utf-8")
            out.append(p)
        return out


class MoodleCampus:
    """Moodle por su API REST de servicios web (token de usuario).

    Usa solo funciones estandar de Moodle 3.x/4.x:
      core_webservice_get_site_info, mod_assign_get_assignments,
      mod_assign_get_submission_status. Los adjuntos se bajan con el mismo token.
    """

    def __init__(self, url: str | None = None, token: str | None = None):
        self.url = (url or config.MOODLE_URL).rstrip("/")
        self.token = token or config.MOODLE_TOKEN
        if not self.url or not self.token:
            raise CampusError("faltan MOODLE_URL y MOODLE_TOKEN en el .env (o usa GESTOR_CAMPUS=demo)")
        self._cache: dict | None = None

    def _ws(self, funcion: str, **params) -> dict | list:
        datos = {"wstoken": self.token, "wsfunction": funcion, "moodlewsrestformat": "json"}
        for k, v in params.items():
            if isinstance(v, list):
                for i, x in enumerate(v):
                    datos[f"{k}[{i}]"] = x
            else:
                datos[k] = v
        req = urllib.request.Request(f"{self.url}/webservice/rest/server.php",
                                     data=urllib.parse.urlencode(datos).encode())
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                res = json.loads(r.read().decode("utf-8"))
        except Exception as e:  # red caida, certificado, etc.
            raise CampusError(f"{funcion}: {e}") from e
        if isinstance(res, dict) and res.get("exception"):
            raise CampusError(f"{funcion}: {res.get('message')}")
        return res

    def _asignaciones(self) -> dict:
        if self._cache is None:
            res = self._ws("mod_assign_get_assignments")
            self._cache = {}
            for c in res.get("courses", []):
                for a in c.get("assignments", []):
                    self._cache[str(a["cmid"])] = {**a, "curso": c.get("fullname", "")}
        return self._cache

    def tareas(self) -> list[dict]:
        out = []
        for cmid, a in self._asignaciones().items():
            estado = self._ws("mod_assign_get_submission_status", assignid=a["id"])
            sub = (estado.get("lastattempt") or {}).get("submission") or {}
            vence = dt.datetime.fromtimestamp(a["duedate"]).strftime("%Y-%m-%d") if a.get("duedate") else None
            out.append({"id": cmid, "curso": a["curso"], "nombre": a["name"], "vence": vence,
                        "entregada": sub.get("status") == "submitted",
                        "url": f"{self.url}/mod/assign/view.php?id={cmid}"})
        return out

    def enunciado(self, tid: str) -> str:
        a = self._asignaciones().get(tid)
        if not a:
            raise CampusError(f"la tarea {tid} no aparece en el campus")
        vence = dt.datetime.fromtimestamp(a["duedate"]).strftime("%Y-%m-%d") if a.get("duedate") else "sin fecha"
        return f"{a['name']}\n\nCierre: {vence}\n\n{_sin_html(a.get('intro', ''))}"

    def descargar(self, tid: str, carpeta: Path) -> list[Path]:
        a = self._asignaciones().get(tid)
        if not a:
            raise CampusError(f"la tarea {tid} no aparece en el campus")
        carpeta.mkdir(parents=True, exist_ok=True)
        out = []
        for f in a.get("introattachments", []):
            sep = "&" if "?" in f["fileurl"] else "?"
            destino = carpeta / Path(f["filename"]).name
            try:
                with urllib.request.urlopen(f"{f['fileurl']}{sep}token={self.token}", timeout=120) as r:
                    destino.write_bytes(r.read())
            except Exception as e:
                raise CampusError(f"no pude bajar {f['filename']}: {e}") from e
            out.append(destino)
        return out


def abrir(modo: str | None = None):
    """El conector que diga GESTOR_CAMPUS (demo, moodle u off -> None)."""
    modo = (modo or config.CAMPUS).lower()
    if modo == "off":
        return None
    if modo == "moodle":
        return MoodleCampus()
    return DemoCampus()
