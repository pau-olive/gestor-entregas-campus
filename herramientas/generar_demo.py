#!/usr/bin/env python3
"""Genera los ficheros inventados de demo/entrada y demo/importados (PDF, PPTX,
ZIP, notebooks...). Todo es contenido de ejemplo. Uso: python3 herramientas/generar_demo.py"""
from __future__ import annotations

import json
import shutil
import zipfile
from pathlib import Path

DEMO = Path(__file__).resolve().parent.parent / "demo"


def pdf(ruta: Path, titulo: str, lineas: list[str]) -> None:
    """PDF minimo valido de una pagina con texto (Helvetica)."""
    def esc(t: str) -> str:
        return t.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    texto = [f"BT /F1 20 Tf 60 770 Td ({esc(titulo)}) Tj ET"]
    y = 730
    for l in lineas:
        texto.append(f"BT /F1 12 Tf 60 {y} Td ({esc(l)}) Tj ET")
        y -= 20
    flujo = "\n".join(texto).encode("latin-1", "replace")
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
            b"/Resources << /Font << /F1 5 0 R >> >> >>",
            b"<< /Length %d >>\nstream\n" % len(flujo) + flujo + b"\nendstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
    out = bytearray(b"%PDF-1.4\n")
    pos = []
    for i, o in enumerate(objs, 1):
        pos.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    out += b"".join(b"%010d 00000 n \n" % p for p in pos)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    ruta.write_bytes(bytes(out))


def pptx(ruta: Path, titulo: str) -> None:
    """Solo lo justo para que se lea el texto de la primera diapositiva."""
    with zipfile.ZipFile(ruta, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("ppt/slides/slide1.xml", f"<p:sld><a:t>{titulo}</a:t></p:sld>")


def notebook(ruta: Path, celdas: list[str]) -> None:
    nb = {"cells": [{"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [],
                     "source": c} for c in celdas],
          "metadata": {"kernelspec": {"name": "python3", "display_name": "Python 3"}},
          "nbformat": 4, "nbformat_minor": 5}
    ruta.write_text(json.dumps(nb, indent=1), encoding="utf-8")


def zipf(ruta: Path, ficheros: dict[str, str]) -> None:
    with zipfile.ZipFile(ruta, "w") as z:
        for n, c in ficheros.items():
            z.writestr(n, c)


def main() -> None:
    ent, imp = DEMO / "entrada", DEMO / "importados"
    for d in (ent, imp):
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True)

    # Enunciados
    pdf(ent / "MP1_RA1_Casos_de_uso.pdf", "MP1 - RA1 - Casos de uso de IA",
        ["Elige un sector y describe cinco casos de uso de IA.", "Entrega: PDF de 4-6 paginas."])
    pdf(ent / "MP1_RA2_Etica_y_sesgos.pdf", "MP1 - RA2 - Etica y sesgos",
        ["Analiza un caso real de sesgo algoritmico y propone medidas."])
    pdf(ent / "MP2_RA1_Regresion.pdf", "MP2 - RA1 - Regresion lineal desde cero",
        ["Implementa el descenso de gradiente sin scikit-learn."])
    pdf(ent / "MP2_RA2_Evaluacion.pdf", "MP2 - RA2 - Evaluacion de modelos",
        ["Compara tres modelos con validacion cruzada estratificada."])
    pdf(ent / "MP3_RA1_KNN.pdf", "MP3 - RA1 - Clasificador KNN", ["Implementa KNN y compara distancias."])
    pdf(ent / "MP3_RA2_Arboles.pdf", "MP3 - RA2 - Arboles de decision", ["Entrena un arbol y un Random Forest."])
    pdf(ent / "MP4_P1_Limpieza.pdf", "MP4 - P1 - Limpieza de datos", ["Limpia el dataset de ventas adjunto."])
    pdf(ent / "MP4_P2_ETL_Spark.pdf", "MP4 - P2 - Pipeline ETL con Spark", ["Disena un pipeline ETL por capas."])

    # Entregas y material
    pdf(ent / "Casos de uso IA - Pau Olive.pdf", "Casos de uso de IA en logistica", ["Entrega de ejemplo."])
    pdf(ent / "Analisis etico - caso de seleccion de personal.pdf", "Analisis etico", ["Entrega de ejemplo."])
    notebook(ent / "regresion_lineal.ipynb", ["import numpy as np", "def gradiente(X, y, w):\n    return X.T @ (X @ w - y) / len(y)"])
    (ent / "knn.py").write_text("def distancia(a, b):\n    return sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5\n",
                                encoding="utf-8")
    zipf(ent / "limpieza_dataset.zip", {"limpieza.py": "import pandas as pd\n", "README.txt": "Entrega de ejemplo\n"})
    notebook(ent / "etl_spark.ipynb", ["from pyspark.sql import SparkSession"])
    (ent / "Guion defensa ETL.md").write_text("# Guion de la defensa\n\n1. Capas bronce, plata y oro\n",
                                             encoding="utf-8")
    (ent / "Lecturas recomendadas MP4.md").write_text(
        "# MP4 · Lecturas recomendadas\n\nMaterial suelto que aun no esta en ninguna actividad.\n", encoding="utf-8")

    # Lo importado del portatil de clase: varias versiones del mismo informe
    for i, sufijo in enumerate(["", " (1)", " (2)"]):
        pdf(imp / f"Informe KNN - Pau Olive{sufijo}.pdf", f"Informe KNN - version {i + 1}", ["Entrega de ejemplo."])
    for n in (1, 2, 3):
        pptx(imp / f"MP2 - Sesion {n}.pptx", f"MP2 - Sesion {n}")
    pdf(imp / "Practica MP3 - ejercicios extra.pdf", "MP3 - Practica - ejercicios extra", ["Sin clasificar."])
    print("demo regenerada")


if __name__ == "__main__":
    main()
