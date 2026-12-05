"""MES COMPLETO — septiembre 2025 con datos reales del cliente (ver escenario_sep2025.py y docs/demo_septiembre_2025.md).

Cada número se calcula dos veces: con la app (controladores reales sobre la base construida) y con el plan del mes
(Python puro, sin la app). Además se cuadra contra el estado de resultados de la contadora, con las diferencias
explicadas. La base se construye una sola vez para todo el módulo.
"""
import pytest

import escenario_sep2025 as S

approx = pytest.approx


@pytest.fixture(scope="module")
def mes(tmp_path_factory, qapp):
    from PyQt5.QtWidgets import QMessageBox

    from app.database.connection import DatabaseManager

    db = DatabaseManager(str(tmp_path_factory.mktemp("sep2025") / "sep2025.db"))
    with pytest.MonkeyPatch.context() as mp:  # el diálogo de presupuesto avisa con QMessageBox
        for nombre in ("information", "warning", "critical"):
            mp.setattr(QMessageBox, nombre, staticmethod(lambda *a, **k: QMessageBox.Ok))
        mp.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Yes))
        e = S.construir(db)
        S.preparar_presupuesto(db, e)
    yield db, e
    db.conn.close()


def _pyl(db):
    from app.controllers.rentabilidad_controller import RentabilidadController

    return RentabilidadController(db).pyl_mensual(S.ANIO, S.MES)


def _cierre(db):
    from app.controllers.cierre_mes_controller import cierre_mes

    return {s["clave"]: s for s in cierre_mes(db, S.ANIO, S.MES)["secciones"]}


# ---------------------------------------------------------------------------------------------- ventas
def test_ventas_por_plato_y_caja(mes):
    db, e = mes
    p = e.plan
    v = _cierre(db)["ventas"]["valores"]
    assert v["platos"] == approx(p.total_platos, abs=0.01)
    assert v["caja"] == approx(sum(d["total"] for d in p.diario.values()), abs=0.01)
    assert v["sobrante"] == approx(S.SOBRANTE_MES) and abs(v["no_explicada"]) < 0.05
    assert _pyl(db)["ventas"] == approx(v["caja"])
    # Contra la contadora: ventas por plato ≈ ventas no gravadas (solo redondeo de cantidades enteras)
    assert abs(p.total_platos - S.CONTADORA["ventas_no_gravadas"]) < S.CONTADORA["ventas_no_gravadas"] * 0.001
    # 115 platos del POS con venta > 0 y 30 días
    assert len(p.ventas) == 30 and len(e.plato) == len(p.platos) >= 100


# ---------------------------------------------------------------------------------------------- inventario
def test_kardex_descuenta_lo_que_dicen_las_recetas(mes):
    db, e = mes
    p = e.plan
    for k, iid in e.insumo.items():
        vendido = -db.fetch_one("SELECT COALESCE(SUM(cantidad),0) FROM movimientos_inventario "
                                "WHERE insumo_id=? AND tipo_movimiento='VENTA'", (iid,))[0]
        assert vendido == approx(p.consumo[k], rel=1e-6, abs=1e-6), k
        comprado = db.fetch_one("SELECT COALESCE(SUM(cantidad),0) FROM movimientos_inventario "
                                "WHERE insumo_id=? AND tipo_movimiento='COMPRA'", (iid,))[0]
        assert comprado * p.precio_u[k] == approx(p.compras[k], abs=0.02), k
        stock, costo = db.fetch_one("SELECT stock_actual, costo_unitario FROM insumos WHERE id=?", (iid,))
        assert stock == approx(p.inicial[k], abs=0.01), k          # el conteo de cierre encontró lo del inicio
        assert costo == approx(p.precio_u[k], abs=1e-6), k          # precio constante (la app redondea a 6 decimales)


def test_cierre_inventario_consumo_real_contra_teorico(mes):
    db, e = mes
    p = e.plan
    inv = _cierre(db)["inventario"]
    v = inv["valores"]
    assert inv["estado"] == "OK" and not v["descuadres"]
    valor_ini = sum(p.inicial[k] * p.precio_u[k] for k in S.INSUMOS)
    assert v["inicial"] == approx(valor_ini, abs=0.05) and v["final"] == approx(valor_ini, abs=0.05)
    assert v["compras"] == approx(sum(p.compras.values()), abs=0.01)
    assert v["real"] == approx(sum(p.compras.values()), abs=0.05)              # inventario estable
    teorico = sum(p.consumo[k] * p.precio_u[k] for k in S.INSUMOS)
    assert v["teorico"] == approx(teorico, abs=0.05)
    assert v["merma"] == approx(v["real"] - v["teorico"]) and v["ajustes"] == approx(-v["merma"], abs=0.05)
    assert v["cobertura"] > 95
    por_cat = {c["categoria"]: c for c in inv["categorias"]}
    for cat in S.CATEGORIAS_COMPRA:
        assert por_cat[cat]["compras"] == approx(S.CONTADORA["costo"][cat], abs=0.01), cat


# ---------------------------------------------------------------------------------------------- compras y costo
def test_costo_de_ventas_igual_a_la_contadora_sin_gas(mes):
    db, _e = mes
    pyl = _pyl(db)
    assert pyl["costo_real"] == approx(S.CONTADORA["costo_total"] - S.CONTADORA["costo"]["Gas"], abs=0.01)
    c = _cierre(db)["compras"]
    assert c["estado"] == "OK" and c["valores"]["diferencia"] == approx(0, abs=0.01)


def test_costo_por_plato(mes):
    from app.controllers.costeo_controller import CosteoController

    db, e = mes
    pu = e.plan.precio_u
    c = CosteoController(db)
    casos = {"COMBO01": 300 * pu["pollo"] + 4 * pu["sazon"],
             "COMPL07": 155 * pu["pescado"] + 25 * pu["aceite"] + 3 * pu["sazon"],
             "ACOMP01": 150 * pu["papitas"] + 15 * pu["aceite"],
             "BEBID01": pu["soda"]}
    for cod, esperado in casos.items():
        assert c.costo_plato(e.plato[cod], "LOCAL")["ingredientes"] == approx(esperado, rel=1e-9), cod
    # Para llevar suma la fiambrera completa (el costeo la cuenta entera; el Kardex, el % para llevar)
    llevar = c.costo_plato(e.plato["COMBO01"], "LLEVAR")
    assert llevar["empaque"] == approx(pu["fiambrera"])
    # Desayunos y cafetería: costo = costo unitario real del POS
    hojaldre = e.plan.recetas["DES05"][0][1]
    assert c.costo_plato(e.plato["DES05"], "LOCAL")["ingredientes"] == approx(hojaldre)


def test_indirectos_por_plato(mes):
    from app.controllers.costeo_controller import CosteoController

    db, e = mes
    pool = CosteoController(db).pool_indirectos(S.MES, S.ANIO)
    assert pool["total_gastos"] == approx(sum(g[3] for g in S.GASTOS), abs=0.01)
    assert pool["planilla"] == approx(_cierre(db)["planilla"]["valores"]["total"])
    assert pool["platos"] == sum(e.plan.total_por_codigo().values())
    assert pool["por_plato"] == approx((pool["total_gastos"] + pool["planilla"]) / pool["platos"])


# ---------------------------------------------------------------------------------------------- planilla y gastos
def test_planilla_devengada_y_pagada(mes):
    from app.utils.calculo_planilla import cargar_config

    db, _e = mes
    pl = _cierre(db)["planilla"]
    v = pl["valores"]
    assert pl["estado"] == "OK"
    assert v["bruto"] == approx(S.CONTADORA["gastos"]["Salarios"], abs=0.005)
    assert v["salarios_pagados"] == approx(S.CONTADORA["gastos"]["Salarios"], abs=0.005)
    assert v["css_pagada"] == approx(S.CONTADORA["gastos"]["CSS"])
    _rec, pcts = cargar_config(db)
    ss, se, riesgo = (pcts.get(k, 0) / 100 for k in ("seguro_social_empleador", "seguro_educativo_empleador",
                                                      "riesgos_profesionales_empleador"))
    assert v["patronal"] == approx(v["bruto"] * (ss + se + riesgo), rel=1e-6)
    assert v["total"] == approx(v["bruto"] + v["patronal"] + v["provisiones"])
    assert v["por_pagar"] == approx(v["total"] - v["salarios_pagados"] - v["css_pagada"])


def test_gastos_por_tipo_iguales_a_lo_registrado(mes):
    from app.utils.gastos_reales import ejecutado_gastos_mes

    db, _e = mes
    esperado = {}
    for _f, _canal, _b, monto, tipo in S.GASTOS:
        esperado[tipo] = esperado.get(tipo, 0) + monto
    assert ejecutado_gastos_mes(db, S.MES, S.ANIO) == approx(esperado)
    g = _cierre(db)["gastos"]
    assert g["estado"] == "OK" and g["valores"]["sin_clasificar"] == approx(0, abs=0.01)


# ---------------------------------------------------------------------------------------------- presupuesto
def test_presupuesto_contra_ejecutado(mes):
    from app.utils.calculo_presupuesto import calcular_compras
    from app.views.modulos.presupuestos import ControlPresupuestoDialog

    db, e = mes
    rep = db.fetch_one("SELECT MAX(id) FROM reportes_ventas")[0]
    compras, planilla, gastos = db.fetch_one(
        "SELECT monto_total, monto_planilla, monto_gastos FROM presupuestos WHERE id=?", (e.presupuesto,))
    assert compras == approx(calcular_compras(db, [rep])[1])
    assert planilla == approx(_cierre(db)["planilla"]["valores"]["total"])      # mismas horas que el mes
    assert gastos == approx(sum(S.GASTOS_PRESUPUESTO.values()))
    dlg = ControlPresupuestoDialog(db, e.presupuesto, 1, S.MES, S.ANIO)
    ejecutado = {}
    for i in range(dlg.tree.topLevelItemCount()):
        it = dlg.tree.topLevelItem(i)
        ejecutado[it.text(0)] = float(it.text(2).replace("$", "").replace(",", ""))
    compras_ejec = sum(v for k, v in ejecutado.items() if k not in ("PLANILLA", "GASTOS FIJOS"))
    assert compras_ejec == approx(sum(e.plan.compras.values()), abs=0.05)


# ---------------------------------------------------------------------------------------------- P&L y contadora
def test_pyl_y_conciliacion_con_la_contadora(mes):
    db, e = mes
    pyl = _pyl(db)
    gastos_caja = sum(g[3] for g in S.GASTOS) + S.CONTADORA["gastos"]["Salarios"]
    assert pyl["total_gastos"] == approx(gastos_caja, abs=0.01)
    assert pyl["utilidad_neta"] == approx(pyl["ventas"] - pyl["costo_real"] - pyl["total_gastos"])
    # Utilidad de la contadora = utilidad de la app + diferencias explicadas:
    #   + otros ingresos que no pasan por el POS  − depreciación (no es salida de caja)
    #   + diferencia de redondeo de las ventas por plato
    #   (gas: costo para la contadora y gasto en la app; sobrante: menos gasto para ella y más venta en la app → 0)
    redondeo = S.CONTADORA["ventas_no_gravadas"] - e.plan.total_platos
    explicada = S.CONTADORA["otros_ingresos"] - S.CONTADORA["gastos"]["Depreciación"] + redondeo
    assert S.CONTADORA["utilidad_neta"] == approx(pyl["utilidad_neta"] + explicada, abs=0.02)


def test_cierre_de_mes_completo_en_verde(mes):
    from app.controllers.cierre_mes_controller import cierre_mes, exportar_cierre

    db, _e = mes
    c = cierre_mes(db, S.ANIO, S.MES)
    assert c["ok"], [(s["clave"], s["nota"]) for s in c["secciones"] if s["estado"] != "OK"]
    import tempfile, os, openpyxl
    ruta = os.path.join(tempfile.mkdtemp(), "cierre.xlsx")
    exportar_cierre(c, ruta, "Italos (demo)")
    assert "Resumen" in openpyxl.load_workbook(ruta).sheetnames


def test_pestana_cierre_de_mes_en_rentabilidad(mes):
    from app.views.modulos.rentabilidad_view import RentabilidadView

    db, _e = mes
    v = RentabilidadView(db)
    v.spn_anio.setValue(S.ANIO)
    v.cmb_mes.setCurrentIndex(S.MES - 1)
    v.tabs.setCurrentIndex(3)
    assert "6 de 6 secciones cuadran" in v.lbl_cierre_estado.text()
    titulos = [v.tree_cierre.topLevelItem(i).text(0) for i in range(v.tree_cierre.topLevelItemCount())]
    assert len(titulos) == 6 and all(t.startswith("✓") for t in titulos)
