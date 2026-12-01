"""Pruebas del gestor sobre los datos de demo, en una carpeta temporal.
Uso: python3 -m unittest discover -s tests -v"""
from __future__ import annotations

import datetime as dt
import importlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))


def cargar_gestor(datos: Path):
    os.environ.update({"GESTOR_DATOS": str(datos), "GESTOR_CAMPUS": "demo", "GESTOR_RCLONE": "",
                       "GESTOR_IMPORT_SSH": "", "GESTOR_FUENTES": "", "GESTOR_NOMBRE": "Curso de prueba"})
    import config
    import campus
    import gestor
    importlib.reload(config)
    importlib.reload(campus)
    return importlib.reload(gestor)


class Fechas(unittest.TestCase):
    def setUp(self):
        self.g = cargar_gestor(Path(tempfile.mkdtemp()) / "datos")

    def test_formatos(self):
        hoy = dt.date(2026, 11, 1)
        self.assertEqual(self.g.leer_fecha("2026-10-24"), "2026-10-24")
        self.assertEqual(self.g.leer_fecha("24/10/2026"), "2026-10-24")
        self.assertEqual(self.g.leer_fecha("24/10/26"), "2026-10-24")
        # sin año: la próxima vez que toque
        self.assertEqual(self.g.leer_fecha("24/10", hoy), "2027-10-24")
        self.assertEqual(self.g.leer_fecha("5/12", hoy), "2026-12-05")

    def test_fecha_mala(self):
        with self.assertRaises(ValueError):
            self.g.leer_fecha("mañana")
        with self.assertRaises(ValueError):
            self.g.leer_fecha("31/02/2026")

    def test_cierre_del_enunciado(self):
        self.assertEqual(self.g.fecha_cierre("Cierre: domingo, 1 de noviembre de 2026, 23:59"), "2026-11-01")
        self.assertEqual(self.g.fecha_cierre("Cierre: 2026-12-14"), "2026-12-14")


class Demo(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.g = cargar_gestor(self.tmp / "datos")
        self.g.preparar_demo()

    def test_actualizar_completo(self):
        m = self.g.cargar()
        msg = self.g.actualizar(m)
        self.assertIn("campus: 2 nuevas, 1 pasan a entregadas", msg)
        self.assertIn("14 actividades, 2 por clasificar, 1 ficheros sin encontrar", msg)
        raiz = self.g.RAIZ
        self.assertTrue((raiz / "INDICE.html").is_file())
        knn = raiz / "MP3 · Programación de inteligencia artificial" / "RA1 · Clasificador KNN desde cero"
        # De las tres copias del informe gana la más nueva y pierde el « (n)»
        self.assertEqual(sorted(p.name for p in (knn / "2 · Entrega").iterdir()),
                         ["Informe KNN - Pau Olive.pdf", "knn.py"])
        self.assertIn(b"version 3", (knn / "2 · Entrega" / "Informe KNN - Pau Olive.pdf").read_bytes())
        # Alta automática desde el campus con su enunciado y adjuntos
        nueva = raiz / "MP4 · Sistemas de Big Data" / "P3 · Consultas sobre un data lake" / "1 · Enunciado"
        self.assertTrue((nueva / "Enunciado (campus).txt").is_file())
        self.assertTrue((nueva / "P3_DataLake_preguntas.md").is_file())
        # Lo que el campus da por entregado cambia de estado
        etl = next(a for a in self.g.cargar()["actividades"] if a.get("campus_id") == "1109")
        self.assertEqual(etl["estado"], "Entregada")
        # Por clasificar, con el módulo adivinado por el contenido
        self.assertTrue((raiz / "Por clasificar" / "MP4 · Sistemas de Big Data" / "Lecturas recomendadas MP4.md").is_file())

    def test_segunda_pasada_no_duplica(self):
        self.g.actualizar(self.g.cargar())
        msg = self.g.actualizar(self.g.cargar())
        self.assertIn("campus: 0 nuevas", msg)
        self.assertEqual(len(self.g.cargar()["actividades"]), 14)

    def test_primera_pasada_solo_marca_vistas(self):
        m = self.g.cargar()
        m["campus_vistos"] = []
        msg = self.g.campus(m)
        self.assertIn("primera pasada", msg)
        self.assertEqual(len(m["actividades"]), 12)

    def test_cli_nueva_y_marcar(self):
        self.g.main(["gestor.py", "nueva", "MP5 · Big Data aplicado", "RA2 · Informe final", "Pendiente", "2027-02-01"])
        self.g.main(["gestor.py", "marcar", "Informe final", "Entregada"])
        a = self.g.una(self.g.cargar(), "Informe final")
        self.assertEqual((a["estado"], a["fecha"]), ("Entregada", "2027-02-01"))
        with self.assertRaises(SystemExit):
            self.g.main(["gestor.py", "marcar", "Informe final", "Casi"])

    def test_panel_y_json(self):
        self.g.actualizar(self.g.cargar())
        html = (self.g.RAIZ / "INDICE.html").read_text(encoding="utf-8")
        self.assertIn("Próximas entregas", html)
        self.assertIn("FALTA: Informe arboles*.pdf", html)
        filas = json.loads((self.g.RAIZ / "actividades.json").read_text(encoding="utf-8"))
        self.assertEqual(len(filas), 14)


if __name__ == "__main__":
    unittest.main()
