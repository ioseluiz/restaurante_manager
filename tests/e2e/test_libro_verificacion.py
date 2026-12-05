"""El libro de verificación manual (Excel con fórmulas) da diferencia 0 en todas sus comparaciones.

Genera el libro, lo recalcula con LibreOffice (sin pantalla) y lee los resultados de las fórmulas. Se omite si
LibreOffice no está instalado.
"""
import os
import shutil
import subprocess
import sys

import pytest

SOFFICE = next((p for p in (shutil.which("soffice"), r"C:\Program Files\LibreOffice\program\soffice.exe",
                            "/Applications/LibreOffice.app/Contents/MacOS/soffice") if p and os.path.exists(p)), None)


@pytest.mark.skipif(SOFFICE is None, reason="LibreOffice no está instalado")
def test_libro_de_verificacion_cuadra(tmp_path, qapp):
    import openpyxl

    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "scripts"))
    import libro_verificacion_sep2025 as libro

    ruta = libro.generar(str(tmp_path / "Verificacion.xlsx"))
    salida = tmp_path / "recalc"
    subprocess.run([SOFFICE, "--headless", "--calc", "--convert-to", "xlsx", "--outdir", str(salida), ruta],
                   check=True, capture_output=True, timeout=180)
    formulas = openpyxl.load_workbook(ruta)
    valores = openpyxl.load_workbook(salida / "Verificacion.xlsx", data_only=True)
    comparaciones, malas = 0, []
    for ws in formulas.worksheets:
        if ws.title == "Contadora":
            continue
        for fila in ws.iter_rows(min_row=2):
            for celda in fila:
                if isinstance(celda.value, str) and celda.value.startswith("=ROUND("):
                    v = valores[ws.title].cell(celda.row, celda.column).value
                    comparaciones += 1
                    if v is None or abs(v) > 0.01:
                        malas.append((ws.title, valores[ws.title].cell(celda.row, 1).value, v))
    assert comparaciones >= 60 and not malas, malas
    # La utilidad de la contadora se reconstruye desde la de la app con las diferencias explicadas
    ult = [r for r in valores["Contadora"].iter_rows(min_row=2, values_only=True) if r[0]][-1]
    assert abs(ult[3]) < 0.01
