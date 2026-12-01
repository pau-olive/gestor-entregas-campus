"""Configuracion del gestor: variables de entorno y, si existe, el fichero .env
de la carpeta del proyecto (formato CLAVE=valor, sin dependencias)."""
from __future__ import annotations

import os
from pathlib import Path

PROYECTO = Path(__file__).resolve().parent


def _cargar_env(fichero: Path) -> None:
    if not fichero.is_file():
        return
    for linea in fichero.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, valor = linea.split("=", 1)
        valor = valor.strip().strip('"').strip("'")
        os.environ.setdefault(clave.strip(), valor)


_cargar_env(PROYECTO / ".env")


def _ruta(valor: str) -> Path:
    p = Path(os.path.expanduser(valor))
    return p if p.is_absolute() else (PROYECTO / p).resolve()


def get(clave: str, defecto: str = "") -> str:
    return os.environ.get(clave, defecto).strip()


DATOS = _ruta(get("GESTOR_DATOS", "datos"))
NOMBRE = get("GESTOR_NOMBRE", "Máster FP · IA y Big Data")
FUENTES_EXTRA = [_ruta(x) for x in get("GESTOR_FUENTES").split(":") if x.strip()]
CAMPUS = get("GESTOR_CAMPUS", "demo").lower()          # demo | moodle | off
MOODLE_URL = get("MOODLE_URL").rstrip("/")
MOODLE_TOKEN = get("MOODLE_TOKEN")
IMPORT_SSH = get("GESTOR_IMPORT_SSH")                  # usuario@equipo (vacio = no importar)
IMPORT_PUERTO = get("GESTOR_IMPORT_PUERTO", "22")
IMPORT_CLAVE = get("GESTOR_IMPORT_CLAVE")              # ruta a la clave SSH (opcional)
IMPORT_RUTA = get("GESTOR_IMPORT_RUTA")                # carpeta remota (p. ej. las Descargas)
RCLONE = get("GESTOR_RCLONE")                          # remoto de rclone, p. ej. "gdrive:" (vacio = no subir)
DRIVE_DIR = get("GESTOR_DRIVE_DIR", NOMBRE)
