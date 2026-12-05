"""Toma de inventario: generar el Excel, llenarlo y cargarlo en la sesión en lugar de digitar campo por campo."""
import openpyxl
import pytest

approx = pytest.approx


def _sesion(db, esc, insumos):
    """Sesión EN_PROCESO con los insumos dados (como la crea NuevoConteoDialog)."""
    cid = db.execute_query("INSERT INTO conteos_inventario (fecha, descripcion, estado) "
                           "VALUES ('2026-05-31','Cierre de mayo','EN_PROCESO')").lastrowid
    for iid in insumos:
        stock, unidad = db.fetch_one("SELECT i.stock_actual, u.nombre FROM insumos i "
                                     "JOIN unidades_medida u ON u.id = i.unidad_base_id WHERE i.id=?", (iid,))
        db.execute_query("INSERT INTO detalle_conteo_inventario (conteo_id, insumo_id, categoria_nombre, unidad_nombre, "
                         "stock_teorico) VALUES (?,?,?,?,?)", (cid, iid, "", unidad, stock or 0))
    return cid


def _excel(db, cid, insumos, ruta):
    from app.reports.conteo_excel import generar_excel_conteo

    filas = []
    for n, iid in enumerate(insumos, 1):
        nombre, unidad = db.fetch_one("SELECT i.nombre, u.nombre FROM insumos i "
                                      "JOIN unidades_medida u ON u.id = i.unidad_base_id WHERE i.id=?", (iid,))
        pres = [p[0] for p in db.fetch_all("SELECT nombre FROM presentaciones_compra WHERE insumo_id=? ORDER BY nombre",
                                           (iid,))]
        filas.append({"numero": n, "nombre": nombre, "unidad": unidad, "presentaciones": pres, "insumo_id": iid})
    return generar_excel_conteo(cid, "2026-05-31", "Cierre de mayo", "Todas", filas, ruta=str(ruta))


def _llenar(ruta, valores):
    """valores: {nombre del insumo: (contar en, cantidad)}"""
    wb = openpyxl.load_workbook(ruta)
    ws = wb.worksheets[0]
    for r in range(1, ws.max_row + 1):
        nombre = ws.cell(r, 2).value
        if nombre in valores:
            unidad, cant = valores[nombre]
            if unidad is not None:
                ws.cell(r, 5, unidad)
            ws.cell(r, 6, cant)
    wb.save(ruta)


def test_formato_trae_lista_de_unidades_e_identificacion(db, esc, tmp_path):
    cid = _sesion(db, esc, [esc.arroz, esc.pollo])
    ruta = _excel(db, cid, [esc.arroz, esc.pollo], tmp_path / "conteo.xlsx")
    wb = openpyxl.load_workbook(ruta)
    ws = wb.worksheets[0]
    assert wb["_datos"].sheet_state == "hidden" and wb["_datos"]["B1"].value == cid
    assert ws.column_dimensions["G"].hidden
    encabezado = [ws.cell(5, c).value for c in range(1, 8)]
    assert encabezado[4:] == ["Contar en", "Cant. Física", "ID"]
    listas = [dv.formula1 for dv in ws.data_validations.dataValidation]
    assert '"Gramo,Saco 10 kg"' in listas


def test_cargar_excel_lleno_la_tabla_y_guarda_en_unidad_base(db, esc, sin_dialogos, tmp_path):
    from app.reports.conteo_excel import leer_excel_conteo
    from app.views.modulos.conteo_inventario import ConteoActivoDialog

    insumos = [esc.arroz, esc.pollo, esc.tomate, esc.aceite]
    cid = _sesion(db, esc, insumos)
    ruta = _excel(db, cid, insumos, tmp_path / "conteo.xlsx")
    _llenar(ruta, {"Arroz": ("Saco 10 kg", 2), "Pollo": (None, 1500), "Aceite": ("Mililitro", "750,5")})  # tomate vacío

    dlg = ConteoActivoDialog(db, cid)
    fila_tomate = dlg._fila_por_insumo[esc.tomate]
    dlg.tbl_ingreso.cellWidget(fila_tomate, 5).setValue(321)          # ya escaneado: no se debe tocar
    res = dlg.aplicar_cantidades(leer_excel_conteo(ruta))
    assert (res["cargadas"], res["vacias"], res["problemas"], res["rechazado"]) == (3, 1, [], None)
    fila_arroz = dlg._fila_por_insumo[esc.arroz]
    assert dlg.tbl_ingreso.cellWidget(fila_arroz, 4).currentText().startswith("Saco 10 kg")
    assert dlg.tbl_ingreso.cellWidget(fila_tomate, 5).value() == 321

    dlg._guardar_cantidades()
    contado = dict(db.fetch_all("SELECT insumo_id, cantidad_contada FROM detalle_conteo_inventario WHERE conteo_id=?",
                                (cid,)))
    assert contado[esc.arroz] == approx(20000)          # 2 sacos × 10 000 g
    assert contado[esc.pollo] == approx(1500)           # vacío en «Contar en» = unidad base
    assert contado[esc.aceite] == approx(750.5)         # «750,5» con coma decimal
    assert contado[esc.tomate] == approx(321)
    dif = db.fetch_one("SELECT diferencia FROM detalle_conteo_inventario WHERE conteo_id=? AND insumo_id=?",
                       (cid, esc.arroz))[0]
    assert dif == approx(20000 - 5000)                  # teórico: 5 000 g de stock inicial


def test_errores_se_informan_por_fila(db, esc, sin_dialogos, tmp_path):
    from app.reports.conteo_excel import leer_excel_conteo
    from app.views.modulos.conteo_inventario import ConteoActivoDialog

    cid = _sesion(db, esc, [esc.arroz, esc.pollo])
    ruta = _excel(db, cid, [esc.arroz, esc.pollo], tmp_path / "conteo.xlsx")
    _llenar(ruta, {"Arroz": ("Bulto 50 lb", 1), "Pollo": (None, "doce")})
    wb = openpyxl.load_workbook(ruta)
    ws = wb.worksheets[0]
    ws.cell(ws.max_row + 1, 2, "Tomate")              # insumo que no está en la sesión
    ws.cell(ws.max_row, 6, -3)
    wb.save(ruta)
    datos = leer_excel_conteo(ruta)
    res = ConteoActivoDialog(db, cid).aplicar_cantidades(datos)
    assert res["cargadas"] == 0
    texto = "\n".join(res["problemas"])
    assert "Bulto 50 lb" in texto and "no reconocida" in texto
    assert "«doce» no es un número" in texto and "negativa" in texto


def test_excel_de_otra_sesion_se_rechaza(db, esc, sin_dialogos, tmp_path):
    from app.reports.conteo_excel import leer_excel_conteo
    from app.views.modulos.conteo_inventario import ConteoActivoDialog

    otra = _sesion(db, esc, [esc.arroz])
    actual = _sesion(db, esc, [esc.arroz])
    ruta = _excel(db, otra, [esc.arroz], tmp_path / "otra.xlsx")
    _llenar(ruta, {"Arroz": (None, 999)})
    dlg = ConteoActivoDialog(db, actual)
    res = dlg.aplicar_cantidades(leer_excel_conteo(ruta))
    assert res["rechazado"] and f"#{otra}" in res["rechazado"]
    assert dlg.tbl_ingreso.cellWidget(dlg._fila_por_insumo[esc.arroz], 5).value() == 0


def test_formato_anterior_sin_identificacion_busca_por_nombre(db, esc, sin_dialogos, tmp_path):
    from app.reports.conteo_excel import leer_excel_conteo
    from app.views.modulos.conteo_inventario import ConteoActivoDialog

    cid = _sesion(db, esc, [esc.arroz])
    ruta = tmp_path / "viejo.xlsx"   # formato v1: # | Descripción | Unidad Base | Presentaciones | Cant. Física
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["#", "Descripción del Insumo", "Unidad Base", "Presentaciones Disponibles", "Cant. Física"])
    ws.append([1, "ARROZ", "Gramo", "Saco 10 kg", 4200])
    wb.save(ruta)
    dlg = ConteoActivoDialog(db, cid)
    res = dlg.aplicar_cantidades(leer_excel_conteo(str(ruta)))
    assert res["cargadas"] == 1 and "formato anterior" in res["avisos"][0]
    assert dlg.tbl_ingreso.cellWidget(dlg._fila_por_insumo[esc.arroz], 5).value() == 4200


def test_toma_de_inventario_grande_es_rapida(db, esc, sin_dialogos, monkeypatch):
    """Con cientos de insumos, crear la sesión, guardar y aplicar no debe congelar la app (macOS la marca como
    «no responde» tras ~2 s): una sola confirmación por operación."""
    import time

    import app.views.modulos.conteo_inventario as ci

    u = db.fetch_one("SELECT id FROM unidades_medida LIMIT 1")[0]
    with db.transaccion():
        for i in range(400):
            iid = db.execute_query("INSERT INTO insumos (nombre, unidad_base_id, stock_actual) VALUES (?,?,5)",
                                   (f"Masivo {i:03d}", u)).lastrowid
            db.execute_query("INSERT INTO presentaciones_compra (insumo_id, nombre, cantidad_contenido, precio_compra, "
                             "costo_unitario_calculado) VALUES (?, 'Caja', 10, 1, 0.1)", (iid,))
    monkeypatch.setattr(ci, "_open_file", lambda p: None)
    t = time.time()
    ci.NuevoConteoDialog(db)._crear()
    cid = db.fetch_one("SELECT MAX(id) FROM conteos_inventario")[0]
    act = ci.ConteoActivoDialog(db, cid)
    act._guardar_cantidades()
    assert time.time() - t < 3.0
    assert db.fetch_one("SELECT COUNT(*) FROM detalle_conteo_inventario WHERE conteo_id=? AND cantidad_contada IS NOT NULL",
                        (cid,))[0] >= 400
