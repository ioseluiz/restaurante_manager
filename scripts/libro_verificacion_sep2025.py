"""Libro de verificación manual del mes de demostración (septiembre 2025).

    python scripts/libro_verificacion_sep2025.py   # -> docs/demo_sep2025/Verificacion_Septiembre_2025.xlsx

Cada hoja trae los DATOS del mes y las FÓRMULAS de Excel que recalculan cada resultado de forma independiente,
junto al «Valor en la app» (leído de la app sobre la base del escenario) y una columna «Diferencia» que debe dar 0.
Así el cliente puede comprobar cualquier número con Excel, sin confiar en el programa.
"""
import os
import sys
import tempfile

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, RAIZ)
sys.path.insert(0, os.path.join(RAIZ, "tests", "e2e"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

SALIDA = os.path.join(RAIZ, "docs", "demo_sep2025", "Verificacion_Septiembre_2025.xlsx")


def _valores_app():
    """Construye el mes en una base temporal y lee los resultados con los controladores de la app."""
    from PyQt5.QtWidgets import QApplication, QMessageBox

    from app.controllers.cierre_mes_controller import cierre_mes
    from app.controllers.costeo_controller import CosteoController
    from app.controllers.rentabilidad_controller import RentabilidadController
    from app.database.connection import DatabaseManager
    from app.utils.gastos_reales import ejecutado_gastos_mes
    import escenario_sep2025 as S

    QApplication.instance() or QApplication(sys.argv)
    for nombre in ("information", "warning", "critical"):
        setattr(QMessageBox, nombre, staticmethod(lambda *a, **k: QMessageBox.Ok))
    db = DatabaseManager(os.path.join(tempfile.mkdtemp(), "verif.db"))
    e = S.construir(db)
    pyl = RentabilidadController(db).pyl_mensual(S.ANIO, S.MES)
    cierre = {s["clave"]: s for s in cierre_mes(db, S.ANIO, S.MES)["secciones"]}
    costeo = CosteoController(db)
    app = {
        "pyl": pyl, "cierre": cierre, "ejecutado": ejecutado_gastos_mes(db, S.MES, S.ANIO),
        "plato": {c: costeo.costo_plato(e.plato[c], "LOCAL")["ingredientes"] for c in ("COMBO01", "COMPL07", "ACOMP01", "COMBO07")},
        "vendido": {k: -db.fetch_one("SELECT COALESCE(SUM(cantidad),0) FROM movimientos_inventario WHERE insumo_id=? "
                                     "AND tipo_movimiento='VENTA'", (iid,))[0] for k, iid in e.insumo.items()},
        "pcts": __import__("app.utils.calculo_planilla", fromlist=["cargar_config"]).cargar_config(db)[1],
    }
    db.conn.close()
    return e.plan, app


def generar(ruta=SALIDA):
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter as L

    import escenario_sep2025 as S

    plan, app = _valores_app()
    rojo, gris, verde = (PatternFill("solid", fgColor=c) for c in ("A20F22", "EEEEEE", "E8F5E9"))
    blanco, negrita = Font(color="FFFFFF", bold=True), Font(bold=True)
    MON, CANT = '#,##0.00', '#,##0.000'

    wb = openpyxl.Workbook()

    def hoja(nombre, cabecera, anchos):
        ws = wb.create_sheet(nombre) if wb.sheetnames != ["Sheet"] else wb.active
        ws.title = nombre
        ws.append(cabecera)
        for c in ws[1]:
            c.fill, c.font = rojo, blanco
            c.alignment = Alignment(wrap_text=True, vertical="center")
        for i, a in enumerate(anchos, 1):
            ws.column_dimensions[L(i)].width = a
        ws.freeze_panes = "A2"
        return ws

    def comparar(ws, fila, etiqueta, celda_calc, valor_app, fmt=MON):
        """Fila «Cálculo Excel | Valor en la app | Diferencia» con la diferencia como fórmula."""
        ws.cell(fila, 1, etiqueta).font = negrita
        ws.cell(fila, 2, f"={celda_calc}").number_format = fmt
        ws.cell(fila, 3, round(valor_app, 6)).number_format = fmt
        ws.cell(fila, 4, f"=ROUND(B{fila}-C{fila},2)").number_format = MON
        for c in range(1, 5):
            ws.cell(fila, c).fill = verde

    # ---------------------------------------------------------------- Portada
    ws = hoja("Léame", ["Verificación manual — Septiembre 2025 (Italos)"], [130])
    texto = [
        "Este libro recalcula con fórmulas de Excel cada resultado del mes que muestra la app.",
        "En cada hoja, las filas verdes comparan: «Cálculo Excel» (fórmulas sobre los datos) · «Valor en la app» · "
        "«Diferencia» (debe dar 0).",
        "Datos reales del cliente: ventas por plato del POS (01/09–07/11/2025), estado de resultados de la contadora de "
        "septiembre 2025, precios del pedido del 30/10/2025, producción semanal y fichas Baño María.",
        "Lo que no existía se completó con supuestos (hoja «Supuestos»).",
        "Hojas: Supuestos · Ventas · Caja · Consumo teórico · Inventario · Costo por plato · Planilla · Gastos · P&L · "
        "Contadora.",
    ]
    for t in texto:
        ws.append([t])
    ws["A1"].font = Font(bold=True, size=14, color="FFFFFF")

    ws = hoja("Supuestos", ["Tema", "Supuesto"], [22, 140])
    for tema, sup in S.SUPUESTOS:
        ws.append([tema, sup])
        ws.cell(ws.max_row, 2).alignment = Alignment(wrap_text=True)

    # ---------------------------------------------------------------- Ventas por plato
    ws = hoja("Ventas", ["Código", "Plato", "Precio", "Cantidad del mes", "Venta = precio × cantidad"], [12, 40, 10, 16, 22])
    tot = plan.total_por_codigo()
    for cod in sorted(tot, key=lambda c: -plan.platos[c]["precio"] * tot[c]):
        r = ws.max_row + 1
        ws.append([cod, plan.platos[cod]["nombre"].title(), plan.platos[cod]["precio"], tot[cod], f"=C{r}*D{r}"])
        ws.cell(r, 5).number_format = MON
    ultima = ws.max_row
    ws.append(["", "TOTAL", "", f"=SUM(D2:D{ultima})", f"=SUM(E2:E{ultima})"])
    tot_ventas = f"Ventas!E{ws.max_row}"
    ws.cell(ws.max_row, 5).number_format = MON
    ws.append([])
    ws.append(["Comparación", "Cálculo Excel", "Valor en la app", "Diferencia"])
    comparar(ws, ws.max_row + 1, "Ventas por plato (Cierre de mes)", tot_ventas, app["cierre"]["ventas"]["valores"]["platos"])

    # ---------------------------------------------------------------- Caja
    ws = hoja("Caja", ["Fecha", "Ventas por plato", "Efectivo", "Tarjeta", "Yappy", "Sobrante",
                       "Total del día = cobros + sobrante"], [12, 16, 14, 14, 12, 12, 26])
    for f, d in plan.diario.items():
        r = ws.max_row + 1
        ws.append([f, d["venta_platos"], d["efectivo"], d["visa_mastercard"], d["yappy"], d["sobrante"], f"=C{r}+D{r}+E{r}+F{r}"])
    ultima = ws.max_row
    ws.append(["TOTAL"] + [f"=SUM({L(c)}2:{L(c)}{ultima})" for c in range(2, 8)])
    fila_tot = ws.max_row
    for c in range(2, 8):
        ws.cell(fila_tot, c).number_format = MON
    ws.append([])
    ws.append(["Comparación", "Cálculo Excel", "Valor en la app", "Diferencia"])
    comparar(ws, ws.max_row + 1, "Ventas del P&L (diario de caja)", f"G{fila_tot}", app["pyl"]["ventas"])
    comparar(ws, ws.max_row + 1, "Cobros = ventas por plato", f"C{fila_tot}+D{fila_tot}+E{fila_tot}",
             app["cierre"]["ventas"]["valores"]["cobros"])

    # ---------------------------------------------------------------- Consumo teórico (plato × insumo)
    ws = hoja("Consumo teórico", ["Código", "Plato", "Cantidad vendida", "Insumo", "Por porción",
                                  "Consumo = vendida × porción"], [12, 36, 16, 34, 14, 24])
    for cod, q in sorted(tot.items()):
        for ins, cant in plan.recetas.get(cod, []):
            r = ws.max_row + 1
            ws.append([cod, plan.platos[cod]["nombre"].title(), q, ins, cant, f"=C{r}*E{r}"])
        if cod.startswith(S.CON_FIAMBRERA):
            r = ws.max_row + 1
            ws.append([cod, plan.platos[cod]["nombre"].title() + " (para llevar)", q, "fiambrera",
                       S.PCT_PLATOS_LLEVAR / 100, f"=C{r}*E{r}"])
    fin_consumo = ws.max_row

    # ---------------------------------------------------------------- Inventario
    ws = hoja("Inventario", ["Insumo (clave)", "Nombre", "Categoría", "Precio presentación", "Contenido",
                             "Costo unitario = precio ÷ contenido", "Inicial (cant.)", "Compras ($)",
                             "Consumo teórico (cant.) = SUMIF", "Final contado (cant.)", "Inicial ($)", "Final ($)",
                             "Consumo real ($) = inicial + compras − final", "Consumo teórico ($)",
                             "No explicado ($) = real − teórico", "Kardex: vendido según la app (cant.)",
                             "Diferencia vendido"],
              [12, 34, 24, 12, 12, 16, 14, 14, 18, 14, 13, 13, 22, 16, 18, 18, 14])
    for k, (nombre, _u, cat, _col, _pres, contenido, precio) in S.INSUMOS.items():
        r = ws.max_row + 1
        ws.append([k, nombre, cat, precio, contenido, f"=D{r}/E{r}", plan.inicial[k], plan.compras[k],
                   f"=SUMIF('Consumo teórico'!D2:D{fin_consumo},A{r},'Consumo teórico'!F2:F{fin_consumo})",
                   plan.inicial[k], f"=G{r}*F{r}", f"=J{r}*F{r}", f"=K{r}+H{r}-L{r}", f"=I{r}*F{r}", f"=M{r}-N{r}",
                   round(app["vendido"][k], 6), f"=ROUND(I{r}-P{r},3)"])
        for c in (6,):
            ws.cell(r, c).number_format = '0.000000'
        for c in (8, 11, 12, 13, 14, 15):
            ws.cell(r, c).number_format = MON
    ultima = ws.max_row
    ws.append(["TOTAL", "", "", "", "", "", "", f"=SUM(H2:H{ultima})", "", "", f"=SUM(K2:K{ultima})",
               f"=SUM(L2:L{ultima})", f"=SUM(M2:M{ultima})", f"=SUM(N2:N{ultima})", f"=SUM(O2:O{ultima})"])
    ft = ws.max_row
    for c in (8, 11, 12, 13, 14, 15):
        ws.cell(ft, c).number_format = MON
    v = app["cierre"]["inventario"]["valores"]
    ws.append([])
    ws.append(["Comparación", "Cálculo Excel", "Valor en la app", "Diferencia"])
    for etiqueta, celda, valor in (("Inventario inicial", f"K{ft}", v["inicial"]), ("Compras recibidas", f"H{ft}", v["compras"]),
                                   ("Inventario final", f"L{ft}", v["final"]), ("Consumo real", f"M{ft}", v["real"]),
                                   ("Consumo teórico", f"N{ft}", v["teorico"]), ("No explicado (merma)", f"O{ft}", v["merma"])):
        comparar(ws, ws.max_row + 1, etiqueta, celda, valor)

    # ---------------------------------------------------------------- Costo por plato
    ws = hoja("Costo por plato", ["Plato", "Insumo", "Porción", "Costo unitario", "Costo = porción × costo unitario"],
              [16, 30, 12, 16, 26])
    inv_fila = {k: i + 2 for i, k in enumerate(S.INSUMOS)}
    r = 2  # filas explícitas (ws.append de una fila vacía desfasa ws.max_row)
    for cod in ("COMBO01", "COMPL07", "ACOMP01", "COMBO07"):
        inicio = r
        for ins, cant in plan.recetas[cod]:
            for c, v in enumerate((cod, ins, cant, f"=Inventario!F{inv_fila[ins]}", f"=C{r}*D{r}"), 1):
                ws.cell(r, c, v)
            ws.cell(r, 4).number_format = '0.000000'
            r += 1
        comparar(ws, r, f"{cod} {plan.platos[cod]['nombre'].title()}", f"SUM(E{inicio}:E{r - 1})",
                 app["plato"][cod], '#,##0.0000')
        r += 2

    # ---------------------------------------------------------------- Planilla
    p = app["pcts"]
    ws = hoja("Planilla", ["Colaborador", "Puesto", "Salario por hora", "Horas 1ª quincena", "Horas 2ª quincena",
                           "Bruto = tarifa × horas", "SS patronal", "SE patronal", "Riesgo profesional",
                           "XIII mes", "Vacaciones", "Prima (indefinidos)", "Costo total", "Contrato"],
              [22, 20, 12, 12, 12, 16, 12, 12, 14, 12, 12, 14, 14, 12])
    ws.append(["% (Parámetros de planilla)", "", "", "", "", "", p.get("seguro_social_empleador", 0) / 100,
               p.get("seguro_educativo_empleador", 0) / 100, p.get("riesgos_profesionales_empleador", 0) / 100,
               p.get("provision_decimo", 0) / 100, p.get("provision_vacaciones", 0) / 100,
               p.get("provision_prima_antiguedad", 0) / 100])
    for c in range(7, 13):
        ws.cell(2, c).number_format = '0.00%'
    for nom, ape, puesto, tarifa, h1, h2, contrato in S.EMPLEADOS:
        r = ws.max_row + 1
        ws.append([f"{nom} {ape}", puesto, tarifa, h1, h2, f"=C{r}*(D{r}+E{r})", f"=F{r}*G$2", f"=F{r}*H$2",
                   f"=F{r}*I$2", f"=F{r}*J$2", f"=F{r}*K$2", f'=IF(N{r}="INDEFINIDO",F{r}*L$2,0)',
                   f"=SUM(F{r}:L{r})", contrato])
        for c in range(6, 14):
            ws.cell(r, c).number_format = MON
    ultima = ws.max_row
    ws.append(["TOTAL", "", "", "", ""] + [f"=SUM({L(c)}3:{L(c)}{ultima})" for c in range(6, 14)])
    ft = ws.max_row
    for c in range(6, 14):
        ws.cell(ft, c).number_format = MON
    pl = app["cierre"]["planilla"]["valores"]
    ws.append([])
    ws.append(["Comparación", "Cálculo Excel", "Valor en la app", "Diferencia"])
    comparar(ws, ws.max_row + 1, "Salario bruto (contadora: 4 912.39)", f"F{ft}", pl["bruto"])
    comparar(ws, ws.max_row + 1, "Cargas patronales (SS + SE + riesgo)", f"G{ft}+H{ft}+I{ft}", pl["patronal"])
    comparar(ws, ws.max_row + 1, "Provisiones", f"J{ft}+K{ft}+L{ft}", pl["provisiones"])
    comparar(ws, ws.max_row + 1, "Costo devengado total", f"M{ft}", pl["total"])

    # ---------------------------------------------------------------- Gastos
    ws = hoja("Gastos", ["Fecha", "Canal", "Beneficiario", "Monto", "Tipo de gasto"], [12, 26, 30, 12, 30])
    for g in S.GASTOS:
        ws.append(list(g[:3]) + [g[3], g[4]])
    ultima = ws.max_row
    ws.append(["", "", "TOTAL", f"=SUM(D2:D{ultima})", ""])
    ft = ws.max_row
    ws.append([])
    ws.append(["Comparación", "Cálculo Excel", "Valor en la app", "Diferencia"])
    for tipo, monto in sorted(app["ejecutado"].items()):
        comparar(ws, ws.max_row + 1, tipo, f'SUMIF(E2:E{ultima},"{tipo}",D2:D{ultima})', monto)
    gastos_fila = ft

    # ---------------------------------------------------------------- P&L
    ws = hoja("P&L", ["Rubro", "Cálculo Excel", "Valor en la app", "Diferencia"], [44, 18, 18, 14])
    caja_tot = f"Caja!G{len(plan.diario) + 2}"
    comparar(ws, 2, "Ventas (diario de caja)", caja_tot, app["pyl"]["ventas"])
    comparar(ws, 3, "Costo de ventas pagado (= compras)", f"Inventario!H{len(S.INSUMOS) + 2}", app["pyl"]["costo_real"])
    comparar(ws, 4, "Utilidad bruta", "B2-B3", app["pyl"]["utilidad_bruta"])
    comparar(ws, 5, "Gastos operativos (gastos + salarios pagados)", f"Gastos!D{gastos_fila}+Planilla!F{9}",
             app["pyl"]["total_gastos"])
    comparar(ws, 6, "Utilidad neta", "B4-B5", app["pyl"]["utilidad_neta"])

    # ---------------------------------------------------------------- Contadora
    ws = hoja("Contadora", ["Rubro", "Contadora (sept. 2025)", "App", "Diferencia", "Explicación"], [40, 18, 14, 14, 80])
    filas = [
        ("Ventas no gravadas / por plato", S.CONTADORA["ventas_no_gravadas"], "=" + tot_ventas,
         "Redondeo a cantidades enteras de platos por día"),
        ("Otros ingresos", S.CONTADORA["otros_ingresos"], 0, "No pasan por el POS ni por la caja: no están en la app"),
        ("Sobrante de caja (en ventas de la app)", 0, f"=Caja!F{len(plan.diario) + 2}",
         "La contadora lo registra como gasto negativo (−752.45); la app lo suma a ventas"),
        ("Costo de venta sin gas", S.CONTADORA["costo_total"] - S.CONTADORA["costo"]["Gas"], "='P&L'!B3", "Igual"),
        ("Gas", S.CONTADORA["costo"]["Gas"], 0, "Costo de venta para la contadora; gasto operativo en la app"),
        ("Gastos (sin depreciación ni faltantes/sobrantes)",
         S.CONTADORA["total_gastos"] - S.CONTADORA["gastos"]["Depreciación"] - S.CONTADORA["gastos"]["Faltantes y sobrantes"],
         f"='P&L'!B5-{S.CONTADORA['costo']['Gas']}", "Igual (sin el gas)"),
        ("Depreciación", S.CONTADORA["gastos"]["Depreciación"], 0, "No es salida de caja: la app (base caja) no la registra"),
        ("Utilidad neta", S.CONTADORA["utilidad_neta"], "='P&L'!B6",
         "Contadora = app + otros ingresos − depreciación − redondeo de ventas"),
    ]
    for rubro, cont, app_v, expl in filas:
        r = ws.max_row + 1
        ws.append([rubro, cont, app_v, f"=ROUND(B{r}-C{r},2)", expl])
        for c in (2, 3, 4):
            ws.cell(r, c).number_format = MON
    r = ws.max_row + 2
    ws.cell(r, 1, "Utilidad app + otros ingresos − depreciación + (ventas contadora − ventas por plato)").font = negrita
    ws.cell(r, 2, f"=C9+B3-B8+(B2-C2)").number_format = MON
    ws.cell(r, 3, "debe igualar la utilidad de la contadora →")
    ws.cell(r, 4, f"=ROUND(B{r}-B9,2)").number_format = MON

    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    wb.save(ruta)
    return ruta


if __name__ == "__main__":
    print("Libro generado:", generar())
